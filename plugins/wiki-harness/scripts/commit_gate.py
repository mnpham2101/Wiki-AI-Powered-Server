"""Refuses a git commit with a bad message, on the wrong branch or with failing tests."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import GitError, clean_env, git, repo_root

SUITES = {name: f"AI-Harness/{name}" for name in ("backend", "AI", "integration_tests")}
PLUGIN_SUITE = ("plugin", "plugins/wiki-harness")
CODE_ROOTS = ("AI-Harness/AI/", "AI-Harness/backend/", "AI-Harness/integration_tests/",
              "AI-Harness/frontend/", "plugins/")
BASELINE = ".claude/test-baseline.json"
SUBJECT = re.compile(r"^(feat|fix|refactor|test|docs|chore|perf)(\([\w.-]+\))?: "
                     r"(?P<text>.+) \[TASK-[A-Z0-9-]+\]$")
HEREDOC_SUBST = re.compile(
    r"\$\(\s*cat\s+<<-?\s*(['\"]?)(\w+)\1\r?\n(.*?)\r?\n[ \t]*\2[ \t]*\r?\n?\s*\)", re.S)
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n(.*?)\n[ \t]*\2[ \t]*(?=\n|$)", re.S)
HERESTRING = re.compile(r"@(['\"])\r?\n(.*?)\r?\n\1@", re.S)
PLACEHOLDER = re.compile("\x00(\\d+)\x00")
SUITE_TIMEOUT_S = 250
BUILD_TIMEOUT_S = 200
FRONTEND = "AI-Harness/frontend/lvl2"


# --- reading the command ----------------------------------------------------

def split_commands(text, escape):
    """Splits a shell line into commands, each a list of words, honouring quotes."""
    commands, words, word, quote, i = [], [], None, None, 0

    def end_word():
        nonlocal word
        if word is not None:
            words.append(word)
        word = None

    while i < len(text):
        char = text[i]
        following = text[i + 1] if i + 1 < len(text) else ""
        if quote:
            if char == quote:
                quote = None
            elif char == escape and quote == '"' and following in ('"', escape, "$", "`"):
                word += following
                i += 1
            else:
                word += char
        elif char in "\"'":
            quote, word = char, word or ""
        elif char == escape and following:
            if following not in "\r\n":
                word = (word or "") + following
            i += 1
        elif char in " \t\r":
            end_word()
        elif char in ";&|\n()":
            end_word()
            if words:
                commands.append(words)
            words = []
        else:
            word = (word or "") + char
        i += 1
    end_word()
    if words:
        commands.append(words)
    return commands


def parse(command, powershell):
    """Returns (commands, texts). Heredocs and here-strings become placeholders into texts."""
    texts = []

    def keep(body):
        texts.append(body.replace("\r\n", "\n"))
        return f"\x00{len(texts) - 1}\x00"

    if powershell:
        command = HERESTRING.sub(lambda m: keep(m.group(2)), command)
    else:
        command = HEREDOC_SUBST.sub(lambda m: keep(m.group(3)), command)
        command = HEREDOC.sub(lambda m: f"<<{keep(m.group(4))} {m.group(3)}", command)
    return split_commands(command, "`" if powershell else "\\"), texts


def native_path(path):
    match = re.match(r"^/([a-zA-Z])(/|$)", path)
    if os.name == "nt" and match:
        return f"{match.group(1)}:/{path[3:]}"
    return os.path.expanduser(path)


def git_call(words):
    """(subcommand, args, -C folder) if the words run git, else None."""
    while words and (words[0] in ("if", "then", "else", "do", "time", "!")
                     or re.match(r"^[A-Za-z_]\w*=", words[0])):
        words = words[1:]
    if not words or re.split(r"[\\/]", words[0])[-1].lower() not in ("git", "git.exe"):
        return None
    folder, i = None, 1
    while i < len(words) and words[i].startswith("-"):
        if words[i] == "-C" and i + 1 < len(words):
            folder = words[i + 1]
            i += 1
        elif words[i] in ("-c", "--git-dir", "--work-tree", "--namespace"):
            i += 1
        i += 1
    if i >= len(words):
        return None
    return words[i], words[i + 1:], folder


def commit_options(args, texts, cwd):
    """Reads the arguments of git commit."""
    options = {"messages": [], "all": False, "paths": [], "readable": True, "skip": False}
    i = 0

    def value(inline):
        nonlocal i
        if inline:
            return inline
        i += 1
        return args[i] if i < len(args) else ""

    def add_message(text):
        if text.startswith("$"):
            options["readable"] = False
        options["messages"].append(PLACEHOLDER.sub(lambda m: texts[int(m.group(1))], text))

    def add_file(name):
        stdin = next((a for a in args if a.startswith("<<")), None)
        if name == "-" and stdin:
            add_message(stdin[2:])
            return
        try:
            add_message((cwd / native_path(name)).read_text(encoding="utf-8-sig"))
        except OSError:
            options["readable"] = False

    while i < len(args):
        arg = args[i]
        if arg in ("--dry-run", "--help", "-h"):
            options["skip"] = True
        elif arg == "--":
            options["paths"] += args[i + 1:]
            break
        elif arg == "--all":
            options["all"] = True
        elif arg == "--message" or arg.startswith("--message="):
            add_message(value(arg.partition("=")[2]))
        elif arg == "--file" or arg.startswith("--file="):
            add_file(value(arg.partition("=")[2]))
        elif re.match(r"^-[A-Za-z]", arg):
            for position, flag in enumerate(arg[1:], 1):
                if flag == "a":
                    options["all"] = True
                elif flag == "m":
                    add_message(value(arg[position + 1:]))
                    break
                elif flag == "F":
                    add_file(value(arg[position + 1:]))
                    break
                elif flag in "Cc":
                    options["readable"] = False
                    value(arg[position + 1:])
                    break
        elif arg.startswith("<<") or re.match(r"^\d*>", arg):
            pass
        elif not arg.startswith("-"):
            options["paths"].append(arg)
        i += 1
    return options


def find_commit(command, powershell, cwd):
    """Describes the git commit inside a command line, or None."""
    commands, texts = parse(command, powershell)
    adds, branch, here = [], None, Path(cwd)
    for words in commands:
        if words[0].lower() in ("cd", "set-location", "pushd") and len(words) > 1:
            here = here / native_path(words[-1])
            continue
        call = git_call(words)
        if not call:
            continue
        sub, args, folder = call
        where = here / native_path(folder) if folder else here
        if sub in ("add", "rm", "mv"):
            adds.append((where, args))
        elif sub in ("checkout", "switch"):
            names = [a for a in args if not a.startswith("-")]
            if names and "--" not in args:
                branch = names[0]
        elif sub == "commit":
            options = commit_options(args, texts, where)
            if not options["skip"]:
                return {**options, "cwd": where, "adds": adds, "branch": branch}
    return None


# --- what is being committed ------------------------------------------------

def names(cwd, *args):
    return [line for line in git(*args, cwd=cwd).splitlines() if line]


def files_to_commit(commit, root):
    """Root-relative paths, including those the same command line is about to stage."""
    files = set(names(root, "diff", "--cached", "--name-only"))
    for where, args in commit["adds"]:
        specs = [a for a in args if not a.startswith("-")]
        if not specs:
            where, specs = root, ["."]
        files.update(names(where, "diff", "--name-only", "--", *specs))
        if "-u" not in args and "--update" not in args:
            files.update(names(where, "ls-files", "--others", "--exclude-standard",
                               "--full-name", "--", *specs))
    if commit["all"]:
        files.update(names(root, "diff", "--name-only"))
    if commit["paths"]:
        files.update(names(commit["cwd"], "diff", "--name-only", "HEAD", "--", *commit["paths"]))
    return sorted(files)


def is_code(path):
    return path.startswith(CODE_ROOTS) and not path.endswith(".md")


def subject_problem(subject):
    if subject.startswith(("Merge ", "Revert ")):
        return None
    match = SUBJECT.match(subject)
    if not match:
        return ("Subject must be '<type>(<scope>): <description> [TASK-<id>]' with type "
                "feat, fix, refactor, test, docs, chore or perf.")
    if len(subject) > 72:
        return f"Subject is {len(subject)} characters; the limit is 72."
    if match.group("text").endswith("."):
        return "Subject must not end with a period."
    return None


# --- tests ------------------------------------------------------------------

def find_python(root):
    for relative in ("AI-Harness/.venv/Scripts/python.exe", "AI-Harness/.venv/bin/python"):
        if (root / relative).is_file():
            return str(root / relative)
    return None


def run_suite(python, folder):
    """(passed count, ok, names of failed tests)."""
    try:
        done = subprocess.run([python, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
                              cwd=folder, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=SUITE_TIMEOUT_S,
                              env={**clean_env(), "PYTHONUTF8": "1"})
    except subprocess.TimeoutExpired:
        return 0, False, [f"timed out after {SUITE_TIMEOUT_S} s"]
    summary = "\n".join(done.stdout.splitlines()[-1:])
    passed = re.search(r"(\d+) passed", summary)
    failed = re.findall(r"^(?:FAILED|ERROR) (\S+)", done.stdout, re.M)
    return int(passed.group(1)) if passed else 0, done.returncode == 0, failed


def run_with_retry(python, folder):
    passed, ok, failed = run_suite(python, folder)
    if ok:
        return passed, ok, failed, []
    again_passed, again_ok, again_failed = run_suite(python, folder)
    if again_ok:
        return again_passed, True, [], failed
    return again_passed, False, again_failed or failed, []


def code_hash(root):
    digest = hashlib.sha256()
    listed = git("ls-files", "-z", "-co", "--exclude-standard", "--", *CODE_ROOTS, BASELINE,
                 cwd=root)
    for name in sorted(filter(None, listed.split("\0"))):
        path = root / name
        if path.is_file():
            digest.update(name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()


def read_baseline(text):
    return json.loads(text) if text else {}


def baseline_now(root):
    path = root / BASELINE
    return read_baseline(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}


def check_suites(root, plugin_changed):
    """(problems, flaky test names). Skips the run when this exact tree already passed."""
    cache = root / git("rev-parse", "--git-dir", cwd=root) / "wiki-harness" / "passed.json"
    tree = code_hash(root)
    suites = {n: f for n, f in SUITES.items() if (root / f).is_dir()}
    if plugin_changed and (root / PLUGIN_SUITE[1] / "tests").is_dir():
        suites[PLUGIN_SUITE[0]] = PLUGIN_SUITE[1]
    try:
        green = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        green = {}
    if green.get("tree") == tree and set(suites) <= set(green.get("suites", [])):
        return [], []

    python = find_python(root)
    if not python:
        return ["AI-Harness/.venv is missing, so the tests cannot run "
                "(see AI-Harness/README.md)."], []
    with ThreadPoolExecutor(max_workers=len(suites) or 1) as pool:
        results = dict(zip(suites, pool.map(
            lambda f: run_with_retry(python, root / f), suites.values())))

    problems, flaky, baseline = [], [], baseline_now(root)
    for name, (passed, ok, failed, unstable) in results.items():
        flaky += unstable
        if not ok:
            problems.append(f"{name} suite: {passed} passed. Failed: {', '.join(failed[:10])}")
        elif passed < baseline.get(name, 0):
            problems.append(f"{name} suite: {passed} passed, baseline is {baseline[name]}.")
    if not problems:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"tree": tree, "suites": sorted(suites)}), encoding="utf-8")
    return problems, flaky


# --- other checks -----------------------------------------------------------

def build_frontend(root):
    npm = shutil.which("npm")
    if not npm:
        return "npm is not installed, so the frontend build cannot run."
    try:
        done = subprocess.run([npm, "run", "build"], cwd=root / FRONTEND, capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=BUILD_TIMEOUT_S, env=clean_env())
    except subprocess.TimeoutExpired:
        return f"npm run build did not finish in {BUILD_TIMEOUT_S} s."
    if done.returncode == 0:
        return None
    tail = " | ".join((done.stdout + done.stderr).strip().splitlines()[-5:])
    return f"npm run build failed: {tail}"


def is_test(path):
    name = path.rsplit("/", 1)[-1]
    return ((name.startswith("test_") and name.endswith(".py")) or name == "conftest.py"
            or bool(re.search(r"\.test\.tsx?$", name)) or "/tests/" in path)


def untested_source(subject, code):
    if not re.match(r"(feat|fix)\b", subject):
        return False
    return (any(f.endswith(".py") and not is_test(f) for f in code)
            and not any(is_test(f) for f in code))


def lowered_baseline(root, files):
    """Names the counts this commit lowers or removes."""
    if BASELINE not in files:
        return []
    try:
        old = read_baseline(git("show", f"HEAD:{BASELINE}", cwd=root))
    except GitError:
        return []
    new = baseline_now(root)
    return [f"{name} {count} -> {new.get(name, 'removed')}" for name, count in old.items()
            if new.get(name, -1) < count]


def is_gated(root):
    """Only this project is gated: other repositories have no baseline file."""
    if (root / BASELINE).is_file():
        return True
    try:
        git("cat-file", "-e", f"HEAD:{BASELINE}", cwd=root)
    except GitError:
        return False
    return True


# --- decision ---------------------------------------------------------------

def decide(payload):
    """None to stay silent, else (deny | ask | note, reason)."""
    command = payload.get("tool_input", {}).get("command", "")
    if "commit" not in command:
        return None
    commit = find_commit(command, payload.get("tool_name") == "PowerShell",
                         payload.get("cwd") or os.getcwd())
    if not commit:
        return None
    try:
        root = repo_root(commit["cwd"])
    except (GitError, OSError):
        return None
    if not is_gated(root):
        return None

    merging = (root / git("rev-parse", "--git-dir", cwd=root) / "MERGE_HEAD").is_file()
    questions = []
    subject = commit["messages"][0].strip().split("\n")[0] if commit["messages"] else ""
    if not merging:
        if not commit["readable"] or not commit["messages"]:
            questions.append("The commit message cannot be read from the command. "
                             "Check that it follows CLAUDE.md.")
        else:
            problem = subject_problem(subject)
            if problem:
                return "deny", problem

    files = files_to_commit(commit, root)
    code = [f for f in files if is_code(f)]
    notes = []
    if code:
        branch = commit["branch"] or git("rev-parse", "--abbrev-ref", "HEAD", cwd=root)
        if branch == "main" and not merging:
            return "deny", ("Code is not committed on main. Create a branch first: "
                            f"git checkout -b feat/<name>. Code files: {', '.join(code[:5])}")
        problems, flaky = check_suites(root, any(f.startswith("plugins/") for f in code))
        if any(f.startswith("AI-Harness/frontend/") for f in code):
            problems += filter(None, [build_frontend(root)])
        if problems:
            return "deny", " ".join(problems)
        if flaky:
            notes.append(f"Flaky tests passed on retry: {', '.join(flaky)}")
        if untested_source(subject, code):
            questions.append("This feat or fix changes Python source but no test file.")

    lowered = lowered_baseline(root, files)
    if lowered:
        questions.append(f"This commit lowers the test baseline: {', '.join(lowered)}.")

    if questions:
        return "ask", " ".join(questions)
    return ("note", " ".join(notes)) if notes else None


def hook():
    result = decide(json.load(sys.stdin))
    if not result:
        return 0
    decision, reason = result
    if decision == "note":
        print(json.dumps({"systemMessage": reason}))
    else:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": decision,
            "permissionDecisionReason": f"wiki-harness: {reason}"}}))
    return 0


def run_only():
    root = repo_root()
    problems, flaky = check_suites(root, True)
    for line in problems:
        print(line, file=sys.stderr)
    if flaky:
        print(f"Flaky tests passed on retry: {', '.join(flaky)}")
    if not problems:
        print("All suites pass at or above the baseline.")
    return 1 if problems else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--hook", action="store_true", help="read a PreToolUse payload from stdin")
    mode.add_argument("--run", action="store_true", help="only run the suites")
    args = parser.parse_args()
    try:
        return hook() if args.hook else run_only()
    except Exception as error:  # a crash must block the commit, not let it through
        print(f"wiki-harness: commit gate failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
