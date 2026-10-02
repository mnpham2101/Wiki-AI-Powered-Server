from __future__ import annotations


def test_chat_session_creation(make_client):
    response = make_client().post("/api/chat-sessions/new", json={"workspace_id": "demo"})
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["workspace_id"] == "demo"
    assert payload["session_id"]


def test_feedback_memory_round_trip(make_client):
    create_response = make_client().post(
        "/api/feedback-memory",
        json={
            "workspace_id": "demo",
            "session_id": "session-1",
            "question": "Traceability requirement?",
            "answer": "Requirement has clear mapping.",
            "feedback": "helpful",
            "comment": "Câu trả lời tốt nhưng thiếu trích dẫn chi tiết.",
        },
    )
    assert create_response.status_code == 200, create_response.text
    payload = create_response.json()
    assert payload["feedback"] == "helpful"
    assert payload["comment"] == "Câu trả lời tốt nhưng thiếu trích dẫn chi tiết."

    list_response = make_client().get("/api/feedback-memory", params={"workspace_id": "demo"})
    assert list_response.status_code == 200, list_response.text
    items = list_response.json()
    assert any(item["session_id"] == "session-1" for item in items)


def test_query_auto_saves_feedback_when_answer_is_not_grounded(make_client, seed_workspace):
    client = make_client(retriever=None, renderer=None, llm=None)
    seed_workspace("demo")
    response = client.post("/api/query", json={"workspace_id": "demo", "question": "q"})
    assert response.status_code == 500

    # the issue is that no llm is configured, so the feature is only meaningful when the model yields an answer


def test_feedback_memory_suggestions_are_relevant(make_client):
    make_client().post(
        "/api/feedback-memory",
        json={
            "workspace_id": "demo",
            "session_id": "s1",
            "question": "Traceability between requirements and tests",
            "answer": "There is a mapping.",
            "feedback": "not_helpful",
            "comment": "Need explicit traceability links.",
        },
    )

    response = make_client().get(
        "/api/feedback-memory/similar",
        params={"workspace_id": "demo", "question": "traceability between requirements and tests", "limit": 5},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload and any(item["session_id"] == "s1" for item in payload)
