import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN / "scripts"))


class Repo:
    """A throwaway git repository shaped like this project."""

    def __init__(self, root: Path):
        self.root = root

    def git(self, *args):
        done = subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True,
                              encoding="utf-8")
        assert done.returncode == 0, f"git {args}: {done.stderr}"
        return done.stdout.strip()

    def write(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")
        return target

    def commit(self, message="chore: setup [TASK-X]"):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def init(self):
        self.root.mkdir(parents=True, exist_ok=True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "core.autocrlf", "false")
        self.git("config", "commit.gpgsign", "false")
        return self


def suite(passing=1, failing=0):
    body = [f"def test_ok_{i}():\n    assert True\n" for i in range(passing)]
    body += [f"def test_bad_{i}():\n    assert False\n" for i in range(failing)]
    return "\n".join(body)


@pytest.fixture(scope="session")
def template_repo(tmp_path_factory):
    r = Repo(tmp_path_factory.mktemp("template") / "repo").init()
    for name in ("backend", "AI", "integration_tests"):
        r.write(f"AI-Harness/{name}/test_{name.lower()}.py", suite(2))
        r.write(f"AI-Harness/{name}/pytest.ini", "[pytest]\ntestpaths = .\n")
    r.write(".claude/test-baseline.json",
            json.dumps({"backend": 2, "AI": 2, "integration_tests": 2}))
    r.write(".gitignore", "__pycache__/\n")
    r.commit()
    r.git("checkout", "-q", "-b", "feat/x")
    return r.root


@pytest.fixture
def repo(tmp_path, template_repo):
    # Copying is much faster on Windows than repeating the git commands for every test.
    return Repo(Path(shutil.copytree(template_repo, tmp_path / "repo")))
