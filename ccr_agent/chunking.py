"""Section chunking for vector indexing."""

from __future__ import annotations

from ccr_agent.text import clean_text


def chunk_text(text: str, max_chars: int = 1800, overlap_chars: int = 180) -> list[str]:
    paragraphs = [part.strip() for part in (text or "").split("\n\n") if part.strip()]
    chunks: list[str] = []
    current = ""

    for paragraph in paragraphs:
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if len(paragraph) > max_chars:
            if current:
                chunks.append(current.strip())
                current = ""
            chunks.extend(split_long_text(paragraph, max_chars, overlap_chars))
            continue
        if len(current) + len(paragraph) + 2 <= max_chars:
            current = f"{current}\n\n{paragraph}".strip()
        else:
            if current:
                chunks.append(current.strip())
            overlap = current[-overlap_chars:] if overlap_chars and current else ""
            current = f"{overlap}\n\n{paragraph}".strip()

    if current:
        chunks.append(current.strip())
    return [chunk for chunk in chunks if clean_text(chunk)]


def split_long_text(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    chunks = []
    start = 0
    while start < len(text):
        end = min(len(text), start + max_chars)
        chunks.append(text[start:end].strip())
        if end == len(text):
            break
        start = max(0, end - overlap_chars)
    return chunks

