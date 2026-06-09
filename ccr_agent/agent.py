"""RAG command-line compliance assistant."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

from ccr_agent.config import DEFAULT_COLLECTION, DEFAULT_DATA_DIR
from ccr_agent.embeddings import make_embedder
from ccr_agent.text import first_sentences


DISCLAIMER = (
    "Not legal advice: this answer is an informational starting point based on retrieved CCR "
    "sections. A qualified attorney or regulator should review compliance decisions."
)


def retrieve(args: argparse.Namespace) -> list[dict[str, Any]]:
    import chromadb

    embedder = make_embedder(args.embedding_provider)
    client = chromadb.PersistentClient(path=str(args.db_dir))
    collection = client.get_or_create_collection(args.collection)
    where = {"title_number": args.title} if args.title else None
    query_embedding = embedder.embed_one(args.query)
    result = collection.query(
        query_embeddings=[query_embedding],
        n_results=args.top_k,
        where=where,
        include=["documents", "metadatas", "distances"],
    )
    docs = result.get("documents", [[]])[0]
    metadatas = result.get("metadatas", [[]])[0]
    distances = result.get("distances", [[]])[0]
    rows = []
    for doc, metadata, distance in zip(docs, metadatas, distances, strict=False):
        rows.append({"document": doc, "metadata": metadata or {}, "distance": distance})
    return rows


def answer_offline(query: str, rows: list[dict[str, Any]]) -> str:
    lines = [DISCLAIMER, ""]
    if needs_follow_up(query):
        lines.extend(
            [
                "I need a few details to be precise: facility type, county/city, operations, "
                "permits held, chemicals/food handled, employees, and whether the site serves "
                "the public.",
                "",
            ]
        )

    if not rows:
        lines.append("No matching indexed CCR sections were found. Run discovery, extraction, and indexing first.")
        return "\n".join(lines)

    lines.append("Potentially relevant CCR sections from retrieval:")
    for idx, row in enumerate(rows, start=1):
        meta = row["metadata"]
        citation = meta.get("citation", "Unknown citation")
        heading = meta.get("section_heading", "")
        url = meta.get("source_url", "")
        snippet = first_sentences(row["document"], 360)
        lines.append(f"{idx}. {citation} - {heading}")
        lines.append(f"   Why it may apply: {snippet}")
        if url:
            lines.append(f"   Source: {url}")
    return "\n".join(lines)


def answer_openai(query: str, rows: list[dict[str, Any]]) -> str:
    from openai import OpenAI

    context_blocks = []
    for idx, row in enumerate(rows, start=1):
        meta = row["metadata"]
        context_blocks.append(
            "\n".join(
                [
                    f"[{idx}] Citation: {meta.get('citation', 'Unknown')}",
                    f"Heading: {meta.get('section_heading', '')}",
                    f"Breadcrumb: {meta.get('breadcrumb_path', '')}",
                    f"Source URL: {meta.get('source_url', '')}",
                    f"Text: {row['document']}",
                ]
            )
        )

    system = (
        "You are a CCR compliance research assistant. Use only the retrieved context. "
        "Do not invent citations. If the context is insufficient, ask follow-up questions. "
        "Every substantive claim must cite a retrieved CCR citation. Include a not legal advice disclaimer."
    )
    user = f"Question: {query}\n\nRetrieved context:\n\n" + "\n\n---\n\n".join(context_blocks)
    client = OpenAI()
    response = client.chat.completions.create(
        model=os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini"),
        temperature=0.1,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    return response.choices[0].message.content or ""


def needs_follow_up(query: str) -> bool:
    text = query.lower()
    facility_words = [
        "restaurant",
        "theater",
        "movie",
        "farm",
        "agricultural",
        "facility",
        "operator",
        "hotel",
        "school",
        "clinic",
        "warehouse",
    ]
    return len(text.split()) < 7 or not any(word in text for word in facility_words)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Ask the CCR compliance agent.")
    parser.add_argument("query", help="Compliance question to answer.")
    parser.add_argument("--db-dir", default=str(DEFAULT_DATA_DIR / "chroma"))
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--embedding-provider", choices=["hash", "openai"], default=None)
    parser.add_argument("--top-k", type=int, default=6)
    parser.add_argument("--title", default=None, help="Optional metadata filter by CCR title number.")
    parser.add_argument("--llm", choices=["auto", "openai", "offline"], default="auto")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    rows = retrieve(args)
    use_openai = args.llm == "openai" or (args.llm == "auto" and bool(os.getenv("OPENAI_API_KEY")))
    if use_openai:
        print(answer_openai(args.query, rows))
    else:
        print(answer_offline(args.query, rows))


if __name__ == "__main__":
    main()

