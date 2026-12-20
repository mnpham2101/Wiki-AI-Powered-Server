"""Lọc PII và bí mật trong câu hỏi trước khi đưa vào model (thay bằng placeholder)."""

from __future__ import annotations

import re
from dataclasses import dataclass

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("API_KEY", re.compile(r"\b(?:sk|pk|lsv2|ghp|xox[bp])[-_][A-Za-z0-9_\-]{8,}\b")),
    ("API_KEY", re.compile(r"(?i)\b(api[_ -]?key|token)\s*[:=]\s*\S+")),
    ("PASSWORD", re.compile(r"(?i)\b(password|passwd|pwd|mật khẩu)\s*(?:[:=]|là)\s*\S+")),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    ("PHONE", re.compile(r"(?<!\w)(?:\+84|0)(?:[\s.-]?\d){9,10}(?!\w)")),
]


@dataclass
class RedactionResult:
    text: str
    found: list[str]


def redact(text: str) -> RedactionResult:
    found: list[str] = []
    for label, pattern in _PATTERNS:
        if pattern.search(text):
            found.append(label)
            text = pattern.sub(f"[{label}]", text)
    return RedactionResult(text=text, found=sorted(set(found)))
