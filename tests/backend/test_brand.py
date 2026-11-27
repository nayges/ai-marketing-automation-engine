from app.services.brand import Rule, check

LINK = "https://www.northwind-flow.example/x?utm_source=a&utm_medium=email&utm_campaign=b&utm_content=c"
ALLOWED = {"www.northwind-flow.example"}


def asset(**kw):
    a = {"channel": "email", "headline": "A clear subject", "body": "Plain body text.", "cta": "Start your trial", "link_url": LINK}
    a.update(kw)
    return a


def codes(findings):
    return sorted({f["code"] for f in findings})


def rules(client):
    return [Rule(r["code"], r["kind"], r["field"], r["channel"], r["pattern"], r["severity"], r["message"]) for r in client.get("/api/brand-rules").json()]


def test_clean_asset_passes(client):
    assert check(asset(), rules(client), ALLOWED) == []


def test_banned_phrases_case_insensitive_word_boundaries(client):
    f = check(asset(body="Results GUARANTEED. Totally risk-free!"), rules(client), ALLOWED)
    assert {"no_guarantees", "no_risk_free"} <= set(codes(f))
    assert all(x["severity"] == "blocking" for x in f if x["code"] in ("no_guarantees", "no_risk_free"))
    assert "no_guarantee" not in codes(check(asset(body="We guaranteeing nothing"), rules(client), ALLOWED))


def test_numeric_claims_need_disclaimer(client):
    assert "numeric_claim_disclaimer" in codes(check(asset(headline="40% faster close"), rules(client), ALLOWED))
    assert "numeric_claim_disclaimer" not in codes(check(asset(headline="40% faster close", body="Based on a 2026 customer survey."), rules(client), ALLOWED))


def test_channel_length_limits(client):
    f = check(asset(channel="search_ad", headline="x" * 31, body="y" * 91), rules(client), ALLOWED)
    assert {"search_headline_length", "search_description_length"} <= set(codes(f))
    assert "search_headline_length" not in codes(check(asset(channel="email", headline="x" * 31), rules(client), ALLOWED))


def test_caps_exclamations_and_cta(client):
    f = check(asset(headline="HUGE news for ERP teams!!", cta=""), rules(client), ALLOWED)
    assert {"no_shouting", "one_exclamation", "cta_required"} <= set(codes(f))
    caps = [x for x in f if x["code"] == "no_shouting"][0]
    assert "HUGE" in caps["excerpt"] and "ERP" not in caps["excerpt"]


def test_link_rules(client):
    f = check(asset(link_url="http://other.example/x?utm_source=a"), rules(client), ALLOWED)
    msgs = " ".join(x["message"] for x in f if x["code"] == "tracked_allowed_link")
    assert "not https" in msgs and "not allowed" in msgs and "utm_medium" in msgs


def test_sensitive_language(client):
    assert "no_personal_attributes" in codes(check(asset(body="As a mother you know how busy month-end is."), rules(client), ALLOWED))


def test_blocking_sorted_first_and_api(client):
    r = client.post("/api/brand-check", json={"channel": "email", "headline": "Click here", "body": "Guaranteed results", "cta": "Go", "link_url": LINK})
    f = r.json()["findings"]
    assert r.json()["blocking"] == 1 and f[0]["severity"] == "blocking" and f[-1]["severity"] == "warning"


def test_admin_rules_validation(client):
    bad = client.post("/api/brand-rules", json={"code": "x_rule", "kind": "sensitive_language", "pattern": "(a+)+", "severity": "blocking", "message": "m m", "actor": "Admin"})
    assert bad.status_code == 422
    bad = client.post("/api/brand-rules", json={"code": "y_rule", "kind": "max_length", "pattern": "ten", "severity": "blocking", "message": "m m", "actor": "Admin"})
    assert bad.status_code == 422
    ok = client.post("/api/brand-rules", json={"code": "no_synergy", "kind": "banned_phrase", "pattern": "synergy", "severity": "warning", "message": "Jargon", "actor": "Admin"})
    assert ok.status_code == 201
    assert "no_synergy" in codes(check(asset(body="Real synergy"), rules(client), ALLOWED))
    off = client.patch(f"/api/brand-rules/{ok.json()['id']}", json={"active": False, "actor": "Admin"})
    assert off.json()["active"] is False
