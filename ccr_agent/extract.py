"""Extract structured CCR sections from discovered section URLs."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from typing import Any

from ccr_agent.config import DEFAULT_DATA_DIR
from ccr_agent.crawl_client import CrawlClient, CrawlFailure, CrawlSettings
from ccr_agent.parsers import markdown_from_result, parse_ccr_section, url_key
from ccr_agent.storage import append_jsonl, read_json, read_jsonl, utc_now_iso, write_json_atomic


def load_url_rows(path: Path, limit: int = 0) -> list[dict[str, Any]]:
    rows = list(read_jsonl(path))
    if limit:
        rows = rows[:limit]
    return rows


async def extract(args: argparse.Namespace) -> None:
    data_dir = Path(args.data_dir)
    urls_file = Path(args.urls_file)
    output_file = Path(args.output_file)
    checkpoint = data_dir / "checkpoints" / "extraction_state.json"

    if args.fresh:
        if checkpoint.exists():
            checkpoint.unlink()
        if output_file.exists():
            output_file.unlink()

    state = read_json(
        checkpoint,
        {"created_at": utc_now_iso(), "updated_at": utc_now_iso(), "processed_keys": [], "failures": []},
    )
    processed_keys = set(state.get("processed_keys", []))
    url_rows = [row for row in load_url_rows(urls_file, args.limit) if row.get("url")]

    settings = CrawlSettings(
        timeout_ms=args.timeout_ms,
        max_retries=args.retries,
        backoff_seconds=args.backoff,
        user_agent=args.user_agent,
    )

    pending = [row for row in url_rows if row.get("url_key", url_key(row["url"])) not in processed_keys]

    async with CrawlClient(settings) as crawler:
        for start in range(0, len(pending), args.concurrency):
            batch = pending[start : start + args.concurrency]
            results = await asyncio.gather(
                *(crawl_and_parse(crawler, row["url"]) for row in batch),
                return_exceptions=True,
            )

            for row, result in zip(batch, results, strict=False):
                key = row.get("url_key", url_key(row["url"]))
                if isinstance(result, Exception):
                    message = result.message if isinstance(result, CrawlFailure) else repr(result)
                    state["failures"].append(
                        {
                            "url": row["url"],
                            "url_key": key,
                            "error": message,
                            "failed_at": utc_now_iso(),
                        }
                    )
                    continue

                record = result
                append_jsonl(output_file, record)
                processed_keys.add(key)

            state["processed_keys"] = sorted(processed_keys)
            state["updated_at"] = utc_now_iso()
            write_json_atomic(checkpoint, state)

            if args.delay_seconds:
                await asyncio.sleep(args.delay_seconds)

    print(
        "Extraction complete: "
        f"{len(processed_keys)} processed, {len(state.get('failures', []))} failures."
    )


async def crawl_and_parse(crawler: CrawlClient, url: str) -> dict[str, Any]:
    result = await crawler.crawl(url)
    retrieved_at = utc_now_iso()
    markdown = markdown_from_result(result)
    html = getattr(result, "html", "") or ""
    return parse_ccr_section(markdown, html, url, retrieved_at)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Extract CCR sections from discovered URLs.")
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    parser.add_argument("--urls-file", default=str(DEFAULT_DATA_DIR / "discovered_section_urls.jsonl"))
    parser.add_argument("--output-file", default=str(DEFAULT_DATA_DIR / "sections.jsonl"))
    parser.add_argument("--limit", type=int, default=0, help="0 means all URLs.")
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--delay-seconds", type=float, default=1.0)
    parser.add_argument("--timeout-ms", type=int, default=60000)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--backoff", type=float, default=2.0)
    parser.add_argument(
        "--user-agent",
        default="CCRComplianceAgent/0.1 (assignment crawler; replace contact in README)",
    )
    parser.add_argument("--fresh", action="store_true", help="Clear checkpoint and output file first.")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    asyncio.run(extract(args))


if __name__ == "__main__":
    main()

