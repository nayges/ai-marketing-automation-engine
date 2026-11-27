from datetime import date, datetime, timedelta, timezone

from conftest import approved_asset, campaign_payload, make_assets, make_campaign


def test_campaign_validation(client):
    assert client.post("/api/campaigns", json=campaign_payload(end_date="2026-10-01")).status_code == 422
    bad = client.post("/api/campaigns", json=campaign_payload(landing_url="https://evil.example/x"))
    assert bad.status_code == 422 and "allowed" in bad.json()["detail"]
    c = make_campaign(client)
    assert c["slug"] == "test-launch" and c["status"] == "draft"
    assert client.post("/api/campaigns", json=campaign_payload()).status_code == 409


def test_generate_is_idempotent_per_slot(client):
    c = make_campaign(client)
    first = make_assets(client, c["id"], "email")
    r = client.post("/api/assets/generate", json={"campaign_id": c["id"], "channel": "email", "variants": ["A", "B"], "actor": "Sam Marketer"})
    assert [i["created"] for i in r.json()["items"]] == [False, False]
    assert [i["asset"]["id"] for i in r.json()["items"]] == [a["id"] for a in first]
    assert first[0]["link_url"].startswith("https://www.northwind-flow.example/flow-analytics?utm_source=newsletter&utm_medium=email&utm_campaign=test-launch")
    assert first[0]["generator"] == "template" and first[0]["status"] == "draft"


def test_generate_rejects_channel_outside_brief(client):
    c = make_campaign(client, channels=["email"])
    r = client.post("/api/assets/generate", json={"campaign_id": c["id"], "channel": "social", "actor": "Sam"})
    assert r.status_code == 422


def test_full_flow_brief_to_schedule(client):
    a = approved_asset(client)
    assert a["status"] == "approved" and a["publishable"]
    when = (datetime.now(timezone.utc) + timedelta(days=5)).replace(microsecond=0)
    r = client.post("/api/schedules", json={"asset_id": a["id"], "publish_at": when.isoformat(), "actor": "Sam Marketer"})
    assert r.status_code == 201 and r.json()["schedule"]["state"] == "ready"
    sid = r.json()["schedule"]["id"]
    again = client.post("/api/schedules", json={"asset_id": a["id"], "publish_at": when.isoformat(), "actor": "Sam Marketer"})
    assert again.json()["created"] is False
    p = client.post(f"/api/schedules/{sid}/mark-published", json={"actor": "Sam Marketer", "external_ref": "https://www.linkedin.com/feed/update/123"})
    assert p.status_code == 200 and p.json()["status"] == "published_manually" and p.json()["published_by"] == "Sam Marketer"


def test_author_cannot_approve(client):
    c = make_campaign(client)
    a = make_assets(client, c["id"], variants=("A",), actor="Sam Marketer")[0]
    client.post(f"/api/assets/{a['id']}/submit", json={"actor": "Sam Marketer"})
    r = client.post(f"/api/assets/{a['id']}/approve", json={"actor": "Sam Marketer"})
    assert r.status_code == 403 and "Separation of duties" in r.json()["detail"]


def test_editor_cannot_approve(client):
    c = make_campaign(client)
    a = make_assets(client, c["id"], variants=("A",), actor="Sam Marketer")[0]
    client.patch(f"/api/assets/{a['id']}", json={"headline": "A plain new subject", "actor": "Priya Approver"})
    client.post(f"/api/assets/{a['id']}/submit", json={"actor": "Sam Marketer"})
    assert client.post(f"/api/assets/{a['id']}/approve", json={"actor": "Priya Approver"}).status_code == 403
    assert client.post(f"/api/assets/{a['id']}/approve", json={"actor": "Marco Reviewer"}).status_code == 200


def test_approval_needs_review_state_and_is_idempotent(client):
    c = make_campaign(client)
    a = make_assets(client, c["id"], variants=("A",))[0]
    assert client.post(f"/api/assets/{a['id']}/approve", json={"actor": "Priya"}).status_code == 409  # still a draft
    client.post(f"/api/assets/{a['id']}/submit", json={"actor": "Sam Marketer"})
    r1 = client.post(f"/api/assets/{a['id']}/approve", json={"actor": "Priya"})
    r2 = client.post(f"/api/assets/{a['id']}/approve", json={"actor": "Priya"})
    assert r1.json()["created"] is True and r2.json()["created"] is False
    assert r1.json()["approval"]["id"] == r2.json()["approval"]["id"]
    assert len(client.get(f"/api/assets/{a['id']}").json()["approvals"]) == 1


def test_blocking_brand_findings_block_submit(client):
    c = make_campaign(client, key_message="Guaranteed 40% faster close")
    a = make_assets(client, c["id"], variants=("A",))[0]
    assert a["blocking_findings"] >= 1
    r = client.post(f"/api/assets/{a['id']}/submit", json={"actor": "Sam Marketer"})
    assert r.status_code == 422 and r.json()["detail"]["findings"]
    fixed = client.patch(f"/api/assets/{a['id']}", json={"headline": "Flow Analytics: a faster close",
                                                         "body": "Hello teams like yours,\n\nA faster close.\n\nStart your trial →", "actor": "Sam Marketer"}).json()
    assert fixed["blocking_findings"] == 0 and fixed["version"] == 2
    assert client.post(f"/api/assets/{a['id']}/submit", json={"actor": "Sam Marketer"}).status_code == 200


def test_rule_added_after_submission_blocks_approval(client):
    c = make_campaign(client)
    a = make_assets(client, c["id"], variants=("A",))[0]
    client.post(f"/api/assets/{a['id']}/submit", json={"actor": "Sam Marketer"})
    client.post("/api/brand-rules", json={"code": "no_dashboard", "kind": "banned_phrase", "pattern": "dashboard", "severity": "blocking",
                                          "message": "Say 'workspace'", "actor": "Admin"})
    r = client.post(f"/api/assets/{a['id']}/approve", json={"actor": "Priya"})
    assert r.status_code == 422


def test_edit_after_approval_invalidates(client):
    a = approved_asset(client)
    when = (datetime.now(timezone.utc) + timedelta(days=10)).replace(microsecond=0)
    sid = client.post("/api/schedules", json={"asset_id": a["id"], "publish_at": when.isoformat(), "actor": "Sam"}).json()["schedule"]["id"]
    e = client.patch(f"/api/assets/{a['id']}", json={"cta": "Book a demo", "actor": "Sam Marketer"}).json()
    assert e["status"] == "draft" and not e["publishable"] and e["approvals"][0]["valid"] is False
    sch = [x for x in client.get("/api/schedules").json() if x["id"] == sid][0]
    assert sch["state"] == "awaiting_approval" and sch["approved"] is False
    r = client.post(f"/api/schedules/{sid}/mark-published", json={"actor": "Sam"})
    assert r.status_code == 409


def test_reject_and_changes_requested_need_comment(client):
    c = make_campaign(client)
    a, b = make_assets(client, c["id"])
    for x in (a, b):
        client.post(f"/api/assets/{x['id']}/submit", json={"actor": "Sam Marketer"})
    assert client.post(f"/api/assets/{a['id']}/reject", json={"decision": "rejected", "comment": "", "actor": "Priya"}).status_code == 422
    r = client.post(f"/api/assets/{a['id']}/reject", json={"decision": "rejected", "comment": "Off-brand tone", "actor": "Priya"})
    assert r.json()["asset"]["status"] == "rejected"
    assert client.patch(f"/api/assets/{a['id']}", json={"cta": "Try it", "actor": "Sam"}).status_code == 409
    r = client.post(f"/api/assets/{b['id']}/reject", json={"decision": "changes_requested", "comment": "Shorter please", "actor": "Priya"})
    assert r.json()["asset"]["status"] == "changes_requested"
    assert client.post(f"/api/assets/{b['id']}/submit", json={"actor": "Sam Marketer"}).json()["status"] == "in_review"


def test_schedule_rules(client):
    a = approved_asset(client)
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    assert client.post("/api/schedules", json={"asset_id": a["id"], "publish_at": past, "actor": "Sam"}).status_code == 422
    from conftest import END_DATE
    outside = f"{date.fromisoformat(END_DATE) + timedelta(days=30)}T10:00:00+00:00"
    assert client.post("/api/schedules", json={"asset_id": a["id"], "publish_at": outside, "actor": "Sam"}).status_code == 422
    naive = (datetime.now() + timedelta(days=3)).replace(microsecond=0).isoformat()
    assert client.post("/api/schedules", json={"asset_id": a["id"], "publish_at": naive, "actor": "Sam"}).status_code == 422


def test_unapproved_slot_states_and_cancel(client):
    c = make_campaign(client)
    a = make_assets(client, c["id"], variants=("A",))[0]
    soon = (datetime.now(timezone.utc) + timedelta(hours=20)).replace(microsecond=0)
    later = (datetime.now(timezone.utc) + timedelta(days=20)).replace(microsecond=0)
    s1 = client.post("/api/schedules", json={"asset_id": a["id"], "publish_at": soon.isoformat(), "actor": "Sam"}).json()["schedule"]
    s2 = client.post("/api/schedules", json={"asset_id": a["id"], "publish_at": later.isoformat(), "actor": "Sam"}).json()["schedule"]
    assert s1["state"] == "at_risk" and s2["state"] == "awaiting_approval"
    assert client.post(f"/api/schedules/{s1['id']}/mark-published", json={"actor": "Sam"}).status_code == 409
    r = client.post(f"/api/schedules/{s1['id']}/cancel", json={"reason": "moved", "actor": "Sam"})
    assert r.json()["status"] == "cancelled"
    ics = client.get("/api/calendar.ics")
    assert ics.headers["content-type"].startswith("text/calendar") and ics.text.count("BEGIN:VEVENT") == 1


def test_no_publication_capability(client):
    meta = client.get("/api/meta").json()
    assert "never publishes" in meta["publishing"]
    paths = client.get("/openapi.json").json()["paths"]
    assert not [p for p in paths if "publish" in p and "mark-published" not in p]
    assert client.get("/api/dashboard").json()["publications"]["automatic"] == 0


def test_audit_trail_records_steps(client):
    a = approved_asset(client)
    actions = [e["action"] for e in client.get(f"/api/assets/{a['id']}").json()["audit"]]
    assert actions == ["asset.generated", "asset.submitted", "asset.approved"]


def test_money_is_serialised_as_exact_decimal_strings(client):
    c = make_campaign(client, budget="4500.50")
    assert c["budget"] == "4500.50"
    detail = client.get(f"/api/campaigns/{c['id']}").json()
    assert detail["budget"] == "4500.50"
    assert all(isinstance(x["budget"], str) for x in client.get("/api/campaigns").json())
