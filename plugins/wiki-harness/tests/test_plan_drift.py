import json
import os
import subprocess
import sys

import pytest

import plan_drift
from conftest import PLUGIN

PLAN = "AI-Harness/docs/planning/AI_lvl2/milestone_2/phase-1-a.md"


def plan_text(files, header=""):
    return (f"# P\n{header}\n### TASK-M2-P1-01 — t\n\n- **Traces:** M2-R1.1\n"
            f"- **Files:** {files}\n- **Commit:** c\n")


@pytest.fixture
def planned(repo):
    repo.write("AI-Harness/AI/changed.py", "a = 1\n")
    repo.write("AI-Harness/AI/same.py", "a = 1\n")
    repo.write(PLAN, plan_text("modify `AI/changed.py`, `AI/same.py`, `AI/gone.py` "
                               "(`token: str`); create `AI/new.py`; every `/ai/*` router"))
    repo.commit("docs: plan [TASK-M2-P1-PLAN]")
    return repo


def change(repo):
    repo.write("AI-Harness/AI/changed.py", "a = 2\n")
    repo.commit("feat: teammate changed it [TASK-X]")


def test_nothing_changed(planned):
    found = plan_drift.drift(planned.root, planned.root / PLAN)
    assert found["changed"] == [] and found["missing"] == ["AI/gone.py"]


def test_changed_file_is_listed_with_its_tasks(planned):
    change(planned)
    [entry] = plan_drift.drift(planned.root, planned.root / PLAN)["changed"]
    assert entry["path"] == "AI/changed.py" and entry["tasks"] == ["TASK-M2-P1-01"]
    assert "teammate changed it" in entry["commits"][0]


def test_baseline_line_is_the_starting_point(planned):
    old = planned.git("rev-parse", "--short", "HEAD")
    change(planned)
    planned.write(PLAN, plan_text("modify `AI/changed.py`",
                                  f"> Requirements baseline: {old}\n"))
    planned.commit("docs: touch plan [TASK-M2-P1-PLAN]")
    found = plan_drift.drift(planned.root, planned.root / PLAN)
    assert found["base"] == old and [e["path"] for e in found["changed"]] == ["AI/changed.py"]


def script(repo, path):
    return subprocess.run([sys.executable, str(PLUGIN / "scripts/plan_drift.py"), path],
                          cwd=repo.root, capture_output=True, encoding="utf-8",
                          env={**os.environ, "PYTHONUTF8": "1"})


def test_script_succeeds_even_with_drift(planned):
    change(planned)
    done = script(planned, PLAN)
    assert done.returncode == 0 and json.loads(done.stdout)["changed"]


def test_unreadable_plan_is_an_error(planned):
    assert script(planned, "nope.md").returncode == 2


def test_shorthand_path_is_matched_by_its_unique_ending(planned):
    planned.write("AI-Harness/AI/ai_service/rag/chain.py", "a = 1\n")
    planned.write(PLAN, plan_text("modify `rag/chain.py`"))
    planned.commit("docs: plan [TASK-M2-P1-PLAN]")
    planned.write("AI-Harness/AI/ai_service/rag/chain.py", "a = 2\n")
    planned.commit("feat: change [TASK-X]")
    found = plan_drift.drift(planned.root, planned.root / PLAN)
    assert found["missing"] == [] and [e["path"] for e in found["changed"]] == ["rag/chain.py"]


def test_a_file_another_plan_creates_is_not_missing(planned):
    planned.write(PLAN.replace("phase-1-a", "phase-2-b"),
                  plan_text("modify `rag/new.py`").replace("P1-01", "P2-01"))
    planned.write(PLAN, plan_text("create `AI/ai_service/rag/new.py`"))
    planned.commit("docs: plans [TASK-M2-P1-PLAN]")
    found = plan_drift.drift(planned.root, planned.root / PLAN.replace("phase-1-a", "phase-2-b"))
    assert found["missing"] == []
