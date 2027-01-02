"""Checks plans, requirements and reports for broken links and missing fields."""
import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote
from typing import NamedTuple

from common import (PLANNING, REPORTS, REQUIREMENTS, blank_fences, definitions, plan_tasks,
                    read_plans, read_requirements, read_status_table, read_text, repo_root)

FORBIDDEN = re.compile(r"milestone_2_backup|backend-backup|manvt|AI_lvl1")
LINK = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")
PHASE_FILE = re.compile(rf"{PLANNING}/milestone_(\d+)/phase-([0-9]+[a-z]?)-[^/]*\.md")
PLAN_README = re.compile(rf"{PLANNING}/milestone_\d+/README\.md")
REPORT_M2 = re.compile(rf"{REPORTS}/M(\d+)-Phase(\d+[A-Z]?)_Overall_report\.md")
DOCUMENT = re.compile(rf"(AI-Harness/docs/planning/|{REQUIREMENTS}/|{REPORTS}/).*\.md")
EXCLUDED = re.compile(r"milestone_2_backup|AI_lvl1|lvl2_course_materials")
ALL_FIELDS = ("Traces", "Objective", "Files", "Tests", "Changes", "Verify", "Commit")
# Milestone 2 tasks often give Steps or Behaviour in place of Changes, and some have no Tests.
M2_FIELDS = ("Traces", "Objective", "Files", "Commit")


class Finding(NamedTuple):
    file: str
    line: int
    rule: str
    message: str


def broken_links(path, text):
    for number, line in enumerate(blank_fences(text).split("\n"), 1):
        for target in LINK.findall(CODE_SPAN.sub("", line)):
            if re.match(r"[a-zA-Z][\w+.-]*:|#", target):
                continue
            if not (path.parent / unquote(target.split("#")[0])).exists():
                yield number, "L1", f"broken link: {target}"


def task_findings(root, name, text, milestone, phase):
    if milestone < 2:
        return
    required = ALL_FIELDS if milestone > 2 or not phase.isdigit() else M2_FIELDS
    known, seen = read_requirements(root), set()
    for task in plan_tasks(text):
        if task["id"] in seen:
            yield task["line"], "L5", f"duplicate task ID {task['id']}"
        seen.add(task["id"])
        missing = [f for f in required
                   if not re.search(rf"^- \*\*{f}\b", task["block"], re.M)]
        if missing:
            yield task["line"], "L3", f"{task['id']} lacks {', '.join(missing)}"
        for key in task["traces"]:
            if key not in known:
                yield task["line"], "L4", f"{task['id']} traces unknown requirement {key}"


def duplicate_requirements(text):
    seen = set()
    for entry in definitions(text):
        if entry["id"] in seen:
            yield entry["line"], "L6", f"duplicate requirement ID {entry['id']}"
        seen.add(entry["id"])


def report_findings(root, text, milestone, phase):
    wanted = [t["id"] for plan in read_plans(root) for t in plan["tasks"]
              if re.match(rf"TASK-M{milestone}-P{phase}-(FIX-)?\d", t["id"])]
    states = read_status_table(text, milestone)[0]
    if not states:
        yield 1, "L7", "no readable 'Subphases and Implementation Status' table"
        return
    missing = [i for i in wanted if i not in states]
    if missing:
        yield 1, "L7", f"status table does not list {', '.join(missing)}"


def lint(root, path):
    path = Path(path).resolve()
    try:
        name = path.relative_to(root.resolve()).as_posix()
    except ValueError:
        return []
    if not DOCUMENT.fullmatch(name) or EXCLUDED.search(name) or not path.is_file():
        return []
    text = read_text(path).replace("\r\n", "\n")
    found = list(broken_links(path, text))
    phase, report = PHASE_FILE.fullmatch(name), REPORT_M2.fullmatch(name)
    is_requirement = name.startswith(f"{REQUIREMENTS}/") and "/analysis/" not in name
    if phase or PLAN_README.fullmatch(name) or is_requirement:
        found += [(n, "L2", f"cites a forbidden source: {m.group()}")
                  for n, line in enumerate(text.split("\n"), 1)
                  if (m := FORBIDDEN.search(line))]
    if phase:
        found += task_findings(root, name, text, int(phase.group(1)), phase.group(2))
    if is_requirement:
        found += duplicate_requirements(text)
    if report and int(report.group(1)) >= 2:
        found += report_findings(root, text, int(report.group(1)), report.group(2))
    return [Finding(name, *item) for item in sorted(found)]


def show(findings):
    return "\n".join(f"{f.file}:{f.line} {f.rule} {f.message}" for f in findings)


def hook():
    payload = json.load(sys.stdin)
    target = payload.get("tool_input", {}).get("file_path")
    if not target or not target.endswith(".md"):
        return 0
    findings = lint(repo_root(Path(target).parent), target)
    if findings:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": f"wiki-harness document check, please fix:\n{show(findings)}"}}))
    return 0


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*")
    parser.add_argument("--hook", action="store_true", help="read a PostToolUse payload")
    args = parser.parse_args()
    try:
        if args.hook:
            sys.stdin.reconfigure(encoding="utf-8")
            return hook()
        if not args.files:
            parser.error("name at least one file")
        root = repo_root()
        findings = [f for file in args.files for f in lint(root, Path(file).resolve())]
    except Exception as error:
        print(f"doc_lint: {error}", file=sys.stderr)
        return 2
    if findings:
        print(show(findings))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
