from .fakes import FakeWorkspaceStore


def _seed(seed_workspace, workspace_id="demo"):
    seed_workspace(workspace_id)


def test_list_is_empty_until_a_workspace_exists(make_client):
    assert make_client().get("/api/workspaces").json() == []


def test_create_then_list_and_get(make_client):
    client = make_client()
    r = client.post("/api/workspaces", json={"workspace_id": "demo"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body == {
        "workspace_id": "demo", "file_count": 0, "process_ids": [],
        "chunk_count": None, "created_at": None, "updated_at": None,
    }
    assert [w["workspace_id"] for w in client.get("/api/workspaces").json()] == ["demo"]
    assert client.get("/api/workspaces/demo").json() == body


def test_create_twice_is_409(make_client):
    client = make_client()
    client.post("/api/workspaces", json={"workspace_id": "demo"})
    r = client.post("/api/workspaces", json={"workspace_id": "demo"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "workspace_exists"


def test_invalid_workspace_id_is_400(make_client):
    client = make_client()
    for payload in [{"workspace_id": "a/b"}, {"workspace_id": "../x"}]:
        r = client.post("/api/workspaces", json=payload)
        assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_id"
    # "." stays a single path segment (unlike "/", which Starlette would 404 on
    # before the handler ever validates it), so this reaches check_ids.
    r = client.get("/api/workspaces/a.b")
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_id"


def test_get_unknown_workspace_is_404(make_client):
    r = make_client().get("/api/workspaces/missing")
    assert r.status_code == 404 and r.json()["error"]["code"] == "workspace_not_found"


def test_info_reflects_uploaded_files(make_client, seed_workspace):
    seed_workspace("demo")
    body = make_client().get("/api/workspaces/demo").json()
    assert body["file_count"] == 1
    assert body["created_at"] == body["updated_at"] == "2026-01-01T00:00:00+00:00"


def test_chunk_count_uses_the_store_when_wired(make_client, seed_workspace):
    seed_workspace("demo")
    store = FakeWorkspaceStore(counts={"demo": 7})
    body = make_client(store=store).get("/api/workspaces/demo").json()
    assert body["chunk_count"] == 7


def test_chunk_count_is_none_when_the_store_fails(make_client, seed_workspace):
    seed_workspace("demo")
    store = FakeWorkspaceStore(error=RuntimeError("down"))
    body = make_client(store=store).get("/api/workspaces/demo").json()
    assert body["chunk_count"] is None


def test_list_ignores_broken_workspace_metadata(make_client, settings):
    metadata_dir = settings.metadata_dir
    metadata_dir.mkdir(parents=True, exist_ok=True)
    (metadata_dir / "broken.json").write_text("{not valid", encoding="utf-8")
    (metadata_dir / "demo.json").write_text("[]", encoding="utf-8")

    body = make_client().get("/api/workspaces").json()
    assert [w["workspace_id"] for w in body] == ["demo"]


def test_workspace_exists_when_raw_docs_folder_is_left_behind(settings):
    from app.api import storage

    (settings.raw_docs_dir / "demo").mkdir(parents=True, exist_ok=True)
    assert storage.workspace_exists(settings, "demo") is True


def test_delete_removes_files_and_metadata(make_client, seed_workspace, settings):
    seed_workspace("demo")
    client = make_client()
    r = client.delete("/api/workspaces/demo")
    assert r.status_code == 204
    assert client.get("/api/workspaces/demo").status_code == 404
    assert client.get("/api/workspaces").json() == []


def test_delete_unknown_workspace_is_404(make_client):
    r = make_client().delete("/api/workspaces/missing")
    assert r.status_code == 404 and r.json()["error"]["code"] == "workspace_not_found"


def test_delete_also_clears_the_vector_store(make_client, seed_workspace):
    seed_workspace("demo")
    store = FakeWorkspaceStore(counts={"demo": 3})
    client = make_client(store=store)
    assert client.delete("/api/workspaces/demo").status_code == 204
    assert store.deleted == ["demo"]


def test_delete_succeeds_even_if_vector_cleanup_fails(make_client, seed_workspace):
    seed_workspace("demo")
    store = FakeWorkspaceStore(error=RuntimeError("down"))
    client = make_client(store=store)
    r = client.delete("/api/workspaces/demo")
    assert r.status_code == 204
    assert client.get("/api/workspaces/demo").status_code == 404


def test_delete_also_clears_the_workspace_agent_run_history(make_client, seed_workspace, settings):
    from app.agents.models import AgentRun
    from app.agents.storage import list_runs, save_run

    seed_workspace("demo")
    save_run(settings.data_dir, AgentRun(
        run_id="r1", workspace_id="demo", process_id="", question="q", expected_answer="",
        answer="a", sources=[], reviews=[], created_at="2026-01-01T00:00:00+00:00",
    ))
    assert len(list_runs(settings.data_dir, "demo")) == 1

    client = make_client()
    assert client.delete("/api/workspaces/demo").status_code == 204
    assert list_runs(settings.data_dir, "demo") == []
