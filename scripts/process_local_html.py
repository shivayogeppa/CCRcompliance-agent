from pathlib import Path
from datetime import datetime
from ccr_agent.parsers import parse_ccr_section
from ccr_agent.storage import append_jsonl

RAW_DIR = Path("data/raw_pages")
OUT_FILE = Path("data/sections.jsonl")

now = datetime.utcnow().isoformat() + "Z"

files = list(RAW_DIR.glob("*.html"))
if not files:
    print("No HTML files found in data/raw_pages. Save pages there then rerun.")
    raise SystemExit(1)

for path in files:
    html = path.read_text(encoding="utf-8")
    source_url = f"file://{path.name}"
    section = parse_ccr_section("", html, source_url, now)
    append_jsonl(OUT_FILE, section)
    print(f"Processed {path.name} -> appended citation: {section.get('citation')}")

print("Done.")
