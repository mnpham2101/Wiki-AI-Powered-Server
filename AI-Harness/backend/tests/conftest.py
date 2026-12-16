from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def env(tmp_path, monkeypatch):
    knowledge = tmp_path / "Knowledge"
    db_path = tmp_path / "harness.db"
    monkeypatch.setenv("KNOWLEDGE_ROOT", str(knowledge))
    monkeypatch.setenv("SQLITE_PATH", str(db_path))
    monkeypatch.setenv("SEED_ADMIN_ID", "admin")
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "1")
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    return SimpleNamespace(knowledge=knowledge, db_path=db_path)


@pytest.fixture
def app(env):
    from app.main import create_app
    application = create_app()
    yield application
    application.state.db.close()


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def db(app):
    return app.state.db


@pytest.fixture
def add_user(app, env):
    """Insert a user directly (bypasses the users service, so files/curation tests stay independent)."""
    def _add(user_id: str, role: str = "editor") -> dict:
        ws = env.knowledge / "User-Workspace" / user_id
        for sub in ("uploads", "archive", "curation"):
            (ws / sub).mkdir(parents=True, exist_ok=True)
        row = (user_id, user_id.title(), role, f"Knowledge/User-Workspace/{user_id}",
               datetime.now(timezone.utc).isoformat())
        app.state.db.execute("INSERT INTO users VALUES (?,?,?,?,?)", row)
        app.state.db.commit()
        return {"user_id": user_id, "role": role, "display_name": user_id.title()}
    return _add
