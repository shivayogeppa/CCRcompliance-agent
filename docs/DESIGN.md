# Design

## Pipeline

1. `discover` crawls browse/table-of-contents pages and stores section URLs.
2. `extract` crawls only section URLs and converts each section into structured JSONL.
3. `coverage` compares discovered URLs with extracted sections and reports gaps.
4. `index` chunks sections and idempotently upserts them into Chroma.
5. `agent` retrieves relevant chunks and answers with citations.

## Key Choices

- Crawl4AI is used for all live web crawling to satisfy the assignment constraint.
- Chroma is used as the vector database because it is free, local, easy to reset, and supports metadata filtering and upsert-style indexing.
- Discovery and extraction are separate so failures in extraction do not hide URL coverage issues.
- Checkpoints are JSON files under `data/checkpoints` so a crash can resume without losing crawl state.
- Ambiguous same-domain CCR links are tracked in `discovered_unknown_urls.jsonl` and followed by default, because completeness is more important than assuming all valid links match one URL pattern.
- The default concurrency is intentionally low. The CCR site terms ask users not to overburden the service, so the crawler favors completeness and resumability over speed.

## Known Limitations

- The parser is heuristic because Westlaw pages can change markup. Coverage reports and parse warnings are therefore part of the deliverable, not an afterthought.
- Title 24 links leave the Westlaw domain. This crawler records external links but focuses on `govt.westlaw.com/calregs`.
- The local hash embedder is a deterministic fallback. For better semantic retrieval, set `OPENAI_API_KEY` and use `--embedding-provider openai`.
