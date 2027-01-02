"""Helpers shared by the wiki-harness scripts. Standard library only."""
import os
import subprocess
from pathlib import Path


class GitError(RuntimeError):
    pass


def clean_env():
    # A GIT_DIR inherited from a caller would redirect every command to the wrong repository.
    return {k: v for k, v in os.environ.items()
            if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX")}


def git(*args, cwd=None):
    done = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=cwd,
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=clean_env())
    if done.returncode != 0:
        raise GitError(done.stderr.strip() or f"git {' '.join(args)} failed")
    return done.stdout.rstrip("\n")


def repo_root(cwd=None):
    return Path(git("rev-parse", "--show-toplevel", cwd=cwd))
