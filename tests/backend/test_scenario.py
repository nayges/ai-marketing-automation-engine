"""The seeded synthetic scenario end to end: loads idempotently, drives the dashboard, experiments and evaluation."""
from sqlalchemy import func, select

from app.config import get_settings
from app.models import Asset, Metric
from app.seed import load_scenario


def load(client):
    r = client.post("/api/demo/load", json={})
    assert r.status_code == 200, r.text
    return r.json()


def test_scenario_loads_idempotently(client, session):
    first = load(client)
    assert first["campaigns"] == 4 and first["assets"] == 14 and first["experiments"] == 5 and first["metric_imports"] == 3
    second = load(client)
    assert second["campaigns"] == 0 and second["assets"] == 0 and second["metric_imports"] == 0
    assert second["totals"] == first["totals"]
    assert session.scalar(select(func.count()).select_from(Asset)) == 14


def test_scenario_statuses_and_dashboard(client):
    load(client)
    d = client.get("/api/dashboard").json()
    assert d["assets_by_status"] == {"approved": 10, "in_review": 2, "draft": 1, "changes_requested": 1}
    assert d["approval"]["decisions"] == {"approved": 11, "changes_requested": 2}
    assert d["publications"]["automatic"] == 0 and d["publications"]["marked_published_by_people"] == 7
    assert d["assets_blocked_by_brand_rules"] == 1
    assert d["capacity_estimate"]["cash_savings"] is None
    perf = {p["slug"]: p for p in d["performance"]}
    assert perf["winter-renewal-reminders"]["completeness"] < 0.7  # deliberately incomplete data
    assert perf["month-end-close-webinar"]["rows"] == 0 and perf["month-end-close-webinar"]["ctr"] is None


def test_rates_match_raw_rows(client, session):
    load(client)
    d = client.get("/api/dashboard").json()
    p = [x for x in d["performance"] if x["slug"] == "flow-analytics-q4-launch"][0]
    rows = list(session.scalars(select(Metric).where(Metric.campaign_id == p["campaign_id"])))
    clicks = sum(m.clicks for m in rows if m.clicks is not None and m.impressions is not None)
    impr = sum(m.impressions for m in rows if m.clicks is not None and m.impressions is not None)
    assert p["ctr_sample"] == impr and p["clicks_known"] == clicks
    assert p["ctr"] == f"{clicks / impr:.6f}"


def test_invalid_rows_file_reports_rejections(client):
    load(client)
    imports = {i["filename"]: i for i in client.get("/api/metrics/imports").json()}
    bad = imports["03-invalid-rows-example.csv"]
    assert bad["rows_total"] == 8 and bad["rows_rejected"] == 6 and bad["rows_inserted"] == 2


def test_experiment_verdicts_on_seed(client):
    load(client)
    ex = {e["name"]: e["analysis"] for e in client.get("/api/experiments").json()}
    assert ex["Q4 search: conversion by ad"]["verdict"] == "insufficient_data"
    assert ex["Q4 email: benefit vs proof subject"]["sample_ratio"] < 0.5
    assert any("Unequal sample sizes" in w for w in ex["Q4 email: benefit vs proof subject"]["warnings"])
    assert any("missing values" in w for w in ex["Renewal social: post angle"]["warnings"])
    for a in ex.values():
        d = a["difference"]
        assert d["low"] <= d["b_minus_a"] <= d["high"]


def test_conclude_requires_ack_when_insufficient(client):
    load(client)
    e = [x for x in client.get("/api/experiments").json() if x["analysis"]["verdict"] == "insufficient_data"][0]
    r = client.post(f"/api/experiments/{e['id']}/conclude", json={"decision": "Keep A", "actor": "Priya Approver"})
    assert r.status_code == 422
    r = client.post(f"/api/experiments/{e['id']}/conclude", json={"decision": "Keep A for now", "acknowledge_insufficient": True, "actor": "Priya Approver"})
    assert r.status_code == 200 and r.json()["status"] == "concluded"
    assert client.post(f"/api/experiments/{e['id']}/conclude", json={"decision": "again", "actor": "Priya"}).status_code == 409


def test_experiment_validation(client):
    load(client)
    assets = client.get("/api/assets?campaign_id=1").json()
    email = [a for a in assets if a["channel"] == "email"]
    li = [a for a in assets if a["channel"] == "linkedin"]
    base = {"campaign_id": 1, "name": "New test", "hypothesis": "Something changes", "metric": "ctr", "actor": "Sam"}
    assert client.post("/api/experiments", json={**base, "variant_a_id": email[0]["id"], "variant_b_id": li[0]["id"]}).status_code == 422
    assert client.post("/api/experiments", json={**base, "variant_a_id": email[0]["id"], "variant_b_id": email[0]["id"]}).status_code == 422
    r = client.post("/api/experiments", json={**base, "variant_a_id": email[0]["id"], "variant_b_id": email[1]["id"]})
    assert r.status_code == 201 and r.json()["min_sample"] == get_settings().min_sample_per_variant


def test_evaluation_against_ground_truth(client):
    load(client)
    ev = client.get("/api/evaluation").json()
    assert ev["available"] and ev["interval_coverage"]["ctr"]["n"] == 10 and ev["interval_coverage"]["cvr"]["n"] == 10
    assert len(ev["experiments"]) == 5
    assert ev["interval_coverage"]["ctr"]["rate"] >= 0.8


def test_reset(client):
    load(client)
    assert client.post("/api/demo/reset").json() == {"status": "reset"}
    assert client.get("/api/campaigns").json() == []


def test_seed_function_without_metrics(session):
    out = load_scenario(session, get_settings(), include_metrics=False)
    session.commit()
    assert out["metric_imports"] == 0 and out["totals"]["metric_rows"] == 0
