def test_backend_health(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "h.db"))
    monkeypatch.setenv("KNOWLEDGE_ROOT", str(tmp_path / "K"))
    from app.main import create_app
    from fastapi.testclient import TestClient
    r = TestClient(create_app()).get("/api/health")
    assert r.json() == {"status": "ok", "service": "backend"}