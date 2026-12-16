import pytest

from app import workspace as ws
from app.errors import BadRequest


def test_ensure_user_dirs_creates_three_plain_folders(tmp_path):
    root = tmp_path / "Knowledge"
    base = ws.ensure_user_dirs(root, "alice")
    assert base == root / "User-Workspace" / "alice"
    assert sorted(p.name for p in base.iterdir()) == ["archive", "curation", "uploads"]


def test_paths_are_derived_from_root_and_ids(tmp_path):
    root = tmp_path / "Knowledge"
    assert ws.archive_dir(root, "alice", 3) == root / "User-Workspace" / "alice" / "archive" / "v3"
    assert ws.curation_dir(root, "alice", "abc123") == root / "User-Workspace" / "alice" / "curation" / "abc123"
    assert ws.core_kb_dir(root) == root / "Core-KB"


def test_display_path_starts_at_knowledge(tmp_path):
    root = tmp_path / "Knowledge"
    p = ws.uploads_dir(root, "alice") / "a.md"
    assert ws.display_path(root, p) == "Knowledge/User-Workspace/alice/uploads/a.md"


@pytest.mark.parametrize("bad", ["Al", "Alice", "a b c", "../x", "test-docs", "x" * 41])
def test_invalid_user_ids_rejected(bad):
    with pytest.raises(BadRequest):
        ws.validate_user_id(bad)


def test_safe_filename_strips_folders_and_checks_type():
    assert ws.safe_filename("C:\\tmp\\..\\policy.md") == "policy.md"
    assert ws.safe_filename("notes/meeting-notes.txt") == "meeting-notes.txt"
    for bad in ["", ".env", "run.exe", "../../etc/passwd"]:
        with pytest.raises(BadRequest):
            ws.safe_filename(bad)


def test_remove_user_dir(tmp_path):
    root = tmp_path / "Knowledge"
    ws.ensure_user_dirs(root, "alice")
    assert ws.remove_user_dir(root, "alice") is True
    assert not (root / "User-Workspace" / "alice").exists()
    assert ws.remove_user_dir(root, "alice") is False


def test_split_version():
    assert ws.split_version("X_v12.34.55.pdf") == ("X", "12.34.55")
    assert ws.split_version("travel-policy-v2.md") == ("travel-policy-v2", None)
    assert ws.split_version("notes.txt") == ("notes", None)
    assert ws.split_version("_v1.md") == ("_v1", None)


def test_version_key_compares_numerically():
    assert ws.version_key("1.10") > ws.version_key("1.9")
    assert ws.version_key("12.34.56") > ws.version_key("12.34.55")
