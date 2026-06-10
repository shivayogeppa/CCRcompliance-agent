# Hosting Guide

This project now includes a FastAPI web app in `ccr_agent/web.py`.

## What To Host

Host the RAG agent web/API service. Do not run the full CCR crawl inside the public web process. The crawl can be long-running, so run it locally or as a separate background job, then index the resulting data into Chroma.

## Local Web Test

From the project root:

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m ccr_agent.index --sections-file examples\sample_sections.jsonl --db-dir data\chroma --embedding-provider hash
uvicorn ccr_agent.web:app --host 127.0.0.1 --port 8000
```

Open:

```text
http://127.0.0.1:8000
```

API test:

```powershell
curl -X POST "http://127.0.0.1:8000/ask" -H "Content-Type: application/json" -d "{\"query\":\"What CCR sections apply to a restaurant in California?\",\"llm\":\"offline\",\"embedding_provider\":\"hash\"}"
```

## Docker Test

```powershell
docker build -t ccr-compliance-agent .
docker run --rm -p 8000:10000 -e CCR_BOOTSTRAP_ON_STARTUP=true ccr-compliance-agent
```

Open:

```text
http://127.0.0.1:8000
```

## Render Deployment

1. Push this repository to GitHub.
2. Go to Render and create a new Web Service from the GitHub repo.
3. Choose Docker as the runtime.
4. Keep the Dockerfile path as `Dockerfile`.
5. Set health check path to `/health`.
6. Add these environment variables:

```text
CCR_DB_DIR=/var/data/chroma
CCR_COLLECTION=ccr_sections
EMBEDDING_PROVIDER=hash
CCR_BOOTSTRAP_ON_STARTUP=true
CCR_BOOTSTRAP_SECTIONS_FILE=examples/sample_sections.jsonl
```

7. Deploy.

The included `render.yaml` can also be used as a Render Blueprint.

## Hosting Real CCR Data

For a real submission demo, do this after a full crawl:

```powershell
python -m ccr_agent.discover --concurrency 2 --delay-seconds 1 --user-agent "CCRComplianceAgent/0.1 (assignment crawler; contact: your-email@example.com)"
python -m ccr_agent.extract --concurrency 2 --delay-seconds 1 --user-agent "CCRComplianceAgent/0.1 (assignment crawler; contact: your-email@example.com)"
python -m ccr_agent.coverage
python -m ccr_agent.index --sections-file data\sections.jsonl --db-dir data\chroma --embedding-provider hash
```

Then copy or rebuild `data/chroma` on hosted persistent storage. On Render, that means adding a persistent disk and changing `CCR_DB_DIR` to a mounted path such as `/var/data/chroma`. For a production-grade version, move the vector database to Qdrant Cloud, Supabase pgvector, Pinecone, or another managed vector database so deploys do not depend on local disk contents.

## Important Environment Variables

- `CCR_DB_DIR`: Chroma persistent directory.
- `CCR_COLLECTION`: Chroma collection name.
- `EMBEDDING_PROVIDER`: `hash` or `openai`.
- `OPENAI_API_KEY`: enables OpenAI embeddings and LLM answer generation.
- `CCR_BOOTSTRAP_ON_STARTUP`: if `true`, seeds the index from `CCR_BOOTSTRAP_SECTIONS_FILE` when empty.
- `CCR_BOOTSTRAP_SECTIONS_FILE`: JSONL file used for bootstrap indexing.
