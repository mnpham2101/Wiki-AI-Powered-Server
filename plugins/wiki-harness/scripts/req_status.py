"""Answers which requirements changed, which have a plan and how far that plan is. Read-only."""
import argparse
import json
import sys

from common import (REQ_ID, Evidence, GitError, git, plan_status, read_plans, read_requirements,
                    repo_root)


class UsageError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def approved(entry):
    return not (entry["draft"] or entry["withdrawn"])


def changed(root, since):
    before, now = read_requirements(root, since), read_requirements(root)
    entries = []
    for key in [*now, *(k for k in before if k not in now)]:
        old, new = before.get(key), now.get(key)
        if old and new and all(old[f] == new[f] for f in ("text", "draft", "withdrawn")):
            continue
        if not old:
            change = "added"
        elif not new:
            change = "removed"
        elif new["withdrawn"] and not old["withdrawn"]:
            change = "withdrawn"
        else:
            change = "changed"
        entries.append({"id": key, "change": change, "file": (new or old)["file"],
                        "line": new["line"] if new else None,
                        "draft": bool(new and new["draft"]),
                        "before": old["text"] if old else None,
                        "after": new["text"] if new else None})
    return entries


def all_plans(root):
    evidence = Evidence(root)
    return [(plan, plan_status(plan, evidence)) for plan in read_plans(root)]


def covering(plans, key):
    found = []
    for plan, result in plans:
        ids = [t["id"] for t in plan["tasks"] if key in t["traces"]]
        if ids:
            found.append({"file": plan["file"], "status": result["status"],
                          "evidence": result["evidence"],
                          "tasks": [t for t in result["tasks"] if t["id"] in ids]})
    return found


def status(root, ids):
    requirements, plans = read_requirements(root), all_plans(root)
    unknown = [i for i in ids if i not in requirements]
    if unknown:
        raise UsageError(f"unknown requirement: {', '.join(unknown)}")
    return [{"id": key, "approved": approved(requirements[key]),
             "plans": covering(plans, key)} for key in ids or requirements]


def uncovered(root, file):
    requirements = read_requirements(root)
    traced = {i for plan in read_plans(root) for t in plan["tasks"] for i in t["traces"]}
    if file:
        name = file.replace("\\", "/").rsplit("/", 1)[-1]
        chosen = {k: v for k, v in requirements.items() if v["file"].rsplit("/", 1)[-1] == name}
        if not chosen:
            raise UsageError(f"no requirements found in: {file}")
    else:
        chosen = {k: v for k, v in requirements.items() if k.startswith("M")}
    return [{"id": key, "file": entry["file"], "text": entry["text"]}
            for key, entry in chosen.items() if approved(entry) and key not in traced]


def stale(root):
    now, cache, entries = read_requirements(root), {}, []
    for plan, result in all_plans(root):
        base = plan["baseline"] or git("log", "-1", "--format=%h", "--", plan["path"], cwd=root)
        if not base:
            continue  # never committed, so it was planned against today's text
        if base not in cache:
            cache[base] = read_requirements(root, base)
        traced = dict.fromkeys(i for t in plan["tasks"] for i in t["traces"])
        for key in traced:
            new, old = now.get(key), cache[base].get(key)
            if not new or not approved(new) and not new["withdrawn"]:
                continue
            if old and old["text"] == new["text"] and old["withdrawn"] == new["withdrawn"]:
                continue
            entries.append({"id": key, "plan": plan["file"], "status": result["status"],
                            "base": base, "withdrawn": new["withdrawn"],
                            "before": old["text"] if old else None, "after": new["text"]})
    return entries


def plans_list(root, wanted):
    return [{"file": plan["file"], "milestone": plan["milestone"], "baseline": plan["baseline"],
             **result} for plan, result in all_plans(root)
            if not wanted or result["status"] == wanted]


def run(argv, cwd=None):
    parser = Parser(prog="req_status.py", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    commands.add_parser("changed", help="requirements that differ from a commit").add_argument(
        "--since", default="HEAD", metavar="REV")
    commands.add_parser("status", help="plans covering requirements").add_argument(
        "ids", nargs="*", metavar="ID")
    commands.add_parser("uncovered", help="approved requirements with no plan").add_argument(
        "file", nargs="?")
    commands.add_parser("stale", help="requirements edited after they were planned")
    commands.add_parser("plans", help="every plan and its status").add_argument(
        "--status", choices=["completed", "in-progress", "not-started", "unknown"])
    args = parser.parse_args(argv)
    root = repo_root(cwd)
    if args.command == "changed":
        return changed(root, args.since)
    if args.command == "status":
        return status(root, args.ids)
    if args.command == "uncovered":
        return uncovered(root, args.file)
    if args.command == "stale":
        return stale(root)
    return plans_list(root, args.status)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        print(json.dumps(run(sys.argv[1:]), indent=1, ensure_ascii=False))
    except (UsageError, GitError, OSError) as error:
        print(f"req_status: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
