"""Reproducible measurements for BENCHMARKS.md.

    python backend/scripts/benchmark.py                                # statistics simulations only
    python backend/scripts/benchmark.py --api http://127.0.0.1:8130    # also time the HTTP API (demo mode; RESETS the demo DB)

The simulations draw binomial counts from KNOWN rates (seeded) and check how often the intervals used by the app
contain the true value, and how often the app's decision rule declares a winner. They describe the methods, not any
real campaign.
"""
from __future__ import annotations

import argparse
import json
import math
import platform
import random
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))

from app.services.stats import compare, newcombe_diff, wilson, z_for  # noqa: E402

SIMS = 20_000
SEED = 20261127


def binom(rng: random.Random, n: int, p: float) -> int:
    return rng.binomialvariate(n, p) if hasattr(rng, "binomialvariate") else sum(rng.random() < p for _ in range(n))


def wald(s: int, n: int, conf: float) -> tuple[float, float]:
    p = s / n
    h = z_for(conf) * math.sqrt(p * (1 - p) / n)
    return max(0.0, p - h), min(1.0, p + h)


def single_coverage(rng, n, p, conf=0.95):
    w = wd = 0
    widths = []
    for _ in range(SIMS):
        s = binom(rng, n, p)
        lo, hi = wilson(s, n, conf)
        w += lo <= p <= hi
        widths.append(hi - lo)
        lo2, hi2 = wald(s, n, conf)
        wd += lo2 <= p <= hi2
    return {"n": n, "p": p, "wilson_coverage": round(w / SIMS, 4), "wald_coverage_for_comparison": round(wd / SIMS, 4),
            "median_wilson_width": round(statistics.median(widths), 6)}


def diff_coverage(rng, n1, n2, p1, p2, conf=0.95):
    cov = 0
    for _ in range(SIMS):
        _, lo, hi = newcombe_diff(binom(rng, n1, p1), n1, binom(rng, n2, p2), n2, conf)
        cov += lo <= (p2 - p1) <= hi
    return {"n_a": n1, "n_b": n2, "p_a": p1, "p_b": p2, "newcombe_coverage": round(cov / SIMS, 4)}


def decision_rates(rng, n1, n2, p1, p2, min_sample):
    out = {"b_better": 0, "a_better": 0, "no_detectable_difference": 0, "insufficient_data": 0}
    for _ in range(SIMS):
        out[compare((binom(rng, n1, p1), n1), (binom(rng, n2, p2), n2), min_sample=min_sample)["verdict"]] += 1
    return {"n_a": n1, "n_b": n2, "p_a": p1, "p_b": p2, "min_sample": min_sample, **{k: round(v / SIMS, 4) for k, v in out.items()}}


def stats_benchmarks() -> dict:
    rng = random.Random(SEED)
    t0 = time.perf_counter()
    res = {
        "simulations_per_scenario": SIMS, "seed": SEED, "confidence": 0.95,
        "wilson_single_rate": [single_coverage(rng, n, p) for n, p in [(200, 0.02), (1000, 0.02), (13000, 0.03), (450, 0.035), (220, 0.09), (300, 0.5)]],
        "newcombe_difference": [diff_coverage(rng, *c) for c in [(32000, 13000, 0.030, 0.039), (13000, 13000, 0.025, 0.025),
                                                                 (447, 222, 0.035, 0.09), (150, 225, 0.04, 0.04), (13000, 12600, 0.012, 0.016)]],
        "decision_rule": {
            "null_equal_rates": decision_rates(rng, 13000, 13000, 0.025, 0.025, 1000),
            "null_unequal_split_70_30": decision_rates(rng, 30000, 13000, 0.03, 0.03, 1000),
            "real_lift_0.9pts_unequal": decision_rates(rng, 32000, 13000, 0.030, 0.039, 1000),
            "real_lift_0.4pts": decision_rates(rng, 13000, 12600, 0.012, 0.016, 1000),
            "tiny_lift_0.05pts": decision_rates(rng, 65000, 65000, 0.0055, 0.006, 1000),
        },
    }
    res["seconds"] = round(time.perf_counter() - t0, 1)
    return res


def pct(v: list[float], q: float) -> float:
    s = sorted(v)
    return round(s[max(0, math.ceil(q * len(s)) - 1)], 1)  # nearest-rank


def api_timings(base: str) -> dict:
    import httpx

    out: dict = {}
    with httpx.Client(base_url=base, timeout=120) as c:
        c.post("/api/demo/reset").raise_for_status()
        t0 = time.perf_counter()
        c.post("/api/demo/load", json={"include_metrics": False}).raise_for_status()
        out["demo_load_without_metrics_s"] = round(time.perf_counter() - t0, 2)
        csv = (ROOT / "sample-data/metrics/01-q4-launch-daily.csv").read_bytes()
        t0 = time.perf_counter()
        r = c.post("/api/metrics/import?actor=Benchmark", files={"file": ("q4.csv", csv, "text/csv")})
        r.raise_for_status()
        out["import_285_row_csv_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        t0 = time.perf_counter()
        c.post("/api/metrics/import?actor=Benchmark", files={"file": ("q4.csv", csv, "text/csv")}).raise_for_status()
        out["reimport_same_file_ms"] = round((time.perf_counter() - t0) * 1000, 1)

        camp = c.post("/api/campaigns", json={"name": "Benchmark campaign", "objective": "leads", "product": "Flow Analytics",
                                              "key_message": "Cut manual steps from monthly reporting", "cta": "Book a demo",
                                              "channels": ["email", "linkedin", "search_ad", "social"], "start_date": "2026-12-01",
                                              "end_date": "2026-12-31", "budget": "100.00", "landing_url": "https://www.northwind-flow.example/b",
                                              "actor": "Benchmark"}).json()
        gen = []
        for ch in ["email", "linkedin", "search_ad", "social"]:
            t0 = time.perf_counter()
            c.post("/api/assets/generate", json={"campaign_id": camp["id"], "channel": ch, "actor": "Benchmark"}).raise_for_status()
            gen.append((time.perf_counter() - t0) * 1000)
        out["generate_ab_pair_template_ms_median"] = round(statistics.median(gen), 1)
        for name, fn, n in [("brand_check", lambda: c.post("/api/brand-check", json={"channel": "email", "headline": "Guaranteed 40% faster close",
                                                                                     "body": "Act now", "cta": "Go"}), 50),
                            ("dashboard", lambda: c.get("/api/dashboard"), 30), ("experiments_list", lambda: c.get("/api/experiments"), 30)]:
            lat = []
            for _ in range(n):
                t0 = time.perf_counter()
                fn().raise_for_status()
                lat.append((time.perf_counter() - t0) * 1000)
            out[f"{name}_ms"] = {"n": n, "median": round(statistics.median(lat), 1), "p95_nearest_rank": pct(lat, 0.95)}
        c.post("/api/demo/reset").raise_for_status()
        c.post("/api/demo/load", json={"include_metrics": True}).raise_for_status()
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--api")
    ap.add_argument("--out", default=str(ROOT / "docs/benchmark-results.json"))
    a = ap.parse_args()
    result = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "machine": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
              "statistics": stats_benchmarks()}
    if a.api:
        result["api_timings"] = {"base": "local demo API (single process, local PostgreSQL 17)", **api_timings(a.api)}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
