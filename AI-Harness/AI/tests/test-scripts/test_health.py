def test_ai_health():
    from ai_service.api.app import create_app
    from fastapi.testclient import TestClient
    r = TestClient(create_app()).get("/ai/health")
    assert r.json()["status"] == "ok" and r.json()["service"] == "ai"