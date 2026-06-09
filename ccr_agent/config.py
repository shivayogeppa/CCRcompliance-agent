"""Project configuration defaults."""

from pathlib import Path

DEFAULT_START_URL = "https://govt.westlaw.com/calregs"
DEFAULT_DATA_DIR = Path("data")
DEFAULT_REPORT_DIR = Path("reports")
DEFAULT_COLLECTION = "ccr_sections"
DEFAULT_USER_AGENT = (
    "CCRComplianceAgent/0.1 "
    "(respectful academic assignment crawler; contact: replace-with-your-email)"
)

REQUIRED_SECTION_FIELDS = [
    "title_number",
    "title_name",
    "section_number",
    "section_heading",
    "citation",
    "breadcrumb_path",
    "source_url",
    "content_markdown",
    "retrieved_at",
]

