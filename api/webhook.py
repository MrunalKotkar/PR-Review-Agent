"""FastAPI app: receives GitHub PR webhooks and exposes approve/reject resume links."""
import logging
import os

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse

load_dotenv()

from langgraph.types import Command  # noqa: E402

from graph.workflow import build_graph  # noqa: E402
from storage.db import init_db  # noqa: E402
from tools.github_tools import verify_webhook_signature  # noqa: E402

logger = logging.getLogger("pr_review_agent")

app = FastAPI(title="PR Review Agent")
_graph = build_graph()


@app.on_event("startup")
def _startup() -> None:
    init_db()


def _thread_id(repo: str, pr_number: int) -> str:
    return f"{repo}#{pr_number}"


def _run_graph(repo: str, pr_number: int) -> None:
    thread_id = _thread_id(repo, pr_number)
    config = {"configurable": {"thread_id": thread_id}}
    initial_state = {"repo": repo, "pr_number": pr_number, "thread_id": thread_id}
    try:
        _graph.invoke(initial_state, config=config)
    except Exception:
        logger.exception("Graph run failed for %s", thread_id)


@app.post("/webhook/github")
async def github_webhook(request: Request, background_tasks: BackgroundTasks) -> dict:
    body = await request.body()
    secret = os.environ.get("GITHUB_WEBHOOK_SECRET", "")
    signature = request.headers.get("X-Hub-Signature-256")
    if not verify_webhook_signature(body, signature, secret):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    if request.headers.get("X-GitHub-Event") != "pull_request":
        return {"status": "ignored", "reason": "not a pull_request event"}

    payload = await request.json()
    action = payload.get("action")
    if action not in ("opened", "synchronize", "reopened"):
        return {"status": "ignored", "reason": f"action '{action}' not handled"}

    repo = payload["repository"]["full_name"]
    pr_number = payload["pull_request"]["number"]

    background_tasks.add_task(_run_graph, repo, pr_number)
    return {"status": "accepted", "repo": repo, "pr_number": pr_number}


def _resolve_decision(thread_id: str, decision: str) -> HTMLResponse:
    config = {"configurable": {"thread_id": thread_id}}
    try:
        _graph.invoke(Command(resume={"decision": decision}), config=config)
    except Exception:
        logger.exception("Failed to resume thread %s with decision %s", thread_id, decision)
        raise HTTPException(status_code=500, detail="Failed to resume review") from None
    return HTMLResponse(f"<html><body><h1>PR review {decision}.</h1></body></html>")


@app.get("/approve/{thread_id:path}")
def approve(thread_id: str) -> HTMLResponse:
    return _resolve_decision(thread_id, "approved")


@app.get("/reject/{thread_id:path}")
def reject(thread_id: str) -> HTMLResponse:
    return _resolve_decision(thread_id, "rejected")


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}
