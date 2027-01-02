"""Lists files a plan names that changed after the plan was written."""
import argparse
import json
import re
import sys
from pathlib import Path

from common import (GitError, git, plan_tasks, read_plans, read_text, relative,
                    repo_root)

PATH = re.compile(r"[\w.@-]+(/[\w.@\[\]-]+)*/?")
VERB = re.compile(r"\b(create|new|add|modify|update|delete|remove|move)\b", re.I)


def named_paths(block):
    """(path, verb) for each path on a task's Files line."""
    files = re.search(r"^- \*\*Files:?\*\*:?(.*?)(?=^- \*\*|^\s*$|\Z)", block, re.M | re.S)
    if not files:
        return
    text, verb = files.group(1), None
    for number, piece in enumerate(text.split("`")):
        if number % 2 == 0:
            words = VERB.findall(piece)
            verb = words[-1].lower() if words else verb
        elif PATH.fullmatch(piece):
            yield piece, verb


def resolve(root, path):
    """Repository path of a plan path, which is usually relative to AI-Harness/."""
    for candidate in (f"AI-Harness/{path}", path):
        if (root / candidate).exists():
            return candidate
    # Plans often shorten paths ("rag/chain.py"): accept a single tracked file with that ending.
    if "/" in path:
        matches = git("ls-files", "--", f":(glob)**/{path}", cwd=root).splitlines()
        if len(matches) == 1:
            return matches[0]
    # A bare file name cannot be placed, so it is not reported as missing.
    return f"AI-Harness/{path}" if "/" in path else None


def planned_files(root):
    """Paths that some plan says to create, so their absence is expected."""
    return {path for plan in read_plans(root) for task in plan["tasks"]
            for path, verb in named_paths(task["block"]) if verb in ("create", "new")}


def same_file(one, other):
    return one == other or one.endswith(f"/{other}") or other.endswith(f"/{one}")


def drift(root, plan_file):
    text = read_text(plan_file).replace("\r\n", "\n")
    baseline = re.search(r"^>\s*Requirements baseline:\s*([0-9a-f]{7,40})", text, re.M)
    base = (baseline.group(1) if baseline
            else git("log", "-1", "--format=%h", "--", relative(root, plan_file), cwd=root))
    paths = {}
    for task in plan_tasks(text):
        for path, verb in named_paths(task["block"]):
            entry = paths.setdefault(path, {"tasks": [], "modify": False})
            entry["tasks"].append(task["id"])
            entry["modify"] = entry["modify"] or verb in ("modify", "update")
    changed, missing, created = [], [], planned_files(root)
    for path, entry in paths.items():
        target = resolve(root, path)
        if not target:
            continue
        commits = git("log", "--oneline", f"{base}..HEAD", "--", target,
                      cwd=root).splitlines() if base else []
        if commits:
            changed.append({"path": path, "commits": commits,
                            "tasks": list(dict.fromkeys(entry["tasks"]))})
        if (entry["modify"] and not (root / target).exists()
                and not any(same_file(path, other) for other in created)):
            missing.append(path)
    return {"base": base or None, "changed": changed, "missing": missing}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan")
    args = parser.parse_args()
    try:
        root = repo_root()
        result = drift(root, root / Path(args.plan).resolve())
    except (GitError, OSError, ValueError) as error:
        print(f"plan_drift: {error}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
