# --- Phase 4 ---
import json
import pathlib
import re

import pytest
from langchain_core.documents import Document

P4_ASSETS = pathlib.Path(__file__).resolve().parents[1] / "test-assets" / "p4-vectorstore"


@pytest.fixture
def chroma_client(tmp_path):
    """A fresh on-disk Chroma per test. EphemeralClient is NOT used: it shares data across a process."""
    from ai_service.vectorstore.client import connect
    return connect(tmp_path / "chroma")


@pytest.fixture
def fake_ef():
    from ai_service.llm.fakes import FakeEmbeddingFunction
    return FakeEmbeddingFunction()


@pytest.fixture
def products():
    return json.loads((P4_ASSETS / "products.json").read_text(encoding="utf-8"))


def md_sections(path: pathlib.Path) -> list[Document]:
    """Test-only splitter: one chunk per '## ' section. Keeps P4 store tests independent of P3."""
    text = path.read_text(encoding="utf-8")
    parts = [p.strip() for p in re.split(r"\n(?=## )", text) if p.strip()]
    return [
        Document(
            page_content=p,
            metadata={"source": path.name, "file_type": "md", "content_type": "text",
                      "strategy": "test_sections", "section": p.splitlines()[0] if p.startswith("## ") else ""},
        )
        for p in parts
    ]


@pytest.fixture
def md_chunks():
    return lambda rel: md_sections(P4_ASSETS / rel)


class FakeBackendClient:
    """Serves file bytes by doc_id like GET /api/files/{doc_id}/content; records the X-User-Id used."""

    def __init__(self, files: dict[str, bytes]):
        self.files = files
        self.calls: list[tuple[str, str]] = []

    def get_file_content(self, doc_id: str, user_id: str) -> bytes:
        from ai_service.backend_client import BackendError
        self.calls.append((doc_id, user_id))
        if doc_id not in self.files:
            raise BackendError(f"GET /api/files/{doc_id}/content -> 404")
        return self.files[doc_id]


@pytest.fixture
def asset_bytes():
    return lambda rel: (P4_ASSETS / rel).read_bytes()
