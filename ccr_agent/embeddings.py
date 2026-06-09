"""Embedding providers used by indexing and retrieval."""

from __future__ import annotations

import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from hashlib import blake2b
from typing import Protocol


TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9.\-]{1,}")


class Embedder(Protocol):
    name: str
    dimension: int

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        ...

    def embed_one(self, text: str) -> list[float]:
        ...


@dataclass(slots=True)
class HashingEmbedder:
    """Deterministic local fallback.

    This is not as semantically strong as a hosted embedding model, but it keeps
    indexing, filtering, and idempotent Chroma upserts testable without API keys.
    """

    dimension: int = 384
    name: str = "local-hash-384"

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_one(text) for text in texts]

    def embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        terms = tokenize_with_bigrams(text)
        counts = Counter(terms)
        for term, count in counts.items():
            digest = blake2b(term.encode("utf-8"), digest_size=8).digest()
            bucket = int.from_bytes(digest[:4], "big") % self.dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[bucket] += sign * (1.0 + math.log(count))

        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]


class OpenAIEmbedder:
    def __init__(self, model: str | None = None):
        from openai import OpenAI

        self.client = OpenAI()
        self.model = model or os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
        self.name = f"openai:{self.model}"
        self.dimension = 1536

    def embed_many(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        response = self.client.embeddings.create(model=self.model, input=texts)
        return [item.embedding for item in response.data]

    def embed_one(self, text: str) -> list[float]:
        return self.embed_many([text])[0]


def tokenize_with_bigrams(text: str) -> list[str]:
    tokens = [match.group(0).lower() for match in TOKEN_RE.finditer(text or "")]
    bigrams = [f"{a}_{b}" for a, b in zip(tokens, tokens[1:], strict=False)]
    return tokens + bigrams


def make_embedder(provider: str | None = None) -> Embedder:
    provider = (provider or os.getenv("EMBEDDING_PROVIDER") or "").strip().lower()
    if not provider:
        provider = "openai" if os.getenv("OPENAI_API_KEY") else "hash"

    if provider == "openai":
        return OpenAIEmbedder()
    if provider == "hash":
        return HashingEmbedder()
    raise ValueError(f"Unknown embedding provider: {provider}. Use 'openai' or 'hash'.")

