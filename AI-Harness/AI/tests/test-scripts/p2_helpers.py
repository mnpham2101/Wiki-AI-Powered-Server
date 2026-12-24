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
        self.headers = {"Content-Type": "text/html; charset=utf-8"}
        self.encoding = "utf-8"

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        pass

    def iter_content(self, chunk_size: int):
        body = self.text.encode(self.encoding)
        for offset in range(0, len(body), chunk_size):
            yield body[offset:offset + chunk_size]

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} HTTP Error", response=self)
