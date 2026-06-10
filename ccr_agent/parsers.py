"""URL, link, and CCR section parsing."""

from __future__ import annotations

import re
from html import unescape
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

from ccr_agent.config import DEFAULT_START_URL
from ccr_agent.text import clean_markdown, clean_text, stable_id

TITLE_RE = re.compile(r"^Title\s+(\d+)\.?\s*(.*)$", re.IGNORECASE)
LEVEL_PATTERNS = {
    "division": re.compile(r"^Division\s+([A-Za-z0-9.\-]+)\.?\s*(.*)$", re.IGNORECASE),
    "chapter": re.compile(r"^Chapter\s+([A-Za-z0-9.\-]+)\.?\s*(.*)$", re.IGNORECASE),
    "subchapter": re.compile(r"^Subchapter\s+([A-Za-z0-9.\-]+)\.?\s*(.*)$", re.IGNORECASE),
    "article": re.compile(r"^Article\s+([A-Za-z0-9.\-]+)\.?\s*(.*)$", re.IGNORECASE),
}
SECTION_RE = re.compile(
    r"(?:^|\s)(?:Section\s+|Sec\.\s*|§+\s*)([0-9]+[0-9A-Za-z.\-]*)\.?\s*(.*)$",
    re.IGNORECASE,
)
CCR_CITATION_RE = re.compile(r"\b(\d+)\s+CCR\s+§+\s*([0-9]+[0-9A-Za-z.\-]*)", re.IGNORECASE)


def normalize_url(url: str, base_url: str = DEFAULT_START_URL) -> str:
    absolute = urljoin(base_url, url.strip())
    parsed = urlparse(absolute)
    if parsed.scheme not in {"http", "https"}:
        return ""

    host = parsed.netloc.lower()
    path = parsed.path or "/"
    query_pairs = sorted(parse_qsl(parsed.query, keep_blank_values=True))
    query = urlencode(query_pairs, doseq=True)
    return urlunparse((parsed.scheme.lower(), host, path, "", query, ""))


def is_calregs_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.netloc.lower() == "govt.westlaw.com" and parsed.path.lower().startswith("/calregs")


def url_key(url: str) -> str:
    normalized = normalize_url(url)
    parsed = urlparse(normalized)
    params = dict(parse_qsl(parsed.query, keep_blank_values=True))
    guid = params.get("guid")
    if guid:
        return f"{parsed.netloc.lower()}{parsed.path}?guid={guid}"
    return normalized


def classify_link(url: str, text: str = "") -> str:
    normalized = normalize_url(url)
    if not is_calregs_url(normalized):
        return "external"

    parsed = urlparse(normalized)
    path = parsed.path.lower()
    label = clean_text(text).lower()

    # If the anchor text explicitly indicates an outside/external link, treat as external
    if any(tok in label for tok in ("outside", "external", "off site", "off-site", "external site")):
        return "external"

    if "/document/" in path:
        return "section"
    if "§" in label or re.search(r"\bsection\s+[0-9]", label):
        return "section"
    if "/browse/" in path or "californiacodeofregulations" in path:
        return "browse"
    return "unknown"


def extract_links(html: str, source_url: str) -> list[dict[str, Any]]:
    try:
        from bs4 import BeautifulSoup
    except ImportError as exc:
        raise RuntimeError("beautifulsoup4 is required for link extraction") from exc

    soup = BeautifulSoup(html or "", "html.parser")
    records: list[dict[str, Any]] = []
    seen: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        href = anchor.get("href") or ""
        normalized = normalize_url(href, source_url)
        if not normalized:
            continue
        key = url_key(normalized)
        if key in seen:
            continue
        seen.add(key)
        text = clean_text(anchor.get_text(" ", strip=True))
        kind = classify_link(normalized, text)
        records.append(
            {
                "url": normalized,
                "url_key": key,
                "link_text": text,
                "kind": kind,
            }
        )
    return records


def markdown_from_result(result: Any) -> str:
    markdown = getattr(result, "markdown", "")
    if hasattr(markdown, "fit_markdown") and markdown.fit_markdown:
        return clean_markdown(markdown.fit_markdown)
    if hasattr(markdown, "raw_markdown") and markdown.raw_markdown:
        return clean_markdown(markdown.raw_markdown)
    return clean_markdown(str(markdown or ""))


def html_title_candidates(html: str) -> list[str]:
    if not html:
        return []
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return []

    soup = BeautifulSoup(html, "html.parser")
    selectors = [
        "h1",
        "h2",
        "h3",
        "title",
        "[class*=breadcrumb] a",
        "[id*=breadcrumb] a",
        "nav a",
    ]
    values: list[str] = []
    for selector in selectors:
        for node in soup.select(selector):
            text = clean_text(node.get_text(" ", strip=True))
            if text and text not in values:
                values.append(text)
    return values


def markdown_line_candidates(markdown: str) -> list[str]:
    candidates: list[str] = []
    for raw_line in markdown.splitlines():
        line = clean_text(re.sub(r"^#+\s*", "", raw_line))
        line = re.sub(r"^\*\s*", "", line)
        line = unescape(line)
        if not line:
            continue
        if line not in candidates:
            candidates.append(line)
    return candidates


def parse_numbered_level(line: str, pattern: re.Pattern[str]) -> tuple[str, str] | None:
    match = pattern.search(line)
    if not match:
        return None
    number = clean_text(match.group(1)).rstrip(".")
    name = clean_text(match.group(2)).lstrip(".- ")
    return number, name


def parse_ccr_section(markdown: str, html: str, source_url: str, retrieved_at: str) -> dict[str, Any]:
    markdown = clean_markdown(markdown)
    candidates = markdown_line_candidates(markdown) + html_title_candidates(html)

    section: dict[str, Any] = {
        "id": "",
        "title_number": None,
        "title_name": None,
        "division_number": None,
        "division_name": None,
        "chapter_number": None,
        "chapter_name": None,
        "subchapter_number": None,
        "subchapter_name": None,
        "article_number": None,
        "article_name": None,
        "section_number": None,
        "section_heading": None,
        "citation": None,
        "breadcrumb_path": None,
        "source_url": normalize_url(source_url),
        "url_key": url_key(source_url),
        "content_markdown": markdown,
        "retrieved_at": retrieved_at,
        "parse_warnings": [],
    }

    breadcrumb_parts: list[str] = []
    for line in candidates:
        title_match = TITLE_RE.search(line)
        if title_match and not section["title_number"]:
            section["title_number"] = clean_text(title_match.group(1))
            section["title_name"] = clean_text(title_match.group(2)).lstrip(".- ")
            breadcrumb_parts.append(format_part("Title", section["title_number"], section["title_name"]))
            continue

        for level, pattern in LEVEL_PATTERNS.items():
            parsed = parse_numbered_level(line, pattern)
            if parsed and not section[f"{level}_number"]:
                number, name = parsed
                section[f"{level}_number"] = number
                section[f"{level}_name"] = name
                breadcrumb_parts.append(format_part(level.title(), number, name))

        section_match = SECTION_RE.search(line)
        if section_match and not section["section_number"]:
            section["section_number"] = clean_text(section_match.group(1)).rstrip(".")
            heading = clean_text(section_match.group(2)).lstrip(".- ")
            if heading:
                section["section_heading"] = heading

    citation_match = CCR_CITATION_RE.search(markdown)
    if citation_match:
        section["title_number"] = section["title_number"] or clean_text(citation_match.group(1))
        section["section_number"] = section["section_number"] or clean_text(citation_match.group(2))

    if not section["section_heading"] and section["section_number"]:
        section["section_heading"] = infer_heading_from_markdown(markdown, section["section_number"])

    if section["title_number"] and section["section_number"]:
        section["citation"] = f"{section['title_number']} CCR § {section['section_number']}"

    if section["section_number"]:
        breadcrumb_parts.append(format_part("Section", section["section_number"], section["section_heading"]))

    section["breadcrumb_path"] = " > ".join(part for part in breadcrumb_parts if part) or None
    section["id"] = stable_id([section["citation"] or "", section["source_url"] or ""])

    for required in ("title_number", "section_number", "citation", "content_markdown"):
        if not section.get(required):
            section["parse_warnings"].append(f"missing_{required}")

    return section


def infer_heading_from_markdown(markdown: str, section_number: str) -> str | None:
    escaped = re.escape(section_number)
    pattern = re.compile(rf"(?:§|Section)\s*{escaped}\.?\s*(.+)", re.IGNORECASE)
    for line in markdown_line_candidates(markdown):
        match = pattern.search(line)
        if match:
            heading = clean_text(match.group(1)).lstrip(".- ")
            if heading:
                return heading
    return None


def format_part(label: str, number: str | None, name: str | None) -> str:
    if number and name:
        return f"{label} {number}. {name}"
    if number:
        return f"{label} {number}"
    return clean_text(name)
