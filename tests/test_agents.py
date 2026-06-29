import hashlib
import hmac
from pathlib import Path

from graph.workflow import _aggregate
from tools import quality_tools, security_tools
from tools.github_tools import verify_webhook_signature

FIXTURE_PATH = Path(__file__).resolve().parent.parent / "fixtures" / "vulnerable_sample.py"
FIXTURE_CONTENT = FIXTURE_PATH.read_text()


def test_security_tools_detect_secret_and_eval():
    findings = security_tools.scan_file_contents("vulnerable_sample.py", FIXTURE_CONTENT)
    tools_hit = {f["tool"] for f in findings}
    assert "detect-secrets" in tools_hit
    assert "bandit" in tools_hit
    bandit_rules = {f["rule"] for f in findings if f["tool"] == "bandit"}
    assert any(rule.startswith("B") for rule in bandit_rules)


def test_quality_tools_ast_anti_patterns():
    findings = quality_tools.run_ast_anti_patterns("vulnerable_sample.py", FIXTURE_CONTENT)
    rules = {f["rule"] for f in findings}
    assert "bare-except" in rules
    assert "mutable-default-arg" in rules
    assert "dangerous-builtin" in rules


def test_quality_tools_scan_file_contents_skips_non_python():
    assert quality_tools.scan_file_contents("readme.md", "# hello") == []


def test_aggregate_severity_scoring():
    state = {
        "security_findings": [{"severity": "critical"}],
        "quality_findings": [{"severity": "low"}, {"severity": "medium"}],
    }
    result = _aggregate(state)
    assert result["severity_score"] == 25 + 1 + 4
    assert result["severity_label"] == "high"


def test_aggregate_no_findings_is_low_severity():
    result = _aggregate({})
    assert result["severity_score"] == 0
    assert result["severity_label"] == "low"


def test_verify_webhook_signature_accepts_valid_signature():
    secret = "topsecret"
    body = b'{"action": "opened"}'
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    header = f"sha256={digest}"
    assert verify_webhook_signature(body, header, secret) is True


def test_verify_webhook_signature_rejects_bad_signature():
    assert verify_webhook_signature(b"{}", "sha256=deadbeef", "topsecret") is False
    assert verify_webhook_signature(b"{}", None, "topsecret") is False
