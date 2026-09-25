"""Manual verification CLI for the ingestion pipeline.

Usage:
    python -m app.ingestion <file> [--workspace demo] [--process SWE.1]
                            [--out chunks.jsonl] [--assets svg-dir]

Ingests one .pdf / .docx / .md / .txt file and prints its format, document ID,
chunk counts per type, token-size spread and any warnings. --out writes one
JSON object per chunk (JSON Lines); --assets exports AUTOSAR diagram SVGs.
Exits 1 with the reason when the file cannot be ingested.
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
    from app.ingestion import IngestionConfig, IngestionError, ingest_document
else:
    from . import IngestionConfig, IngestionError, ingest_document


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.ingestion", description=__doc__.split("\n\n")[0])
    parser.add_argument("file", type=Path, help="document to ingest")
    parser.add_argument("--workspace", default="demo", help="workspace_id tag (default: demo)")
    parser.add_argument("--process", default="", help="process_id tag, e.g. SWE.1")
    parser.add_argument("--out", type=Path, help="JSON Lines file to write the chunks to")
    parser.add_argument("--assets", type=Path, help="directory for exported AUTOSAR diagram SVGs")
    args = parser.parse_args(argv[1:])

    try:
        result = ingest_document(args.file, args.workspace, args.process, IngestionConfig(asset_dir=args.assets))
    except IngestionError as exc:
        print(f"INGEST FAILED: {exc}")
        return 1

    print(f"{result.source_filename}: {result.format.value}, document_id={result.document_id}, "
          f"{len(result.chunks)} chunks")
    for kind, count in sorted(result.counts_by_type.items()):
        sizes = [c.token_count for c in result.chunks if c.chunk_type == kind]
        print(f"{kind:8} {count:4} chunks  tokens min/median/max = "
              f"{min(sizes)}/{int(statistics.median(sizes))}/{max(sizes)}")
    for warning in result.warnings:
        print(f"WARNING: {warning}")
    if args.out:
        lines = (json.dumps(c.to_dict(), ensure_ascii=False) for c in result.chunks)
        args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Wrote {len(result.chunks)} chunks to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
