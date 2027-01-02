import json
import os
import subprocess
import sys

from conftest import PLUGIN

import task_gate


def test_uncommitted_code_blocks(repo):
    repo.write("AI-Harness/AI/new.py", "x = 1\n")
    out = task_gate.decide({"cwd": str(repo.root)})
    assert out["decision"] == "block" and "AI-Harness/AI/new.py" in out["reason"]


def test_staged_code_blocks(repo):
    repo.write("AI-Harness/backend/new.py", "x = 1\n")
    repo.git("add", "-A")
    assert task_gate.decide({"cwd": str(repo.root)})["decision"] == "block"


def test_clean_tree_passes(repo):
    assert task_gate.decide({"cwd": str(repo.root)}) is None


def test_uncommitted_documents_pass(repo):
    repo.write("AI-Harness/docs/a.md", "a\n")
    assert task_gate.decide({"cwd": str(repo.root)}) is None


def test_second_stop_passes_to_avoid_a_loop(repo):
    repo.write("AI-Harness/AI/new.py", "x = 1\n")
    assert task_gate.decide({"cwd": str(repo.root), "stop_hook_active": True}) is None


def test_outside_a_repository_passes(tmp_path):
    assert task_gate.decide({"cwd": str(tmp_path)}) is None


def test_script_prints_the_decision(repo):
    repo.write("AI-Harness/AI/new.py", "x = 1\n")
    done = subprocess.run([sys.executable, str(PLUGIN / "scripts/task_gate.py")],
                          input=json.dumps({"cwd": str(repo.root)}), capture_output=True,
                          text=True, env={**os.environ, "PYTHONUTF8": "1"})
    assert done.returncode == 0 and json.loads(done.stdout)["decision"] == "block"
