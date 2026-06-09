"""Text normalization and stable identifiers."""

from __future__ import annotations

import hashlib
import re
from typing import Iterable


WHITESPACE_RE = re.compile(r"\s+")


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    value = value.replace("\xa0", " ")
    return WHITESPACE_RE.sub(" ", value).strip()


def clean_markdown(value: str | None) -> str:
    if not value:
        return ""
    lines = [line.rstrip() for line in value.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def stable_id(parts: Iterable[str], length: int = 24) -> str:
    joined = "\x1f".join(part for part in parts if part is not None)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:length]


def first_sentences(text: str, max_chars: int = 420) -> str:
    text = clean_text(re.sub(r"\[[^\]]+\]\([^)]+\)", "", text))
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars]
    sentence_end = max(cut.rfind("."), cut.rfind(";"), cut.rfind(":"))
    if sentence_end > max_chars * 0.45:
        return cut[: sentence_end + 1]
    return cut.rstrip() + "..."

