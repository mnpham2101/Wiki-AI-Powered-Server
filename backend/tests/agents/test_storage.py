from __future__ import annotations

from app.agents.models import AgentRun, ReviewResult, SourceRef
from app.agents.storage import get_run, list_runs, save_run, update_run


def _run(run_id="r1", workspace_id="ws"):
    return AgentRun(
        run_id=run_id, workspace_id=workspace_id, process_id="", question="q", expected_answer="",
        answer="a", sources=[SourceRef(1, "spec.md", "Spec > 1", "text", "Evidence.")],
        reviews=[ReviewResult("general", "pass", "pass", 0.9, "ok")], created_at="2026-01-01T00:00:00+00:00",
    )


def test_save_and_list_round_trips_nested_dataclasses(tmp_path):
    save_run(tmp_path, _run())
    [run] = list_runs(tmp_path, "ws")
    assert run.run_id == "r1"
    assert run.sources[0].source_filename == "spec.md"
    assert run.reviews[0].mode == "general" and run.reviews[0].confidence == 0.9


def test_list_runs_is_empty_for_an_unknown_workspace(tmp_path):
    assert list_runs(tmp_path, "nope") == []


def test_get_run_finds_by_id(tmp_path):
    save_run(tmp_path, _run("r1"))
    save_run(tmp_path, _run("r2"))
    assert get_run(tmp_path, "ws", "r2").run_id == "r2"
    assert get_run(tmp_path, "ws", "missing") is None


def test_update_run_persists_the_decision(tmp_path):
    save_run(tmp_path, _run())
    updated = update_run(tmp_path, "ws", "r1", status="approved", reviewer="giang", decision_note="looks right")
    assert updated.status == "approved" and updated.reviewer == "giang"

    reloaded = get_run(tmp_path, "ws", "r1")
    assert reloaded.status == "approved" and reloaded.decision_note == "looks right"


def test_update_run_returns_none_for_unknown_id(tmp_path):
    save_run(tmp_path, _run())
    assert update_run(tmp_path, "ws", "missing", status="approved") is None


def test_workspaces_do_not_share_runs(tmp_path):
    save_run(tmp_path, _run("r1", workspace_id="ws1"))
    save_run(tmp_path, _run("r1", workspace_id="ws2"))
    assert len(list_runs(tmp_path, "ws1")) == 1
    assert len(list_runs(tmp_path, "ws2")) == 1
