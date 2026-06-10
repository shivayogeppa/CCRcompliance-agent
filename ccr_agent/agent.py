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
    import re

    embedder = make_embedder(args.embedding_provider)
    client = chromadb.PersistentClient(path=str(args.db_dir))
    collection = client.get_or_create_collection(args.collection)
    where = {"title_number": args.title} if args.title else None
    query_embedding = embedder.embed_one(args.query)
    # Request extra candidates so we can deduplicate and re-rank by sector relevance.
    n_lookup = max(args.top_k * 4, args.top_k + 10)
    result = collection.query(
        query_embeddings=[query_embedding],
        n_results=n_lookup,
        where=where,
        include=["documents", "metadatas", "distances"],
    )
    docs = result.get("documents", [[]])[0]
    metadatas = result.get("metadatas", [[]])[0]
    distances = result.get("distances", [[]])[0]
    rows = []
    for doc, metadata, distance in zip(docs, metadatas, distances, strict=False):
        rows.append({"document": doc, "metadata": metadata or {}, "distance": distance})
    # Re-rank using a hybrid of BM25 (textual match) and embedding distance,
    # plus an explicit sector keyword boost. Then deduplicate by citation.
    sector = getattr(args, "sector", None)
    try:
        from rank_bm25 import BM25Okapi

        def tokenize(text: str) -> list[str]:
            return re.findall(r"\w+", (text or "").lower())

        corpus = [
            " ".join(
                [
                    str(r["metadata"].get("section_heading", "")),
                    str(r["metadata"].get("breadcrumb_path", "")),
                    str(r["metadata"].get("citation", "")),
                    r["document"],
                ]
            )
            for r in rows
        ]
        tokenized = [tokenize(c) for c in corpus]
        bm25 = BM25Okapi(tokenized)
        q_tokens = tokenize(args.query)
        bm25_scores = bm25.get_scores(q_tokens) if tokenized else [0.0] * len(rows)
        max_b = max(bm25_scores) if bm25_scores else 0.0

        # Build final scores combining normalized BM25 and embedding distance similarity.
        emb_weight = 0.5
        bm_weight = 0.45
        sector_boost = 0.1

        normalized_bm = [(s / max_b) if max_b > 0 else 0.0 for s in bm25_scores]
        for i, r in enumerate(rows):
            distance = r.get("distance", 1.0) or 1.0
            # Convert distance (lower better) to a 0..1 similarity score
            dist_sim = max(0.0, 1.0 - float(distance))
            score = emb_weight * dist_sim + bm_weight * normalized_bm[i]
            if sector:
                s = sector.lower()
                text = (corpus[i] or "").lower()
                if s in text:
                    score += sector_boost
            r["_final_score"] = score

        rows.sort(key=lambda r: r.get("_final_score", 0.0), reverse=True)
        # If a sector is provided, ensure sector-matching documents are prioritized
        # and guarantee at least `min_sector` such items when available.
        if sector:
            s = sector.lower()
            # ensure `corpus` exists (BM25 branch defines it)
            if "corpus" not in locals():
                corpus = [
                    " ".join(
                        [
                            str(r["metadata"].get("section_heading", "")),
                            str(r["metadata"].get("breadcrumb_path", "")),
                            str(r["metadata"].get("citation", "")),
                            r["document"],
                        ]
                    )
                    for r in rows
                ]

            sector_rows = [
                r for i, r in enumerate(rows) if s in (corpus[i] or "").lower() or s in (r["metadata"].get("section_heading", "") or "").lower()
            ]
            non_sector_rows = [r for r in rows if r not in sector_rows]

            # Selection: pick up to `min_sector` unique sector items first (if available),
            # then fill the rest from remaining candidates (sector then non-sector) until top-k.
            min_sector = max(0, getattr(args, "min_sector", 1) or 0)
            selected = []
            seen = set()

            def citation_key(r):
                return (r["metadata"].get("citation") or r["metadata"].get("source_url") or "").strip()

            # pick sector-specific items first
            for r in sector_rows:
                c = citation_key(r)
                if not c or c in seen:
                    continue
                selected.append(r)
                seen.add(c)
                if len(selected) >= min(min_sector, args.top_k):
                    break

            # then iterate through remaining candidates (sector_rows then non_sector_rows)
            for r in sector_rows + non_sector_rows:
                if len(selected) >= args.top_k:
                    break
                c = citation_key(r)
                if not c or c in seen:
                    continue
                selected.append(r)
                seen.add(c)

            return selected[: args.top_k]

        # Default dedupe and top-k selection when no sector requested
        unique = []
        seen = set()
        for r in rows:
            citation = (r["metadata"].get("citation") or r["metadata"].get("source_url") or "").strip()
            if citation in seen:
                continue
            seen.add(citation)
            unique.append(r)
            if len(unique) >= args.top_k:
                break

        return unique
    except Exception:
        # If BM25 isn't available, fall back to previous simple sector boost using metadata.
        for r in rows:
            score = r.get("distance", 1.0) or 1.0
            if sector:
                s = sector.lower()
                text = " ".join(
                    [
                        str(r["metadata"].get("section_heading", "")),
                        str(r["metadata"].get("breadcrumb_path", "")),
                        str(r["metadata"].get("citation", "")),
                        r["document"],
                    ]
                ).lower()
                if s in text:
                    score *= 0.8
            r["_score"] = score
        rows.sort(key=lambda r: r.get("_score", r.get("distance", 1.0)))

    unique = []
    seen = set()
    for r in rows:
        citation = (r["metadata"].get("citation") or r["metadata"].get("source_url") or "").strip()
        if citation in seen:
            continue
        seen.add(citation)
        unique.append(r)
        if len(unique) >= args.top_k:
            break

    return unique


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
        # Omit printing the source URL in plain-text offline answers.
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
    parser.add_argument("--sector", default=None, help="Optional facility/sector keyword to bias retrieval (e.g., 'restaurant').")
    parser.add_argument("--min-sector", type=int, default=1, help="Minimum number of sector-matching results to include when available.")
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

