"""Campaign-metrics import (CSV). Idempotent: the same file twice is a no-op; re-imports upsert by (asset, day).

Accepted layouts (detected from the header row):
* generic:    date, utm_campaign, utm_content, impressions, clicks, conversions, spend
* ads_export: Day, Campaign, Ad, Impr., Clicks, Conversions, Cost   (typical ad-platform export; Campaign/Ad hold the UTM slugs)

Empty cells mean "missing" and are stored as NULL — never as zero — and an empty cell never erases a value that an
earlier import provided. Rows are rejected (with a reason) for unknown campaigns/assets, bad numbers, negative values,
clicks > impressions, conversions > clicks, dates outside the campaign window, or duplicates inside the file.
"""
from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Asset, Campaign, Metric, MetricImport
from .audit import audit

LAYOUTS = {
    "generic": {"date": "date", "utm_campaign": "campaign", "utm_content": "content", "impressions": "impressions", "clicks": "clicks",
                "conversions": "conversions", "spend": "spend"},
    "ads_export": {"day": "date", "campaign": "campaign", "ad": "content", "impr.": "impressions", "clicks": "clicks",
                   "conversions": "conversions", "cost": "spend"},
}
MAX_ROWS = 50_000
MAX_ERRORS = 200


class ImportError_(ValueError):
    pass


@dataclass
class ImportResult:
    batch: MetricImport
    created: bool


def _detect(header: list[str]) -> tuple[str, dict[int, str]]:
    norm = [h.strip().lower() for h in header]
    for name, mapping in LAYOUTS.items():
        if all(k in norm for k in mapping):
            return name, {norm.index(k): v for k, v in mapping.items()}
    raise ImportError_("Unrecognised header. Expected columns: " + "; ".join(", ".join(m) for m in LAYOUTS.values()))


def _int(v: str, name: str) -> int | None:
    v = v.strip().replace(",", "").replace("\u00a0", "")
    if v == "":
        return None
    if not v.isdigit():
        raise ValueError(f"{name} must be a whole number ≥ 0")
    return int(v)


def _money(v: str) -> Decimal | None:
    v = v.strip().replace(",", "").lstrip("$")
    if v == "":
        return None
    try:
        d = Decimal(v)
    except InvalidOperation as exc:
        raise ValueError("spend must be a number") from exc
    if d < 0 or d != d.quantize(Decimal("0.01")):
        raise ValueError("spend must be ≥ 0 with at most 2 decimals")
    return d


def _date(v: str) -> date:
    v = v.strip()
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            pass
    raise ValueError("date must be YYYY-MM-DD or YYYYMMDD")


def import_csv(db: Session, data: bytes, *, source: str, filename: str | None, actor: str) -> ImportResult:
    digest = hashlib.sha256(data).hexdigest()
    existing = db.scalars(select(MetricImport).where(MetricImport.sha256 == digest)).first()
    if existing:
        return ImportResult(existing, False)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ImportError_("File must be UTF-8 CSV") from exc
    reader = csv.reader(io.StringIO(text))
    try:
        header = next(reader)
    except StopIteration as exc:
        raise ImportError_("File is empty") from exc
    layout, cols = _detect(header)
    campaigns = {c.slug: c for c in db.scalars(select(Campaign))}
    assets = {a.utm_content: a for a in db.scalars(select(Asset))}
    seen: set[tuple[int, date]] = set()
    errors: list[dict] = []
    total = inserted = updated = missing = 0
    rejected = 0
    batch = MetricImport(source=source if source != "csv" else ("csv" if layout == "generic" else "ads_export_csv"), filename=(filename or "")[:200] or None,
                         sha256=digest, rows_total=0, rows_inserted=0, rows_updated=0, rows_rejected=0, rows_with_missing_values=0,
                         errors=[], imported_by=actor)
    db.add(batch)
    db.flush()

    def reject(row_no: int, reason: str):
        nonlocal rejected
        rejected += 1
        if len(errors) < MAX_ERRORS:
            errors.append({"row": row_no, "reason": reason})

    for row_no, raw in enumerate(reader, start=2):
        if not any(c.strip() for c in raw):
            continue
        total += 1
        if total > MAX_ROWS:
            raise ImportError_(f"Too many rows (max {MAX_ROWS})")
        rec = {cols[i]: (raw[i] if i < len(raw) else "") for i in cols}
        try:
            day = _date(rec["date"])
            impressions, clicks = _int(rec["impressions"], "impressions"), _int(rec["clicks"], "clicks")
            conversions, spend = _int(rec["conversions"], "conversions"), _money(rec["spend"])
        except ValueError as exc:
            reject(row_no, str(exc))
            continue
        camp = campaigns.get(rec["campaign"].strip().lower())
        if not camp:
            reject(row_no, "unknown campaign (utm_campaign)")
            continue
        asset = assets.get(rec["content"].strip().lower())
        if not asset or asset.campaign_id != camp.id:
            reject(row_no, "unknown asset for this campaign (utm_content)")
            continue
        if not camp.start_date <= day <= camp.end_date:
            reject(row_no, f"date {day} is outside the campaign window {camp.start_date}..{camp.end_date}")
            continue
        if impressions is not None and clicks is not None and clicks > impressions:
            reject(row_no, "clicks exceed impressions")
            continue
        if clicks is not None and conversions is not None and conversions > clicks:
            reject(row_no, "conversions exceed clicks")
            continue
        if (asset.id, day) in seen:
            reject(row_no, "duplicate asset/day inside this file")
            continue
        seen.add((asset.id, day))
        if None in (impressions, clicks, conversions, spend):
            missing += 1
        m = db.scalars(select(Metric).where(Metric.asset_id == asset.id, Metric.day == day)).first()
        values = {"impressions": impressions, "clicks": clicks, "conversions": conversions, "spend": spend}
        if m:
            merged = {k: (v if v is not None else getattr(m, k)) for k, v in values.items()}
            if merged["impressions"] is not None and merged["clicks"] is not None and merged["clicks"] > merged["impressions"] or \
               merged["clicks"] is not None and merged["conversions"] is not None and merged["conversions"] > merged["clicks"]:
                reject(row_no, "values conflict with earlier import for this asset/day")
                continue
            for k, v in merged.items():
                setattr(m, k, v)
            m.import_id = batch.id
            updated += 1
        else:
            db.add(Metric(campaign_id=camp.id, asset_id=asset.id, day=day, import_id=batch.id, **values))
            inserted += 1
    batch.rows_total, batch.rows_inserted, batch.rows_updated = total, inserted, updated
    batch.rows_rejected, batch.rows_with_missing_values, batch.errors = rejected, missing, errors
    db.flush()
    audit(db, actor, "metrics.imported", "metric_import", batch.id, layout=layout, rows=total, inserted=inserted, updated=updated,
          rejected=rejected, missing=missing, sha256=digest[:16])
    return ImportResult(batch, True)


def rows_to_csv(rows: list[dict]) -> bytes:
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(list(LAYOUTS["generic"]))
    for r in rows:
        w.writerow([r["date"], r["utm_campaign"], r["utm_content"], "" if r["impressions"] is None else r["impressions"],
                    "" if r["clicks"] is None else r["clicks"], "" if r["conversions"] is None else r["conversions"],
                    "" if r["spend"] is None else r["spend"]])
    return out.getvalue().encode()
