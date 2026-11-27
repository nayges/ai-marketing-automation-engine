import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app import db
from app.db import Base


def test_migrated_schema_matches_models():
    with db.get_engine().connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == []


def test_audit_is_append_only(client):
    client.post("/api/segments", json={"name": "Trials", "rules": [{"attribute": "lifecycle_stage", "op": "eq", "value": "trial"}], "actor": "Sam"})
    with db.get_engine().connect() as conn:
        assert conn.execute(text("select count(*) from audit_events")).scalar() >= 1
        with pytest.raises(DBAPIError, match="append-only"):
            conn.execute(text("update audit_events set actor = 'x'"))
        conn.rollback()
        with pytest.raises(DBAPIError, match="append-only"):
            conn.execute(text("delete from audit_events"))
        conn.rollback()


def test_check_constraints_enforced():
    with db.get_engine().connect() as conn:
        with pytest.raises(DBAPIError):
            conn.execute(text("insert into brand_rules (code, kind, field, pattern, severity, message, active, created_at, updated_at) "
                              "values ('x', 'nonsense', 'any', '', 'blocking', 'm', true, now(), now())"))
        conn.rollback()
