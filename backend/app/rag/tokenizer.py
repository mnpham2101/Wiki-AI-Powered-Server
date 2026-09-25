"""Tokenizer for BM25 that keeps identifiers whole.

`[SRS_BSW_00003]`, `SWS_Os_00012` and `5.2.1` each stay one token, so an
exact-ID query matches exactly. Underscore identifiers also emit their parts
(`srs`, `bsw`, `00003`) so a partial query still matches. The same function
runs on chunks and on queries.
"""
from __future__ import annotations

import re

# Alphanumeric runs joined by "_" or "." (a trailing sentence period is not kept).
_TOKEN = re.compile(r"[A-Za-z0-9]+(?:[_.][A-Za-z0-9]+)*")


def tokenize(text: str, *, parts: bool = True) -> list[str]:
    """Lower-cased tokens; `parts=False` omits the sub-parts of underscore identifiers."""
    tokens: list[str] = []
    for match in _TOKEN.finditer(text):
        token = match.group(0).lower()
        tokens.append(token)
        if parts and "_" in token:
            tokens.extend(part for part in token.split("_") if part)
    return tokens
