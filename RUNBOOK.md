# Runbook: From Step 1 To GitHub Submission

Run these commands from the repository root.

## 1. Create And Enter The Project

```powershell
cd C:\path\to\ccr-compliance-agent
```

## 2. Create A Virtual Environment

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 3. Prepare Crawl4AI

```powershell
crawl4ai-setup
crawl4ai-doctor
```

## 4. Optional API Key

```powershell
Copy-Item .env.example .env
notepad .env
```

Add your OpenAI key if you want stronger embeddings and LLM-written answers. Without it, the local fallback still runs.

## 5. Run Tests

```powershell
pytest
```

## 6. Smoke Test The Index And Agent Locally

```powershell
python -m ccr_agent.index --sections-file examples\sample_sections.jsonl --db-dir data\chroma --embedding-provider hash
python -m ccr_agent.agent "What CCR sections apply to a restaurant in California?" --embedding-provider hash --llm offline
```

This proves the index and agent path before the live crawl.

## 7. Smoke Crawl The Real Site

Replace the user-agent contact in the command with your email.

```powershell
python -m ccr_agent.discover --max-pages 20 --concurrency 1 --delay-seconds 2 --fresh --user-agent "CCRComplianceAgent/0.1 (assignment crawler; contact: your-email@example.com)"
python -m ccr_agent.extract --limit 10 --concurrency 1 --delay-seconds 2 --fresh --user-agent "CCRComplianceAgent/0.1 (assignment crawler; contact: your-email@example.com)"
python -m ccr_agent.coverage
```

Open `reports\coverage_report.md` and inspect failures, parse warnings, and missing fields.

## 8. Full Crawl

Only run this after the smoke crawl looks correct.

```powershell
python -m ccr_agent.discover --concurrency 2 --delay-seconds 1 --user-agent "CCRComplianceAgent/0.1 (assignment crawler; contact: your-email@example.com)"
python -m ccr_agent.extract --concurrency 2 --delay-seconds 1 --user-agent "CCRComplianceAgent/0.1 (assignment crawler; contact: your-email@example.com)"
python -m ccr_agent.coverage
```

The full crawl may take a long time. It is resumable through `data\checkpoints`.

## 9. Index Full Data

Local deterministic mode:

```powershell
python -m ccr_agent.index --sections-file data\sections.jsonl --embedding-provider hash
```

Recommended semantic mode:

```powershell
python -m ccr_agent.index --sections-file data\sections.jsonl --embedding-provider openai
```

## 10. Ask The Agent

```powershell
python -m ccr_agent.agent "What CCR sections apply to a restaurant in California?" --top-k 8
python -m ccr_agent.agent "What regulations should a movie theater operator be aware of?" --top-k 8
python -m ccr_agent.agent "What laws apply to farms or agricultural facilities?" --top-k 8
```

## 11. Final GitHub Submission

```powershell
git init
git add .
git commit -m "Build CCR compliance agent"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/ccr-compliance-agent.git
git push -u origin main
```

Before sending the GitHub link, confirm:

- `README.md` is honest about coverage.
- `data\discovered_section_urls.jsonl`, `data\sections.jsonl`, and `reports\coverage_report.md` exist.
- The agent command returns cited sections and a not-legal-advice disclaimer.
