import pytest

from app.services.segments import SegmentError, is_sensitive, validate_rules


@pytest.mark.parametrize("attr", ["age", "age_band", "ageBand", "gender", "Ethnicity", "religious_affiliation", "health_status", "disability",
                                  "sexual_orientation", "political_views", "income", "pregnancy", "marital-status", "precise_location"])
def test_sensitive_attributes_refused(attr):
    assert is_sensitive(attr)
    with pytest.raises(SegmentError, match="sensitive or protected"):
        validate_rules([{"attribute": attr, "op": "eq", "value": "x"}])


@pytest.mark.parametrize("attr", ["lifecycle_stage", "last_activity_days", "company_size", "industry", "region", "plan_tier"])
def test_business_attributes_not_flagged(attr):
    assert not is_sensitive(attr)


def test_unknown_attribute_and_bad_values():
    with pytest.raises(SegmentError, match="not an allowed attribute"):
        validate_rules([{"attribute": "favourite_colour", "op": "eq", "value": "blue"}])
    with pytest.raises(SegmentError, match="Invalid value"):
        validate_rules([{"attribute": "industry", "op": "eq", "value": "casinos"}])
    with pytest.raises(SegmentError, match="integer"):
        validate_rules([{"attribute": "last_activity_days", "op": "gt", "value": "30"}])
    with pytest.raises(SegmentError, match="supports eq"):
        validate_rules([{"attribute": "industry", "op": "gt", "value": "retail"}])
    with pytest.raises(SegmentError, match="at least one"):
        validate_rules([])


def test_preview_counts_match_python(client):
    import csv
    from pathlib import Path

    rows = list(csv.DictReader((Path(__file__).resolve().parents[2] / "sample-data" / "audience_accounts.csv").open()))
    expected = sum(1 for r in rows if r["industry"] in ("manufacturing", "logistics") and int(r["last_activity_days"]) <= 14)
    r = client.post("/api/segments/preview", json={"rules": [{"attribute": "industry", "op": "in", "value": ["manufacturing", "logistics"]},
                                                             {"attribute": "last_activity_days", "op": "lte", "value": 14}]})
    assert r.status_code == 200
    assert r.json()["matching_accounts"] == expected and r.json()["total_accounts"] == 800
    assert r.json()["description"] == "industry in manufacturing, logistics and last activity days ≤ 14"


def test_create_segment_api(client):
    body = {"name": "Trials", "rules": [{"attribute": "lifecycle_stage", "op": "eq", "value": "trial"}], "actor": "Sam Marketer"}
    r = client.post("/api/segments", json=body)
    assert r.status_code == 201 and r.json()["size"] > 0
    assert client.post("/api/segments", json=body).status_code == 409
    bad = client.post("/api/segments", json={**body, "name": "Bad", "rules": [{"attribute": "gender", "op": "eq", "value": "f"}]})
    assert bad.status_code == 422 and "protected" in bad.json()["detail"]
