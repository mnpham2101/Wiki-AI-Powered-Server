"""Manual verification CLI for the Markdown chunker.

Usage:
    python -m app.chunking <markdown-file> [out.jsonl] [--verify]

Writes one JSON object per chunk (JSON Lines) to out.jsonl when given, and
always prints the number of chunks per type and their token-size spread.
--verify also checks that every non-heading Markdown line is carried by a
chunk, and exits 1 listing the lines that are not.
Run from the backend/ directory (the parent of `app`).
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from app.chunking import chunk_markdown
    from app.chunking._verify import verify_coverage
else:
    from . import chunk_markdown
    from ._verify import verify_coverage


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.chunking", description=__doc__.split("\n\n")[0])
    parser.add_argument("markdown", type=Path, help="Markdown produced by build_markdown")
    parser.add_argument("output", type=Path, nargs="?", help="JSON Lines file to write")
    parser.add_argument("--verify", action="store_true", help="check that no content was lost")
    args = parser.parse_args(argv[1:])

    markdown = args.markdown.read_text(encoding="utf-8")
    chunks = chunk_markdown(markdown)
    if args.output:
        lines = (json.dumps(c.to_dict(), ensure_ascii=False) for c in chunks)
        args.output.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Wrote {len(chunks)} chunks to {args.output}")
    _print_summary(chunks)

    if args.verify:
        missing = verify_coverage(markdown, chunks)
        if missing:
            print(f"VERIFY FAILED: {len(missing)} line(s) not carried by any chunk:")
            for line in missing[:20]:
                print(f"  {line[:100]}")
            return 1
        print("VERIFY OK: every non-heading line is carried by a chunk")
    return 0


def _print_summary(chunks) -> None:
    for kind in ("text", "table", "diagram"):
        sizes = [c.token_count for c in chunks if c.chunk_type == kind]
        if sizes:
            print(f"{kind:8} {len(sizes):4} chunks  tokens min/median/max = "
                  f"{min(sizes)}/{int(statistics.median(sizes))}/{max(sizes)}")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
