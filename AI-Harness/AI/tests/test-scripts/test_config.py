from ai_service.config import get_settings

def test_relative_paths_resolve_against_harness_root(monkeypatch):
    monkeypatch.setenv("CHROMA_PATH", "AI/data/chroma")
    s = get_settings()
    assert s.chroma_path.parts[-3:] == ("AI", "data", "chroma")

def test_absolute_path_kept(monkeypatch, tmp_path):
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path))
    assert get_settings().chroma_path == tmp_path