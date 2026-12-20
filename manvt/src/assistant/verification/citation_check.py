"""Kiểm tra câu trả lời SAU khi model trả lời (grounding check).

Tương đương bước "tách số trong câu trả lời, so với dữ liệu tool" trong ví dụ HR của bài giảng:
1. Mọi id nguồn trong ngoặc vuông phải có trong `sources` của các tool đã chạy.
2. Requirement ID kiểu AUTOSAR (SWS_/SRS_/ECUC_/RS_...) phải xuất hiện nguyên văn trong kết quả tool.
3. Khi trích dẫn cấu hình ECU (PRJ-...), mọi con số trong câu trả lời phải có trong dữ liệu tool.
4. Có dùng tool thì phải ghi nguồn; không dùng tool nào thì chỉ được nói "chưa có / không tìm thấy".
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from langchain_core.messages import BaseMessage, ToolMessage

CITATION_RE = re.compile(r"\[((?:CP|MOD|GLOSS|PRJ)-[^\[\]\s,;]+(?:\s[^\[\]\s,;]+)*)\]")
SPEC_ID_RE = re.compile(r"\b(?:SWS|SRS|ECUC|RS|PRS|TPS|CONSTR)_[A-Za-z0-9]+_\d{3,}\b")
NUMBER_RE = re.compile(r"(?<![\w.\-/])\d+(?:[.,]\d+)?(?![\w\-/])")
NOT_FOUND_PHRASES = (
    "chưa có",
    "không tìm thấy",
    "không có thông tin",
    "không có trong",
    "chỉ xem được",
    "không xem được",
    "không thể",
)


@dataclass
class ToolEvidence:
    sources: set[str] = field(default_factory=set)
    text: str = ""
    numbers: set[str] = field(default_factory=set)
    successful_calls: int = 0


@dataclass
class CitationResult:
    ok: bool
    cited: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def problem(self) -> str:
        return "; ".join(self.problems)


def extract_citations(answer: str) -> list[str]:
    return list(dict.fromkeys(g.strip() for g in CITATION_RE.findall(answer)))


def _norm_number(n: str) -> str:
    return n.replace(",", ".").rstrip("0").rstrip(".") if "." in n or "," in n else n


def collect_evidence(messages: list[BaseMessage]) -> ToolEvidence:
    ev = ToolEvidence()
    parts: list[str] = []
    for m in messages:
        if not isinstance(m, ToolMessage) or m.status == "error":
            continue
        content = m.content if isinstance(m.content, str) else json.dumps(m.content)
        try:
            payload = json.loads(content)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict) and payload.get("sources"):
            ev.successful_calls += 1
            ev.sources.update(payload["sources"])
        parts.append(content)
    ev.text = "\n".join(parts)
    ev.numbers = {_norm_number(n) for n in NUMBER_RE.findall(ev.text)}
    return ev


def collect_sources(messages: list[BaseMessage]) -> set[str]:
    return collect_evidence(messages).sources


def verify_answer(answer: str, ev: ToolEvidence) -> CitationResult:
    cited = extract_citations(answer)
    problems: list[str] = []

    invalid = [c for c in cited if c not in ev.sources]
    if invalid:
        problems.append(f"id nguồn không có trong kết quả tool: {', '.join(invalid)}")

    fake_ids = [s for s in dict.fromkeys(SPEC_ID_RE.findall(answer)) if s not in ev.text]
    if fake_ids:
        problems.append(f"requirement ID không có trong kết quả tool: {', '.join(fake_ids)}")

    if any(c.startswith("PRJ-") for c in cited):
        nums = [n for n in NUMBER_RE.findall(answer) if _norm_number(n) not in ev.numbers]
        if nums:
            problems.append(f"con số không khớp dữ liệu cấu hình: {', '.join(nums)}")

    low = answer.lower()
    says_not_found = any(p in low for p in NOT_FOUND_PHRASES)
    if ev.sources and not cited and not says_not_found:
        problems.append("câu trả lời dùng thông tin từ tool nhưng không ghi nguồn")
    if not ev.sources and not says_not_found:
        problems.append("câu trả lời không dựa trên kết quả tool nào")

    return CitationResult(ok=not problems, cited=cited, problems=problems)


def verify_citations(answer: str, sources: set[str]) -> CitationResult:
    """Dạng rút gọn khi chỉ có danh sách nguồn (dùng cho chain glossary và test)."""
    return verify_answer(answer, ToolEvidence(sources=set(sources), text=" ".join(sources)))
