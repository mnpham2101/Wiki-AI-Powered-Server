"""Shared helpers for Phase 2 parser tests."""

from pathlib import Path

import requests
from langchain_core.documents import Document


ASSETS = Path(__file__).resolve().parents[1] / "test-assets" / "p2-parsers"


def show(docs: list[Document]) -> None:
    """Print parser output when pytest runs with -s."""
    for index, doc in enumerate(docs):
        print(f"\n--- document {index} ---\n{doc.page_content}\nmetadata={doc.metadata}")


class FakeResponse:
    """Provide the response fields used by parser tests without network calls."""

    def __init__(self, text: str, status_code: int = 200):
        self.text = text
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Client Error")
