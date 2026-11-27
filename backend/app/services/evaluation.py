"""Checks the analytics against the labelled synthetic ground truth (true click and conversion rates per asset slot)."""
from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import Asset, Experiment
from . import stats
from .workflow import analyse, totals_for


def slot_key(a: Asset) -> str:
    return f"{a.campaign.slug}/{a.channel}/{a.segment.name if a.segment else 'all'}/{a.variant}"


def evaluate(db: Session, s: Settings, sample_dir: Path) -> dict:
    gt_path = sample_dir / "ground_truth.json"
    if not gt_path.exists():
        return {"available": False, "reason": "ground_truth.json not found"}
    gt = json.loads(gt_path.read_text(encoding="utf-8"))
    rows, covered, n = [], {"ctr": 0, "cvr": 0}, {"ctr": 0, "cvr": 0}
    for a in db.scalars(select(Asset).order_by(Asset.id)):
        truth = gt["slots"].get(slot_key(a))
        if not truth:
            continue
        t = totals_for(db, a.id)
        if not t["rows"]:
            continue
        item = {"asset_id": a.id, "slot": slot_key(a), "rows": t["rows"]}
        for metric, (succ, trials), true in (("ctr", (t["ctr_clicks"], t["ctr_impressions"]), truth["ctr"]),
                                             ("cvr", (t["cvr_conversions"], t["cvr_clicks"]), truth["cvr"])):
            w = stats.wilson(succ, trials, s.confidence_level)
            if w is None:
                continue
            inside = w[0] <= true <= w[1]
            n[metric] += 1
            covered[metric] += inside
            item[metric] = {"true": true, "observed": succ / trials, "interval": [round(w[0], 6), round(w[1], 6)], "trials": trials, "covers_truth": inside}
        rows.append(item)
    exps = []
    for e in db.scalars(select(Experiment).order_by(Experiment.id)):
        truth = gt["experiments"].get(e.name)
        if not truth:
            continue
        r = analyse(db, e, s)
        d = r["difference"]
        true_diff = truth["true_b_minus_a"]
        exps.append({"id": e.id, "name": e.name, "metric": e.metric, "verdict": r["verdict"], "true_b_minus_a": true_diff,
                     "interval": None if d is None else [round(d["low"], 6), round(d["high"], 6)],
                     "interval_covers_truth": None if d is None else d["low"] <= true_diff <= d["high"],
                     "designed_as": truth["designed_as"]})
    return {
        "available": True, "confidence_level": s.confidence_level,
        "interval_coverage": {m: {"covered": covered[m], "n": n[m], "rate": round(covered[m] / n[m], 4) if n[m] else None} for m in n},
        "assets": rows, "experiments": exps,
        "method": "Wilson intervals per asset compared with the true rates used to simulate the data; with only a few dozen "
                  "intervals, coverage is a sanity check, not a calibration measurement (see BENCHMARKS.md for 20,000 simulations).",
    }
