"""Hosted FastAPI app for the CCR compliance agent."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ccr_agent.agent import answer_offline, answer_openai, retrieve
from ccr_agent.config import DEFAULT_COLLECTION, DEFAULT_DATA_DIR, DEFAULT_START_URL
from ccr_agent.index import index_sections


PROJECT_ROOT = Path(__file__).resolve().parent.parent
WEB_ROOT = Path(__file__).resolve().parent / "web_assets"
ASSET_ROOT = PROJECT_ROOT / "assets"


def env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def db_dir() -> str:
    return os.getenv("CCR_DB_DIR", "data/chroma")


def collection_name() -> str:
    return os.getenv("CCR_COLLECTION", DEFAULT_COLLECTION)


class AskRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=2000)
    top_k: int = Field(6, ge=1, le=20)
    title: str | None = Field(None, max_length=20)
    llm: Literal["auto", "openai", "offline"] = "auto"
    embedding_provider: Literal["hash", "openai"] | None = None
    live: bool = False


class AskResponse(BaseModel):
    answer: str
    citations: list[dict[str, Any]]
    result_count: int


app = FastAPI(
    title="CCR Compliance Agent",
    description="RAG assistant for California Code of Regulations compliance research.",
    version="0.1.0",
)
app.mount("/static", StaticFiles(directory=WEB_ROOT), name="static")
app.mount("/assets", StaticFiles(directory=ASSET_ROOT), name="assets")


@app.on_event("startup")
def bootstrap_index() -> None:
    """Optionally seed a small index so hosted demos start with a working app."""
    if not env_bool("CCR_BOOTSTRAP_ON_STARTUP", default=False):
        return

    sections_file = Path(os.getenv("CCR_BOOTSTRAP_SECTIONS_FILE", "examples/sample_sections.jsonl"))
    if not sections_file.exists() or collection_count() > 0:
        return

    args = argparse.Namespace(
        sections_file=str(sections_file),
        db_dir=db_dir(),
        collection=collection_name(),
        embedding_provider=os.getenv("EMBEDDING_PROVIDER") or "hash",
        batch_size=64,
        max_chars=1800,
        overlap_chars=180,
    )
    index_sections(args)


@app.get("/", response_class=FileResponse)
def home() -> FileResponse:
    return FileResponse(WEB_ROOT / "index.html")


@app.get("/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "collection": collection_name(),
        "db_dir": db_dir(),
        "indexed_chunks": collection_count(),
    }


@app.post("/ask", response_model=AskResponse)
async def ask(request: AskRequest) -> AskResponse:
    args = argparse.Namespace(
        query=request.query,
        db_dir=db_dir(),
        collection=collection_name(),
        embedding_provider=request.embedding_provider,
        top_k=request.top_k,
        title=request.title,
        llm=request.llm,
    )

    try:
        rows = retrieve(args)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Vector index is not ready. Build or bootstrap the Chroma index first. Error: {exc}",
        ) from exc

    # If no rows were found, optionally run a live discovery -> extraction -> indexing
    # pipeline when requested by the caller (`live` flag) or enabled via env.
    live_enabled = request.live or env_bool("CCR_ENABLE_LIVE_CRAWL", default=False)
    if not rows and live_enabled:
        import argparse as _argparse
        from pathlib import Path as _Path

        # Run discovery -> extraction -> indexing using the same data dir used by the app.
        data_dir_path = Path(os.getenv("CCR_DATA_DIR", str(DEFAULT_DATA_DIR)))
        # Build discover args
        discover_args = _argparse.Namespace(
            start_url=os.getenv("CCR_START_URL", DEFAULT_START_URL),
            data_dir=str(data_dir_path),
            max_depth=int(os.getenv("CCR_MAX_DEPTH", 100)),
            max_pages=int(os.getenv("CCR_MAX_PAGES", 0)),
            concurrency=int(os.getenv("CCR_CONCURRENCY", 2)),
            delay_seconds=float(os.getenv("CCR_DELAY_SECONDS", 1.0)),
            timeout_ms=int(os.getenv("CCR_TIMEOUT_MS", 60000)),
            retries=int(os.getenv("CCR_RETRIES", 3)),
            backoff=float(os.getenv("CCR_BACKOFF", 2.0)),
            follow_unknown_calregs=True,
            user_agent=os.getenv("CCR_USER_AGENT", "CCRComplianceAgent/0.1 (crawler)"),
            fresh=False,
        )

        # Import modules lazily so the web app can still start without crawler deps.
        from ccr_agent import discover as _discover
        from ccr_agent import extract as _extract

        await _discover.discover(discover_args)

        extract_args = _argparse.Namespace(
            data_dir=str(data_dir_path),
            urls_file=str(_Path(data_dir_path) / "discovered_section_urls.jsonl"),
            output_file=str(_Path(data_dir_path) / "sections.jsonl"),
            limit=0,
            concurrency=int(os.getenv("CCR_EXTRACT_CONCURRENCY", 2)),
            delay_seconds=float(os.getenv("CCR_EXTRACT_DELAY_SECONDS", 1.0)),
            timeout_ms=int(os.getenv("CCR_TIMEOUT_MS", 60000)),
            retries=int(os.getenv("CCR_RETRIES", 3)),
            backoff=float(os.getenv("CCR_BACKOFF", 2.0)),
            user_agent=os.getenv("CCR_USER_AGENT", "CCRComplianceAgent/0.1 (crawler)"),
            fresh=False,
        )

        await _extract.extract(extract_args)

        index_args = _argparse.Namespace(
            sections_file=str(_Path(data_dir_path) / "sections.jsonl"),
            db_dir=db_dir(),
            collection=collection_name(),
            embedding_provider=os.getenv("EMBEDDING_PROVIDER") or "hash",
            batch_size=int(os.getenv("CCR_INDEX_BATCH_SIZE", 64)),
            max_chars=int(os.getenv("CCR_INDEX_MAX_CHARS", 1800)),
            overlap_chars=int(os.getenv("CCR_INDEX_OVERLAP_CHARS", 180)),
        )

        # index_sections is CPU and IO bound; run in thread to avoid blocking the event loop.
        import asyncio as _asyncio

        await _asyncio.to_thread(index_sections, index_args)

        # Re-run retrieval after indexing
        rows = retrieve(args)

    use_openai = request.llm == "openai" or (
        request.llm == "auto" and bool(os.getenv("OPENAI_API_KEY"))
    )
    try:
        answer = answer_openai(request.query, rows) if use_openai else answer_offline(request.query, rows)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Answer generation failed: {exc}") from exc

    citations = []
    seen = set()
    for row in rows:
        meta = row.get("metadata", {})
        citation = meta.get("citation")
        if not citation or citation in seen:
            continue
        seen.add(citation)
        citations.append(
            {
                "citation": citation,
                "heading": meta.get("section_heading", ""),
                "breadcrumb_path": meta.get("breadcrumb_path", ""),
            }
        )

    return AskResponse(answer=answer, citations=citations, result_count=len(rows))


def collection_count() -> int:
    try:
        import chromadb

        client = chromadb.PersistentClient(path=db_dir())
        collection = client.get_or_create_collection(collection_name())
        return int(collection.count())
    except Exception:
        return 0

