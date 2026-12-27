def test_both_services_up_and_cross_wired(harness):
    assert harness.backend.get("/api/health").json()["service"] == "backend"
    assert harness.ai.get("/ai/health").json()["service"] == "ai"
    for user in ("alice", "bob", "carol"):
        assert (harness.knowledge_root / "User-Workspace" / user).is_dir()

def test_unknown_user_cannot_ask(harness):
    assert harness.backend.post("/api/ask", json={"question": "Q?"}, headers={"X-User-Id": "mallory"}).status_code == 401
