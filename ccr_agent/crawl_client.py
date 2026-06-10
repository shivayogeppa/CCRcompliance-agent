"""Crawl4AI wrapper with retries and polite pacing."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any

from ccr_agent.config import DEFAULT_USER_AGENT


@dataclass(slots=True)
class CrawlSettings:
    timeout_ms: int = 60000
    max_retries: int = 3
    backoff_seconds: float = 2.0
    user_agent: str = DEFAULT_USER_AGENT
    headless: bool = True


class CrawlFailure(RuntimeError):
    def __init__(self, url: str, message: str):
        super().__init__(f"{url}: {message}")
        self.url = url
        self.message = message


def load_crawl4ai() -> tuple[Any, Any, Any, Any]:
    try:
        from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig
    except ImportError:
        from crawl4ai import AsyncWebCrawler, CacheMode
        from crawl4ai.async_configs import BrowserConfig, CrawlerRunConfig
    return AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode


class CrawlClient:
    def __init__(self, settings: CrawlSettings):
        self.settings = settings
        AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode = load_crawl4ai()
        self._run_config = CrawlerRunConfig(
            cache_mode=CacheMode.ENABLED,
            page_timeout=settings.timeout_ms,
        )
        self._browser_config = BrowserConfig(
            headless=settings.headless,
            user_agent=settings.user_agent,
        )
        self._crawler_cls = AsyncWebCrawler
        self._crawler = None

    async def __aenter__(self) -> "CrawlClient":
        self._crawler = self._crawler_cls(config=self._browser_config)
        await self._crawler.__aenter__()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._crawler:
            await self._crawler.__aexit__(exc_type, exc, tb)

    async def crawl(self, url: str) -> Any:
        assert self._crawler is not None, "CrawlClient must be used as an async context manager"
        last_error = ""
        for attempt in range(1, self.settings.max_retries + 1):
            try:
                result = await self._crawler.arun(url=url, config=self._run_config)
                success = bool(getattr(result, "success", True))
                status_code = getattr(result, "status_code", None)
                if success and (status_code is None or int(status_code) < 500):
                    return result
                last_error = getattr(result, "error_message", "") or f"HTTP status {status_code}"
            except Exception as exc:  # Crawl4AI/Playwright exceptions are intentionally surfaced.
                last_error = repr(exc)

            if attempt < self.settings.max_retries:
                await asyncio.sleep(self.settings.backoff_seconds * (2 ** (attempt - 1)))

        raise CrawlFailure(url, last_error or "crawl failed")

