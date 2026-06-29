"""Thin wrapper over the GitHub REST API: fetch PR diffs/files and post reviews."""
import hashlib
import hmac
import os

import requests

GITHUB_API = "https://api.github.com"


def _headers(accept: str = "application/vnd.github+json") -> dict:
    token = os.environ["GITHUB_TOKEN"]
    return {
        "Authorization": f"Bearer {token}",
        "Accept": accept,
        "X-GitHub-Api-Version": "2022-11-28",
    }


def get_pr_info(repo: str, pr_number: int) -> dict:
    url = f"{GITHUB_API}/repos/{repo}/pulls/{pr_number}"
    resp = requests.get(url, headers=_headers(), timeout=30)
    resp.raise_for_status()
    return resp.json()


def get_pr_diff(repo: str, pr_number: int) -> str:
    """Raw unified diff text for the whole PR."""
    url = f"{GITHUB_API}/repos/{repo}/pulls/{pr_number}"
    resp = requests.get(url, headers=_headers("application/vnd.github.v3.diff"), timeout=30)
    resp.raise_for_status()
    return resp.text


def list_changed_files(repo: str, pr_number: int) -> list[dict]:
    """List of changed files: filename, status, additions, deletions, patch."""
    url = f"{GITHUB_API}/repos/{repo}/pulls/{pr_number}/files"
    files: list[dict] = []
    page = 1
    while True:
        resp = requests.get(
            url, headers=_headers(), params={"per_page": 100, "page": page}, timeout=30
        )
        resp.raise_for_status()
        batch = resp.json()
        files.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return files


def fetch_file_content(repo: str, path: str, ref: str) -> str:
    """Fetch a file's raw text content at a given ref (commit sha/branch)."""
    url = f"https://raw.githubusercontent.com/{repo}/{ref}/{path}"
    resp = requests.get(url, headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"}, timeout=30)
    resp.raise_for_status()
    return resp.text


def post_review_comment(
    repo: str,
    pr_number: int,
    summary_body: str,
    inline_comments: list[dict] | None = None,
    event: str = "COMMENT",
) -> dict:
    """Post a PR review. inline_comments: [{path, line, body}, ...]."""
    url = f"{GITHUB_API}/repos/{repo}/pulls/{pr_number}/reviews"
    payload = {"body": summary_body, "event": event}
    if inline_comments:
        payload["comments"] = [
            {"path": c["path"], "line": c["line"], "body": c["body"], "side": "RIGHT"}
            for c in inline_comments
        ]
    resp = requests.post(url, headers=_headers(), json=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()


def verify_webhook_signature(payload_body: bytes, signature_header: str | None, secret: str) -> bool:
    """Verify GitHub's X-Hub-Signature-256 HMAC over the raw request body."""
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), payload_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(f"sha256={expected}", signature_header)
