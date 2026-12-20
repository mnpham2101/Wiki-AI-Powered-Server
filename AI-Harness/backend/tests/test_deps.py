import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from app.deps import current_user, require_roles
from app.errors import Conflict
from tests.helpers import hdr


@pytest.fixture
def probe(app):
    @app.get("/api/_probe/me")
    def me(user: dict = Depends(current_user)):
        return {"user_id": user["user_id"], "role": user["role"]}

    @app.get("/api/_probe/admin")
    def admin_only(user: dict = Depends(require_roles("system_admin"))):
        return {"ok": True}

    @app.get("/api/_probe/conflict")
    def conflict():
        raise Conflict("already there")

    return TestClient(app)


def test_missing_header_is_401(probe):
    r = probe.get("/api/_probe/me")
    assert r.status_code == 401
    assert r.json() == {"detail": "missing X-User-Id header"}


def test_unknown_user_is_401_and_logged(probe, caplog):
    caplog.set_level("INFO")
    assert probe.get("/api/_probe/me", headers=hdr("ghost")).status_code == 401
    assert "event=auth.unknown_user user=ghost" in caplog.text


def test_unknown_user_log_names_database_and_hint(probe, env, caplog):
    caplog.set_level("INFO")
    probe.get("/api/_probe/me", headers=hdr("ghost"))
    assert f"db={env.db_path}" in caplog.text
    assert "hint=" in caplog.text


def test_seed_admin_resolves(probe):
    assert probe.get("/api/_probe/me", headers=hdr("admin")).json() == {"user_id": "admin", "role": "system_admin"}


def test_wrong_role_is_403_and_logged(probe, add_user, caplog):
    caplog.set_level("INFO")
    add_user("bob", "editor")
    r = probe.get("/api/_probe/admin", headers=hdr("bob"))
    assert r.status_code == 403
    assert "event=auth.denied user=bob role=editor need=system_admin path=/api/_probe/admin" in caplog.text


def test_app_error_maps_to_status(probe):
    r = probe.get("/api/_probe/conflict")
    assert (r.status_code, r.json()) == (409, {"detail": "already there"})
