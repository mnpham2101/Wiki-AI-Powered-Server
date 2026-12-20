import os
from ai_service.config import get_settings

def test_relative_paths_resolve_against_harness_root(monkeypatch):
    monkeypatch.setenv("CHROMA_PATH", "AI/data/chroma")
    s = get_settings()
    assert s.chroma_path.parts[-3:] == ("AI", "data", "chroma")

def test_absolute_path_kept(monkeypatch, tmp_path):
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path))
    assert get_settings().chroma_path == tmp_path

def test_tiktoken_cache_dir_is_absolute_and_independent_of_cwd(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    ai_dir = Path(__file__).resolve().parents[2]
    env = {**os.environ, "TIKTOKEN_CACHE_DIR": "AI/data/tiktoken", "PYTHONPATH": str(ai_dir)}
    out = subprocess.run(
        [sys.executable, "-c", "import os, ai_service.config; print(os.environ['TIKTOKEN_CACHE_DIR'])"],
        cwd=tmp_path, env=env, capture_output=True, text=True, check=True).stdout.strip()
    assert Path(out) == ai_dir.parent / "AI" / "data" / "tiktoken"


def test_backend_url_default_is_ipv4_loopback(monkeypatch):
    monkeypatch.delenv("BACKEND_URL", raising=False)
    assert get_settings().backend_url == "http://127.0.0.1:8001"
