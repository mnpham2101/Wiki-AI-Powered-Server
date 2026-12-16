from app.config import get_settings

def test_relative_paths_resolve_against_harness_root(monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", "backend/data/harness.db")
    s = get_settings()
    assert s.sqlite_path.parts[-3:] == ("backend", "data", "harness.db")

def test_absolute_path_kept(monkeypatch, tmp_path):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "h.db"))
    assert get_settings().sqlite_path == tmp_path / "h.db"