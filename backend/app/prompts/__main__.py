"""Manual inspection CLI for the prompt registry (TASK-304).

Usage:
    python -m app.prompts                 # list templates and their versions
    python -m app.prompts --show NAME [--version N] [--process SWE.1]

--show prints the system message of NAME (latest version unless --version is
given), with the guidance for --process if any. Run from the backend/
directory (the parent of `app`).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from app.prompts import PromptNotFound, default_registry
    from app.prompts.guidance import process_guidance
else:
    from . import PromptNotFound, default_registry
    from .guidance import process_guidance


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.prompts", description=__doc__.split("\n\n")[0])
    parser.add_argument("--show", metavar="NAME", help="print the system message of this template")
    parser.add_argument("--version", help="template version for --show (default: latest)")
    parser.add_argument("--process", help="process_id for --show, e.g. SWE.1")
    args = parser.parse_args(argv[1:])

    registry = default_registry()
    if args.show is None:
        for name in registry.names():
            print(f"{name:14} versions: {', '.join(registry.versions(name))}")
        return 0
    try:
        template = registry.get(args.show, args.version)
    except PromptNotFound as exc:
        print(f"NOT FOUND: {exc}")
        return 1
    print(f"# {template.name}@{template.version}")
    print(template.system.replace("$process_guidance", process_guidance(args.process)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
