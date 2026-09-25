import pytest
from pydantic import ValidationError

from app.api.deps import Settings
from app.api.ids import validate_process_id, validate_workspace_id
from app.api.schemas import QueryRequest


def test_query_defaults():
    q = QueryRequest(workspace_id="demo", question="What?")
    assert (q.mode, q.k, q.process_id) == ("general", None, None)


@pytest.mark.parametrize("k", [0, 21])
def test_k_bounds(k):
    with pytest.raises(ValidationError):
        QueryRequest(workspace_id="demo", question="q", k=k)


def test_empty_question_and_unknown_mode():
    with pytest.raises(ValidationError):
        QueryRequest(workspace_id="demo", question="")
    with pytest.raises(ValidationError):
        QueryRequest(workspace_id="demo", question="q", mode="poem")


def test_id_helpers():
    assert validate_process_id("SWE.1") == "SWE.1"
    assert validate_process_id(None) == "" == validate_process_id("")
    assert validate_workspace_id("demo_1-a") == "demo_1-a"
    for bad in ("a.b", "../x", "", "a/b", "_x", "x" * 65):
        with pytest.raises(ValueError):
            validate_workspace_id(bad)
    for bad in ("../x", "SWE 1", ".x"):
        with pytest.raises(ValueError):
            validate_process_id(bad)


def test_settings_from_env(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "1")
    monkeypatch.setenv("CORS_ORIGINS", "http://a, http://b")
    s = Settings.from_env()
    assert s.raw_docs_dir == tmp_path / "raw_docs" and s.max_upload_bytes == 1024 * 1024
    assert s.cors_origins == ("http://a", "http://b")
