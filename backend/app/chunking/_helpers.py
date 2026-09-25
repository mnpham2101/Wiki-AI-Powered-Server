"""Small shared helpers for the chunking package."""
from __future__ import annotations

import math
import re
from typing import Callable, Iterator

TokenCounter = Callable[[str], int]

_FENCE_RE = re.compile(r"^\s*(```|~~~)")


def estimate_tokens(text: str) -> int:
    """Cheap token estimate (~4 characters per token); swap in a real
    tokenizer through the `count_tokens` parameter when one is available."""
    return math.ceil(len(text) / 4) if text else 0


def iter_lines_outside_fences(markdown: str) -> Iterator[tuple[str, bool]]:
    """Yield (line, in_fence) for every line; fence delimiter lines count as
    inside the fence, so callers can ignore `#` and `|` characters in code."""
    in_fence = False
    for line in markdown.splitlines():
        if _FENCE_RE.match(line):
            in_fence = not in_fence
            yield line, True
            continue
        yield line, in_fence
