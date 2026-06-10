"""Idempotent upsert of CCR chunks into Supabase.

Usage:
  Set `SUPABASE_URL` and `SUPABASE_KEY` in your environment (or .env).
  Ensure a table `ccr_sections` exists with a primary key `id` and columns
  suitable for storing `document`, `embedding` (float8[]), and `metadata` (jsonb).

Example table SQL (run once in your Supabase project):

  CREATE TABLE ccr_sections (
    id text PRIMARY KEY,
    document text,
    citation text,
    source_url text,
    embedding double precision[],
    metadata jsonb,
    chunk_index int,
    chunk_count int,
    inserted_at timestamptz DEFAULT now()
  );

This module reads `sections.jsonl`, chunks documents, computes embeddings,
and performs idempotent upserts into Supabase using the deterministic `id` from
`stable_id` so re-indexing is safe.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any


from ccr_agent.chunking import chunk_text
from ccr_agent.config import DEFAULT_DATA_DIR
from ccr_agent.embeddings import make_embedder
from ccr_agent.storage import read_jsonl
from ccr_agent.text import stable_id


def iter_chunks(sections_file: Path, max_chars: int, overlap_chars: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for section in read_jsonl(sections_file):
        content = section.get("content_markdown") or ""
        citation = section.get("citation") or section.get("source_url") or "unknown"
        heading = section.get("section_heading") or ""
        prefix = f"{citation}. {heading}\n\n".strip()
        chunks = chunk_text(content, max_chars=max_chars, overlap_chars=overlap_chars)
        for index, chunk in enumerate(chunks):
            doc = f"{prefix}\n\n{chunk}".strip()
            rows.append(
                {
                    "id": stable_id([section.get("source_url", ""), citation, str(index)]),
                    "document": doc,
                    "citation": citation,
                    "source_url": section.get("source_url"),
                    "metadata": {k: v for k, v in section.items() if k not in ("content_markdown",)},
                    "chunk_index": index,
                    "chunk_count": len(chunks),
                }
            )
    return rows


def upsert_to_supabase(args: argparse.Namespace) -> None:
    try:
        from supabase import create_client
    except Exception as e:  # pragma: no cover - helpful runtime error
        raise RuntimeError(
            "Missing dependency 'supabase'. Install from requirements.txt or pip install supabase" +
            f" (error: {e})"
        )

    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    if not url or not key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_KEY must be set in the environment")

    supabase = create_client(url, key)

    sections_file = Path(args.sections_file)
    embedder = make_embedder(args.embedding_provider)

    rows = iter_chunks(sections_file, args.max_chars, args.overlap_chars)
    print(f"Prepared {len(rows)} chunks for upsert to Supabase (table: {args.table}).")

    for start in range(0, len(rows), args.batch_size):
        batch = rows[start : start + args.batch_size]
        embeddings = embedder.embed_many([r["document"] for r in batch])
        payloads = []
        for r, emb in zip(batch, embeddings):
            payloads.append(
                {
                    "id": r["id"],
                    "document": r["document"],
                    "citation": r.get("citation"),
                    "source_url": r.get("source_url"),
                    "embedding": emb,
                    "metadata": r.get("metadata"),
                    "chunk_index": r.get("chunk_index"),
                    "chunk_count": r.get("chunk_count"),
                }
            )

        resp = supabase.table(args.table).upsert(payloads).execute()
        if resp.status_code >= 300:
            print("Warning: upsert returned status", resp.status_code, resp.data)

    print("Supabase upsert complete.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Upsert CCR chunks into Supabase.")
    parser.add_argument("--sections-file", default=str(DEFAULT_DATA_DIR / "sections.jsonl"))
    parser.add_argument("--table", default="ccr_sections")
    parser.add_argument("--embedding-provider", choices=["hash", "openai"], default=None)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--max-chars", type=int, default=1800)
    parser.add_argument("--overlap-chars", type=int, default=180)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    upsert_to_supabase(args)


if __name__ == "__main__":
    main()
