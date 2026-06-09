# CCR Compliance Agent

End-to-end prototype for crawling the California Code of Regulations (CCR), extracting sections as structured Markdown, indexing them in a vector database, and answering facility-operator compliance questions with citations.

## What This Repository Contains

- Crawl4AI URL discovery for `https://govt.westlaw.com/calregs`
- Separate section extraction into canonical CCR JSONL
- Persistent checkpoints for crash-safe resume
- Coverage report that proves what was discovered, extracted, missed, and duplicated
- Chroma vector index with metadata filtering and idempotent upserts
- CLI RAG agent with citations and a clear not-legal-advice disclaimer

## Why Chroma

Chroma is used because it has a free local mode, persistent storage, metadata filtering, and upsert support. That makes it ideal for a prototype where the evaluator can run the whole pipeline without setting up paid cloud infrastructure. For production, I would evaluate Qdrant Cloud or Supabase pgvector depending on deployment constraints.

## Canonical Section Schema

Each row in `data/sections.jsonl` includes:

- `title_number`, `title_name`
- `division_number`, `division_name`
- `chapter_number`, `chapter_name`
- `subchapter_number`, `subchapter_name`
- `article_number`, `article_name`
- `section_number`, `section_heading`
- `citation`
- `breadcrumb_path`
- `source_url`
- `content_markdown`
- `retrieved_at`
- `parse_warnings`

Missing hierarchy levels are stored as `null`.

## Quick Start

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
crawl4ai-setup
pytest
```

Smoke test without crawling:

```powershell
python -m ccr_agent.index --sections-file examples\sample_sections.jsonl --db-dir data\chroma --embedding-provider hash
python -m ccr_agent.agent "What CCR sections apply to a restaurant in California?" --embedding-provider hash --llm offline
```

Smoke crawl:

```powershell
python -m ccr_agent.discover --max-pages 20 --concurrency 1 --delay-seconds 2 --fresh --user-agent "CCRComplianceAgent/0.1 (assignment crawler; contact: your-email@example.com)"
python -m ccr_agent.extract --limit 10 --concurrency 1 --delay-seconds 2 --fresh --user-agent "CCRComplianceAgent/0.1 (assignment crawler; contact: your-email@example.com)"
python -m ccr_agent.coverage
```

Full run:

```powershell
python -m ccr_agent.discover --concurrency 2 --delay-seconds 1 --user-agent "CCRComplianceAgent/0.1 (assignment crawler; contact: your-email@example.com)"
python -m ccr_agent.extract --concurrency 2 --delay-seconds 1 --user-agent "CCRComplianceAgent/0.1 (assignment crawler; contact: your-email@example.com)"
python -m ccr_agent.coverage
python -m ccr_agent.index --sections-file data\sections.jsonl --embedding-provider openai
python -m ccr_agent.agent "What regulations should a movie theater operator be aware of?" --top-k 8
```

See `RUNBOOK.md` for exact step-by-step GitHub submission commands.

## Coverage And Completeness Strategy

The assignment emphasizes complete extraction. This project treats coverage as a first-class output:

- Discovery state records every visited browse page, queued page, section URL, and failure.
- Ambiguous same-domain CCR links are written to `data/discovered_unknown_urls.jsonl` and followed by default so unusual navigation patterns are not silently missed.
- Extraction state records every processed section URL and failure.
- `python -m ccr_agent.coverage` compares discovered URLs with extracted rows.
- Duplicate citations and missing required fields are reported.
- Partial or imperfect coverage is visible instead of hidden.

## Agent Behavior

The agent:

- Retrieves CCR chunks from Chroma.
- Uses metadata filters such as `--title 17` when needed.
- Returns citations and source URLs.
- Asks follow-up questions when the facility description is too vague.
- Includes a not-legal-advice disclaimer.
- Uses OpenAI for final answer drafting when `OPENAI_API_KEY` is set, otherwise uses a deterministic offline answer format.

## Known Limitations

- Westlaw markup can change, so parser warnings must be reviewed after each crawl.
- The local hash embedder is reliable for smoke tests but weaker than real semantic embeddings.
- This prototype focuses on `govt.westlaw.com/calregs`; Title 24 may require a separate source strategy because the CCR home page points to an external DGS site.
- A full CCR crawl can take a long time. Use checkpoints and run respectfully.

## What I Would Improve Next

- Add per-title expected-count reconciliation against an authoritative table of contents.
- Add HTML fixture tests from several real CCR titles after manual inspection.
- Add a small FastAPI endpoint for evaluator demos.
- Add a dashboard showing coverage by title, chapter, failure reason, and retry count.
- Add source diffing so changed CCR sections can be re-indexed incrementally.
