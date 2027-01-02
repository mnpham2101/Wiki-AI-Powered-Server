import json
import os
import subprocess
import sys

import pytest

import doc_lint
from conftest import PLUGIN

DOCS = "AI-Harness/docs"
REQ = f"{DOCS}/requirements/5. requirements_M2.md"
M2 = f"{DOCS}/planning/AI_lvl2/milestone_2"
M3 = f"{DOCS}/planning/AI_lvl2/milestone_3"
REPORTS = f"{DOCS}/reports"
FIELDS = ["Traces", "Objective", "Files", "Tests", "Changes", "Verify", "Commit"]


def task(task_id, skip=(), traces="M2-R1.1"):
    values = {name: "x" for name in FIELDS}
    values["Traces"] = traces
    return f"### {task_id} — t\n\n" + "".join(
        f"- **{name}:** {values[name]}\n" for name in FIELDS if name not in skip) + "\n"


@pytest.fixture
def docs(repo):
    repo.write(REQ, "| ID | R |\n|---|---|\n| M2-R1.1 | one |\n")
    return repo


def rules(repo, path, text):
    repo.write(path, text)
    return [f.rule for f in doc_lint.lint(repo.root, repo.root / path)]


def test_clean_plan_has_no_findings(docs):
    assert rules(docs, f"{M2}/phase-1-a.md", "# P\n\n" + task("TASK-M2-P1-01")) == []


def test_l1_broken_link(docs):
    assert rules(docs, f"{M2}/README.md", "[x](missing.md)\n") == ["L1"]


def test_l1_accepts_existing_encoded_and_web_links(docs):
    docs.write(f"{M2}/a b.md", "x\n")
    text = ("[a](a%20b.md#top) [b](https://example.invalid) [c](#here) "
            "`[d](nowhere.md)`\n\n```\n[e](nowhere.md)\n```\n")
    assert rules(docs, f"{M2}/README.md", text) == []


@pytest.mark.parametrize("word", ["milestone_2_backup", "backend-backup", "manvt", "AI_lvl1"])
def test_l2_forbidden_source(docs, word):
    assert rules(docs, f"{M2}/phase-1-a.md", f"see {word}\n") == ["L2"]


def test_l2_does_not_apply_to_other_documents(docs):
    assert rules(docs, f"{M2}/plan_tooling.md", "never cite manvt\n") == []


def test_l3_m2_needs_traces_objective_files_commit(docs):
    assert rules(docs, f"{M2}/phase-1-a.md",
                 task("TASK-M2-P1-01", skip=("Tests", "Changes", "Verify"))) == []
    assert rules(docs, f"{M2}/phase-1-a.md",
                 task("TASK-M2-P1-01", skip=("Objective",))) == ["L3"]


@pytest.mark.parametrize("path, task_id", [(f"{M3}/phase-1-a.md", "TASK-M3-P1-01"),
                                           (f"{M2}/phase-3a-b.md", "TASK-M2-P3A-01")])
def test_l3_new_plans_need_every_field(docs, path, task_id):
    assert rules(docs, path, task(task_id, skip=("Verify",))) == ["L3"]


def test_l3_skips_m1(docs):
    path = f"{DOCS}/planning/AI_lvl2/milestone_1/phase-1-a.md"
    assert rules(docs, path, task("TASK-M1-P1-01", skip=("Traces",))) == []


def test_l4_unknown_requirement(docs):
    assert rules(docs, f"{M2}/phase-1-a.md",
                 task("TASK-M2-P1-01", traces="M2-R1.1, M2-R9.9")) == ["L4"]


def test_l5_duplicate_task(docs):
    assert rules(docs, f"{M2}/phase-1-a.md",
                 task("TASK-M2-P1-01") + task("TASK-M2-P1-01")) == ["L5"]


def test_l6_duplicate_requirement(docs):
    assert rules(docs, REQ, "| M2-R1.1 | a |\n| M2-R1.1 | b |\n") == ["L6"]


def test_l6_ignores_a_moved_to_stub(docs):
    docs.write(f"{DOCS}/requirements/2.1. animation.md", "## FE-10 — Animation\n")
    assert rules(docs, f"{DOCS}/requirements/2. frontend.md",
                 "## FE-10 — Animation\n\n**Moved to** elsewhere.\n") == []


def table(*tasks):
    return ("## Subphases and Implementation Status\n| Subphase | Tasks | Status | Report |\n"
            "|---|---|---|---|\n" + "".join(f"| s | {t} | Done | — |\n" for t in tasks))


def test_l7_report_must_list_every_task(docs):
    docs.write(f"{M2}/phase-1-a.md", task("TASK-M2-P1-01") + task("TASK-M2-P1-02"))
    path = f"{REPORTS}/M2-Phase1_Overall_report.md"
    assert rules(docs, path, "# R\n") == ["L7"]
    assert rules(docs, path, table("TASK-M2-P1-01")) == ["L7"]
    assert rules(docs, path, table("TASK-M2-P1-01", "TASK-M2-P1-02")) == []


def test_l7_does_not_apply_to_m1_reports(docs):
    assert rules(docs, f"{REPORTS}/Phase6_Overall_report.md", "# R\n") == []


def test_command_reports_file_line_and_rule(docs):
    docs.write(f"{M2}/README.md", "ok\n[x](missing.md)\n")
    done = subprocess.run([sys.executable, str(PLUGIN / "scripts/doc_lint.py"),
                           f"{M2}/README.md"], cwd=docs.root, capture_output=True,
                          encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})
    assert done.returncode == 1
    assert done.stdout.startswith(f"{M2}/README.md:2 L1 ")


def hook(docs, path):
    return subprocess.run([sys.executable, str(PLUGIN / "scripts/doc_lint.py"), "--hook"],
                          input=json.dumps({"cwd": str(docs.root),
                                            "tool_input": {"file_path": str(docs.root / path)}}),
                          cwd=docs.root, capture_output=True, encoding="utf-8",
                          env={**os.environ, "PYTHONUTF8": "1"})


def test_hook_feeds_findings_back(docs):
    docs.write(f"{M2}/README.md", "[x](missing.md)\n")
    done = hook(docs, f"{M2}/README.md")
    out = json.loads(done.stdout)["hookSpecificOutput"]
    assert done.returncode == 0 and out["hookEventName"] == "PostToolUse"
    assert "L1" in out["additionalContext"]


def test_hook_ignores_other_files(docs):
    docs.write("AI-Harness/AI/a.md", "[x](missing.md)\n")
    done = hook(docs, "AI-Harness/AI/a.md")
    assert done.returncode == 0 and done.stdout == ""


def test_l1_ignores_double_backtick_code(docs):
    assert rules(docs, f"{M2}/README.md", "| `` ```md `` with `![x](x.png)` |\n") == []
