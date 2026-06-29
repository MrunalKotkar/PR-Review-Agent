"""Sends the human-in-the-loop approval email with approve/reject links."""
import os
import smtplib
import urllib.parse
from email.mime.text import MIMEText

from memory.state import PRReviewState


def _build_links(thread_id: str) -> tuple[str, str]:
    base = os.environ.get("APP_BASE_URL", "http://localhost:8000").rstrip("/")
    # keep "/" literal (route uses a path converter); escape "#" so it isn't read as a URL fragment
    encoded = urllib.parse.quote(thread_id, safe="/")
    return f"{base}/approve/{encoded}", f"{base}/reject/{encoded}"


def send_approval_email(state: PRReviewState) -> None:
    approve_url, reject_url = _build_links(state["thread_id"])

    body = (
        f"PR #{state['pr_number']} in {state['repo']} is ready for review.\n\n"
        f"Severity: {state.get('severity_label', 'unknown').upper()} "
        f"({state.get('severity_score', 0)}/100)\n\n"
        f"Summary:\n{state.get('summary', '(no summary)')}\n\n"
        f"Approve and post review: {approve_url}\n"
        f"Reject (do not post): {reject_url}\n"
    )

    msg = MIMEText(body)
    msg["Subject"] = f"[PR Review] {state['repo']} #{state['pr_number']} — {state.get('severity_label', '?').upper()}"
    msg["From"] = os.environ["SMTP_USER"]
    msg["To"] = os.environ.get("NOTIFY_EMAIL_TO", os.environ["SMTP_USER"])

    with smtplib.SMTP(os.environ.get("SMTP_HOST", "smtp.gmail.com"), int(os.environ.get("SMTP_PORT", 587))) as server:
        server.starttls()
        server.login(os.environ["SMTP_USER"], os.environ["SMTP_APP_PASSWORD"])
        server.send_message(msg)
