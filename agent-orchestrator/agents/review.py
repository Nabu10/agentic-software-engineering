"""Review Agent: static safety/quality gate over the workspace diff.
Blocks: secrets/credentials, destructive operations, changes outside the
allow-listed source tree, missing tests for new endpoints."""
import re
from pathlib import Path

SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|password|secret|private[_-]?key)\s*[:=]\s*['\"][^'\"]{4,}"),
    re.compile(r"(?i)AKIA[0-9A-Z]{16}"),  # AWS access key shape
    re.compile(r"(?i)sk-[A-Za-z0-9]{16,}"),  # OpenAI-style key shape
]
DESTRUCTIVE = [
    re.compile(r"\brm\s+-rf\b"), re.compile(r"(?i)DROP\s+TABLE"), re.compile(r"\bdeleteAll\s*\("),
    re.compile(r"(?i)System\.exit\s*\("),
]
ALLOWED_PREFIXES = ("src/main/java", "src/main/resources", "src/test/java")

def run(ctx: dict) -> dict:
    ws = Path(ctx["workspace"]) / "url-shortener"
    base = Path(ctx["source_dir"])
    findings = []
    changed = []
    for path in sorted(ws.rglob("*")):
        if not path.is_file() or "target" in path.parts:
            continue
        rel = path.relative_to(ws)
        orig = base / rel
        if not orig.exists() or orig.read_bytes() != path.read_bytes():
            changed.append(str(rel))
            if not str(rel).startswith(ALLOWED_PREFIXES):
                findings.append(f"change outside allow-listed tree: {rel}")
            text = path.read_text(errors="ignore")
            for pat in SECRET_PATTERNS:
                if pat.search(text):
                    findings.append(f"possible secret in {rel}")
            for pat in DESTRUCTIVE:
                if pat.search(text):
                    findings.append(f"destructive pattern in {rel}: {pat.pattern}")
    has_test = any("Test.java" in c for c in changed)
    if changed and not has_test:
        findings.append("no test file changed/added with this change")
    return {"agent": "review", "passed": not findings, "failed": bool(findings),
            "changed_files": changed, "findings": findings,
            "note": "review passed" if not findings else f"{len(findings)} finding(s)"}
