import re

from app.config import HARNESS_ROOT, get_settings

def test_relative_paths_resolve_against_harness_root(monkeypatch):
    monkeypatch.setenv("SQLITE_PATH", "backend/data/harness.db")
    s = get_settings()
    assert s.sqlite_path.parts[-3:] == ("backend", "data", "harness.db")

def test_absolute_path_kept(monkeypatch, tmp_path):
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "h.db"))
    assert get_settings().sqlite_path == tmp_path / "h.db"

def test_ai_service_url_default_is_ipv4_loopback(monkeypatch):
    monkeypatch.delenv("AI_SERVICE_URL", raising=False)
    assert get_settings().ai_service_url == "http://127.0.0.1:8002"


def test_env_example_service_urls_use_ipv4_loopback():
    env = (HARNESS_ROOT / ".env.example").read_text(encoding="utf-8")
    for key in ("BACKEND_URL", "AI_SERVICE_URL", "VITE_API_BASE_URL"):
        value = re.search(rf"^{key}=(\S+)", env, re.M).group(1)
        assert value.startswith("http://127.0.0.1:"), key
