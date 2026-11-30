"""JSON persistence for agent runs (TASK-405/503): one file per workspace,
atomic write, in-process lock - the same convention as `app.api.storage`.
"""
from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict
from pathlib import Path

from .models import AgentRun, ReviewResult, SourceRef

_lock = threading.Lock()


def _runs_path(data_dir: Path, workspace_id: str) -> Path:
    return Path(data_dir) / "agent_runs" / f"{workspace_id}.json"


def _from_dict(data: dict) -> AgentRun:
    data = dict(data)
    data["sources"] = [SourceRef(**s) for s in data["sources"]]
    data["reviews"] = [ReviewResult(**r) for r in data["reviews"]]
    return AgentRun(**data)


def _atomic_write(path: Path, runs: list[AgentRun]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps([asdict(r) for r in runs], ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def list_runs(data_dir: Path, workspace_id: str) -> list[AgentRun]:
    path = _runs_path(data_dir, workspace_id)
    if not path.exists():
        return []
    return [_from_dict(d) for d in json.loads(path.read_text(encoding="utf-8"))]


def get_run(data_dir: Path, workspace_id: str, run_id: str) -> AgentRun | None:
    return next((r for r in list_runs(data_dir, workspace_id) if r.run_id == run_id), None)


def save_run(data_dir: Path, run: AgentRun) -> None:
    path = _runs_path(data_dir, run.workspace_id)
    with _lock:
        runs = list_runs(data_dir, run.workspace_id)
        runs.append(run)
        _atomic_write(path, runs)


def update_run(data_dir: Path, workspace_id: str, run_id: str, **changes: object) -> AgentRun | None:
    """Apply `changes` (e.g. `status=`, `reviewer=`) to the stored run and
    re-persist it; returns the updated run, or None if `run_id` is unknown."""
    path = _runs_path(data_dir, workspace_id)
    with _lock:
        runs = list_runs(data_dir, workspace_id)
        updated: AgentRun | None = None
        for run in runs:
            if run.run_id == run_id:
                for key, value in changes.items():
                    setattr(run, key, value)
                updated = run
                break
        if updated is not None:
            _atomic_write(path, runs)
        return updated


def delete_runs(data_dir: Path, workspace_id: str) -> None:
    """Remove the workspace's run history (TASK-402: called on workspace delete)."""
    with _lock:
        _runs_path(data_dir, workspace_id).unlink(missing_ok=True)
