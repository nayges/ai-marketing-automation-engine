import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://marketing:marketing_local_dev@localhost:5433/marketing_test")
os.environ["APP_MODE"] = "demo"
os.environ["SAMPLE_DATA_DIR"] = str(ROOT / "sample-data")
os.environ["RATE_LIMIT_PER_MINUTE"] = "100000"
os.environ["API_KEYS"] = ""
os.environ["GENERATOR"] = "template"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import db  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.seed import load_reference, truncate_all  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _database():
    get_settings.cache_clear()
    db.reset_engine()
    with db.get_engine().begin() as conn:  # start from an empty schema so the migrations are exercised
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    db.init_db()
    yield
    db.reset_engine()


@pytest.fixture(autouse=True)
def _clean_tables():
    with db.session_factory()() as s:
        truncate_all(s)
        load_reference(s, get_settings())
        s.commit()
    yield


@pytest.fixture
def client():
    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c
    get_settings.cache_clear()


@pytest.fixture
def session():
    s = db.session_factory()()
    yield s
    s.close()


from datetime import date, timedelta  # noqa: E402

# Fixed start (metrics fixtures use Oct/Nov 2026 dates); end moves with the clock so "future" slots stay inside the window.
END_DATE = (date.today() + timedelta(days=90)).isoformat()
LANDING = "https://www.northwind-flow.example/flow-analytics"


def campaign_payload(**over):
    p = {"name": "Test launch", "objective": "leads", "product": "Flow Analytics", "key_message": "See every order in one live dashboard",
         "proof_point": "Set up in an afternoon", "offer": "30-day guided trial", "cta": "Start your trial", "channels": ["email", "linkedin", "search_ad"],
         "start_date": "2026-10-15", "end_date": END_DATE, "budget": "1000.00", "currency": "CAD", "landing_url": LANDING, "actor": "Sam Marketer"}
    p.update(over)
    return p


def make_campaign(client, **over) -> dict:
    r = client.post("/api/campaigns", json=campaign_payload(**over))
    assert r.status_code == 201, r.text
    return r.json()


def make_assets(client, campaign_id: int, channel: str = "email", segment_id=None, variants=("A", "B"), actor="Sam Marketer") -> list[dict]:
    r = client.post("/api/assets/generate", json={"campaign_id": campaign_id, "channel": channel, "segment_id": segment_id,
                                                  "variants": list(variants), "actor": actor})
    assert r.status_code == 201, r.text
    return [i["asset"] for i in r.json()["items"]]


def approved_asset(client, channel="email", **campaign_over) -> dict:
    c = make_campaign(client, **campaign_over)
    a = make_assets(client, c["id"], channel, variants=("A",))[0]
    assert client.post(f"/api/assets/{a['id']}/submit", json={"actor": "Sam Marketer"}).status_code == 200
    r = client.post(f"/api/assets/{a['id']}/approve", json={"actor": "Priya Approver"})
    assert r.status_code == 200, r.text
    return r.json()["asset"]
