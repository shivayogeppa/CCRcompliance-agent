"""Coverage and completeness reporting."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from ccr_agent.config import DEFAULT_DATA_DIR, DEFAULT_REPORT_DIR, REQUIRED_SECTION_FIELDS
from ccr_agent.storage import read_json, read_jsonl, write_json_atomic
from ccr_agent.text import clean_text


def build_report(args: argparse.Namespace) -> dict[str, Any]:
    discovered = list(read_jsonl(Path(args.discovered_file)))
    sections = list(read_jsonl(Path(args.sections_file)))
    extraction_state = read_json(Path(args.extraction_checkpoint), {})
    discovery_state = read_json(Path(args.discovery_checkpoint), {})

    discovered_keys = {row.get("url_key") for row in discovered if row.get("url_key")}
    extracted_keys = {row.get("url_key") for row in sections if row.get("url_key")}
    missing_keys = sorted(discovered_keys - extracted_keys)

    citations: defaultdict[str, list[str]] = defaultdict(list)
    missing_fields: list[dict[str, Any]] = []
    title_counts: Counter[str] = Counter()

    for row in sections:
        citation = row.get("citation") or "missing"
        citations[citation].append(row.get("source_url", ""))
        title_counts[str(row.get("title_number") or "unknown")] += 1
        missing = [field for field in REQUIRED_SECTION_FIELDS if not clean_text(str(row.get(field) or ""))]
        if missing:
            missing_fields.append(
                {"source_url": row.get("source_url"), "citation": row.get("citation"), "missing": missing}
            )

    duplicates = {
        citation: urls for citation, urls in citations.items() if citation != "missing" and len(urls) > 1
    }

    report = {
        "discovered_section_urls": len(discovered_keys),
        "extracted_sections": len(extracted_keys),
        "coverage_percent": round((len(extracted_keys) / len(discovered_keys) * 100), 2)
        if discovered_keys
        else 0.0,
        "missing_extractions": len(missing_keys),
        "duplicate_citations": duplicates,
        "missing_required_fields": missing_fields[:200],
        "missing_required_field_count": len(missing_fields),
        "sections_by_title": dict(sorted(title_counts.items())),
        "discovery_failures": len(discovery_state.get("failures", [])),
        "extraction_failures": len(extraction_state.get("failures", [])),
        "sample_missing_url_keys": missing_keys[:50],
    }
    return report


def write_markdown(path: Path, report: dict[str, Any]) -> None:
    lines = [
        "# CCR Coverage Report",
        "",
        "## Summary",
        "",
        f"- Discovered section URLs: {report['discovered_section_urls']}",
        f"- Extracted sections: {report['extracted_sections']}",
        f"- Coverage: {report['coverage_percent']}%",
        f"- Missing extractions: {report['missing_extractions']}",
        f"- Discovery failures: {report['discovery_failures']}",
        f"- Extraction failures: {report['extraction_failures']}",
        f"- Duplicate citations: {len(report['duplicate_citations'])}",
        f"- Sections missing required fields: {report['missing_required_field_count']}",
        "",
        "## Sections By Title",
        "",
    ]
    for title, count in report["sections_by_title"].items():
        lines.append(f"- Title {title}: {count}")

    if report["sample_missing_url_keys"]:
        lines.extend(["", "## Sample Missing URL Keys", ""])
        lines.extend(f"- {key}" for key in report["sample_missing_url_keys"])

    if report["missing_required_fields"]:
        lines.extend(["", "## Sample Missing Required Fields", ""])
        for row in report["missing_required_fields"][:25]:
            lines.append(f"- {row.get('citation') or 'unknown'}: {', '.join(row['missing'])}")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate CCR coverage report.")
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    parser.add_argument("--report-dir", default=str(DEFAULT_REPORT_DIR))
    parser.add_argument("--discovered-file", default=str(DEFAULT_DATA_DIR / "discovered_section_urls.jsonl"))
    parser.add_argument("--sections-file", default=str(DEFAULT_DATA_DIR / "sections.jsonl"))
    parser.add_argument(
        "--discovery-checkpoint",
        default=str(DEFAULT_DATA_DIR / "checkpoints" / "discovery_state.json"),
    )
    parser.add_argument(
        "--extraction-checkpoint",
        default=str(DEFAULT_DATA_DIR / "checkpoints" / "extraction_state.json"),
    )
    args = parser.parse_args()

    report = build_report(args)
    report_dir = Path(args.report_dir)
    write_json_atomic(report_dir / "coverage_report.json", report)
    write_markdown(report_dir / "coverage_report.md", report)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

