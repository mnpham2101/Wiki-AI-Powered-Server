import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from app.errors import BadRequest

USER_ID_RE = re.compile(r"^[a-z0-9_-]{3,40}$")
FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,120}$")
ALLOWED_EXTENSIONS = {".md", ".txt", ".pdf", ".html", ".svg"}
RESERVED_IDS = {"test-docs"}
USER_SUBDIRS = ("uploads", "archive", "curation")
VERSION_SUFFIX_RE = re.compile(r"^(?P<base>.+?)_v(?P<ver>\d+(?:\.\d+)*)$")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_user_id(user_id: str) -> str:
    if not USER_ID_RE.match(user_id or "") or user_id in RESERVED_IDS:
        raise BadRequest(f"invalid user_id {user_id!r}: use 3-40 chars a-z 0-9 _ -")
    return user_id


def safe_filename(name: str) -> str:
    base = Path(name or "").name
    if not FILENAME_RE.match(base):
        raise BadRequest(f"invalid filename {name!r}")
    if Path(base).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise BadRequest(f"file type not allowed: {base} (allowed: {sorted(ALLOWED_EXTENSIONS)})")
    return base


def split_version(filename: str) -> tuple[str, str | None]:
    stem = Path(filename).stem
    m = VERSION_SUFFIX_RE.match(stem)
    return (m["base"], m["ver"]) if m else (stem, None)


def version_key(version: str) -> tuple[int, ...]:
    return tuple(int(p) for p in version.split("."))


def user_dir(root: Path, user_id: str) -> Path:
    return root / "User-Workspace" / validate_user_id(user_id)


def uploads_dir(root: Path, user_id: str) -> Path:
    return user_dir(root, user_id) / "uploads"


def archive_dir(root: Path, user_id: str, version: int | str) -> Path:
    return user_dir(root, user_id) / "archive" / f"v{version}"


def curation_dir(root: Path, user_id: str, doc_id: str) -> Path:
    return user_dir(root, user_id) / "curation" / doc_id


def core_kb_dir(root: Path) -> Path:
    return root / "Core-KB"


def ensure_user_dirs(root: Path, user_id: str) -> Path:
    base = user_dir(root, user_id)
    for sub in USER_SUBDIRS:
        (base / sub).mkdir(parents=True, exist_ok=True)
    return base


def remove_user_dir(root: Path, user_id: str) -> bool:
    base = user_dir(root, user_id)
    if not base.exists():
        return False
    shutil.rmtree(base)
    return True


def display_path(root: Path, path: Path) -> str:
    """Path shown in DB, API and logs, e.g. Knowledge/User-Workspace/alice/uploads/a.md."""
    return path.resolve().relative_to(root.resolve().parent).as_posix()


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))
