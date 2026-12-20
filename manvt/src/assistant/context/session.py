"""Danh tính người hỏi lấy từ phiên đăng nhập (mô phỏng SSO bằng data/users.json).

Ctx được truyền vào agent qua `context=`; tool đọc qua `runtime.context`.
Model không thấy và không sửa được các trường này.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Ctx:
    user_id: str
    team_id: str


class UnknownUserError(Exception):
    pass


def load_session(user_id: str, data_dir: Path) -> Ctx:
    users = json.loads((data_dir / "users.json").read_text(encoding="utf-8"))["users"]
    if user_id not in users:
        raise UnknownUserError(f"Không tìm thấy phiên đăng nhập cho {user_id}")
    return Ctx(user_id=user_id, team_id=users[user_id]["team_id"])


def list_users(data_dir: Path) -> dict[str, dict]:
    return json.loads((data_dir / "users.json").read_text(encoding="utf-8"))["users"]
