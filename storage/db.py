"""SQLite-backed metrics store, read by the Streamlit dashboard."""
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from memory.state import PRReviewState


def _db_path() -> str:
    path = os.environ.get("METRICS_DB_PATH", "storage/metrics.db")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    return path


def init_db() -> None:
    conn = sqlite3.connect(_db_path())
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            repo TEXT NOT NULL,
            pr_number INTEGER NOT NULL,
            severity_score INTEGER,
            severity_label TEXT,
            security_finding_count INTEGER,
            quality_finding_count INTEGER,
            approval_status TEXT,
            summary TEXT,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


def record_review(state: PRReviewState) -> None:
    init_db()
    conn = sqlite3.connect(_db_path())
    conn.execute(
        """
        INSERT INTO reviews (
            repo, pr_number, severity_score, severity_label,
            security_finding_count, quality_finding_count,
            approval_status, summary, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            state["repo"],
            state["pr_number"],
            state.get("severity_score", 0),
            state.get("severity_label", "low"),
            len(state.get("security_findings", [])),
            len(state.get("quality_findings", [])),
            state.get("approval_status", "pending"),
            state.get("summary", ""),
            datetime.now(timezone.utc).isoformat(),
        ),
    )
    conn.commit()
    conn.close()


def fetch_all_reviews() -> list[dict]:
    init_db()
    conn = sqlite3.connect(_db_path())
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM reviews ORDER BY created_at DESC").fetchall()
    conn.close()
    return [dict(row) for row in rows]
