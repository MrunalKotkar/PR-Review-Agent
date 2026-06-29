"""LangGraph state graph: orchestrator -> {security, quality, summarizer} -> aggregator
-> hitl_gate (interrupt) -> post_review | rejected.
"""
import os
import sqlite3
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from agents.orchestrator import run_orchestrator
from agents.quality_agent import run_quality_agent
from agents.security_agent import run_security_agent
from agents.summarizer_agent import run_summarizer_agent
from hitl.approval import send_approval_email
from memory.state import PRReviewState
from storage.db import record_review
from tools.github_tools import post_review_comment

SEVERITY_WEIGHTS = {"critical": 25, "high": 10, "medium": 4, "low": 1}


def _aggregate(state: PRReviewState) -> dict:
    findings = state.get("security_findings", []) + state.get("quality_findings", [])
    score = sum(SEVERITY_WEIGHTS.get(f.get("severity", "low").lower(), 1) for f in findings)
    score = min(score, 100)
    if score >= 50:
        label = "critical"
    elif score >= 25:
        label = "high"
    elif score >= 10:
        label = "medium"
    else:
        label = "low"
    return {"severity_score": score, "severity_label": label}


def _hitl_gate(state: PRReviewState) -> dict:
    send_approval_email(state)
    decision = interrupt(
        {
            "repo": state["repo"],
            "pr_number": state["pr_number"],
            "severity_label": state["severity_label"],
            "severity_score": state["severity_score"],
            "summary": state.get("summary", ""),
        }
    )
    return {"approval_status": decision.get("decision", "rejected")}


def _route_after_hitl(state: PRReviewState) -> str:
    return "post_review" if state.get("approval_status") == "approved" else "rejected"


def _post_review(state: PRReviewState) -> dict:
    findings = state.get("security_findings", []) + state.get("quality_findings", [])
    inline_comments = [
        {"path": f["file"], "line": f["line"], "body": f"**[{f['tool']}/{f['rule']}]** {f['message']}"}
        for f in findings
        if f.get("line")
    ]
    body = (
        f"### Automated PR Review — severity: **{state['severity_label'].upper()}** "
        f"({state['severity_score']}/100)\n\n{state.get('summary', '')}"
    )
    post_review_comment(state["repo"], state["pr_number"], body, inline_comments)
    record_review(state)
    return {}


def _rejected(state: PRReviewState) -> dict:
    record_review(state)
    return {}


_checkpointer: SqliteSaver | None = None


def get_checkpointer() -> SqliteSaver:
    """Persistent (non-context-manager) SQLite checkpointer, kept open for the app's lifetime
    so a paused run can be resumed from a later, unrelated HTTP request."""
    global _checkpointer
    if _checkpointer is None:
        db_path = os.environ.get("CHECKPOINT_DB_PATH", "storage/checkpoints.db")
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path, check_same_thread=False)
        _checkpointer = SqliteSaver(conn)
    return _checkpointer


def build_graph():
    graph = StateGraph(PRReviewState)
    graph.add_node("orchestrator", run_orchestrator)
    graph.add_node("security", run_security_agent)
    graph.add_node("quality", run_quality_agent)
    graph.add_node("summarizer", run_summarizer_agent)
    graph.add_node("aggregator", _aggregate)
    graph.add_node("hitl_gate", _hitl_gate)
    graph.add_node("post_review", _post_review)
    graph.add_node("rejected", _rejected)

    graph.add_edge(START, "orchestrator")
    graph.add_edge("orchestrator", "security")
    graph.add_edge("orchestrator", "quality")
    graph.add_edge("orchestrator", "summarizer")
    graph.add_edge("security", "aggregator")
    graph.add_edge("quality", "aggregator")
    graph.add_edge("summarizer", "aggregator")
    graph.add_edge("aggregator", "hitl_gate")
    graph.add_conditional_edges(
        "hitl_gate", _route_after_hitl, {"post_review": "post_review", "rejected": "rejected"}
    )
    graph.add_edge("post_review", END)
    graph.add_edge("rejected", END)

    return graph.compile(checkpointer=get_checkpointer())
