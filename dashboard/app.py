"""Streamlit dashboard: review history, severity trends, agent outputs."""
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

load_dotenv()

from storage.db import fetch_all_reviews  # noqa: E402

st.set_page_config(page_title="PR Review Agent Dashboard", layout="wide")
st.title("Multi-Agent PR Review Dashboard")

reviews = fetch_all_reviews()

if not reviews:
    st.info("No reviews recorded yet. Open a PR on the sandbox repo to generate one.")
    st.stop()

df = pd.DataFrame(reviews)
df["created_at"] = pd.to_datetime(df["created_at"])

col1, col2, col3 = st.columns(3)
col1.metric("Total reviews", len(df))
col2.metric("Approved", int((df["approval_status"] == "approved").sum()))
col3.metric("Avg severity score", round(df["severity_score"].mean(), 1))

st.subheader("Severity over time")
st.line_chart(df.sort_values("created_at").set_index("created_at")["severity_score"])

st.subheader("Review history")
st.dataframe(
    df[
        [
            "created_at",
            "repo",
            "pr_number",
            "severity_label",
            "severity_score",
            "security_finding_count",
            "quality_finding_count",
            "approval_status",
        ]
    ],
    use_container_width=True,
)

st.subheader("PR summaries")
for row in reviews:
    with st.expander(f"{row['repo']} #{row['pr_number']} — {row['severity_label'].upper()}"):
        st.write(row["summary"] or "(no summary)")
        st.caption(
            f"Security findings: {row['security_finding_count']} · "
            f"Quality findings: {row['quality_finding_count']} · "
            f"Status: {row['approval_status']}"
        )
