"""Stops a dev-agent from finishing while code is uncommitted."""
import json
import sys

from common import GitError, git, repo_root
from commit_gate import is_code, is_gated


def uncommitted_code(root):
    entries = git("status", "--porcelain", "-z", "--untracked-files=all", cwd=root).split("\0")
    paths, skip = [], False
    for entry in entries:
        if skip:
            skip = False  # the old name of a rename
        elif entry:
            paths.append(entry[3:])
            skip = entry[0] in "RC"
    return [p for p in paths if is_code(p)]


def decide(payload):
    if payload.get("stop_hook_active"):
        return None  # the agent already got one reminder
    try:
        root = repo_root(payload.get("cwd"))
    except (GitError, OSError):
        return None
    files = uncommitted_code(root) if is_gated(root) else []
    if not files:
        return None
    return {"decision": "block",
            "reason": f"wiki-harness: commit these files or report why not: {', '.join(files[:10])}"}


def main():
    try:
        result = decide(json.load(sys.stdin))
    except Exception as error:
        print(f"wiki-harness: task gate failed: {error}", file=sys.stderr)
        return 1
    if result:
        print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
