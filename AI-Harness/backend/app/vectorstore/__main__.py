"""Manual CLI for the vector store: index a Markdown file, search a workspace.

Usage:
    python -m app.vectorstore index <markdown> --workspace demo [--fake] [--db PATH]
    python -m app.vectorstore search "query" --workspace demo [-k 4] [--fake] [--db PATH]

--fake embeds with the deterministic FakeEmbedder (no API key, no network; the
results are only lexically meaningful) and defaults --db to a separate folder
so fake vectors never mix with real ones. Run from the backend/ directory.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from app.chunking import chunk_markdown
    from app.vectorstore.embedder import Embedder, EmbeddingError, FakeEmbedder, OpenAIEmbedder
    from app.vectorstore.indexer import index_chunks
    from app.vectorstore.qdrant_store import QdrantStore
    from app.vectorstore.search import search_text
    from app.vectorstore.settings import VectorStoreSettings
    from app.vectorstore.store import VectorStoreError
else:
    from app.chunking import chunk_markdown
    from .embedder import Embedder, EmbeddingError, FakeEmbedder, OpenAIEmbedder
    from .indexer import index_chunks
    from .qdrant_store import QdrantStore
    from .search import search_text
    from .settings import VectorStoreSettings
    from .store import VectorStoreError

FAKE_DIM = 64


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.vectorstore", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("index", "search"):
        p = sub.add_parser(name)
        p.add_argument("--workspace", required=True)
        p.add_argument("--fake", action="store_true", help="use FakeEmbedder instead of OpenAI")
        p.add_argument("--db", help="Qdrant folder (default: VECTOR_DB_PATH; '<default>_fake' with --fake)")
        if name == "index":
            p.add_argument("markdown", type=Path)
        else:
            p.add_argument("query")
            p.add_argument("-k", type=int, default=4)
    return parser


def build_backend(args, settings: VectorStoreSettings) -> tuple[Embedder, QdrantStore]:
    if args.fake:
        embedder: Embedder = FakeEmbedder(FAKE_DIM)
        default_db = settings.vector_db_path + "_fake"
    else:
        embedder = OpenAIEmbedder.from_settings(settings)  # raises without OPENAI_API_KEY
        default_db = settings.vector_db_path
    db = args.db or default_db
    if db != ":memory:":
        Path(db).mkdir(parents=True, exist_ok=True)
    return embedder, QdrantStore(embedder.dim, db)


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv[1:])
    try:
        embedder, store = build_backend(args, VectorStoreSettings.from_env())
        if args.command == "index":
            return _index(args, embedder, store)
        return _search(args, embedder, store)
    except (EmbeddingError, VectorStoreError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def _owned(chunk, path: Path):
    """Bare Markdown has no document id: use the file stem for it and its chunk ids."""
    doc_id = chunk.doc_id or path.stem
    prefix = f"{chunk.doc_id or 'doc'}:"
    fix = lambda cid: doc_id + ":" + cid[len(prefix):] if cid.startswith(prefix) else cid
    return replace(chunk, doc_id=doc_id, chunk_id=fix(chunk.chunk_id),
                   related_chunk_ids=[fix(c) for c in chunk.related_chunk_ids],
                   source_filename=path.name, source_format="markdown")


def _index(args, embedder: Embedder, store: QdrantStore) -> int:
    markdown = args.markdown.read_text(encoding="utf-8")
    chunks = [_owned(c, args.markdown) for c in chunk_markdown(markdown)]
    report = index_chunks(args.workspace, chunks, embedder, store)
    print(f"chunks in {report.chunks_in}, written {report.points_written}, documents {report.documents}, "
          f"replaced {report.replaced_points}, {report.elapsed_seconds:.2f}s, "
          f"failed batches {len(report.failed_batches)}")
    for start, message in report.failed_batches:
        print(f"  batch at chunk {start}: {message}")
    print(f"workspace {args.workspace!r} now holds {store.count(args.workspace)} chunks")
    return 0 if report.ok else 1


def _search(args, embedder: Embedder, store: QdrantStore) -> int:
    hits = search_text(args.workspace, args.query, args.k, embedder, store)
    if not hits:
        print("no results")
        return 0
    for rank, hit in enumerate(hits, 1):
        chunk = hit.chunk
        preview = " ".join(chunk.text.split())[:100]
        print(f"{rank}. {hit.score:.3f}  [{chunk.chunk_type}] {' > '.join(chunk.heading_path)}")
        print(f"     {chunk.chunk_id}  {preview}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
