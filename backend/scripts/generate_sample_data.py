"""Generates the synthetic demo scenario in sample-data/ (deterministic; run: python backend/scripts/generate_sample_data.py).

Everything is fictional: the company "Northwind Flow", its product "Flow Analytics", the 800 B2B audience accounts, the
reviewers' names and every metric. Delivery data is simulated from known TRUE rates (written to ground_truth.json) so
the A/B analysis can be checked against the truth. Deliberate imperfections: missing days, missing clicks/conversions/spend,
unequal traffic splits, an under-powered test, a brief with a banned claim, and a file of invalid rows.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.services.simulate import daily_rows  # noqa: E402
from app.services.utm import slug  # noqa: E402
from app.services.workflow import utm_content_for  # noqa: E402

SEED = 20261127
LANDING = "https://www.northwind-flow.example/flow-analytics"

SEGMENTS = [
    {"name": "Mid-size manufacturing & logistics", "rules": [{"attribute": "industry", "op": "in", "value": ["manufacturing", "logistics"]},
                                                               {"attribute": "company_size", "op": "in", "value": ["51-200", "201-1000"]}]},
    {"name": "Active trials", "rules": [{"attribute": "lifecycle_stage", "op": "eq", "value": "trial"}, {"attribute": "last_activity_days", "op": "lte", "value": 14}]},
    {"name": "Customers inactive 30+ days", "rules": [{"attribute": "lifecycle_stage", "op": "eq", "value": "customer"},
                                                        {"attribute": "last_activity_days", "op": "gte", "value": 30}]},
    {"name": "Large professional services & manufacturing", "rules": [{"attribute": "industry", "op": "in", "value": ["professional_services", "manufacturing"]},
                                                                       {"attribute": "company_size", "op": "in", "value": ["201-1000", "1000+"]}]},
]

CAMPAIGNS = [
    {"name": "Flow Analytics Q4 launch", "objective": "leads", "product": "Flow Analytics",
     "key_message": "See every order, shipment and invoice in one live dashboard", "proof_point": "Set up in an afternoon with 40 ready-made connectors",
     "offer": "30-day guided trial", "cta": "Start your trial", "channels": ["email", "linkedin", "search_ad"], "start_date": "2026-10-01",
     "end_date": "2026-11-30", "budget": "18000.00", "currency": "CAD", "landing_url": LANDING + "?ref=q4", "status": "active", "created_by": "Sam Marketer"},
    {"name": "Winter renewal reminders", "objective": "retention", "product": "Flow Analytics Pro",
     "key_message": "Your year-end reports are ready to automate", "proof_point": "Scheduled reports now export straight to your accounting tool",
     "offer": None, "cta": "Review your reports", "channels": ["email", "social"], "start_date": "2026-11-01", "end_date": "2026-12-31",
     "budget": "6000.00", "currency": "CAD", "landing_url": LANDING + "/renewal", "status": "active", "created_by": "Alex Writer"},
    {"name": "Month-end close webinar", "objective": "awareness", "product": "Flow Analytics for Finance",
     "key_message": "Guaranteed 40% faster month-end close for your finance team", "proof_point": "A live walkthrough with two finance leads",
     "offer": "Free 45-minute webinar on 10 December", "cta": "Save your seat", "channels": ["linkedin", "email"], "start_date": "2026-12-01",
     "end_date": "2026-12-20", "budget": "4500.00", "currency": "CAD", "landing_url": "https://www.northwind-flow.example/webinars/month-end",
     "status": "active", "created_by": "Sam Marketer"},
    {"name": "Spring pricing preview", "objective": "sales", "product": "Flow Analytics",
     "key_message": "New team plans with predictable pricing", "proof_point": None, "offer": None, "cta": "See the plans", "channels": ["email"],
     "start_date": "2027-03-01", "end_date": "2027-03-31", "budget": "3000.00", "currency": "CAD", "landing_url": LANDING + "/pricing",
     "status": "draft", "created_by": "Alex Writer"},
]

# Asset slots and their (synthetic) review history. Times are UTC. "edit" = the author changes text before resubmitting.
A, P, M = "Sam Marketer", "Priya Approver", "Marco Reviewer"
ASSETS = [
    # Q4 launch: everything approved in early October
    {"c": 0, "channel": "email", "segment": SEGMENTS[0]["name"], "variant": "A", "by": A, "at": "2026-10-02T13:00:00Z",
     "history": [["submit", A, "2026-10-02T15:10:00Z"], ["approved", P, "2026-10-03T10:05:00Z", None]]},
    {"c": 0, "channel": "email", "segment": SEGMENTS[0]["name"], "variant": "B", "by": A, "at": "2026-10-02T13:00:00Z",
     "history": [["submit", A, "2026-10-02T15:12:00Z"], ["changes_requested", P, "2026-10-03T10:20:00Z", "Subject line should name the proof point plainly"],
                 ["edit", A, "2026-10-03T14:00:00Z", {"headline": "Set up in an afternoon: 40 ready-made connectors"}],
                 ["submit", A, "2026-10-03T14:05:00Z"], ["approved", P, "2026-10-05T09:30:00Z", None]]},
    {"c": 0, "channel": "linkedin", "segment": SEGMENTS[0]["name"], "variant": "A", "by": A, "at": "2026-10-03T09:00:00Z",
     "history": [["submit", A, "2026-10-03T09:40:00Z"], ["approved", M, "2026-10-04T16:00:00Z", None]]},
    {"c": 0, "channel": "linkedin", "segment": SEGMENTS[0]["name"], "variant": "B", "by": A, "at": "2026-10-03T09:00:00Z",
     "history": [["submit", A, "2026-10-03T09:42:00Z"], ["approved", M, "2026-10-04T16:02:00Z", None]]},
    {"c": 0, "channel": "search_ad", "segment": None, "variant": "A", "by": A, "at": "2026-10-04T11:00:00Z",
     "history": [["submit", A, "2026-10-04T11:15:00Z"], ["approved", P, "2026-10-06T08:45:00Z", None]]},
    {"c": 0, "channel": "search_ad", "segment": None, "variant": "B", "by": A, "at": "2026-10-04T11:00:00Z",
     "history": [["submit", A, "2026-10-04T11:16:00Z"], ["approved", P, "2026-10-06T08:47:00Z", None]]},
    # Renewal: approved; one social post was edited after approval and is back in review
    {"c": 1, "channel": "email", "segment": SEGMENTS[2]["name"], "variant": "A", "by": "Alex Writer", "at": "2026-10-27T10:00:00Z",
     "history": [["submit", "Alex Writer", "2026-10-27T10:30:00Z"], ["approved", M, "2026-10-28T12:00:00Z", None]]},
    {"c": 1, "channel": "email", "segment": SEGMENTS[2]["name"], "variant": "B", "by": "Alex Writer", "at": "2026-10-27T10:00:00Z",
     "history": [["submit", "Alex Writer", "2026-10-27T10:31:00Z"], ["approved", M, "2026-10-28T12:03:00Z", None]]},
    {"c": 1, "channel": "social", "segment": None, "variant": "A", "by": "Alex Writer", "at": "2026-10-28T09:00:00Z",
     "history": [["submit", "Alex Writer", "2026-10-28T09:20:00Z"], ["approved", P, "2026-10-29T11:00:00Z", None],
                 ["edit", "Alex Writer", "2026-11-20T16:00:00Z", {"body": "Year-end reports, automated: scheduled exports now go straight to your accounting tool. Review your reports."}],
                 ["submit", "Alex Writer", "2026-11-20T16:05:00Z"]]},
    {"c": 1, "channel": "social", "segment": None, "variant": "B", "by": "Alex Writer", "at": "2026-10-28T09:00:00Z",
     "history": [["submit", "Alex Writer", "2026-10-28T09:21:00Z"], ["approved", P, "2026-10-29T11:02:00Z", None]]},
    # Webinar: brief contains a banned claim; reviews still in progress
    {"c": 2, "channel": "linkedin", "segment": SEGMENTS[3]["name"], "variant": "A", "by": A, "at": "2026-11-23T10:00:00Z",
     "history": [["edit", A, "2026-11-24T09:00:00Z", {"headline": "Flow Analytics for Finance: a faster month-end close",
                                                       "body": "For professional services and manufacturing teams:\n\nCut the manual steps out of your month-end close.\n\nA live walkthrough with two finance leads.\n\nFree 45-minute webinar on 10 December.\n\nSave your seat."}],
                 ["submit", A, "2026-11-24T09:05:00Z"]]},
    {"c": 2, "channel": "linkedin", "segment": SEGMENTS[3]["name"], "variant": "B", "by": A, "at": "2026-11-23T10:00:00Z",
     "history": [["edit", A, "2026-11-23T10:20:00Z", {"body": "For professional services and manufacturing teams:\n\nA live walkthrough with two finance leads.\n\nSee how Flow Analytics for Finance removes manual steps from the month-end close.\n\nFree 45-minute webinar on 10 December.\n\nSave your seat."}],
                 ["submit", A, "2026-11-23T10:30:00Z"], ["approved", M, "2026-11-24T15:00:00Z", None]]},
    {"c": 2, "channel": "email", "segment": None, "variant": "A", "by": A, "at": "2026-11-23T11:00:00Z", "history": []},
    {"c": 2, "channel": "email", "segment": None, "variant": "B", "by": A, "at": "2026-11-23T11:00:00Z",
     "history": [["edit", A, "2026-11-23T11:10:00Z", {"body": "Hello teams like yours,\n\nA live walkthrough with two finance leads.\n\nSee how Flow Analytics for Finance removes manual steps from the month-end close.\n\nFree 45-minute webinar on 10 December.\n\nSave your seat →"}],
                 ["submit", A, "2026-11-23T11:20:00Z"], ["changes_requested", P, "2026-11-25T09:00:00Z", "Please add the webinar date to the subject line"]]},
]

SCHEDULES = [  # (asset index, publish_at, created_at, published?)
    (0, "2026-10-08T14:00:00Z", "2026-10-05T12:00:00Z", True), (1, "2026-10-08T14:00:00Z", "2026-10-05T12:00:00Z", True),
    (2, "2026-10-08T15:00:00Z", "2026-10-05T12:05:00Z", True), (3, "2026-10-08T15:00:00Z", "2026-10-05T12:05:00Z", True),
    (6, "2026-11-03T14:00:00Z", "2026-10-29T12:00:00Z", True), (7, "2026-11-03T14:00:00Z", "2026-10-29T12:00:00Z", True),
    (9, "2026-11-03T16:00:00Z", "2026-10-29T12:10:00Z", True),
    (6, "2026-11-28T14:00:00Z", "2026-11-18T10:00:00Z", False), (8, "2026-11-28T16:00:00Z", "2026-11-18T10:05:00Z", False),
    (9, "2026-12-05T16:00:00Z", "2026-11-18T10:06:00Z", False), (11, "2026-12-02T15:00:00Z", "2026-11-24T15:30:00Z", False),
    (10, "2026-12-01T15:00:00Z", "2026-11-24T15:31:00Z", False), (13, "2026-12-03T14:00:00Z", "2026-11-24T15:32:00Z", False),
    (12, "2026-12-04T14:00:00Z", "2026-11-24T15:33:00Z", False),
]

# True rates for simulation: (impressions/day, ctr, cvr, cpm)
TRUTH = {
    0: (700, 0.030, 0.08, "24.00"), 1: (300, 0.039, 0.08, "24.00"),       # email: unequal split 70/30, real lift
    2: (1400, 0.0055, 0.05, "31.00"), 3: (1300, 0.0060, 0.05, "31.00"),   # LinkedIn: tiny true difference
    4: (220, 0.045, 0.06, "55.00"), 5: (90, 0.050, 0.09, "55.00"),        # search: conversion test, under-powered
    6: (600, 0.025, 0.05, "12.00"), 7: (600, 0.025, 0.05, "12.00"),       # renewal email: no true difference
    8: (900, 0.012, 0.04, "6.00"), 9: (900, 0.016, 0.04, "6.00"),         # renewal social: real lift, many missing clicks
}
EXPERIMENTS = [
    {"name": "Q4 email: benefit vs proof subject", "c": 0, "a": 0, "b": 1, "metric": "ctr", "min_sample": 1000,
     "hypothesis": "Leading with the proof point (setup time) earns more clicks than leading with the benefit", "designed_as": "real lift, unequal 70/30 split"},
    {"name": "Q4 LinkedIn: copy angle", "c": 0, "a": 2, "b": 3, "metric": "ctr", "min_sample": 1000,
     "hypothesis": "The proof angle lifts LinkedIn click-through", "designed_as": "tiny true difference (0.05 points)"},
    {"name": "Q4 search: conversion by ad", "c": 0, "a": 4, "b": 5, "metric": "conversion_rate", "min_sample": 400,
     "hypothesis": "The offer-led search ad converts better after the click", "designed_as": "real lift but under-powered (few clicks on B)"},
    {"name": "Renewal email: benefit vs proof", "c": 1, "a": 6, "b": 7, "metric": "ctr", "min_sample": 1000,
     "hypothesis": "Mentioning the accounting export lifts renewal clicks", "designed_as": "no true difference"},
    {"name": "Renewal social: post angle", "c": 1, "a": 8, "b": 9, "metric": "ctr", "min_sample": 1000,
     "hypothesis": "The proof-led post earns more clicks", "designed_as": "real lift, ~25% of days missing clicks"},
]


def audience(rng: random.Random, n: int = 800) -> list[dict]:
    from app.services.segments import ATTRIBUTES as AT

    w = {"industry": [22, 16, 12, 8, 20, 15, 7], "company_size": [10, 28, 32, 20, 10], "region": [30, 10, 10, 8, 15, 12, 8, 7],
         "lifecycle_stage": [55, 10, 28, 7], "product_interest": [40, 25, 20, 15]}
    rows = []
    for i in range(1, n + 1):
        r = {"account_ref": f"ACC-{i:04d}"}
        for k in ("industry", "company_size", "region", "lifecycle_stage", "product_interest"):
            r[k] = rng.choices(AT[k]["values"], weights=w[k])[0]
        r["plan_tier"] = "none" if r["lifecycle_stage"] == "prospect" else rng.choices(["starter", "pro", "enterprise"], [50, 35, 15])[0]
        r["last_activity_days"] = int(rng.expovariate(1 / 25)) if r["lifecycle_stage"] != "churned" else 90 + rng.randrange(300)
        rows.append(r)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--out", default=str(ROOT / "sample-data"))
    args = ap.parse_args()
    out = Path(args.out)
    (out / "metrics").mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)

    acc = audience(rng)
    with (out / "audience_accounts.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(acc[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(acc)

    slugs = [slug(c["name"], 50) for c in CAMPAIGNS]
    contents = [utm_content_for(slugs[a["c"]], a["channel"], a["segment"], a["variant"]) for a in ASSETS]
    slots = {}
    gen_rows: list[dict] = []
    ads_rows: list[dict] = []
    for idx, (impr, ctr, cvr, cpm) in TRUTH.items():
        a = ASSETS[idx]
        key = f"{slugs[a['c']]}/{a['channel']}/{a['segment'] or 'all'}/{a['variant']}"
        slots[key] = {"ctr": ctr, "cvr": cvr, "impressions_per_day": impr, "utm_content": contents[idx]}
        if a["c"] == 0:
            rows = daily_rows(rng, start=date(2026, 10, 8), days=49, impressions_per_day=impr, true_ctr=ctr, true_cvr=cvr, cpm=Decimal(cpm),
                              missing_day_p=0.03, missing_conv_p=0.04)
            gen_rows += [{**r, "utm_campaign": slugs[0], "utm_content": contents[idx]} for r in rows]
        else:
            social = a["channel"] == "social"
            rows = daily_rows(rng, start=date(2026, 11, 3), days=23, impressions_per_day=impr, true_ctr=ctr, true_cvr=cvr, cpm=Decimal(cpm),
                              missing_day_p=0.10 if social else 0.04, missing_clicks_p=0.25 if social else 0.0,
                              missing_conv_p=0.0 if social else 0.20, missing_spend_p=0.15)
            ads_rows += [{**r, "utm_campaign": slugs[1], "utm_content": contents[idx]} for r in rows]

    def fmt(v):
        return "" if v is None else str(v)

    with (out / "metrics" / "01-q4-launch-daily.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["date", "utm_campaign", "utm_content", "impressions", "clicks", "conversions", "spend"])
        for r in sorted(gen_rows, key=lambda r: (r["date"], r["utm_content"])):
            w.writerow([r["date"], r["utm_campaign"], r["utm_content"], fmt(r["impressions"]), fmt(r["clicks"]), fmt(r["conversions"]), fmt(r["spend"])])
    with (out / "metrics" / "02-renewal-ads-export.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["Day", "Campaign", "Ad", "Impr.", "Clicks", "Conversions", "Cost"])
        for r in sorted(ads_rows, key=lambda r: (r["date"], r["utm_content"])):
            w.writerow([r["date"].replace("-", ""), r["utm_campaign"], r["utm_content"], f"{r['impressions']:,}", fmt(r["clicks"]),
                        fmt(r["conversions"]), fmt(r["spend"])])
    with (out / "metrics" / "03-invalid-rows-example.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["date", "utm_campaign", "utm_content", "impressions", "clicks", "conversions", "spend"])
        w.writerows([
            ["2026-11-26", "unknown-campaign", contents[0], "100", "3", "0", "2.40"],
            ["2026-11-26", slugs[0], contents[0], "100", "150", "0", "2.40"],
            ["2026-11-26", slugs[0], contents[1], "-5", "0", "0", "0"],
            ["26/11/2026", slugs[0], contents[2], "100", "1", "0", "3.10"],
            ["2026-09-15", slugs[0], contents[3], "100", "1", "0", "3.10"],
            ["2026-11-26", slugs[0], contents[4], "80", "4", "1", "4.40"],
            ["2026-11-26", slugs[0], contents[4], "80", "4", "1", "4.40"],
            ["2026-11-26", slugs[0], contents[5], "40", "2", "", ""],
        ])

    exps = {}
    for e in EXPERIMENTS:
        ta, tb = TRUTH[e["a"]], TRUTH[e["b"]]
        i = 1 if e["metric"] == "ctr" else 2
        exps[e["name"]] = {"true_b_minus_a": round(tb[i] - ta[i], 6), "designed_as": e["designed_as"]}
    (out / "ground_truth.json").write_text(json.dumps({"_note": "Synthetic. True rates used by backend/scripts/generate_sample_data.py.",
                                                        "seed": args.seed, "slots": slots, "experiments": exps}, indent=2) + "\n", encoding="utf-8")
    scenario = {"_note": "Fictional scenario for the demo. Names, companies and history are invented.",
                "segments": SEGMENTS, "campaigns": CAMPAIGNS, "assets": ASSETS, "schedules": SCHEDULES, "experiments": EXPERIMENTS,
                "metric_files": ["01-q4-launch-daily.csv", "02-renewal-ads-export.csv", "03-invalid-rows-example.csv"]}
    (out / "scenario.json").write_text(json.dumps(scenario, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(acc)} accounts, {len(gen_rows)} + {len(ads_rows)} metric rows, {len(ASSETS)} asset slots, {len(EXPERIMENTS)} experiments")


if __name__ == "__main__":
    main()
