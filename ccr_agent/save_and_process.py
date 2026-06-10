from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from typing import Any

from ccr_agent.config import DEFAULT_DATA_DIR, DEFAULT_USER_AGENT
from ccr_agent.crawl_client import CrawlClient, CrawlSettings
from ccr_agent.parsers import parse_ccr_section
from ccr_agent.storage import append_jsonl, ensure_parent, utc_now_iso


async def fetch_and_save(url: str, data_dir: Path, settings: CrawlSettings) -> dict[str, Any]:
    async with CrawlClient(settings) as crawler:
        result = await crawler.crawl(url)

    html = getattr(result, "html", "") or ""
    raw_dir = data_dir / "raw_pages"
    raw_dir.mkdir(parents=True, exist_ok=True)
    # filename by stable id of url
    from ccr_agent.text import stable_id

    fname = stable_id([url]) + ".html"
    path = raw_dir / fname
    with path.open("w", encoding="utf-8") as f:
        f.write(html)

    print(f"Saved rendered HTML to {path}")

    retrieved_at = utc_now_iso()
    section = parse_ccr_section("", html, url, retrieved_at)

    # append to sections.jsonl
    sections_file = data_dir / "sections.jsonl"
    append_jsonl(sections_file, section)
    print(f"Appended parsed section to {sections_file}")
    return {"section": section, "html_path": str(path)}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Fetch a URL, save HTML, parse section, and optionally index.")
    parser.add_argument("--url", required=True, help="URL to fetch and process")
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR), help="Data directory")
    parser.add_argument("--timeout-ms", type=int, default=60000)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--backoff", type=float, default=2.0)
    parser.add_argument("--user-agent", default=DEFAULT_USER_AGENT)
    parser.add_argument("--index", action="store_true", help="Run indexing after processing")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    data_dir = Path(args.data_dir)

    settings = CrawlSettings(timeout_ms=args.timeout_ms, max_retries=args.retries, backoff_seconds=args.backoff, user_agent=args.user_agent)

    result = asyncio.run(fetch_and_save(args.url, data_dir, settings))

    if args.index:
        import argparse as _argparse
        from ccr_agent.index import index_sections

        index_args = _argparse.Namespace(
            sections_file=str(data_dir / "sections.jsonl"),
            db_dir=str(data_dir / "chroma"),
            collection="ccr_sections",
            embedding_provider=None,
            batch_size=64,
            max_chars=1800,
            overlap_chars=180,
        )
        print("Starting indexing (in thread) ...")
        asyncio.run(asyncio.to_thread(index_sections, index_args))
        print("Indexing complete")


if __name__ == "__main__":
    main()
