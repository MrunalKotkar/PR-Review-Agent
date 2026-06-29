"""Quality agent: runs Pylint, Radon complexity, and AST anti-pattern checks."""
from memory.state import PRReviewState
from tools.quality_tools import scan_file_contents


def run_quality_agent(state: PRReviewState) -> dict:
    file_contents = state.get("file_contents", {})
    findings = []
    for filename, content in file_contents.items():
        findings.extend(scan_file_contents(filename, content))
    return {"quality_findings": findings}
