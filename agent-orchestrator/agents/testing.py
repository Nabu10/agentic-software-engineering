"""Testing Agent: runs the real Java test suite in the isolated workspace and
analyses failures. The command is overridable (ORCHESTRATOR_TEST_COMMAND)
so the demo and the pytest suite can stub it; by default it runs Maven."""
import os
import shutil
import subprocess
from pathlib import Path

MAX_ATTEMPTS = 3  # initial run + 2 bounded retries

def _find_maven() -> str | None:
    """Locate mvn: PATH, MAVEN_BIN, then this sandbox's known install."""
    for cand in (os.environ.get("MAVEN_BIN"), shutil.which("mvn"),
                 str(Path.home() / "workspace" / ".tools" / "apache-maven-3.9.9" / "bin" / "mvn")):
        if cand and Path(cand).exists():
            return cand
    return None

def _test_env() -> dict:
    """Ensure the Maven subprocess can find Java (sandbox JDK fallback)."""
    env = dict(os.environ)
    jdk = Path.home() / "workspace" / ".tools" / "jdk-17.0.11+9"
    if (jdk / "bin" / "java").exists():
        env.setdefault("JAVA_HOME", str(jdk))
        env["PATH"] = f"{jdk / 'bin'}:{env.get('PATH', '')}"
    return env

def default_command() -> list[str]:
    if os.environ.get("ORCHESTRATOR_TEST_COMMAND"):
        return os.environ["ORCHESTRATOR_TEST_COMMAND"].split()
    mvn = _find_maven()
    if mvn is None:
        return ["mvn", "-o", "test"]  # will surface as "not found" with guidance
    m2 = Path.home() / ".m2" / "repository"
    return [mvn, "-o", f"-Dmaven.repo.local={m2}", "test"]

def run(ctx: dict, command: list[str] | None = None) -> dict:
    cmd = command or default_command()
    cwd = Path(ctx["workspace"]) / "url-shortener"
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=300, env=_test_env())
    except subprocess.TimeoutExpired:
        return {"agent": "testing", "passed": False, "failed": True,
                "note": "test run timed out after 300s (bounded retry applies)"}
    except FileNotFoundError:
        return {"agent": "testing", "passed": False, "failed": True,
                "note": f"test runner not found: {cmd[0]} — install Maven or set ORCHESTRATOR_TEST_COMMAND"}
    tail = (proc.stdout + proc.stderr)[-3000:]
    import re
    # Surefire prints one line per test class plus a final overall line in the
    # Results section; the LAST match is the overall total.
    matches = re.findall(r"Tests run: (\d+), Failures: (\d+), Errors: (\d+), Skipped: (\d+)", tail)
    summary = f"Tests run: {matches[-1][0]}, Failures: {matches[-1][1]}, Errors: {matches[-1][2]}, Skipped: {matches[-1][3]}" if matches else "no surefire summary found"
    passed = proc.returncode == 0
    analysis = ""
    if not passed:
        fails = re.findall(r"\[ERROR\].{0,160}", tail)
        analysis = "Failure analysis: " + ("; ".join(fails[:3]) if fails else "see test output tail")
    return {"agent": "testing", "passed": passed, "failed": not passed,
            "summary": summary, "note": analysis or "all tests passed",
            "output_tail": tail[-1200:]}
