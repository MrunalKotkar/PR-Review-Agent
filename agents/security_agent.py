"""Security agent: runs Bandit + detect-secrets over every changed file."""
from memory.state import PRReviewState
from tools.security_tools import scan_file_contents


def run_security_agent(state: PRReviewState) -> dict:
    file_contents = state.get("file_contents", {})
    findings = []
    for filename, content in file_contents.items():
        findings.extend(scan_file_contents(filename, content))
    return {"security_findings": findings}
