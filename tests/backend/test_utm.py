import pytest

from app.services.utm import UtmError, build_utm, parse_utm, slug

ALLOWED = {"www.northwind-flow.example", "northwind-flow.example"}
BASE = "https://www.northwind-flow.example/pricing"


def test_builds_params_in_fixed_order():
    r = build_utm(BASE, source="LinkedIn", medium="paid_social", campaign="Q4 Launch", content="Variant A", allowed_domains=ALLOWED)
    assert r.url == "https://www.northwind-flow.example/pricing?utm_source=linkedin&utm_medium=paid_social&utm_campaign=q4-launch&utm_content=variant-a"
    assert any("normalised" in w for w in r.warnings)


def test_deterministic():
    kw = dict(source="newsletter", medium="email", campaign="q4", content="a", allowed_domains=ALLOWED)
    assert build_utm(BASE, **kw).url == build_utm(BASE, **kw).url


def test_keeps_other_params_and_fragment_replaces_existing_utm():
    r = build_utm(BASE + "?ref=nav&utm_source=old#plans", source="google", medium="cpc", campaign="q4", allowed_domains=ALLOWED)
    assert r.url == "https://www.northwind-flow.example/pricing?ref=nav&utm_source=google&utm_medium=cpc&utm_campaign=q4#plans"
    assert "existing utm_source=old replaced" in r.warnings


def test_round_trip_parse():
    r = build_utm(BASE, source="google", medium="cpc", campaign="q4", content="ad-1", term="erp dashboards", allowed_domains=ALLOWED)
    assert parse_utm(r.url) == {"utm_source": "google", "utm_medium": "cpc", "utm_campaign": "q4", "utm_content": "ad-1", "utm_term": "erp-dashboards"}


@pytest.mark.parametrize("url,msg", [
    ("http://www.northwind-flow.example/x", "https"),
    ("javascript:alert(1)", "https"),
    ("https://evil.example/x", "not on the allowed list"),
    ("https://user:pw@www.northwind-flow.example/x", "credentials"),
])
def test_rejects_unsafe_urls(url, msg):
    with pytest.raises(UtmError, match=msg):
        build_utm(url, source="a", medium="email", campaign="b", allowed_domains=ALLOWED)


def test_rejects_personal_data_in_values():
    with pytest.raises(UtmError, match="personal data"):
        build_utm(BASE, source="a", medium="email", campaign="b", content="jane.doe@example.com", allowed_domains=ALLOWED)
    with pytest.raises(UtmError, match="personal data"):
        build_utm(BASE, source="a", medium="email", campaign="b", term="4165550199", allowed_domains=ALLOWED)


def test_medium_vocabulary_and_empty_values():
    with pytest.raises(UtmError, match="vocabulary"):
        build_utm(BASE, source="a", medium="banner-thing", campaign="b", allowed_domains=ALLOWED)
    with pytest.raises(UtmError, match="empty"):
        build_utm(BASE, source="!!!", medium="email", campaign="b", allowed_domains=ALLOWED)


def test_slug():
    assert slug("  Winter Renewal / Reminders!! ") == "winter-renewal-reminders"
    assert len(slug("x" * 300)) == 100


def test_api(client):
    r = client.post("/api/utm/build", json={"base_url": BASE, "source": "newsletter", "medium": "email", "campaign": "Q4"})
    assert r.status_code == 200 and r.json()["params"]["utm_campaign"] == "q4"
    r = client.post("/api/utm/build", json={"base_url": "https://other.example", "source": "a", "medium": "email", "campaign": "b"})
    assert r.status_code == 422 and "allowed" in r.json()["detail"]
