"""Quality scanning tools: Pylint, Radon complexity, and an AST anti-pattern pass."""
import ast
import json
import subprocess
import tempfile
from pathlib import Path

# Cyclomatic complexity score above which Radon results are surfaced as findings.
COMPLEXITY_THRESHOLD = 10


def run_pylint(file_path: Path) -> list[dict]:
    proc = subprocess.run(
        ["pylint", "--output-format=json", str(file_path)],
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
    for issue in report:
        findings.append(
            {
                "tool": "pylint",
                "file": file_path.name,
                "line": issue.get("line", 0),
                "severity": issue.get("type", "convention"),
                "rule": issue.get("symbol", ""),
                "message": issue.get("message", ""),
            }
        )
    return findings


def run_radon_complexity(file_path: Path) -> list[dict]:
    proc = subprocess.run(
        ["radon", "cc", "-j", str(file_path)],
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
    for block in report.get(str(file_path), []):
        complexity = block.get("complexity", 0)
        if complexity > COMPLEXITY_THRESHOLD:
            findings.append(
                {
                    "tool": "radon",
                    "file": file_path.name,
                    "line": block.get("lineno", 0),
                    "severity": "medium" if complexity <= 20 else "high",
                    "rule": "high-cyclomatic-complexity",
                    "message": f"{block.get('name')} has cyclomatic complexity {complexity} "
                    f"(threshold {COMPLEXITY_THRESHOLD})",
                }
            )
    return findings


class _AntiPatternVisitor(ast.NodeVisitor):
    def __init__(self):
        self.findings: list[dict] = []

    def visit_ExceptHandler(self, node: ast.ExceptHandler):
        if node.type is None:
            self.findings.append(("bare-except", node.lineno, "Bare 'except:' swallows all exceptions"))
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef):
        for default in node.args.defaults:
            if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                self.findings.append(
                    ("mutable-default-arg", node.lineno, f"Mutable default argument in '{node.name}'")
                )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call):
        if isinstance(node.func, ast.Name) and node.func.id in ("eval", "exec"):
            self.findings.append(("dangerous-builtin", node.lineno, f"Use of '{node.func.id}()' is dangerous"))
        self.generic_visit(node)


def run_ast_anti_patterns(filename: str, content: str) -> list[dict]:
    try:
        tree = ast.parse(content, filename=filename)
    except SyntaxError:
        return []
    visitor = _AntiPatternVisitor()
    visitor.visit(tree)
    return [
        {
            "tool": "ast",
            "file": filename,
            "line": line,
            "severity": "medium",
            "rule": rule,
            "message": message,
        }
        for rule, line, message in visitor.findings
    ]


_TMP_ROOT = Path(__file__).resolve().parent.parent / ".scan_tmp"


def scan_file_contents(filename: str, content: str) -> list[dict]:
    """Run pylint/radon/ast against in-memory Python file content.

    The temp dir is created under the project root rather than the OS temp dir
    to avoid cross-drive path issues on Windows (see tools/security_tools.py).
    """
    if not filename.endswith(".py"):
        return []
    findings = run_ast_anti_patterns(filename, content)
    _TMP_ROOT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=_TMP_ROOT) as tmpdir:
        tmp_path = Path(tmpdir) / Path(filename).name
        tmp_path.write_text(content, encoding="utf-8")
        findings.extend(run_pylint(tmp_path))
        findings.extend(run_radon_complexity(tmp_path))
        for f in findings:
            f["file"] = filename
    return findings
