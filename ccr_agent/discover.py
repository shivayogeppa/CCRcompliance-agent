"""Discover CCR browse pages and section URLs."""

from __future__ import annotations

import argparse
import asyncio
from collections import deque
from pathlib import Path
from typing import Any

from ccr_agent.config import DEFAULT_DATA_DIR, DEFAULT_START_URL
from ccr_agent.crawl_client import CrawlClient, CrawlFailure, CrawlSettings
from ccr_agent.parsers import extract_links, normalize_url, url_key
from ccr_agent.storage import read_json, utc_now_iso, write_json_atomic, write_jsonl


def default_state(start_url: str) -> dict[str, Any]:
    normalized = normalize_url(start_url)
    return {
        "created_at": utc_now_iso(),
        "updated_at": utc_now_iso(),
        "queue": [{"url": normalized, "depth": 0}],
        "queued_keys": [url_key(normalized)],
        "visited_keys": [],
        "browse_urls": {},
        "section_urls": {},
        "unknown_urls": {},
        "failures": [],
    }


def write_discovery_outputs(data_dir: Path, state: dict[str, Any]) -> None:
    section_rows = sorted(state["section_urls"].values(), key=lambda row: row["url_key"])
    browse_rows = sorted(state["browse_urls"].values(), key=lambda row: row["url_key"])
    unknown_rows = sorted(state.get("unknown_urls", {}).values(), key=lambda row: row["url_key"])
    write_jsonl(data_dir / "discovered_section_urls.jsonl", section_rows)
    write_jsonl(data_dir / "discovered_browse_urls.jsonl", browse_rows)
    write_jsonl(data_dir / "discovered_unknown_urls.jsonl", unknown_rows)


async def discover(args: argparse.Namespace) -> None:
    data_dir = Path(args.data_dir)
    checkpoint = data_dir / "checkpoints" / "discovery_state.json"

    if args.fresh and checkpoint.exists():
        checkpoint.unlink()

    state = read_json(checkpoint, default_state(args.start_url))
    queue = deque(state.get("queue", []))
    queued_keys = set(state.get("queued_keys", []))
    visited_keys = set(state.get("visited_keys", []))
    pages_crawled = 0

    settings = CrawlSettings(
        timeout_ms=args.timeout_ms,
        max_retries=args.retries,
        backoff_seconds=args.backoff,
        user_agent=args.user_agent,
        headless=not args.headful,
    )

    async with CrawlClient(settings) as crawler:
        while queue:
            if args.max_pages and pages_crawled >= args.max_pages:
                break

            batch = []
            while queue and len(batch) < args.concurrency:
                item = queue.popleft()
                key = url_key(item["url"])
                if key in visited_keys:
                    continue
                batch.append(item)

            if not batch:
                continue

            results = await asyncio.gather(
                *(crawl_one(crawler, item["url"]) for item in batch),
                return_exceptions=True,
            )

            for item, result in zip(batch, results, strict=False):
                source_url = item["url"]
                source_key = url_key(source_url)
                depth = int(item["depth"])
                visited_keys.add(source_key)
                pages_crawled += 1

                if isinstance(result, Exception):
                    message = result.message if isinstance(result, CrawlFailure) else repr(result)
                    state["failures"].append(
                        {
                            "url": source_url,
                            "url_key": source_key,
                            "depth": depth,
                            "error": message,
                            "failed_at": utc_now_iso(),
                        }
                    )
                    continue

                html = getattr(result, "html", "") or ""
                links = extract_links(html, source_url)
                for link in links:
                    kind = link["kind"]
                    record = {
                        **link,
                        "source_url": source_url,
                        "depth": depth + 1,
                        "discovered_at": utc_now_iso(),
                    }
                    if kind == "section":
                        state["section_urls"][link["url_key"]] = record
                    elif kind in {"browse", "unknown"}:
                        if kind == "browse":
                            state["browse_urls"][link["url_key"]] = record
                        else:
                            state.setdefault("unknown_urls", {})[link["url_key"]] = record
                            if not args.follow_unknown_calregs:
                                continue
                        if depth + 1 <= args.max_depth and link["url_key"] not in visited_keys:
                            if link["url_key"] not in queued_keys:
                                queue.append({"url": link["url"], "depth": depth + 1})
                                queued_keys.add(link["url_key"])

            state["queue"] = list(queue)
            state["queued_keys"] = sorted(queued_keys)
            state["visited_keys"] = sorted(visited_keys)
            state["updated_at"] = utc_now_iso()
            write_json_atomic(checkpoint, state)
            write_discovery_outputs(data_dir, state)

            if args.delay_seconds:
                await asyncio.sleep(args.delay_seconds)

    write_discovery_outputs(data_dir, state)
    print(
        "Discovery complete: "
        f"{len(state['browse_urls'])} browse URLs, "
        f"{len(state['section_urls'])} section URLs, "
        f"{len(state.get('unknown_urls', {}))} unknown CCR URLs, "
        f"{len(state['failures'])} failures."
    )


async def crawl_one(crawler: CrawlClient, url: str) -> Any:
    return await crawler.crawl(url)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Discover CCR section URLs with Crawl4AI.")
    parser.add_argument("--start-url", default=DEFAULT_START_URL)
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    parser.add_argument("--max-depth", type=int, default=100)
    parser.add_argument("--max-pages", type=int, default=0, help="0 means no page limit.")
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--delay-seconds", type=float, default=1.0)
    parser.add_argument("--timeout-ms", type=int, default=60000)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--backoff", type=float, default=2.0)
    parser.add_argument(
        "--skip-unknown-calregs",
        dest="follow_unknown_calregs",
        action="store_false",
        help="Do not follow same-domain CCR links that do not match known Browse/Document patterns.",
    )
    parser.set_defaults(follow_unknown_calregs=True)
    parser.add_argument(
        "--user-agent",
        default="CCRComplianceAgent/0.1 (assignment crawler; replace contact in README)",
    )
    parser.add_argument("--headful", action="store_true", help="Run browser headful (non-headless)")
    parser.add_argument("--fresh", action="store_true", help="Start a new discovery checkpoint.")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    asyncio.run(discover(args))


if __name__ == "__main__":
    main()
