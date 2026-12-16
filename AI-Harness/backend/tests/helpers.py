from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]          # Wiki-AI-Power-Server/
P1A_DOCS = REPO_ROOT / "Knowledge" / "User-Workspace" / "test-docs" / "p1a"
P1A_ASSETS = REPO_ROOT / "Knowledge" / "User-Workspace" / "test-docs" / "test-assets" / "p1a"


def hdr(user_id: str) -> dict:
    return {"X-User-Id": user_id}


def doc_bytes(name: str) -> bytes:
    path = P1A_DOCS / name
    return (path if path.exists() else P1A_ASSETS / name).read_bytes()
