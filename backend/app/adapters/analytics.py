"""Analytics adapters. Only a deterministic MOCK adapter ships: it simulates daily delivery data so the import path can be
exercised without an analytics account. It is labelled "mock_analytics" everywhere and its numbers are synthetic.

A real adapter (e.g. an ad platform or GA4 reporting API) would implement the same `fetch()` signature and return rows in
the generic import layout; none is included or claimed.
"""
from __future__ import annotations

import hashlib
import random
from datetime import date
from decimal import Decimal
from typing import Protocol

from ..services.simulate import daily_rows


class AnalyticsAdapter(Protocol):
    name: str

    def fetch(self, campaign_slug: str, utm_contents: list[str], start: date, end: date) -> list[dict]: ...


class MockAnalyticsAdapter:
    name = "mock_analytics"

    def fetch(self, campaign_slug: str, utm_contents: list[str], start: date, end: date) -> list[dict]:
        out = []
        days = (end - start).days + 1
        for content in sorted(utm_contents):
            seed = int(hashlib.sha256(f"{campaign_slug}|{content}|{start}|{end}".encode()).hexdigest()[:12], 16)
            rng = random.Random(seed)
            ctr = 0.004 + (seed % 300) / 10000  # 0.4% .. 3.4%, fixed per asset
            for r in daily_rows(rng, start=start, days=days, impressions_per_day=400 + seed % 900, true_ctr=ctr, true_cvr=0.06,
                                cpm=Decimal("18.00"), missing_clicks_p=0.05):
                out.append({**r, "utm_campaign": campaign_slug, "utm_content": content})
        return out
