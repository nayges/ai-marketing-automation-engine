from conftest import make_assets, make_campaign

HEADER = "date,utm_campaign,utm_content,impressions,clicks,conversions,spend\n"


def setup(client):
    c = make_campaign(client)
    a, b = make_assets(client, c["id"], "email")
    return c, a, b


def upload(client, text, name="m.csv"):
    return client.post("/api/metrics/import?actor=Sam%20Marketer", files={"file": (name, text.encode(), "text/csv")})


def test_import_inserts_and_is_idempotent(client):
    c, a, b = setup(client)
    csv_text = HEADER + f"2026-11-02,{c['slug']},{a['utm_content']},1000,30,2,24.00\n2026-11-02,{c['slug']},{b['utm_content']},500,20,1,12.00\n"
    r = upload(client, csv_text)
    assert r.status_code == 200, r.text
    imp = r.json()["import"]
    assert r.json()["created"] and imp["rows_inserted"] == 2 and imp["rows_rejected"] == 0
    again = upload(client, csv_text)
    assert again.json()["created"] is False and again.json()["import"]["id"] == imp["id"]
    assert len(client.get(f"/api/metrics?campaign_id={c['id']}").json()) == 2


def test_missing_values_stay_missing_and_do_not_erase(client):
    c, a, _ = setup(client)
    upload(client, HEADER + f"2026-11-02,{c['slug']},{a['utm_content']},1000,30,2,24.00\n")
    r = upload(client, HEADER + f"2026-11-02,{c['slug']},{a['utm_content']},1100,,,\n2026-11-03,{c['slug']},{a['utm_content']},900,,,\n")
    imp = r.json()["import"]
    assert imp["rows_updated"] == 1 and imp["rows_inserted"] == 1 and imp["rows_with_missing_values"] == 2
    rows = {m["day"]: m for m in client.get(f"/api/metrics?asset_id={a['id']}").json()}
    assert rows["2026-11-02"] == {**rows["2026-11-02"], "impressions": 1100, "clicks": 30, "conversions": 2, "spend": "24.00"}
    assert rows["2026-11-03"]["clicks"] is None and rows["2026-11-03"]["spend"] is None


def test_rejections_with_reasons(client):
    c, a, b = setup(client)
    s, ca, cb = c["slug"], a["utm_content"], b["utm_content"]
    body = HEADER + "\n".join([
        f"2026-11-02,nope,{ca},10,1,0,1.00",
        f"2026-11-02,{s},nope,10,1,0,1.00",
        f"2026-11-02,{s},{ca},10,11,0,1.00",
        f"2026-11-02,{s},{ca},10,5,6,1.00",
        f"2026-11-02,{s},{ca},-1,0,0,1.00",
        f"2026-11-02,{s},{ca},10,1,0,1.005",
        f"02/11/2026,{s},{ca},10,1,0,1.00",
        f"2026-10-01,{s},{ca},10,1,0,1.00",
        f"2026-11-04,{s},{cb},10,1,0,1.00",
        f"2026-11-04,{s},{cb},10,1,0,1.00",
    ]) + "\n"
    imp = upload(client, body).json()["import"]
    assert imp["rows_total"] == 10 and imp["rows_inserted"] == 1 and imp["rows_rejected"] == 9
    reasons = " | ".join(e["reason"] for e in imp["errors"])
    for frag in ("unknown campaign", "unknown asset", "clicks exceed impressions", "conversions exceed clicks", "whole number",
                 "at most 2 decimals", "YYYY-MM-DD", "outside the campaign window", "duplicate asset/day"):
        assert frag in reasons, frag


def test_ads_export_layout(client):
    c, a, _ = setup(client)
    body = f'Day,Campaign,Ad,Impr.,Clicks,Conversions,Cost\n20261105,{c["slug"]},{a["utm_content"]},"1,234",12,1,$9.87\n'
    imp = upload(client, body).json()["import"]
    assert imp["source"] == "ads_export_csv" and imp["rows_inserted"] == 1
    m = client.get(f"/api/metrics?asset_id={a['id']}").json()[0]
    assert m["impressions"] == 1234 and m["spend"] == "9.87"


def test_bad_files(client):
    setup(client)
    assert upload(client, "foo,bar\n1,2\n").status_code == 422
    assert upload(client, "").status_code == 422
    assert client.post("/api/metrics/import?actor=x", files={"file": ("m.csv", b"\xff\xfe\x00", "text/csv")}).status_code == 422


def test_webhook_import(client):
    c, a, _ = setup(client)
    body = HEADER + f"2026-11-06,{c['slug']},{a['utm_content']},100,3,0,2.00\n"
    r = client.post("/api/webhooks/metrics", content=body.encode(), headers={"Content-Type": "text/csv"})
    assert r.status_code == 200 and r.json()["import"]["source"] == "webhook"


def test_mock_analytics_sync_is_labelled_and_deterministic(client):
    from conftest import approved_asset

    a = approved_asset(client)
    body = {"campaign_id": a["campaign_id"], "start_date": "2026-11-01", "end_date": "2026-11-14", "actor": "Sam Marketer"}
    r = client.post("/api/analytics/sync", json=body)
    assert r.status_code == 200 and r.json()["synthetic"] is True and r.json()["import"]["source"] == "mock_analytics"
    assert r.json()["import"]["rows_inserted"] == 14
    assert client.post("/api/analytics/sync", json=body).json()["created"] is False  # same synthetic file -> same hash
