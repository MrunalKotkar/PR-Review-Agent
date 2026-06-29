# Multi-Agent Code Review & PR Assistant

A LangGraph-based multi-agent system that reviews GitHub pull requests automatically.
An Orchestrator fans out to Security, Quality, and Summarizer agents in parallel, an
Aggregator scores severity, a human approves/rejects by email, and the approved
review is posted back to the PR — all on a $0 stack.

## Architecture

```
GitHub PR opened/updated --webhook--> FastAPI
                                          |
                                     orchestrator (fetch diff + changed files)
                                          |
                    +---------------------+---------------------+
                    |                     |                     |
                 security              quality              summarizer
            (Bandit, detect-secrets) (Pylint, Radon, AST)   (local Ollama LLM)
                    |                     |                     |
                    +---------------------+---------------------+
                                          |
                                     aggregator (merge findings, score severity)
                                          |
                                    hitl_gate  --email (approve/reject links)--> reviewer
                                          |
                         approved --------+-------- rejected
                            |                            |
                      post_review                   (recorded, no post)
                  (GitHub review +
                   metrics DB row)
```

The graph pauses at `hitl_gate` using LangGraph's `interrupt()` and a SQLite
checkpointer, so it survives a process restart and resumes later when the reviewer
clicks an approve/reject link in their email — even from a separate HTTP request.

## Stack (all free tiers)

| Piece | Choice |
|---|---|
| LLM | Local [Ollama](https://ollama.com) model (e.g. `llama3.1:8b`) — no API cost |
| GitHub integration | Personal Access Token + single-repo webhook (no GitHub App) |
| Hosting | [Render](https://render.com) free web service |
| HITL notification | Email via Gmail SMTP app password |
| Tracing | [LangSmith](https://smith.langchain.com) free tier |
| Metrics store | SQLite (`storage/metrics.db`) |
| Dashboard | Streamlit |

## Setup

### 1. Install dependencies

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
```

### 2. Install and run Ollama

```bash
# https://ollama.com/download
ollama pull llama3.1:8b
ollama serve   # runs at http://localhost:11434
```

### 3. Create a sandbox GitHub repo + PAT

1. Create a new repo on GitHub to use as your test target (e.g. `pr-review-sandbox`).
2. Create a [Personal Access Token](https://github.com/settings/tokens) with `repo` scope.
3. In that repo's **Settings → Webhooks**, add a webhook:
   - Payload URL: your app's `/webhook/github` endpoint (use `ngrok` locally, see below)
   - Content type: `application/json`
   - Secret: any string — put the same value in `GITHUB_WEBHOOK_SECRET`
   - Events: just "Pull requests"

### 4. Gmail app password

Enable 2FA on the Gmail account you'll send from, then create an
[app password](https://myaccount.google.com/apppasswords). Use that (not your normal
password) as `SMTP_APP_PASSWORD`.

### 5. LangSmith

Create a free account at smith.langchain.com, grab an API key.

### 6. Configure environment

```bash
cp .env.example .env
# fill in GITHUB_TOKEN, GITHUB_WEBHOOK_SECRET, GITHUB_REPO, SMTP_*, LANGCHAIN_API_KEY
```

## Run locally

```bash
uvicorn api.webhook:app --reload
```

Expose it publicly for GitHub to reach (free [ngrok](https://ngrok.com)):

```bash
ngrok http 8000
```

Point the sandbox repo's webhook at the ngrok HTTPS URL + `/webhook/github`, and set
`APP_BASE_URL` in `.env` to that same ngrok URL (so the approve/reject email links work).

Open a PR on the sandbox repo — within a few seconds you should get an email with the
severity, summary, and approve/reject links. Clicking **approve** posts the review
(inline comments + summary) back to the PR.

### Dashboard

```bash
streamlit run dashboard/app.py
```

## Deploying to Render (free tier)

1. Push this repo to GitHub.
2. Create a new Render **Web Service**, connect the repo.
3. Build command: `pip install -r requirements.txt`
4. Start command: `uvicorn api.webhook:app --host 0.0.0.0 --port $PORT`
5. Add all the `.env` variables in Render's environment settings, with `APP_BASE_URL`
   set to the Render service's public URL.
6. Update the sandbox repo's webhook payload URL to point at Render.

Notes:
- Render's free tier spins the service down after inactivity — the first webhook
  after idle time will be slow (cold start). Fine for a demo.
- `OLLAMA_BASE_URL` must point at a reachable Ollama instance. Render's free tier
  can't run Ollama itself (no GPU, limited resources) — either keep the LLM call
  pointed at an Ollama instance on your own machine (exposed via ngrok) or swap in
  a free-tier hosted model (Gemini/Groq) for the deployed version.

## Tests

```bash
pytest tests/
```

Covers the deterministic tool wrappers (Bandit/detect-secrets/Pylint/Radon/AST),
the aggregator's severity scoring, and webhook signature verification.

## Known limitations (acceptable for a portfolio project)

- The approve/reject links are unauthenticated beyond the unguessable thread ID —
  fine for a personal sandbox repo, not for production multi-tenant use.
- Reject does not loop back for edits/retry — it just records the outcome.
- SQLite storage resets on Render free-tier redeploys (no persistent disk).
