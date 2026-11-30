from app.ingestion import IngestionError

from .fakes import MARKDOWN, FakeIngestor


def _post(client, name="spec.md", data=MARKDOWN, ws="demo", process="SWE.1", **extra):
    return client.post(
        "/api/upload",
        data={"workspace_id": ws, "process_id": process, **extra},
        files={"file": (name, data, "text/markdown")},
    )


def test_upload_markdown_through_real_ingest(make_client, settings):
    ingestor = FakeIngestor()
    r = _post(make_client(ingestor=ingestor))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["original_filename"] == "spec.md" and body["size_bytes"] == len(MARKDOWN)
    assert body["workspace_id"] == "demo" and body["process_id"] == "SWE.1"
    assert body["format"] == "markdown" and body["chunk_count"] == len(ingestor.store["demo"]) > 0
    assert sum(body["counts_by_type"].values()) == body["chunk_count"]
    assert body["document_id"] and isinstance(body["warnings"], list)
    chunk = ingestor.store["demo"][0]
    assert chunk.workspace_id == "demo" and chunk.process_id == "SWE.1"
    assert chunk.source_filename == "spec.md"  # not the stored uuid__ name
    stored = list((settings.raw_docs_dir / "demo").iterdir())
    assert len(stored) == 1 and stored[0].name == f"{body['file_id']}__spec.md"


def test_ingest_runs_off_the_event_loop(make_client):
    ingestor = FakeIngestor()
    _post(make_client(ingestor=ingestor))
    assert ingestor.loop_flags == [False]


def test_files_listed_after_upload(make_client):
    client = make_client(ingestor=FakeIngestor())
    assert client.get("/api/files", params={"workspace_id": "demo"}).json() == []
    file_id = _post(client).json()["file_id"]
    _post(client, ws="other")
    listed = client.get("/api/files", params={"workspace_id": "demo"}).json()
    assert [f["file_id"] for f in listed] == [file_id]
    assert listed[0]["original_filename"] == "spec.md"


def test_invalid_ids_are_400_and_write_nothing(make_client, settings):
    client = make_client(ingestor=FakeIngestor())
    for ws, process in [("a/b", ""), ("../x", ""), ("a.b", ""), ("demo", "../x"), ("demo", "SWE 1")]:
        r = _post(client, ws=ws, process=process)
        assert r.status_code == 400, (ws, process)
        assert r.json()["error"]["code"] == "invalid_id"
    assert not settings.raw_docs_dir.exists()
    assert client.get("/api/files", params={"workspace_id": "a/b"}).status_code == 400


def test_oversize_is_413_and_partial_file_removed(make_client, settings):
    ingestor = FakeIngestor()
    r = _post(make_client(ingestor=ingestor), data=b"a" * (settings.max_upload_bytes + 1))
    assert r.status_code == 413 and r.json()["error"]["code"] == "file_too_large"
    assert list((settings.raw_docs_dir / "demo").iterdir()) == [] and not ingestor.calls


def test_unsupported_extension_is_415(make_client):
    ingestor = FakeIngestor()
    r = _post(make_client(ingestor=ingestor), name="virus.exe", data=b"MZ")
    assert r.status_code == 415 and r.json()["error"]["code"] == "unsupported_type"
    assert not ingestor.calls


def test_traversal_filename_stays_in_folder(make_client, settings):
    ingestor = FakeIngestor()
    r = _post(make_client(ingestor=ingestor), name="../../evil.md")
    assert r.status_code == 200 and r.json()["original_filename"] == "evil.md"
    (stored,) = (settings.raw_docs_dir / "demo").iterdir()
    assert stored.resolve().parent == (settings.raw_docs_dir / "demo").resolve()
    assert stored.name.endswith("__evil.md")


def test_ingestion_error_is_422_and_file_removed(make_client, settings):
    client = make_client(ingestor=FakeIngestor(error=IngestionError("corrupt file")))
    r = _post(client)
    assert r.status_code == 422
    assert r.json()["error"] == {"code": "ingestion_failed", "message": "corrupt file"}
    assert list((settings.raw_docs_dir / "demo").iterdir()) == []
    assert client.get("/api/files", params={"workspace_id": "demo"}).json() == []


def test_empty_markdown_is_422_from_real_ingest(make_client):
    r = _post(make_client(ingestor=FakeIngestor()), data=b"")
    assert r.status_code == 422
