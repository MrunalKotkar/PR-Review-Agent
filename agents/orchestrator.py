"""The Orchestrator: fetches the PR diff and changed-file contents, seeds shared state."""
from memory.state import PRReviewState
from tools.github_tools import fetch_file_content, get_pr_diff, get_pr_info, list_changed_files


def run_orchestrator(state: PRReviewState) -> dict:
    repo = state["repo"]
    pr_number = state["pr_number"]

    pr_info = get_pr_info(repo, pr_number)
    head_sha = pr_info["head"]["sha"]

    diff = get_pr_diff(repo, pr_number)
    changed = list_changed_files(repo, pr_number)
    changed_files = [f["filename"] for f in changed if f["status"] != "removed"]

    file_contents = {}
    for filename in changed_files:
        try:
            file_contents[filename] = fetch_file_content(repo, filename, head_sha)
        except Exception:
            # binary file, or fetch failed - skip, specialists just won't see it
            continue

    return {
        "diff": diff,
        "changed_files": changed_files,
        "file_contents": file_contents,
        "approval_status": "pending",
    }
