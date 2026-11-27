"""Seed command for the synthetic demo scenario.

    python -m app.seed               # audience, brand rules, campaigns, drafts, review history, schedules, metrics (idempotent)
    python -m app.seed --reset       # wipe everything first (demo databases only)
    python -m app.seed --reference-only   # only audience accounts and brand rules

Drafts are produced by the real generator and every review step goes through the real workflow functions; only the
timestamps of the historical steps are back-dated (they are part of the fictional scenario).
"""
from __future__ import annotations

import argparse
import csv
import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .config import Settings, get_settings
from .db import BACKEND_DIR, init_db, session_factory
from .models import Asset, AudienceAccount, BrandRule, Campaign, Experiment, Metric, Schedule, Segment

TABLES = "audit_events, experiments, metrics, metric_imports, schedules, approvals, assets, segments, campaigns, brand_rules, audience_accounts"


def sample_dir(s: Settings) -> Path:
    return Path(s.sample_data_dir) if s.sample_data_dir else BACKEND_DIR.parent / "sample-data"


def truncate_all(db: Session) -> None:
    # TRUNCATE (not DELETE) so the append-only audit trigger is not bypassed row by row; demo/test use only.
    db.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))


def _ts(v: str) -> datetime:
    return datetime.fromisoformat(v.replace("Z", "+00:00"))


def load_reference(db: Session, s: Settings) -> dict:
    d = sample_dir(s)
    added_acc = added_rules = 0
    if not db.scalar(select(func.count()).select_from(AudienceAccount)):
        with (d / "audience_accounts.csv").open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                db.add(AudienceAccount(**{**r, "last_activity_days": int(r["last_activity_days"])}))
                added_acc += 1
    for r in json.loads((d / "brand_rules.json").read_text(encoding="utf-8"))["rules"]:
        if not db.scalars(select(BrandRule).where(BrandRule.code == r["code"])).first():
            db.add(BrandRule(code=r["code"], kind=r["kind"], field=r.get("field", "any"), channel=r.get("channel"), pattern=r.get("pattern", ""),
                             severity=r["severity"], message=r["message"], active=True))
            added_rules += 1
    db.flush()
    return {"accounts_added": added_acc, "brand_rules_added": added_rules}


def load_scenario(db: Session, s: Settings, include_metrics: bool = True) -> dict:
    from .services import segments as seg
    from .services import workflow as wf
    from .services.metrics_import import import_csv

    ref = load_reference(db, s)
    d = sample_dir(s)
    sc = json.loads((d / "scenario.json").read_text(encoding="utf-8"))
    created = {"campaigns": 0, "assets": 0, "schedules": 0, "experiments": 0, "metric_imports": 0}

    segments = {}
    for sd in sc["segments"]:
        sg = db.scalars(select(Segment).where(Segment.name == sd["name"])).first()
        if not sg:
            rules = seg.validate_rules(sd["rules"])
            sg = Segment(name=sd["name"], description=seg.describe(rules), rules=rules, size=seg.count_matching(db, rules)[0], created_by="Sam Marketer")
            db.add(sg)
            db.flush()
        segments[sd["name"]] = sg

    campaigns = []
    for cd in sc["campaigns"]:
        c = db.scalars(select(Campaign).where(Campaign.name == cd["name"])).first()
        if not c:
            data = {**cd, "start_date": date.fromisoformat(cd["start_date"]), "end_date": date.fromisoformat(cd["end_date"]), "budget": Decimal(cd["budget"])}
            c = wf.create_campaign(db, data, cd["created_by"], s)
            c.status = cd["status"]
            created["campaigns"] += 1
        campaigns.append(c)

    assets: list[Asset] = []
    for ad in sc["assets"]:
        c = campaigns[ad["c"]]
        sg = segments.get(ad["segment"]) if ad["segment"] else None
        g = wf.generate_assets(db, c, ad["channel"], sg, [ad["variant"]], ad["by"], s, at=_ts(ad["at"]))[0]
        a = g.asset
        if g.created:
            created["assets"] += 1
            for step in ad["history"]:
                kind, who, at = step[0], step[1], _ts(step[2])
                if kind == "submit":
                    wf.submit_asset(db, a, who, s, at=at)
                elif kind == "edit":
                    wf.edit_asset(db, a, step[3], who, s, at=at)
                else:
                    wf.decide(db, a, kind, who, step[3], s, at=at)
            db.flush()
        assets.append(a)

    for idx, publish_at, created_at, published in sc["schedules"]:
        a = assets[idx]
        sch, new = wf.schedule_asset(db, a, _ts(publish_at), a.created_by, None, now=_ts(created_at))
        if new:
            sch.created_at = _ts(created_at)
            created["schedules"] += 1
            if published:
                wf.mark_published(db, sch, a.created_by, None, at=_ts(publish_at))

    for ed in sc["experiments"]:
        if not db.scalars(select(Experiment).where(Experiment.name == ed["name"])).first():
            wf.create_experiment(db, campaigns[ed["c"]], assets[ed["a"]], assets[ed["b"]], name=ed["name"], hypothesis=ed["hypothesis"],
                                 metric=ed["metric"], min_sample=ed["min_sample"], actor="Sam Marketer")
            created["experiments"] += 1

    if include_metrics:
        for fname in sc["metric_files"]:
            res = import_csv(db, (d / "metrics" / fname).read_bytes(), source="csv", filename=fname, actor="Sam Marketer")
            created["metric_imports"] += int(res.created)
    db.flush()
    return {**ref, **created, "totals": {"campaigns": db.query(Campaign).count(), "assets": db.query(Asset).count(),
                                          "schedules": db.query(Schedule).count(), "metric_rows": db.query(Metric).count()}}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reset", action="store_true", help="truncate all tables first (demo only)")
    ap.add_argument("--reference-only", action="store_true")
    args = ap.parse_args()
    s = get_settings()
    if args.reset and s.app_mode != "demo":
        raise SystemExit("--reset is only allowed in demo mode")
    init_db()
    with session_factory()() as db:
        if args.reset:
            truncate_all(db)
        out = load_reference(db, s) if args.reference_only else load_scenario(db, s)
        db.commit()
    print(json.dumps(out))


if __name__ == "__main__":
    main()
