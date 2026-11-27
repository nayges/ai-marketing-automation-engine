"""Dashboard metrics, computed from database rows on every request. No stored or hand-entered KPI values."""
from __future__ import annotations

import statistics
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import Approval, Asset, Campaign, Experiment, Metric, MetricImport, Schedule
from . import stats
from .workflow import analyse, now_utc, schedule_state


def _ci(s: int, n: int, conf: float):
    w = stats.wilson(s, n, conf)
    return None if w is None else [round(w[0], 6), round(w[1], 6)]


def campaign_performance(db: Session, c: Campaign, s: Settings) -> dict:
    rows = list(db.scalars(select(Metric).where(Metric.campaign_id == c.id)))
    impr = sum(m.impressions or 0 for m in rows)
    ctr_i = sum(m.impressions for m in rows if m.impressions is not None and m.clicks is not None)
    ctr_c = sum(m.clicks for m in rows if m.impressions is not None and m.clicks is not None)
    cvr_c = sum(m.clicks for m in rows if m.clicks is not None and m.conversions is not None)
    cvr_v = sum(m.conversions for m in rows if m.clicks is not None and m.conversions is not None)
    conv = sum(m.conversions or 0 for m in rows)
    spend = sum((m.spend for m in rows if m.spend is not None), Decimal("0"))
    cpa_rows = [m for m in rows if m.spend is not None and m.conversions is not None]
    cpa_spend = sum((m.spend for m in cpa_rows), Decimal("0"))
    cpa_conv = sum(m.conversions for m in cpa_rows)
    complete = sum(1 for m in rows if None not in (m.impressions, m.clicks, m.conversions, m.spend))
    return {
        "campaign_id": c.id, "name": c.name, "slug": c.slug, "status": c.status, "rows": len(rows),
        "rows_complete": complete, "completeness": round(complete / len(rows), 4) if rows else None,
        "impressions": impr, "clicks_known": ctr_c, "conversions_known": conv,
        "ctr": str(stats.rate(ctr_c, ctr_i)) if ctr_i else None, "ctr_interval": _ci(ctr_c, ctr_i, s.confidence_level),
        "ctr_sample": ctr_i,
        "conversion_rate": str(stats.rate(cvr_v, cvr_c)) if cvr_c else None, "conversion_interval": _ci(cvr_v, cvr_c, s.confidence_level),
        "conversion_sample": cvr_c,
        "spend": f"{spend:.2f}", "currency": c.currency, "budget": f"{c.budget:.2f}",
        "cost_per_conversion": f"{(cpa_spend / cpa_conv).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)}" if cpa_conv else None,
        "cost_per_conversion_rows": len(cpa_rows),
        "spend_note": "spend is summed over days where it was reported; cost per conversion uses only days where both spend and conversions are known",
    }


def dashboard(db: Session, s: Settings) -> dict:
    campaigns = list(db.scalars(select(Campaign).order_by(Campaign.start_date)))
    assets = list(db.scalars(select(Asset)))
    approvals = list(db.scalars(select(Approval).order_by(Approval.id)))
    schedules = list(db.scalars(select(Schedule)))
    now = now_utc()

    turnaround = [(a.approved_at - a.created_at).total_seconds() / 3600 for a in assets if a.approved_at and a.status == "approved"]
    gen_ms = [a.generation_ms for a in assets if a.generation_ms is not None]
    by_asset: dict[int, list[Approval]] = {}
    for ap in approvals:
        by_asset.setdefault(ap.asset_id, []).append(ap)
    reviewed = len(by_asset)
    first_time = sum(1 for lst in by_asset.values() if lst[0].decision == "approved")
    decisions = Counter(ap.decision for ap in approvals)
    states = Counter(schedule_state(x, s, now)["state"] for x in schedules)
    findings = Counter(f["code"] for a in assets if a.status not in ("rejected",) for f in a.brand_findings)
    generated = sum(1 for a in assets if not a.generator.startswith("human"))
    capacity_h = generated * max(0.0, s.manual_minutes_per_draft - s.review_minutes_per_draft) / 60

    experiments = []
    for e in db.scalars(select(Experiment).order_by(Experiment.id)):
        r = analyse(db, e, s)
        experiments.append({"id": e.id, "name": e.name, "metric": e.metric, "status": e.status, "verdict": r["verdict"],
                            "a_rate": r["a"]["rate"], "b_rate": r["b"]["rate"], "a_trials": r["a"]["trials"], "b_trials": r["b"]["trials"],
                            "difference": r["difference"]})
    return {
        "campaigns": len(campaigns), "campaigns_by_status": dict(Counter(c.status for c in campaigns)),
        "assets": len(assets), "assets_by_status": dict(Counter(a.status for a in assets)),
        "assets_by_generator": dict(Counter(a.generator for a in assets)),
        "draft_turnaround_hours": {"median": round(statistics.median(turnaround), 2) if turnaround else None, "n": len(turnaround),
                                   "definition": "asset created → approved, for currently approved assets"},
        "generation_ms_median": round(statistics.median(gen_ms), 3) if gen_ms else None,
        "approval": {"assets_reviewed": reviewed, "approved_first_time": first_time,
                     "first_time_approval_rate": round(first_time / reviewed, 4) if reviewed else None,
                     "decisions": dict(decisions),
                     "approval_rate": round(decisions["approved"] / sum(decisions.values()), 4) if approvals else None,
                     "awaiting_review": sum(1 for a in assets if a.status == "in_review")},
        "brand_findings_by_code": dict(findings.most_common()),
        "assets_blocked_by_brand_rules": sum(1 for a in assets if a.blocking_findings and a.status not in ("rejected",)),
        "schedules": len(schedules), "schedule_states": dict(states),
        "publications": {"automatic": 0, "marked_published_by_people": sum(1 for x in schedules if x.status == "published_manually"),
                         "note": "The app never publishes. People post the approved content and mark the slot."},
        "metric_imports": db.query(MetricImport).count(), "metric_rows": db.query(Metric).count(),
        "performance": [campaign_performance(db, c, s) for c in campaigns],
        "experiments": experiments,
        "capacity_estimate": {
            "kind": "estimate: capacity, not cash savings", "hours": round(capacity_h, 2),
            "value_at_hourly_cost": f"{capacity_h * s.hourly_cost:.2f}",
            "formula": "generated drafts × (manual_minutes_per_draft − review_minutes_per_draft) / 60",
            "assumptions": {"manual_minutes_per_draft": s.manual_minutes_per_draft, "review_minutes_per_draft": s.review_minutes_per_draft,
                            "hourly_cost": s.hourly_cost, "drafts": generated},
            "cash_savings": None, "note": "Cash savings are not claimed: they exist only if paid hours or agency fees actually change.",
        },
        "confidence_level": s.confidence_level,
    }
