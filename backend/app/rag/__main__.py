"""Manual query CLI for the hybrid retriever.

Usage:
    python -m app.rag "query" --workspace demo [-k 5] [--filter chunk_type=table]
                      [--mode hybrid|vector|bm25] [--no-rerank] [--explain] [--demo]

Prints rank, final score, sources, doc_id, heading path and a text snippet
for each result. --explain adds each result's rank in the vector, BM25 and
fused lists. --demo queries a small built-in in-memory workspace (no store,
key or model needed); otherwise the real store and embedder of TASK-301
(`app.vectorstore`) are used.
Run from the backend/ directory (the parent of `app`).
"""
from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from app.rag import RetrievedChunk, build_retriever
    from app.rag._demo import demo_index
else:
    from . import RetrievedChunk, build_retriever
    from ._demo import demo_index


def _parse_filters(pairs: list[str]) -> dict[str, object]:
    filters: dict[str, object] = {}
    for pair in pairs:
        key, sep, value = pair.partition("=")
        if not sep or not key:
            raise ValueError(f"--filter expects key=value, got {pair!r}")
        filters[key] = value
    return filters


def _snippet(text: str, width: int = 100) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= width else flat[: width - 3] + "..."


def _rank_of(chunk_id: str, stage: list[RetrievedChunk]) -> str:
    for rank, hit in enumerate(stage, start=1):
        if hit.chunk.chunk_id == chunk_id:
            return str(rank)
    return "-"


def main(argv: list[str], store=None, embedder=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.rag", description=__doc__.split("\n\n")[0])
    parser.add_argument("query")
    parser.add_argument("--workspace", default="demo")
    parser.add_argument("-k", type=int, default=5)
    parser.add_argument("--filter", action="append", default=[], metavar="KEY=VALUE")
    parser.add_argument("--mode", choices=["hybrid", "vector", "bm25"], default="hybrid")
    parser.add_argument("--no-rerank", action="store_true")
    parser.add_argument("--explain", action="store_true")
    parser.add_argument("--demo", action="store_true", help="use the built-in in-memory demo workspace")
    args = parser.parse_args(argv)

    try:
        filters = _parse_filters(args.filter) or None
        if store is None:
            if args.demo:
                store = demo_index(args.workspace)
                embedder = store.embedder
            else:
                try:
                    vs = importlib.import_module("app.vectorstore")
                except ImportError:
                    print("error: app.vectorstore (TASK-301) is not available; use --demo", file=sys.stderr)
                    return 2
                store, embedder = vs.get_store(), vs.get_embedder()
        retriever = build_retriever(store, embedder, reranker="none" if args.no_rerank else None)
        trace = retriever.retrieve_with_trace(args.workspace, args.query, args.k, filters)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.mode == "vector":
        results = retriever.retrieve_vector(args.workspace, args.query, args.k, filters)
    elif args.mode == "bm25":
        results = retriever.retrieve_bm25(args.workspace, args.query, args.k, filters)
    else:
        results = trace.results
    if not results:
        print("no results")
        return 0
    for rank, hit in enumerate(results, start=1):
        c = hit.chunk
        print(f"{rank}. score={hit.score:.4f} sources={','.join(hit.sources)} doc={c.doc_id} "
              f"path={' > '.join(c.heading_path)}")
        if args.explain:
            print(f"   vector#{_rank_of(c.chunk_id, trace.vector)} bm25#{_rank_of(c.chunk_id, trace.bm25)} "
                  f"fused#{_rank_of(c.chunk_id, trace.fused)}")
        print(f"   {_snippet(c.text)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
