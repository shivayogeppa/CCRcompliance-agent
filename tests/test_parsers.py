from ccr_agent.parsers import classify_link, parse_ccr_section, url_key


def test_parse_ccr_section_from_markdown():
    markdown = """
# Title 17. Public Health

Division 1. State Department of Health Services

Chapter 4. Preventive Medical Service

Article 1. General

§ 1234. Facility sanitation.

Operators shall maintain records.
"""
    row = parse_ccr_section(markdown, "", "https://govt.westlaw.com/calregs/Document/Iabc", "2026-06-09T00:00:00Z")
    assert row["title_number"] == "17"
    assert row["title_name"] == "Public Health"
    assert row["division_number"] == "1"
    assert row["chapter_number"] == "4"
    assert row["article_number"] == "1"
    assert row["section_number"] == "1234"
    assert row["section_heading"] == "Facility sanitation."
    assert row["citation"] == "17 CCR § 1234"
    assert "Title 17. Public Health" in row["breadcrumb_path"]


def test_url_key_prefers_guid_for_westlaw_deduplication():
    a = "https://govt.westlaw.com/calregs/Browse/Home?guid=I123&transitionType=Default"
    b = "https://govt.westlaw.com/calregs/Browse/Home?transitionType=Other&guid=I123"
    assert url_key(a) == url_key(b)


def test_classify_links():
    assert classify_link("https://govt.westlaw.com/calregs/Document/Iabc", "§ 100") == "section"
    assert classify_link("https://govt.westlaw.com/calregs/Browse/Home", "Title 17") == "browse"
    assert classify_link("https://govt.westlaw.com/calregs/Document/Iabc", "outside") == "external"

