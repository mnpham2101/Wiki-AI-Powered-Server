"""Helpers shared by the wiki-harness scripts. Standard library only."""
import os
import re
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


# --- documents ---------------------------------------------------------------

DOCS = "AI-Harness/docs"
REQUIREMENTS = f"{DOCS}/requirements"
PLANNING = f"{DOCS}/planning/AI_lvl2"
REPORTS = f"{DOCS}/reports"

REQ_ID = r"(?:M\d+-R\d+[A-Z]?\.\d+|(?:CORE|AI|BE|FE)-\d+(?:\.\d+)?)"
TASK_ID = r"TASK-M\d+-P\d+[A-Z]?(?:-FIX)?-\d{2}"
MARKER = re.compile(r"\s*\[(draft|withdrawn)\]")
# Milestone requirements are table rows; Level-2 requirements are headings.
ROW = re.compile(r"^\|\s*\**(M\d+-R\d+[A-Z]?\.\d+)\**((?:\s*\[(?:draft|withdrawn)\])*)\**\s*\|(.*)$")
HEADING = re.compile(r"^(#{2,5})\s+\**((?:CORE|AI|BE|FE)-\d+(?:\.\d+)?)(?![\w]|\.\d)(.*)$")


def read_text(path):
    return Path(path).read_text(encoding="utf-8-sig")


def relative(root, path):
    return Path(path).relative_to(root).as_posix()


def blank_fences(text):
    """Empties fenced code blocks, keeping line numbers: their '#' lines are not headings."""
    lines, fence = [], None
    for line in text.split("\n"):
        mark = re.match(r"\s*(`{3,}|~{3,})", line)
        if fence:
            if mark and mark.group(1).startswith(fence):
                fence = None
            lines.append("")
        elif mark:
            fence = mark.group(1)
            lines.append("")
        else:
            lines.append(line)
    return "\n".join(lines)


def definitions(text):
    """Every requirement defined in one requirements file, in order."""
    lines = text.split("\n")
    plain = blank_fences(text).split("\n")
    for number, line in enumerate(plain, 1):
        row, heading = ROW.match(line), HEADING.match(line)
        if row:
            found, markers, body = row.group(1), row.group(2), row.group(3)
        elif heading:
            level, found, markers = len(heading.group(1)), heading.group(2), heading.group(3)
            end = number
            while end < len(plain):
                other = re.match(r"^(#+)\s", plain[end])
                if other and (len(other.group(1)) <= level or HEADING.match(plain[end])):
                    break
                end += 1
            body = "\n".join([heading.group(3), *lines[number:end]])
            if "**Moved to" in body:
                continue
        else:
            continue
        yield {"id": found, "line": number,
               "text": " ".join(MARKER.sub("", body).split()).strip("| "),
               "draft": "[draft]" in markers, "withdrawn": "[withdrawn]" in markers}


def requirement_files(root, rev=None):
    """(path, text) of each requirements file, from the working tree or a commit."""
    if rev is None:
        for path in sorted((root / REQUIREMENTS).glob("*.md")):
            yield relative(root, path), read_text(path)
        return
    for name in git("ls-tree", "--name-only", rev, f"{REQUIREMENTS}/", cwd=root).splitlines():
        if name.endswith(".md"):
            yield name, git("show", f"{rev}:{name}", cwd=root).lstrip("\ufeff")


def read_requirements(root, rev=None):
    found = {}
    for name, text in requirement_files(root, rev):
        for entry in definitions(text.replace("\r\n", "\n")):
            found.setdefault(entry.pop("id"), {"file": name, **entry})
    return found


def plan_tasks(text):
    plain = blank_fences(text).split("\n")
    for number, line in enumerate(plain):
        head = re.match(rf"^#{{3,4}}\s+({TASK_ID})\b\W*(.*)$", line)
        if not head:
            continue
        end = number + 1
        while end < len(plain) and not re.match(r"^#{1,4}\s", plain[end]):
            end += 1
        block = "\n".join(plain[number + 1:end])
        traces = re.search(r"^- \*\*Traces:?\*\*:?(.*)$", block, re.M)
        files = re.search(r"^- \*\*Files:?\*\*:?(.*?)(?=^- \*\*|^\s*$|\Z)", block, re.M | re.S)
        yield {"id": head.group(1), "title": head.group(2).strip(), "line": number + 1,
               "traces": re.findall(REQ_ID, traces.group(1)) if traces else [],
               "files": re.findall(r"`([^`]+)`", files.group(1)) if files else [],
               "block": block}


def read_plans(root):
    """One record per phase file that has tasks."""
    plans = []
    for path in sorted((root / PLANNING).glob("milestone_*/phase-*.md")):
        milestone = re.fullmatch(r"milestone_(\d+)", path.parent.name)
        if not milestone:
            continue  # milestone_2_backup and friends are not plans
        text = read_text(path)
        tasks = list(plan_tasks(text))
        if not tasks:
            continue
        baseline = re.search(r"^>\s*Requirements baseline:\s*([0-9a-f]{7,40})", text, re.M)
        plans.append({"file": path.relative_to(root / PLANNING).as_posix(),
                      "path": relative(root, path), "milestone": int(milestone.group(1)),
                      "baseline": baseline.group(1) if baseline else None, "tasks": tasks})
    return plans


# --- plan status -------------------------------------------------------------

TASK_LIST = re.compile(r"(?<![\w-])(?:TASK-M\d+-)?P(\d+[A-Z]?)-(FIX-)?(\d{2})"
                       r"((?:\s*(?:,|–|—|-|to)\s*\d{2}(?![\w-]))*)")
STATUS_HEADING = re.compile(r"^##+\s.*(Subphases and Implementation Status|Completion Checklist)",
                            re.I)


def expand_task_ids(cell, milestone):
    """'P1A-12–15' or 'TASK-M1-P5-01, 02' written out as full task IDs."""
    ids = []
    for match in TASK_LIST.finditer(cell):
        phase, fix, first, rest = match.groups()
        numbers = [int(first)]
        for separator, number in re.findall(r"(,|–|—|-|to)\s*(\d{2})", rest):
            if separator == ",":
                numbers.append(int(number))
            else:
                numbers += range(numbers[-1] + 1, int(number) + 1)
        ids += [f"TASK-M{milestone}-P{phase}-{fix or ''}{n:02d}" for n in numbers]
    return list(dict.fromkeys(ids))


def cell_state(cell):
    value = cell.strip().strip("*").strip().lower()
    if value.startswith("partial"):
        return "partial"
    if value.startswith(("⏳", "❌", "not ")):
        return "not-done"
    if value.startswith(("✅", "done", "complete")):
        return "done"
    return "unknown"


def read_status_table(text, milestone):
    """({task id: done | not-done | partial | unknown}, the section's text)."""
    lines = text.replace("\r\n", "\n").split("\n")
    start = next((i for i, line in enumerate(lines) if STATUS_HEADING.match(line)), None)
    if start is None:
        return {}, ""
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"^##?\s", lines[i])),
               len(lines))
    states, columns = {}, None
    for line in lines[start + 1:end]:
        if not line.lstrip().startswith("|"):
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if all(re.fullmatch(r":?-+:?", c or "-") for c in cells):
            continue
        if columns is None:
            names = [c.strip("* ").lower() for c in cells]
            tasks = next((i for i, n in enumerate(names) if n.startswith("task")), None)
            status = next((i for i, n in enumerate(names) if n.startswith("status")), None)
            columns = (tasks, status)
            continue
        tasks, status = columns
        if tasks is None or tasks >= len(cells):
            continue
        state = cell_state(cells[status]) if status is not None and status < len(cells) else "unknown"
        for task_id in expand_task_ids(cells[tasks], milestone):
            states[task_id] = state
    return states, "\n".join(lines[start:end])


class Evidence:
    """Reports and commit tags, read once."""

    def __init__(self, root):
        self.root = root
        folder = root / REPORTS
        self.reports = {p.name: read_text(p) for p in sorted(folder.glob("*.md"))}
        try:
            subjects = git("log", "--all", "--format=%s", cwd=root)
        except GitError:
            subjects = ""  # no commits yet
        self.tagged = set(re.findall(rf"\[({TASK_ID})\]", subjects))

    def overall(self, milestone, phase):
        names = [f"M{milestone}-Phase{phase}_Overall_report.md"]
        if milestone == 1:
            names = [f"Phase{phase}_Overall_report.md", f"Phase-{phase}-report.md"]
        return next((n for n in names if n in self.reports), None)


def plan_status(plan, evidence):
    """The plan's status and each task's, following the order of sources in the plan's 5.3."""
    milestone = plan["milestone"]
    milestone_report = f"Milestone{milestone}-report.md"
    tasks, overall_names, hints = [], set(), []
    unreadable = False
    for task in plan["tasks"]:
        phase = re.search(r"-P(\d+[A-Z]?)-", task["id"]).group(1)
        overall = evidence.overall(milestone, phase)
        states = {}
        if overall:
            overall_names.add(overall)
            states = read_status_table(evidence.reports[overall], milestone)[0]
            unreadable = unreadable or not states
        listed = states.get(task["id"])
        prefix = f"M{milestone}-Phase{phase}_"
        named = next((n for n, text in evidence.reports.items()
                      if n != overall and n != milestone_report
                      and (re.search(rf"{task['id']}(?!\d)", text)
                           or milestone >= 2 and n.startswith(prefix))), None)
        if listed in ("done", "not-done"):
            state, source = listed, overall
        elif listed == "partial":
            state, source = "unknown", overall
            hints.append(f"{overall}: partial")
        elif milestone_report in evidence.reports:
            state, source = "done", milestone_report
        elif named:
            state, source = "unknown", named
            hints.append(named)
        elif task["id"] in evidence.tagged:
            state, source = "unknown", "commit"
            hints.append(f"commit {task['id']}")
        elif overall:
            state, source = "unknown", overall
        else:
            state, source = "not-done", None
        tasks.append({"id": task["id"], "state": state, "source": source})

    found = {t["state"] for t in tasks}
    if found == {"done"}:
        status = "completed"
    elif "done" in found or hints:
        status = "in-progress"
    elif overall_names:
        status = "unknown"
    else:
        status = "not-started"
    sources = sorted({t["source"] for t in tasks if t["source"]} | set(hints))
    notes = ["status table could not be read"] if unreadable else []
    return {"status": status, "tasks": tasks, "evidence": sources, "notes": notes}
