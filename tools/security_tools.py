"""Security scanning tools: Bandit (vuln patterns) and detect-secrets (hardcoded secrets)."""
import json
import subprocess
import tempfile
from pathlib import Path


def run_bandit(file_path: Path) -> list[dict]:
    """Run Bandit on a single Python file, return structured findings."""
    proc = subprocess.run(
        ["bandit", "-f", "json", "-q", str(file_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if not proc.stdout:
        return []
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return []
    findings = []
    for issue in report.get("results", []):
        findings.append(
            {
                "tool": "bandit",
                "file": file_path.name,
                "line": issue.get("line_number", 0),
                "severity": issue.get("issue_severity", "UNDEFINED").lower(),
                "rule": issue.get("test_id", ""),
                "message": issue.get("issue_text", ""),
            }
        )
    return findings


def run_detect_secrets(file_path: Path) -> list[dict]:
    """Run detect-secrets scan on a single file, return structured findings."""
    proc = subprocess.run(
        ["detect-secrets", "scan", str(file_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if not proc.stdout:
        return []
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return []
    findings = []
    for path_key, secrets in report.get("results", {}).items():
        for secret in secrets:
            findings.append(
                {
                    "tool": "detect-secrets",
                    "file": file_path.name,
                    "line": secret.get("line_number", 0),
                    "severity": "high",
                    "rule": secret.get("type", "secret"),
                    "message": f"Possible hardcoded secret: {secret.get('type', 'unknown type')}",
                }
            )
    return findings


_TMP_ROOT = Path(__file__).resolve().parent.parent / ".scan_tmp"


def scan_file_contents(filename: str, content: str) -> list[dict]:
    """Run both scanners against in-memory file content (used for PR-changed files).

    The temp dir is created under the project root rather than the OS temp dir:
    detect-secrets silently returns no results when the scanned path and the
    working directory are on different drives (a Windows os.path.relpath quirk).
    """
    _TMP_ROOT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=_TMP_ROOT) as tmpdir:
        tmp_path = Path(tmpdir) / Path(filename).name
        tmp_path.write_text(content, encoding="utf-8")
        findings = []
        if tmp_path.suffix == ".py":
            findings.extend(run_bandit(tmp_path))
        findings.extend(run_detect_secrets(tmp_path))
        for f in findings:
            f["file"] = filename
        return findings
