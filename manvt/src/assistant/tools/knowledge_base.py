"""Kho tri thức AUTOSAR (Tuần 1): dữ liệu JSON tự soạn + tìm kiếm BM25 đơn giản.

Tuần 2 thay `search` bằng vector RAG trên PDF spec mà không đổi interface tool.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[\w\-]+", text.lower())


class KnowledgeBase:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.modules: dict[str, dict] = json.loads(
            (data_dir / "modules.json").read_text(encoding="utf-8")
        )["modules"]
        self.glossary: dict[str, str] = json.loads(
            (data_dir / "glossary.json").read_text(encoding="utf-8")
        )["terms"]
        self.chunks: list[dict] = []
        for path in sorted((data_dir / "corpus").glob("*.jsonl")):
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    self.chunks.append(json.loads(line))
        self._index()

    # ---- BM25 ----
    def _index(self) -> None:
        self._docs: list[Counter] = []
        for ch in self.chunks:
            boosted = " ".join([ch["title"], ch["module"], *ch["keywords"] * 2])
            self._docs.append(Counter(_tokenize(f"{boosted} {ch['text']}")))
        self._avgdl = sum(sum(d.values()) for d in self._docs) / max(len(self._docs), 1)
        df: Counter = Counter()
        for d in self._docs:
            df.update(d.keys())
        n = len(self._docs)
        self._idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query: str, module: str | None = None, k: int = 3) -> list[dict]:
        terms = _tokenize(query)
        k1, b = 1.5, 0.75
        scored = []
        for ch, doc in zip(self.chunks, self._docs):
            if module and ch["module"].lower() != module.lower():
                continue
            dl = sum(doc.values())
            score = 0.0
            for t in terms:
                if t in doc:
                    tf = doc[t]
                    score += (
                        self._idf.get(t, 0)
                        * tf
                        * (k1 + 1)
                        / (tf + k1 * (1 - b + b * dl / self._avgdl))
                    )
            if score > 0:
                scored.append((score, ch))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [ch for _, ch in scored[:k]]

    # ---- lookup ----
    def module_names(self) -> list[str]:
        return list(self.modules)

    def find_module(self, name: str) -> str | None:
        for key in self.modules:
            if key.lower() == name.strip().lower():
                return key
        return None

    def find_term_exact(self, term: str) -> str | None:
        t = term.strip().strip("?").strip().lower()
        for key in self.glossary:
            if key.lower() == t:
                return key
        return None

    def find_term(self, term: str) -> str | None:
        """Khớp chính xác trước; sau đó khớp nguyên từ (từ 3 ký tự trở lên) để tránh khớp bừa."""
        exact = self.find_term_exact(term)
        if exact:
            return exact
        t = term.strip().lower()
        if len(t) < 3:
            return None
        for key in self.glossary:
            k = key.lower()
            if re.search(rf"(?<![\w-]){re.escape(t)}(?![\w-])", k) or (
                len(k) >= 3 and re.search(rf"(?<![\w-]){re.escape(k)}(?![\w-])", t)
            ):
                return key
        return None

    def project_config(self, team_id: str) -> dict | None:
        path = self.data_dir / "projects" / f"{team_id}.json"
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
