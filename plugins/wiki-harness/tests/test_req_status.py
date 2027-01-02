import json
import os
import subprocess
import sys

import pytest

import common
import req_status
from conftest import PLUGIN

DOCS = "AI-Harness/docs"
M1 = f"{DOCS}/planning/AI_lvl2/milestone_1"
M2 = f"{DOCS}/planning/AI_lvl2/milestone_2"
REQ = f"{DOCS}/requirements/5. requirements_M2.md"
REPORTS = f"{DOCS}/reports"


def requirements(**rows):
    body = "".join(f"| {key.replace('_', '-', 1).replace('_', '.')} | {text} | test |\n"
                   for key, text in rows.items())
    return "# R\n\n| ID | Requirement | Check |\n|---|---|---|\n" + body


def task(task_id, traces, files="`AI/x.py`"):
    return (f"### {task_id} — title\n\n- **Traces:** {traces}\n- **Objective:** o\n"
            f"- **Files:** {files}\n- **Commit:** c\n\n")


def add_plan(repo, path, *tasks, header=""):
    repo.write(path, f"# Phase\n{header}\n## 4. Tasks\n\n" + "".join(tasks))


@pytest.fixture
def docs(repo):
    repo.write(REQ, requirements(M2_R1_1="one", M2_R1_10="ten ớ ✅", M2_R2_1="two"))
    repo.write(f"{DOCS}/requirements/3. requirements_AI.md",
               "# AI\n\n## AI-01 — Graph\n\nBody.\n\n### Notes\n\nMore.\n\n## AI-02 — Other\n\nX.\n")
    add_plan(repo, f"{M2}/phase-1-layers.md", task("TASK-M2-P1-01", "M2-R1.1"),
             task("TASK-M2-P1-02", "M2-R1.10"))
    repo.commit("docs: requirements and plans [TASK-M2-P1-PLAN]")
    return repo


def query(repo, *args):
    return req_status.run(list(args), repo.root)


def plan(repo, name):
    return next(p for p in query(repo, "plans") if p["file"].endswith(name))


def states(result):
    return {t["id"]: t["state"] for t in result["tasks"]}


# --- requirements -----------------------------------------------------------

def test_ids_match_exactly(docs):
    [entry] = query(docs, "status", "M2-R1.1")
    assert [t["id"] for t in entry["plans"][0]["tasks"]] == ["TASK-M2-P1-01"]


def test_level2_text_runs_to_the_next_requirement(docs):
    found = common.read_requirements(docs.root)
    assert "More." in found["AI-01"]["text"] and "X." not in found["AI-01"]["text"]


def test_unknown_id_is_an_error(docs):
    with pytest.raises(req_status.UsageError, match="unknown requirement"):
        query(docs, "status", "M2-R9.9")


def test_added_changed_and_withdrawn(docs):
    docs.write(REQ, requirements(M2_R1_1="one, revised", M2_R1_10="ten ớ ✅", M2_R2_1="two",
                                 M2_R3_1="three")
               .replace("M2-R1.1 |", "M2-R1.1 [draft] |")
               .replace("M2-R2.1 |", "M2-R2.1 [withdrawn] |")
               .replace("M2-R3.1 |", "M2-R3.1 [draft] |"))
    found = {e["id"]: e for e in query(docs, "changed")}
    assert {k: v["change"] for k, v in found.items()} == {
        "M2-R1.1": "changed", "M2-R2.1": "withdrawn", "M2-R3.1": "added"}
    assert found["M2-R1.1"]["draft"] and "revised" in found["M2-R1.1"]["after"]
    assert "revised" not in found["M2-R1.1"]["before"]


def test_unchanged_requirements_are_not_listed(docs):
    assert query(docs, "changed") == []


def test_uncovered_lists_approved_milestone_ids(docs):
    docs.write(REQ, requirements(M2_R1_1="one", M2_R2_1="two", M2_R3_1="three")
               .replace("M2-R3.1 |", "M2-R3.1 [draft] |"))
    assert [e["id"] for e in query(docs, "uncovered")] == ["M2-R2.1"]


def test_uncovered_covers_level2_ids_when_the_file_is_named(docs):
    found = query(docs, "uncovered", "3. requirements_AI.md")
    assert [e["id"] for e in found] == ["AI-01", "AI-02"]


def test_stale_after_the_text_changes(docs):
    assert query(docs, "stale") == []
    docs.write(REQ, requirements(M2_R1_1="rewritten", M2_R1_10="ten ớ ✅", M2_R2_1="two"))
    docs.commit("docs: revise [TASK-REQ]")
    [entry] = query(docs, "stale")
    assert entry["id"] == "M2-R1.1" and entry["status"] == "not-started"


def test_stale_uses_the_baseline_line(docs):
    old = docs.git("rev-parse", "--short", "HEAD")
    docs.write(REQ, requirements(M2_R1_1="rewritten", M2_R1_10="ten ớ ✅", M2_R2_1="two"))
    docs.commit("docs: revise [TASK-REQ]")
    add_plan(docs, f"{M2}/phase-1-layers.md", task("TASK-M2-P1-01", "M2-R1.1"),
             header=f"> Requirements baseline: {old}\n")
    docs.commit("docs: replan [TASK-M2-P1-PLAN]")
    assert [e["id"] for e in query(docs, "stale")] == ["M2-R1.1"]


# --- status tables ----------------------------------------------------------

@pytest.mark.parametrize("cell, expected", [
    ("P1A-01 (Identity) · P1A-02 (Paths)", ["01", "02"]),
    ("P1A-11 (client) · P1A-12–15 (UI)", ["11", "12", "13", "14", "15"]),
    ("TASK-M1-P1A-01 to 03", ["01", "02", "03"]),
    ("TASK-M1-P1A-15, 16, 20", ["15", "16", "20"]),
    ("P1A-01, 02", ["01", "02"]),
    ("P1A-07 (token, plus P1A-13)", ["07", "13"]),
])
def test_short_task_lists_expand(cell, expected):
    assert common.expand_task_ids(cell, 1) == [f"TASK-M1-P1A-{n}" for n in expected]


@pytest.mark.parametrize("header, row", [
    ("| Subphase | Tasks | Status | Report |", "| 1 | P2-01 | ✅ Done | — |"),
    ("| Subphase | Tasks | What | Report | Status |", "| 1 | P2-01 | w | same | Done, 3 tests |"),
    ("| Task | Commit Hash | Status | Details |", "| **P2-01** x | `abc` | ✅ | d |"),
])
def test_both_column_orders_and_the_checklist(header, row):
    text = (f"## Subphases and Implementation Status\n\n{header}\n"
            f"{'|---' * (header.count('|') - 1)}|\n{row}\n\n## Next\n")
    assert common.read_status_table(text, 1)[0] == {"TASK-M1-P2-01": "done"}


@pytest.mark.parametrize("status, expected", [
    ("Partial", "partial"), ("⏳ not run", "not-done"), ("❌", "not-done"),
    ("Not started", "not-done"), ("see below", "unknown"),
])
def test_status_cells(status, expected):
    text = ("## Subphases and Implementation Status\n| Subphase | Tasks | Status | Report |\n"
            f"|---|---|---|---|\n| 1 | P2-01 | {status} | — |\n")
    assert common.read_status_table(text, 2)[0] == {"TASK-M2-P2-01": expected}


# --- plan status ------------------------------------------------------------

def table(*rows):
    return ("## Subphases and Implementation Status\n\n| Subphase | Tasks | Status | Report |\n"
            "|---|---|---|---|\n" + "".join(f"| s | {t} | {s} | this report |\n" for t, s in rows))


def test_nothing_means_not_started(docs):
    assert plan(docs, "phase-1-layers.md")["status"] == "not-started"


def test_planning_tags_do_not_count(docs):
    docs.commit("docs: replan [TASK-M2-P1-PLAN]")
    assert plan(docs, "phase-1-layers.md")["status"] == "not-started"


def test_a_tagged_commit_is_evidence_only(docs):
    docs.commit("feat: x [TASK-M2-P1-01]")
    found = plan(docs, "phase-1-layers.md")
    assert found["status"] == "in-progress"
    assert states(found) == {"TASK-M2-P1-01": "unknown", "TASK-M2-P1-02": "not-done"}


def test_overall_report_table_completes_a_plan(docs):
    # A subphase without a report of its own is covered by the table.
    docs.write(f"{REPORTS}/M2-Phase1_Overall_report.md",
               table(("TASK-M2-P1-01", "Done"), ("TASK-M2-P1-02", "Done")))
    assert plan(docs, "phase-1-layers.md")["status"] == "completed"


def test_partial_table_is_in_progress(docs):
    docs.write(f"{REPORTS}/M2-Phase1_Overall_report.md",
               table(("TASK-M2-P1-01", "Done"), ("TASK-M2-P1-02", "Not started")))
    found = plan(docs, "phase-1-layers.md")
    assert found["status"] == "in-progress" and states(found)["TASK-M2-P1-02"] == "not-done"


def test_unreadable_table_is_unknown(docs):
    docs.write(f"{REPORTS}/M2-Phase1_Overall_report.md", "# Report\n\nAll good.\n")
    found = plan(docs, "phase-1-layers.md")
    assert found["status"] == "unknown"
    assert set(states(found).values()) == {"unknown"}


def test_milestone_report_covers_tasks_no_table_lists(docs):
    add_plan(docs, f"{M1}/phase-6-integration.md", task("TASK-M1-P6-01", "AI-01"))
    docs.write(f"{REPORTS}/Phase6_Overall_report.md", "# Phase 6\n")
    docs.write(f"{REPORTS}/Milestone1-report.md", "# M1\n")
    assert plan(docs, "phase-6-integration.md")["status"] == "completed"


def test_m1_report_is_not_read_for_m2(docs):
    docs.write(f"{REPORTS}/Phase1_Overall_report.md", table(("P1-01", "Done"), ("P1-02", "Done")))
    assert plan(docs, "phase-1-layers.md")["status"] == "not-started"


def test_script_prints_utf8_json(docs):
    done = subprocess.run([sys.executable, str(PLUGIN / "scripts/req_status.py"), "status",
                           "M2-R1.10"], cwd=docs.root, capture_output=True, encoding="utf-8",
                          env={**os.environ, "PYTHONUTF8": ""})
    assert done.returncode == 0
    assert json.loads(done.stdout)[0]["id"] == "M2-R1.10"


def test_script_exit_code_for_unknown_id(docs):
    done = subprocess.run([sys.executable, str(PLUGIN / "scripts/req_status.py"), "status", "X-1"],
                          cwd=docs.root, capture_output=True, encoding="utf-8")
    assert done.returncode == 2 and "unknown requirement" in done.stderr
