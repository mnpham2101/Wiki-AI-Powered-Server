import json
import os
import shutil
import subprocess
import sys

import pytest

import commit_gate
from conftest import PLUGIN, suite

GOOD = "feat(ai): add thing [TASK-M2-P1-01]"


@pytest.fixture(autouse=True)
def use_this_python(monkeypatch):
    monkeypatch.setattr(commit_gate, "find_python", lambda root: sys.executable)


def run(repo, command, tool="Bash"):
    return commit_gate.decide({"tool_name": tool, "cwd": str(repo.root),
                               "tool_input": {"command": command}})


def change_code(repo, name="AI-Harness/AI/mod.py", test=True):
    repo.write(name, "x = 1\n")
    if test:
        repo.write("AI-Harness/AI/test_mod.py", suite(1))
    repo.git("add", "-A")


@pytest.mark.parametrize("command", [
    "git status", "git log --grep 'git commit'", "echo git commit",
    "git commit-tree HEAD", "git commit --dry-run -m x", "ls",
])
def test_ignores_commands_that_do_not_commit(repo, command):
    assert run(repo, command) is None


@pytest.mark.parametrize("command", [
    f'git commit -m "{GOOD}"',
    f'git commit -m "{GOOD}" -m "body text"',
    f"git commit --message='{GOOD}'",
    f"git commit -m \"$(cat <<'EOF'\n{GOOD}\n\nbody; with && operators\nEOF\n)\"",
    f"git commit -F - <<'EOF'\n{GOOD}\nEOF",
])
def test_reads_every_bash_message_form(repo, command):
    repo.write("notes.md", "n\n")
    repo.git("add", "-A")
    assert run(repo, command) is None


def test_reads_powershell_here_string(repo):
    repo.write("notes.md", "n\n")
    repo.git("add", "-A")
    assert run(repo, f"git commit -m @'\n{GOOD}\n\nbody\n'@", tool="PowerShell") is None


def test_reads_message_file(repo):
    repo.write("notes.md", "n\n")
    repo.git("add", "-A")
    repo.write("../msg.txt", GOOD + "\n")
    assert run(repo, "git commit -F ../msg.txt") is None


@pytest.mark.parametrize("subject", [
    "added a thing",
    "feat(ai): add thing",
    "feat(ai): add thing. [TASK-1]",
    "feature: add thing [TASK-1]",
    "feat(ai): " + "a" * 60 + " [TASK-M2-P1-01]",
])
def test_bad_subject_is_denied(repo, subject):
    repo.write("notes.md", "n\n")
    repo.git("add", "-A")
    assert run(repo, f'git commit -m "{subject}"')[0] == "deny"


@pytest.mark.parametrize("subject", ["Merge branch 'main' into feat/x", 'Revert "feat: x [TASK-1]"'])
def test_merge_and_revert_subjects_are_exempt(repo, subject):
    repo.write("notes.md", "n\n")
    repo.git("add", "-A")
    assert run(repo, f"git commit -m '{subject}'" if '"' in subject
               else f'git commit -m "{subject}"') is None


@pytest.mark.parametrize("command", ["git commit", "git commit --amend --no-edit",
                                     'git commit -m "$MSG"'])
def test_unreadable_message_asks(repo, command):
    assert run(repo, command)[0] == "ask"


def test_code_on_main_is_denied(repo):
    repo.git("checkout", "-q", "main")
    change_code(repo)
    decision, reason = run(repo, f'git commit -m "{GOOD}"')
    assert decision == "deny" and "main" in reason


def test_documents_on_main_are_allowed_without_tests(repo):
    repo.git("checkout", "-q", "main")
    repo.write("docs/a.md", "a\n")
    repo.write("AI-Harness/AI/dirty.py", "broken(\n")
    assert run(repo, f'git add docs/a.md && git commit -m "{GOOD}"') is None


def test_add_in_the_same_command_counts_unstaged_files(repo):
    repo.git("checkout", "-q", "main")
    repo.write("AI-Harness/AI/new.py", "x = 1\n")
    assert run(repo, f'git add -A && git commit -m "{GOOD}"')[0] == "deny"


def test_dash_a_counts_modified_tracked_files(repo):
    repo.git("checkout", "-q", "main")
    repo.write("AI-Harness/AI/test_ai.py", suite(3))
    assert run(repo, f'git commit -am "{GOOD}"')[0] == "deny"


def test_branch_created_in_the_same_command_is_used(repo):
    repo.git("checkout", "-q", "main")
    change_code(repo)
    assert run(repo, f'git checkout -b feat/y && git commit -m "{GOOD}"') is None


def test_cd_and_dash_c_find_the_repository(repo, tmp_path):
    repo.git("checkout", "-q", "main")
    change_code(repo)
    for command in (f'cd "{repo.root}" && git commit -m "{GOOD}"',
                    f'git -C "{repo.root}" commit -m "{GOOD}"'):
        payload = {"tool_name": "Bash", "cwd": str(tmp_path),
                   "tool_input": {"command": command}}
        assert commit_gate.decide(payload)[0] == "deny"


def test_other_repository_is_not_gated(tmp_path):
    from conftest import Repo
    other = Repo(tmp_path / "other").init()
    other.write("a.py", "x = 1\n")
    other.git("add", "-A")
    assert run(other, 'git commit -m "whatever"') is None


def test_green_suites_allow_the_commit(repo):
    change_code(repo)
    assert run(repo, f'git commit -m "{GOOD}"') is None


def test_failing_test_is_denied_and_named(repo):
    change_code(repo)
    repo.write("AI-Harness/AI/test_ai.py", suite(2, failing=1))
    decision, reason = run(repo, f'git add -A && git commit -m "{GOOD}"')
    assert decision == "deny" and "test_bad_0" in reason


def test_fewer_tests_than_baseline_is_denied(repo):
    change_code(repo, test=False)
    (repo.root / "AI-Harness/backend/test_backend.py").write_text(suite(1), encoding="utf-8")
    decision, reason = run(repo, f'git add -A && git commit -m "chore: x [TASK-1]"')
    assert decision == "deny" and "1 passed, baseline is 2" in reason


def test_flaky_suite_is_retried_once_and_named(repo):
    flag = repo.root.parent / "ran-once"
    change_code(repo)
    repo.write("AI-Harness/AI/test_flaky.py",
               "import pathlib\n\ndef test_flaky():\n"
               f"    flag = pathlib.Path(r'{flag}')\n"
               "    first = not flag.exists()\n    flag.write_text('x')\n    assert not first\n")
    decision, reason = run(repo, f'git add -A && git commit -m "{GOOD}"')
    assert decision == "note" and "test_flaky" in reason


def test_missing_environment_denies_code_commits_only(repo, monkeypatch):
    monkeypatch.setattr(commit_gate, "find_python", lambda root: None)
    change_code(repo)
    decision, reason = run(repo, f'git commit -m "{GOOD}"')
    assert decision == "deny" and ".venv" in reason


def test_green_tree_is_not_tested_again(repo, monkeypatch):
    change_code(repo)
    assert run(repo, f'git commit -m "{GOOD}"') is None
    monkeypatch.setattr(commit_gate, "run_suite",
                        lambda *a: pytest.fail("suites ran again"))
    assert run(repo, f'git commit -m "{GOOD}"') is None


def test_hook_prints_the_decision_as_json(repo):
    payload = {"tool_name": "Bash", "cwd": str(repo.root),
               "tool_input": {"command": 'git commit -m "bad"'}}
    done = subprocess.run([sys.executable, str(PLUGIN / "scripts/commit_gate.py"), "--hook"],
                          input=json.dumps(payload), capture_output=True, text=True,
                          env={**os.environ, "PYTHONUTF8": "1"})
    out = json.loads(done.stdout)["hookSpecificOutput"]
    assert done.returncode == 0
    assert out["hookEventName"] == "PreToolUse" and out["permissionDecision"] == "deny"


def test_unexpected_error_blocks(repo):
    done = subprocess.run([sys.executable, str(PLUGIN / "scripts/commit_gate.py"), "--hook"],
                          input="not json", capture_output=True, text=True)
    assert done.returncode == 2


def frontend(repo, script):
    repo.write("AI-Harness/frontend/lvl2/package.json",
               json.dumps({"name": "f", "version": "1.0.0", "scripts": {"build": script}}))
    repo.write("AI-Harness/frontend/lvl2/src/app.ts", "export const a = 1;\n")
    repo.git("add", "-A")


@pytest.mark.skipif(not shutil.which("npm"), reason="npm is not installed")
def test_broken_frontend_build_is_denied(repo):
    frontend(repo, "node -e \"process.exit(1)\"")
    decision, reason = run(repo, 'git commit -m "chore(frontend): x [TASK-1]"')
    assert decision == "deny" and "npm run build" in reason


@pytest.mark.skipif(not shutil.which("npm"), reason="npm is not installed")
def test_working_frontend_build_is_allowed(repo):
    frontend(repo, "node -e \"process.exit(0)\"")
    assert run(repo, 'git commit -m "chore(frontend): x [TASK-1]"') is None


@pytest.mark.parametrize("kind", ["feat", "fix"])
def test_source_without_a_test_asks(repo, kind):
    change_code(repo, test=False)
    decision, reason = run(repo, f'git commit -m "{kind}(ai): x [TASK-1]"')
    assert decision == "ask" and "test" in reason


def test_refactor_without_a_test_is_allowed(repo):
    change_code(repo, test=False)
    assert run(repo, 'git commit -m "refactor(ai): x [TASK-1]"') is None


@pytest.mark.parametrize("text", ['{"backend": 1, "AI": 2, "integration_tests": 2}',
                                  '{"AI": 2, "integration_tests": 2}'])
def test_lowering_the_baseline_asks(repo, text):
    repo.write(".claude/test-baseline.json", text)
    repo.git("add", "-A")
    decision, reason = run(repo, 'git commit -m "chore: x [TASK-1]"')
    assert decision == "ask" and "backend" in reason


def test_deleting_the_baseline_asks(repo):
    repo.git("rm", "-q", ".claude/test-baseline.json")
    assert run(repo, 'git commit -m "chore: x [TASK-1]"')[0] == "ask"


def test_raising_the_baseline_is_allowed(repo):
    repo.write(".claude/test-baseline.json",
               '{"backend": 3, "AI": 2, "integration_tests": 2}')
    repo.git("add", "-A")
    assert run(repo, 'git commit -m "chore: x [TASK-1]"') is None
