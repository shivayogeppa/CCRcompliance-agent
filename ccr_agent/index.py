"""Index CCR sections into Chroma."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from ccr_agent.chunking import chunk_text
from ccr_agent.config import DEFAULT_COLLECTION, DEFAULT_DATA_DIR
from ccr_agent.embeddings import make_embedder
from ccr_agent.storage import read_jsonl
from ccr_agent.text import first_sentences, stable_id


def sanitize_metadata(section: dict[str, Any], chunk_index: int, chunk_count: int) -> dict[str, Any]:
    allowed = {
        "title_number",
        "title_name",
        "division_number",
        "division_name",
        "chapter_number",
        "chapter_name",
        "subchapter_number",
        "subchapter_name",
        "article_number",
        "article_name",
        "section_number",
        "section_heading",
        "citation",
        "breadcrumb_path",
        "source_url",
        "retrieved_at",
    }
    metadata: dict[str, Any] = {}
    for key in allowed:
        value = section.get(key)
        if value is None:
            continue
        metadata[key] = value if isinstance(value, (str, int, float, bool)) else str(value)
    metadata["chunk_index"] = chunk_index
    metadata["chunk_count"] = chunk_count
    return metadata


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
                    "metadata": sanitize_metadata(section, index, len(chunks)),
                }
            )
    return rows


def index_sections(args: argparse.Namespace) -> None:
    import chromadb

    sections_file = Path(args.sections_file)
    db_dir = Path(args.db_dir)
    db_dir.mkdir(parents=True, exist_ok=True)

    embedder = make_embedder(args.embedding_provider)
    client = chromadb.PersistentClient(path=str(db_dir))
    collection = client.get_or_create_collection(
        name=args.collection,
        metadata={"hnsw:space": "cosine", "embedding_provider": embedder.name},
    )

    rows = iter_chunks(sections_file, args.max_chars, args.overlap_chars)
    for start in range(0, len(rows), args.batch_size):
        batch = rows[start : start + args.batch_size]
        embeddings = embedder.embed_many([row["document"] for row in batch])
        collection.upsert(
            ids=[row["id"] for row in batch],
            documents=[row["document"] for row in batch],
            metadatas=[row["metadata"] for row in batch],
            embeddings=embeddings,
        )

    print(
        f"Indexed {len(rows)} chunks from {sections_file} into {db_dir} "
        f"collection '{args.collection}' using {embedder.name}."
    )
    if rows:
        print("Example indexed chunk:", first_sentences(rows[0]["document"], 220))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Index CCR sections into Chroma.")
    parser.add_argument("--sections-file", default=str(DEFAULT_DATA_DIR / "sections.jsonl"))
    parser.add_argument("--db-dir", default=str(DEFAULT_DATA_DIR / "chroma"))
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--embedding-provider", choices=["hash", "openai"], default=None)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--max-chars", type=int, default=1800)
    parser.add_argument("--overlap-chars", type=int, default=180)
    return parser


def main() -> None:
    args = build_parser().parse_args()
    index_sections(args)


if __name__ == "__main__":
    main()

