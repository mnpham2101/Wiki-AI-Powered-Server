"""Parser Test Report CLI.

Usage (run from backend/):
    python -m app.parser_eval [files...] [--out parser_test_report.md]

Always evaluates the generated golden fixtures; files given on the command
line are evaluated as real documents. Writes the Markdown report to --out (or
prints it) and exits 1 when any evaluated file fails its pass mark.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from app.parser_eval.corpus import build_corpus
    from app.parser_eval.report import render_report
    from app.parser_eval.runner import REAL_DOCUMENT_CONFIG, evaluate_file
else:
    from .corpus import build_corpus
    from .report import render_report
    from .runner import REAL_DOCUMENT_CONFIG, evaluate_file


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.parser_eval", description=__doc__.split("\n\n")[0])
    parser.add_argument("files", nargs="*", type=Path, help="real documents to evaluate")
    parser.add_argument("--out", type=Path, help="write the report here instead of printing it")
    args = parser.parse_args(argv[1:])

    with tempfile.TemporaryDirectory() as work:
        golden = [evaluate_file(f.path, trap=f.trap) for f in build_corpus(Path(work))]
    real = [evaluate_file(p, REAL_DOCUMENT_CONFIG) for p in args.files]

    report = render_report(golden, real)
    if args.out:
        args.out.write_text(report, encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(report)
    failed = [r for r in golden + real if not r.skipped and not r.verdict.passed]
    for r in failed:
        print(f"FAIL {r.name}: {'; '.join(r.verdict.reasons)}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
