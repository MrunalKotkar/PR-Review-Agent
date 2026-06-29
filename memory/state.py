"""Shared LangGraph state schema for a single PR review run."""
from typing import Literal, TypedDict


class Finding(TypedDict):
    tool: str
    file: str
    line: int
    severity: str
    rule: str
    message: str


class PRReviewState(TypedDict, total=False):
    # identity
    repo: str
    pr_number: int
    thread_id: str

    # orchestrator output
    diff: str
    changed_files: list[str]
    file_contents: dict[str, str]

    # specialist outputs
    security_findings: list[Finding]
    quality_findings: list[Finding]
    summary: str

    # aggregator output
    severity_score: int
    severity_label: Literal["low", "medium", "high", "critical"]

    # HITL
    approval_status: Literal["pending", "approved", "rejected"]
    reviewer_edits: str | None
