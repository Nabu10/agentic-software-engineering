"""Orchestrator tests: dependency graph, ambiguity, retries, approval gate,
rollback, audit log, and the FastAPI endpoints. Run: pytest -q (from agent-orchestrator/)."""
import shutil
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import engine as engine_mod
from agents import planning, requirement
from engine import Store, WorkflowEngine

PROJECT = Path(__file__).resolve().parent.parent.parent
REAL_SOURCE = PROJECT / "url-shortener"


def wait_for(fn, timeout=60, interval=0.5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        got = fn()
        if got:
            return got
        time.sleep(interval)
    raise AssertionError(f"condition not met within {timeout}s")


# Exact agent-added controller blocks (kept in sync with agents/coding.py).
PURGE_BLOCK = '''    @DeleteMapping("/api/urls/expired")
    public java.util.Map<String, Object> purgeExpired() {
        return java.util.Map.of("purged", service.purgeExpired());
    }

'''
SUMMARY_BLOCK = '''    @GetMapping("/api/urls/{code}/analytics/summary")
    public java.util.Map<String, Object> analyticsSummary(@PathVariable String code) {
        return service.analyticsSummary(code);
    }

'''


def _strip_agent_changes(source: Path):
    """Revert agent-added changes in the tmp copy so gate tests start from
    the pre-agent baseline (live demo merges have already landed them in the
    real tree). The service-level changes stay: the coding agent must report
    them as 'already applied' and still add the missing pieces."""
    ctrl = source / "src/main/java/com/niebex/urlshortener/controller/UrlController.java"
    text = ctrl.read_text()
    for block in (PURGE_BLOCK, SUMMARY_BLOCK):
        assert block in text, f"strip block missing: {block[:60]}"
        text = text.replace(block, "")
    ctrl.write_text(text)
    for name in ("ExpirationDefaultsTest.java", "AnalyticsSummaryTest.java"):
        p = source / "src/test/java/com/niebex/urlshortener" / name
        if p.exists():
            p.unlink()


@pytest.fixture()
def tmp_engine(tmp_path, monkeypatch):
    monkeypatch.setenv("ORCHESTRATOR_TEST_COMMAND", "true")  # stub the Java test run
    monkeypatch.setattr(engine_mod, "WORKSPACE_BASE", tmp_path / "workspaces")
    source = tmp_path / "url-shortener"
    shutil.copytree(REAL_SOURCE, source, ignore=shutil.ignore_patterns("target", ".git"))
    _strip_agent_changes(source)
    store = Store(db_path=tmp_path / "test.db")
    return WorkflowEngine(store=store, source_dir=source), source, tmp_path


def _controller(source: Path) -> str:
    return (source / "src/main/java/com/niebex/urlshortener/controller/UrlController.java").read_text()


# --- dependency graph ----------------------------------------------------
def test_levels_topological_and_parallel():
    tasks = planning.build_tasks("brownfield")
    lv = planning.levels(tasks)
    flat = [t for level in lv for t in level]
    assert sorted(flat) == sorted(t["id"] for t in tasks)
    pos = {t: i for i, level in enumerate(lv) for t in level}
    for t in tasks:
        for dep in t["depends_on"]:
            assert pos[dep] < pos[t["id"]]
    # db-changes and api-implementation share the same level (parallelisable)
    assert "db-changes" in lv[1] and "api-implementation" in lv[1]


def test_levels_rejects_cycle():
    bad = [{"id": "a", "depends_on": ["b"]}, {"id": "b", "depends_on": ["a"]}]
    with pytest.raises(ValueError, match="cycle"):
        planning.levels(bad)


# --- ambiguity ------------------------------------------------------------
def test_ambiguous_expiration_detected():
    out = requirement.run({"requirement": "URLs should automatically expire."})
    assert out["ambiguous"] is True
    assert any("default expiration" in q for q in out["clarification_questions"])


def test_expiration_with_period_is_not_ambiguous():
    out = requirement.run({"requirement": "URLs should automatically expire after 30 days."})
    assert out["ambiguous"] is False


def test_add_expiration_support_proceeds_with_documented_default():
    out = requirement.run({"requirement": "Add URL expiration support to the existing application."})
    assert out["ambiguous"] is False
    assert any("30 days" in a for a in out["assumptions"])


# --- retry bound ----------------------------------------------------------
def test_retry_bound_is_three(tmp_engine, monkeypatch):
    eng, _, _ = tmp_engine
    monkeypatch.setenv("ORCHESTRATOR_TEST_COMMAND", "false")  # always fail
    task = {"id": "unit-tests", "name": "t", "agent": "testing",
            "depends_on": [], "status": "pending", "attempts": 0}
    ctx = {"workflow_id": "x", "requirement": "r", "scenario": "brownfield",
           "source_dir": str(REAL_SOURCE), "workspace": str(tmp_engine[2] / "ws")}
    eng._run_task("x", ctx, task)
    assert task["attempts"] == 3
    assert task["status"] == "failed"


# --- end-to-end: approval gate + merge ------------------------------------
def test_approval_gate_blocks_merge_until_approved(tmp_engine):
    eng, source, tmp_path = tmp_engine
    assert "purgeExpired" not in _controller(source)
    wf = eng.create("Add URL expiration support to the existing application.")
    wf_id = wf["id"]
    wf = wait_for(lambda: (w := eng.get(wf_id)) and w["status"] == "AWAITING_APPROVAL" and w or None)
    # Gate holds: source tree untouched while awaiting approval.
    assert "purgeExpired" not in _controller(source)
    approved = eng.approve(wf_id)
    assert approved["status"] == "MERGED"
    assert "purgeExpired" in _controller(source)
    assert any("UrlController.java" in f for f in approved["result"]["merged_files"])
    assert (tmp_path / "workspaces" / wf_id / "url-shortener" / "pom.xml").exists()


def test_reject_rolls_back(tmp_engine):
    eng, source, tmp_path = tmp_engine
    wf = eng.create("Add URL expiration support to the existing application.")
    wf_id = wf["id"]
    wait_for(lambda: (w := eng.get(wf_id)) and w["status"] == "AWAITING_APPROVAL" and w or None)
    ws = tmp_path / "workspaces" / wf_id
    assert ws.exists()
    rejected = eng.reject(wf_id, "not what I asked for")
    assert rejected["status"] == "ROLLED_BACK"
    assert not ws.exists()
    assert "purgeExpired" not in _controller(source)


def test_audit_log_complete(tmp_engine):
    eng, _, _ = tmp_engine
    wf = eng.create("Add URL expiration support to the existing application.")
    wf_id = wf["id"]
    done = wait_for(lambda: (w := eng.get(wf_id)) and w["status"] == "AWAITING_APPROVAL" and w or None)
    agents = [a["agent"] for a in done["audit_log"]]
    for expected in ("orchestrator", "requirement", "planning", "coding", "testing", "review", "documentation"):
        assert expected in agents, f"missing audit entries for {expected}"
    actions = [a["action"] for a in done["audit_log"]]
    assert "workflow_created" in actions and "awaiting_approval" in actions


def test_ambiguous_workflow_pauses_then_resumes(tmp_engine):
    eng, _, _ = tmp_engine
    wf = eng.create("URLs should automatically expire.")
    wf_id = wf["id"]
    paused = wait_for(lambda: (w := eng.get(wf_id)) and w["status"] == "NEEDS_CLARIFICATION" and w or None)
    assert paused["clarification_questions"]
    eng.clarify(wf_id, {"default_expiration": "30 days", "customizable": True})
    done = wait_for(lambda: (w := eng.get(wf_id)) and w["status"] == "AWAITING_APPROVAL" and w or None)
    assert done["status"] == "AWAITING_APPROVAL"


# --- API ------------------------------------------------------------------
def test_api_create_and_clarify_flow(tmp_engine, monkeypatch):
    import main as app_main
    from fastapi.testclient import TestClient
    eng, _, _ = tmp_engine
    monkeypatch.setattr(app_main, "engine", eng)
    client = TestClient(app_main.app)
    assert client.get("/health").json()["status"] == "ok"
    r = client.post("/api/workflows", json={"scenario": "ambiguous"})
    assert r.status_code == 201
    wf_id = r.json()["id"]
    wait_for(lambda: (w := eng.get(wf_id)) and w["status"] == "NEEDS_CLARIFICATION" and w or None)
    r = client.post(f"/api/workflows/{wf_id}/clarify",
                    json={"answers": {"default_expiration": "30 days", "customizable": True}})
    assert r.status_code == 200
    wait_for(lambda: (w := eng.get(wf_id)) and w["status"] == "AWAITING_APPROVAL" and w or None)
    r = client.post(f"/api/workflows/{wf_id}/reject", json={"reason": "demo reject"})
    assert r.status_code == 200 and r.json()["status"] == "ROLLED_BACK"
    assert client.post(f"/api/workflows/{wf_id}/approve").status_code == 409
