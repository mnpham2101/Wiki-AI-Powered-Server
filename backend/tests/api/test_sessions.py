from __future__ import annotations

TURN = {
    "question": "What does SWE.1 cover?",
    "answer": "Software requirements analysis. See https://www.autosar.org/standards",
    "sources": [{"source_filename": "spec.md", "heading_path": "SWE.1"}],
}


def _body(**over):
    return {"workspace_id": "demo", "session_id": "s1", "consent": True, "turns": [TURN], **over}


def _saved_dirs(settings):
    base = settings.data_dir / "session_contexts"
    return list(base.iterdir()) if base.exists() else []


def test_consent_false_writes_nothing(make_client, settings):
    response = make_client().post("/api/sessions/close", json=_body(consent=False))
    assert response.status_code == 200, response.text
    assert response.json()["saved"] is False
    assert _saved_dirs(settings) == []


def test_consent_true_persists_session(make_client, settings):
    response = make_client().post("/api/sessions/close", json=_body())
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["saved"] is True
    assert payload["session_id"] == "s1"
    assert payload["expires_at"]
    assert len(_saved_dirs(settings)) == 1


def test_empty_turns_is_a_noop(make_client, settings):
    response = make_client().post("/api/sessions/close", json=_body(turns=[]))
    assert response.status_code == 200, response.text
    assert response.json()["saved"] is False
    assert _saved_dirs(settings) == []


def test_missing_consent_defaults_to_nothing_written(make_client, settings):
    body = _body()
    del body["consent"]
    response = make_client().post("/api/sessions/close", json=body)
    assert response.json()["saved"] is False
    assert _saved_dirs(settings) == []


def test_bad_workspace_id_is_rejected(make_client):
    response = make_client().post("/api/sessions/close", json=_body(workspace_id="../etc"))
    assert response.status_code == 400
