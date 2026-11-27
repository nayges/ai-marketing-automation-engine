"""Deterministic simulation of daily delivery data for labelled synthetic experiments.

Used by the sample-data generator and by the mock analytics adapter. Every row is synthetic and the true rates are
known, so the analytics (intervals, verdicts) can be checked against ground truth.
"""
from __future__ import annotations

import random
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal


def daily_rows(rng: random.Random, *, start: date, days: int, impressions_per_day: int, true_ctr: float, true_cvr: float,
               cpm: Decimal, missing_day_p: float = 0.0, missing_clicks_p: float = 0.0, missing_conv_p: float = 0.0,
               missing_spend_p: float = 0.0) -> list[dict]:
    rows = []
    for i in range(days):
        if rng.random() < missing_day_p:
            continue  # no row at all for this day (export gap)
        impr = max(0, int(rng.gauss(impressions_per_day, impressions_per_day * 0.15)))
        clicks = rng.binomialvariate(impr, true_ctr) if impr else 0
        conv = rng.binomialvariate(clicks, true_cvr) if clicks else 0
        spend = (cpm * impr / 1000).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        row = {"date": (start + timedelta(days=i)).isoformat(), "impressions": impr, "clicks": clicks, "conversions": conv, "spend": spend}
        if rng.random() < missing_clicks_p:
            row["clicks"] = None
            row["conversions"] = None  # without clicks, conversions cannot be attributed either
        elif rng.random() < missing_conv_p:
            row["conversions"] = None
        if rng.random() < missing_spend_p:
            row["spend"] = None
        rows.append(row)
    return rows
