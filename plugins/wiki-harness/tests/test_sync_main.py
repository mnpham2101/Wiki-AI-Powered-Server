import json
import os
import subprocess
import sys

import pytest

import sync_main
from conftest import PLUGIN, Repo


@pytest.fixture
def team(tmp_path):
    """A server, my clone and a teammate's clone."""
    server = tmp_path / "server.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(server)], check=True)
    mate = Repo(tmp_path / "mate").init()
    mate.write("shared.txt", "one\n")
    mate.commit()
    mate.git("remote", "add", "origin", str(server))
    mate.git("push", "-q", "-u", "origin", "main")
    subprocess.run(["git", "clone", "-q", "-c", "core.autocrlf=false", str(server),
                    str(tmp_path / "mine")], check=True)
    mine = Repo(tmp_path / "mine")
    for key, value in (("user.name", "Me"), ("user.email", "me@example.invalid"),
                       ("core.autocrlf", "false"), ("commit.gpgsign", "false")):
        mine.git("config", key, value)
    return mine, mate


def teammate_pushes(mate, path="other.txt", text="x\n"):
    mate.write(path, text)
    sha = mate.commit("feat: teammate [TASK-X]")
    mate.git("push", "-q")
    return sha


def server_refs(mine):
    return mine.git("ls-remote", "origin")


def test_new_branch_starts_from_the_newest_main(team):
    mine, mate = team
    sha = teammate_pushes(mate)
    result = sync_main.sync(mine.root, "feat/m2-p4-usage")
    assert result["status"] == "ok" and result["new_commits"] == 1 and not result["pushed"]
    assert mine.git("rev-parse", "--abbrev-ref", "HEAD") == "feat/m2-p4-usage"
    assert mine.git("rev-parse", "HEAD") == sha == mine.git("rev-parse", "main")


@pytest.mark.parametrize("dirt", ["shared.txt", "untracked.txt"])
def test_dirty_tree_stops_and_keeps_the_files(team, dirt):
    mine, _ = team
    mine.write(dirt, "mine\n")
    result = sync_main.sync(mine.root, "feat/a")
    assert result["status"] == "dirty" and result["files"] == [dirt]
    assert (mine.root / dirt).read_text() == "mine\n"
    assert mine.git("rev-parse", "--abbrev-ref", "HEAD") == "main"


def test_diverged_main_stops(team):
    mine, mate = team
    teammate_pushes(mate)
    mine.write("local.txt", "x\n")
    local = mine.commit("docs: local [TASK-X]")
    assert sync_main.sync(mine.root, "feat/a")["status"] == "diverged"
    assert mine.git("rev-parse", "main") == local


def test_local_commits_on_main_are_kept(team):
    mine, _ = team
    mine.write("local.txt", "x\n")
    local = mine.commit("docs: local [TASK-X]")
    assert sync_main.sync(mine.root, "feat/a")["status"] == "ok"
    assert mine.git("rev-parse", "HEAD") == local


def test_existing_branch_is_rebased_while_main_moves_forward(team):
    mine, mate = team
    mine.git("switch", "-q", "-c", "feat/a")
    mine.write("feature.txt", "f\n")
    mine.commit("feat: mine [TASK-X]")
    sha = teammate_pushes(mate)
    result = sync_main.sync(mine.root, "feat/a")
    assert result["status"] == "ok" and sha.startswith(result["base"])
    assert mine.git("merge-base", "main", "feat/a") == sha


def test_pushed_branch_is_flagged(team):
    mine, mate = team
    mine.git("switch", "-q", "-c", "feat/a")
    mine.write("feature.txt", "f\n")
    mine.commit("feat: mine [TASK-X]")
    mine.git("push", "-q", "-u", "origin", "feat/a")
    teammate_pushes(mate)
    before = server_refs(mine)
    assert sync_main.sync(mine.root, "feat/a")["pushed"] is True
    assert "refs/heads/feat/a" in server_refs(mine)
    assert server_refs(mine).split("refs/heads/feat/a")[0] == before.split("refs/heads/feat/a")[0]


def test_branch_that_is_only_on_the_server_is_continued(team):
    mine, mate = team
    mate.git("switch", "-q", "-c", "feat/a")
    mate.write("theirs.txt", "t\n")
    mate.commit("feat: theirs [TASK-X]")
    mate.git("push", "-q", "-u", "origin", "feat/a")
    assert sync_main.sync(mine.root, "feat/a")["status"] == "ok"
    assert (mine.root / "theirs.txt").exists()


def test_conflict_is_aborted_and_listed(team):
    mine, mate = team
    mine.git("switch", "-q", "-c", "feat/a")
    mine.write("shared.txt", "mine\n")
    tip = mine.commit("feat: mine [TASK-X]")
    mine.git("switch", "-q", "main")
    teammate_pushes(mate, "shared.txt", "theirs\n")
    result = sync_main.sync(mine.root, "feat/a")
    assert result["status"] == "conflict" and result["conflicts"] == ["shared.txt"]
    assert mine.git("rev-parse", "feat/a") == tip
    assert mine.git("rev-parse", "--abbrev-ref", "HEAD") == "main"
    assert mine.git("status", "--porcelain") == ""


def test_unreachable_server(team):
    mine, _ = team
    mine.git("remote", "set-url", "origin", str(mine.root.parent / "gone.git"))
    assert sync_main.sync(mine.root, "feat/a")["status"] == "fetch-failed"


def test_script_exits_1_when_it_stops(team):
    mine, _ = team
    mine.write("untracked.txt", "x\n")
    done = subprocess.run([sys.executable, str(PLUGIN / "scripts/sync_main.py"), "--branch",
                           "feat/a"], cwd=mine.root, capture_output=True, encoding="utf-8",
                          env={**os.environ, "PYTHONUTF8": "1"})
    assert done.returncode == 1 and json.loads(done.stdout)["status"] == "dirty"


def test_branch_may_not_be_main(team):
    mine, _ = team
    assert sync_main.sync(mine.root, "main")["status"] == "failed"
