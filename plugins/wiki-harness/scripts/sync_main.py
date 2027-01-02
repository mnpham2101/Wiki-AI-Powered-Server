"""Updates main from the server and puts a feature branch on top of it.

Never pushes, stashes, resets or forces; it stops at anything risky.
"""
import argparse
import json
import sys

from common import GitError, git, repo_root


def succeeds(root, *args):
    try:
        git(*args, cwd=root)
    except GitError:
        return False
    return True


def sync(root, branch):
    result = {"status": "ok", "branch": branch, "base": None, "new_commits": 0,
              "conflicts": [], "pushed": False}

    def stop(status, message, **extra):
        return {**result, "status": status, "message": message, **extra}

    if branch == "main" or not succeeds(root, "check-ref-format", "--branch", branch):
        return stop("failed", f"not a usable feature branch name: {branch}")
    dirty = git("status", "--porcelain", "--untracked-files=all", cwd=root).splitlines()
    if dirty:
        return stop("dirty", "Commit or set aside these files first.",
                    files=[line[3:] for line in dirty])

    try:
        remote = git("config", "branch.main.remote", cwd=root)
        merge_ref = git("config", "branch.main.merge", cwd=root)
        git("fetch", "--quiet", remote, cwd=root)
        upstream = f"{remote}/{merge_ref.removeprefix('refs/heads/')}"
        git("rev-parse", "--verify", upstream, cwd=root)
    except GitError as error:
        return stop("fetch-failed", f"Cannot update main from its upstream: {error}")

    old = git("rev-parse", "main", cwd=root)
    behind = not succeeds(root, "merge-base", "--is-ancestor", upstream, "main")
    if behind and not succeeds(root, "merge-base", "--is-ancestor", "main", upstream):
        return stop("diverged", f"Local main and {upstream} each have commits the other lacks.")
    started_on = git("rev-parse", "--abbrev-ref", "HEAD", cwd=root)
    try:
        if behind:
            if started_on == "main":
                git("merge", "--quiet", "--ff-only", upstream, cwd=root)
            else:
                git("fetch", "--quiet", ".", f"refs/remotes/{upstream}:refs/heads/main", cwd=root)
        result["new_commits"] = int(git("rev-list", "--count", f"{old}..main", cwd=root))
        result["base"] = git("rev-parse", "--short", "main", cwd=root)
        on_server = succeeds(root, "rev-parse", "--verify", f"refs/remotes/{remote}/{branch}")
        result["pushed"] = on_server
        if succeeds(root, "rev-parse", "--verify", f"refs/heads/{branch}"):
            git("switch", "--quiet", branch, cwd=root)
        elif on_server:
            git("switch", "--quiet", "--create", branch, "--track", f"{remote}/{branch}", cwd=root)
        else:
            git("switch", "--quiet", "--create", branch, "main", cwd=root)
        git("rebase", "--quiet", "main", cwd=root)
    except GitError as error:
        conflicts = git("diff", "--name-only", "--diff-filter=U", cwd=root).splitlines()
        if not conflicts:
            return stop("failed", str(error))
        git("rebase", "--abort", cwd=root)
        git("switch", "--quiet", started_on, cwd=root)
        return stop("conflict", f"Rebasing {branch} onto main conflicts; nothing was changed.",
                    conflicts=conflicts)
    return result


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--branch", required=True)
    args = parser.parse_args()
    try:
        result = sync(repo_root(), args.branch)
    except (GitError, OSError) as error:
        print(f"sync_main: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
