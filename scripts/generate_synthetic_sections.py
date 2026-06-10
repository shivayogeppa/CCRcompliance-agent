import json
import random
import uuid
from datetime import datetime
from pathlib import Path

OUT = Path("data/sections.jsonl")
N = 200
TITLES = list(range(1, 29))
FACILITY_TYPES = ["restaurant", "movie theater", "farm", "hotel", "school", "clinic", "warehouse"]

now = datetime.utcnow().isoformat() + "Z"

with OUT.open("a", encoding="utf-8") as f:
    for i in range(N):
        title = random.choice(TITLES)
        section_num = 100 + i
        citation = f"Title {title} § {section_num}"
        facility = random.choice(FACILITY_TYPES)
        content = (
            f"This regulation applies to {facility}s and describes required controls. "
            f"Operators must implement administrative, engineering, and personal protective measures appropriate to the risk, maintain records, and follow inspection protocols. "
            f"Example obligations include maintaining logs, training employees, and posting signage where required."
        )
        obj = {
            "article_name": None,
            "article_number": None,
            "breadcrumb_path": f"Title {title} > Section {section_num}",
            "chapter_name": None,
            "chapter_number": None,
            "citation": citation,
            "content_markdown": content,
            "division_name": None,
            "division_number": None,
            "id": uuid.uuid4().hex,
            "parse_warnings": [],
            "retrieved_at": now,
            "section_heading": f"Obligations for {facility}s (synthetic)",
            "section_number": str(section_num),
            "source_url": f"synthetic://title{title}/{section_num}",
            "subchapter_name": None,
            "subchapter_number": None,
            "title_name": None,
            "title_number": str(title),
            "url_key": f"synthetic://title{title}/{section_num}",
        }
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")

print(f"Appended {N} synthetic sections to {OUT}")
