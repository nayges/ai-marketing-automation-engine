"""Production auth (identities and roles from API keys), demo endpoints hidden, headers, limits, logging redaction."""
import json
import logging

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.logging_setup import JsonFormatter, redact
from conftest import campaign_payload

KEYS = ("sam:marketer:marketer-key-test-only1,priya:approver:approver-key-test-only,"
        "ada:admin:admin-key-test-only-12,n8n:viewer:viewer-key-test-only-1")
MARKETER = {"X-API-Key": "marketer-key-test-only1"}
APPROVER = {"X-API-Key": "approver-key-test-only"}
ADMIN = {"X-API-Key": "admin-key-test-only-12"}
VIEWER = {"X-API-Key": "viewer-key-test-only-1"}


@pytest.fixture
def prod(monkeypatch):
    monkeypatch.setenv("APP_MODE", "production")
    monkeypatch.setenv("API_KEYS", KEYS)
    monkeypatch.setenv("WEBHOOK_SECRET", "hook-secret-test-only")
    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c
    get_settings.cache_clear()


def test_production_requires_key(prod):
    assert prod.get("/api/health").status_code == 200
    assert prod.get("/api/meta").status_code == 200
    assert prod.get("/api/campaigns").status_code == 401
    assert prod.get("/api/campaigns", headers={"X-API-Key": "wrong-key-wrong-key"}).status_code == 401
    assert prod.get("/api/campaigns", headers=VIEWER).status_code == 200


def test_roles(prod):
    body = campaign_payload(actor="someone-else")
    assert prod.post("/api/campaigns", json=body, headers=VIEWER).status_code == 403
    assert prod.post("/api/campaigns", json=body, headers=APPROVER).status_code == 403
    r = prod.post("/api/campaigns", json=body, headers=MARKETER)
    assert r.status_code == 201 and r.json()["created_by"] == "sam"  # identity from the key, not the body
    rule = {"code": "no_foo", "kind": "banned_phrase", "pattern": "foo", "severity": "warning", "message": "no foo"}
    assert prod.post("/api/brand-rules", json=rule, headers=MARKETER).status_code == 403
    assert prod.post("/api/brand-rules", json=rule, headers=ADMIN).status_code == 201


def test_prod_separation_of_duties_uses_key_identity(prod):
    c = prod.post("/api/campaigns", json=campaign_payload(), headers=MARKETER).json()
    a = prod.post("/api/assets/generate", json={"campaign_id": c["id"], "channel": "email", "variants": ["A"]}, headers=MARKETER).json()["items"][0]["asset"]
    assert a["created_by"] == "sam"
    prod.post(f"/api/assets/{a['id']}/submit", json={}, headers=MARKETER)
    assert prod.post(f"/api/assets/{a['id']}/approve", json={"actor": "priya"}, headers=MARKETER).status_code == 403  # role
    r = prod.post(f"/api/assets/{a['id']}/approve", json={"actor": "sam"}, headers=APPROVER)  # body name ignored
    assert r.status_code == 200 and r.json()["approval"]["approver"] == "priya"


def test_demo_endpoints_hidden_in_production(prod):
    assert prod.post("/api/demo/reset", headers=ADMIN).status_code == 404
    assert prod.post("/api/demo/load", headers=ADMIN).status_code == 404
    assert prod.post("/api/analytics/sync", json={"campaign_id": 1, "start_date": "2026-11-01", "end_date": "2026-11-02"}, headers=ADMIN).status_code == 404


def test_webhook_secret(prod):
    assert prod.post("/api/webhooks/metrics", content=b"x").status_code == 401
    assert prod.post("/api/webhooks/metrics", content=b"x", headers={"X-Webhook-Secret": "wrong"}).status_code == 401
    assert prod.post("/api/webhooks/metrics", content=b"foo\n", headers={"X-Webhook-Secret": "hook-secret-test-only"}).status_code == 422


def test_settings_validation():
    with pytest.raises(ValueError, match="API_KEYS"):
        Settings(app_mode="production", api_keys=None)
    from app.security import parse_keys

    with pytest.raises(ValueError):
        parse_keys("sam:superuser:aaaaaaaaaaaaaaaaaaaa")
    with pytest.raises(ValueError):
        parse_keys("sam:marketer:short")


def test_security_headers_and_limits(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in r.headers["content-security-policy"]
    big = client.post("/api/metrics/import?actor=x", files={"file": ("m.csv", b"a" * 5_000_100, "text/csv")})
    assert big.status_code == 413


def test_rate_limit(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "3")
    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as c:
        codes = [c.get("/api/campaigns").status_code for _ in range(5)]
    get_settings.cache_clear()
    assert codes[:3] == [200, 200, 200] and codes[-1] == 429


def test_log_redaction():
    assert redact("mail jane.doe@example.com Bearer abc.def") == "mail [email] Bearer [redacted]"
    rec = logging.makeLogRecord({"msg": "hello", "name": "marketing.http", "levelname": "INFO", "who": "x@y.example"})
    out = json.loads(JsonFormatter().format(rec))
    assert out["who"] == "[email]" and out["msg"] == "hello"


def test_validation_errors_are_structured(client):
    r = client.post("/api/campaigns", json={"name": "x"})
    assert r.status_code == 422 and r.json()["detail"] == "Validation failed" and r.json()["errors"]


def test_demo_requires_actor_name(client):
    body = campaign_payload()
    body.pop("actor")
    r = client.post("/api/campaigns", json=body)
    assert r.status_code == 422 and "actor name" in r.json()["detail"]
