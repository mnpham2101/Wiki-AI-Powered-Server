from ai_service.vectorstore.client import connect


def test_persistent_client_writes_folder_and_heartbeats(tmp_path, caplog):
    caplog.set_level("INFO")
    client = connect(tmp_path / "chroma")
    beat = client.heartbeat()
    files = sorted(p.name for p in (tmp_path / "chroma").iterdir())
    print("heartbeat:", beat, "| files:", files)
    assert isinstance(beat, int)
    assert "chroma.sqlite3" in files
    assert "event=chroma.connected mode=persistent" in caplog.text


def test_default_path_comes_from_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path / "from_env"))
    connect()
    assert (tmp_path / "from_env" / "chroma.sqlite3").exists()


def test_in_memory_client_answers():
    assert isinstance(connect(in_memory=True).heartbeat(), int)
