"""Workflow engine: dependency-graph execution, bounded retries, human
approval gate, rollback, and a complete audit log.

Persistence: SQLite locally (orchestrator.db); if DATABASE_URL points at
Postgres and psycopg is installed, the same schema is used there instead.
The Postgres branch is implemented but has not been exercised against a live
Postgres server in this sandbox (no server available here).
"""
import json
import os
import shutil
import sqlite3
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from agents import architecture, coding, documentation, planning, requirement, review, testing

MAX_ATTEMPTS = 3  # initial try + 2 bounded retries
BASE_DIR = Path(__file__).resolve().parent
SOURCE_DIR = Path(os.environ.get("ORCHESTRATOR_SOURCE_DIR", BASE_DIR.parent / "url-shortener"))
WORKSPACE_BASE = Path(os.environ.get("ORCHESTRATOR_WORKSPACE_DIR", BASE_DIR / "workspaces"))
DB_PATH = Path(os.environ.get("ORCHESTRATOR_DB", BASE_DIR / "orchestrator.db"))

SCENARIOS = {
    "greenfield": "Build a URL shortener with URL creation, redirection, and click analytics.",
    "brownfield": "Add URL expiration support to the existing application.",
    "ambiguous": "URLs should automatically expire.",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    """Workflow + audit-log store (SQLite, or Postgres when configured)."""

    def __init__(self, db_path: Path = DB_PATH):
        self.backend = "sqlite"
        self.db_url = os.environ.get("DATABASE_URL", "")
        self._lock = threading.Lock()
        if self.db_url.startswith(("postgres://", "postgresql://")):
            try:
                import psycopg  # type: ignore
                self._pg = psycopg
                self.backend = "postgres"
            except ImportError:
                pass
        self._conn = None
        if self.backend == "sqlite":
            db_path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
        self._init_schema()

    @property
    def ph(self):
        return "%s" if self.backend == "postgres" else "?"

    def _connect_pg(self):
        return self._pg.connect(self.db_url, autocommit=True)

    def _execute(self, sql, params=(), fetch=False):
        with self._lock:
            if self.backend == "postgres":
                with self._connect_pg() as conn:
                    with conn.cursor() as cur:
                        cur.execute(sql, params)
                        if fetch:
                            cols = [d.name for d in cur.description]
                            return [dict(zip(cols, row)) for row in cur.fetchall()]
                        return None
            else:
                cur = self._conn.execute(sql, params)
                self._conn.commit()
                if fetch:
                    return [dict(r) for r in cur.fetchall()]
                return None

    def _init_schema(self):
        if self.backend == "postgres":
            self._execute("""CREATE TABLE IF NOT EXISTS workflows (
                id TEXT PRIMARY KEY, requirement TEXT NOT NULL, scenario TEXT,
                status TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                tasks_json TEXT DEFAULT '[]', clarification_json TEXT DEFAULT '[]',
                result_json TEXT DEFAULT '{}')""")
            self._execute("""CREATE TABLE IF NOT EXISTS audit_log (
                id SERIAL PRIMARY KEY, workflow_id TEXT NOT NULL, ts TEXT NOT NULL,
                agent TEXT NOT NULL, action TEXT NOT NULL, result TEXT NOT NULL)""")
        else:
            self._execute("""CREATE TABLE IF NOT EXISTS workflows (
                id TEXT PRIMARY KEY, requirement TEXT NOT NULL, scenario TEXT,
                status TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                tasks_json TEXT DEFAULT '[]', clarification_json TEXT DEFAULT '[]',
                result_json TEXT DEFAULT '{}')""")
            self._execute("""CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT, workflow_id TEXT NOT NULL, ts TEXT NOT NULL,
                agent TEXT NOT NULL, action TEXT NOT NULL, result TEXT NOT NULL)""")

    def insert_workflow(self, wf: dict):
        p = self.ph
        self._execute(
            f"INSERT INTO workflows (id, requirement, scenario, status, created_at, updated_at, tasks_json, clarification_json, result_json) "
            f"VALUES ({p},{p},{p},{p},{p},{p},{p},{p},{p})",
            (wf["id"], wf["requirement"], wf["scenario"], wf["status"], wf["created_at"],
             wf["updated_at"], json.dumps(wf.get("tasks", [])),
             json.dumps(wf.get("clarification_questions", [])),
             json.dumps(wf.get("result", {}))))

    def update_workflow(self, wf_id: str, **fields):
        p = self.ph
        sets, params = [], []
        for k, v in fields.items():
            if k in ("tasks", "clarification_questions", "result"):
                k = {"tasks": "tasks_json", "clarification_questions": "clarification_json",
                     "result": "result_json"}[k]
                v = json.dumps(v)
            sets.append(f"{k}={p}")
            params.append(v)
        sets.append(f"updated_at={p}")
        params.append(_now())
        params.append(wf_id)
        self._execute(f"UPDATE workflows SET {', '.join(sets)} WHERE id={p}", tuple(params))

    def get_workflow(self, wf_id: str):
        p = self.ph
        rows = self._execute(f"SELECT * FROM workflows WHERE id={p}", (wf_id,), fetch=True)
        if not rows:
            return None
        row = rows[0]
        return {"id": row["id"], "requirement": row["requirement"], "scenario": row["scenario"],
                "status": row["status"], "created_at": row["created_at"], "updated_at": row["updated_at"],
                "tasks": json.loads(row["tasks_json"] or "[]"),
                "clarification_questions": json.loads(row["clarification_json"] or "[]"),
                "result": json.loads(row["result_json"] or "{}"),
                "audit_log": self.audit_for(wf_id)}

    def list_workflows(self):
        rows = self._execute("SELECT * FROM workflows ORDER BY created_at DESC", fetch=True)
        out = []
        for row in rows:
            out.append({"id": row["id"], "requirement": row["requirement"], "scenario": row["scenario"],
                        "status": row["status"], "created_at": row["created_at"],
                        "updated_at": row["updated_at"],
                        "tasks": json.loads(row["tasks_json"] or "[]"),
                        "clarification_questions": json.loads(row["clarification_json"] or "[]"),
                        "result": json.loads(row["result_json"] or "{}")})
        return out

    def audit(self, wf_id: str, agent: str, action: str, result: str):
        p = self.ph
        self._execute(
            f"INSERT INTO audit_log (workflow_id, ts, agent, action, result) VALUES ({p},{p},{p},{p},{p})",
            (wf_id, _now(), agent, action, result))

    def audit_for(self, wf_id: str):
        p = self.ph
        return self._execute(
            f"SELECT ts, agent, action, result FROM audit_log WHERE workflow_id={p} ORDER BY id",
            (wf_id,), fetch=True)


class WorkflowEngine:
    def __init__(self, store: Store | None = None, source_dir: Path = SOURCE_DIR):
        self.store = store or Store()
        self.source_dir = Path(source_dir)
        self._lock = threading.Lock()
        # Parallel tasks share one workspace: serialise the coding agent so two
        # tasks (db-changes + api-implementation) never edit the same files at once.
        self._coding_lock = threading.Lock()

    # -- public API ------------------------------------------------------
    def create(self, requirement: str, scenario: str | None = None) -> dict:
        wf_id = uuid.uuid4().hex[:12]
        wf = {"id": wf_id, "requirement": requirement.strip(),
              "scenario": scenario or "brownfield", "status": "CREATED",
              "created_at": _now(), "updated_at": _now(),
              "tasks": [], "clarification_questions": [], "result": {}}
        self.store.insert_workflow(wf)
        self.store.audit(wf_id, "orchestrator", "workflow_created", requirement.strip()[:300])
        threading.Thread(target=self._run, args=(wf_id,), daemon=True).start()
        return self.store.get_workflow(wf_id)

    def get(self, wf_id: str):
        return self.store.get_workflow(wf_id)

    def list_workflows(self):
        return self.store.list_workflows()

    def clarify(self, wf_id: str, answers: dict) -> dict | None:
        wf = self.store.get_workflow(wf_id)
        if not wf or wf["status"] != "NEEDS_CLARIFICATION":
            return None
        extra = " Clarification: " + "; ".join(f"{k} = {v}" for k, v in answers.items()) + "."
        self.store.update_workflow(wf_id, requirement=wf["requirement"] + extra,
                                   clarification_questions=[])
        self.store.audit(wf_id, "human", "clarification_provided", json.dumps(answers))
        threading.Thread(target=self._run, args=(wf_id,), daemon=True).start()
        return self.store.get_workflow(wf_id)

    def approve(self, wf_id: str) -> dict | None:
        wf = self.store.get_workflow(wf_id)
        if not wf or wf["status"] != "AWAITING_APPROVAL":
            return None
        merged = self._merge(wf_id)
        self.store.update_workflow(wf_id, status="MERGED",
                                   result={**wf["result"], "merged_files": merged})
        self.store.audit(wf_id, "human", "approved_and_merged",
                         f"merged {len(merged)} file(s): {', '.join(merged)}")
        return self.store.get_workflow(wf_id)

    def reject(self, wf_id: str, reason: str = "") -> dict | None:
        wf = self.store.get_workflow(wf_id)
        if not wf or wf["status"] != "AWAITING_APPROVAL":
            return None
        ws = WORKSPACE_BASE / wf_id
        if ws.exists():
            shutil.rmtree(ws)  # rollback: discard the isolated workspace entirely
        self.store.update_workflow(wf_id, status="ROLLED_BACK",
                                   result={**wf["result"], "reject_reason": reason})
        self.store.audit(wf_id, "human", "rejected_and_rolled_back",
                         reason or "change rejected at approval gate; workspace discarded")
        return self.store.get_workflow(wf_id)

    # -- execution -------------------------------------------------------
    def _run(self, wf_id: str):
        wf = self.store.get_workflow(wf_id)
        if not wf:
            return
        ctx = {"workflow_id": wf_id, "requirement": wf["requirement"],
               "scenario": wf["scenario"], "source_dir": str(self.source_dir),
               "workspace": str(WORKSPACE_BASE / wf_id)}
        try:
            self.store.update_workflow(wf_id, status="ANALYZING")
            req = requirement.run(ctx)
            self.store.audit(wf_id, "requirement", "analyzed",
                             f"scenario={req['scenario']}; ambiguous={req['ambiguous']}")
            if req["ambiguous"] and not wf["result"].get("clarified"):
                self.store.update_workflow(wf_id, status="NEEDS_CLARIFICATION",
                                           clarification_questions=req["clarification_questions"])
                self.store.audit(wf_id, "requirement", "clarification_requested",
                                 "; ".join(req["clarification_questions"]))
                return
            # An "ambiguous" requirement that has been clarified executes as the
            # concrete change it turned out to be (expiration = brownfield).
            ctx["scenario"] = "brownfield" if req["scenario"] == "ambiguous" else req["scenario"]
            self.store.update_workflow(wf_id, scenario=ctx["scenario"])
            plan = planning.run(ctx)
            tasks = plan["tasks"]
            self.store.update_workflow(wf_id, status="PLANNED", tasks=tasks)
            self.store.audit(wf_id, "planning", "task_graph_built",
                             f"{len(tasks)} tasks, {len(plan['levels'])} levels: {plan['levels']}")
            self._prepare_workspace(wf_id)
            self.store.update_workflow(wf_id, status="EXECUTING")
            for level in plan["levels"]:
                self._run_level(wf_id, ctx, tasks, level)
                failed = [t for t in tasks if t["status"] == "failed"]
                if failed:
                    self.store.update_workflow(wf_id, status="FAILED", tasks=tasks,
                                               result={"failed_tasks": [t["id"] for t in failed]})
                    self.store.audit(wf_id, "orchestrator", "workflow_failed",
                                     f"task(s) failed after {MAX_ATTEMPTS} attempts: {[t['id'] for t in failed]}")
                    return
                self.store.update_workflow(wf_id, tasks=tasks)
            self.store.update_workflow(wf_id, status="AWAITING_APPROVAL", tasks=tasks,
                                       result={"summary": "All tasks succeeded; awaiting human approval."})
            self.store.audit(wf_id, "orchestrator", "awaiting_approval",
                             "all tasks passed; merge blocked until human approval")
        except Exception as e:  # never let the background thread die silently
            self.store.update_workflow(wf_id, status="FAILED",
                                       result={"error": f"{type(e).__name__}: {e}"})
            self.store.audit(wf_id, "orchestrator", "workflow_failed", f"{type(e).__name__}: {e}")

    def _prepare_workspace(self, wf_id: str):
        ws = WORKSPACE_BASE / wf_id
        if ws.exists():
            shutil.rmtree(ws)
        ws.mkdir(parents=True, exist_ok=True)
        shutil.copytree(self.source_dir, ws / "url-shortener",
                        ignore=shutil.ignore_patterns("target", ".git", "__pycache__", ".venv"))
        self.store.audit(wf_id, "orchestrator", "workspace_prepared",
                         f"isolated copy at {ws / 'url-shortener'}")

    def _run_level(self, wf_id, ctx, tasks, level):
        by_id = {t["id"]: t for t in tasks}
        with ThreadPoolExecutor(max_workers=len(level)) as pool:
            futures = {pool.submit(self._run_task, wf_id, ctx, by_id[tid]): tid for tid in level}
            for fut in as_completed(futures):
                fut.result()  # _run_task records failures in the task dict; never raises

    def _run_task(self, wf_id, ctx, task):
        dispatch = {"architecture": architecture.run, "coding": coding.run,
                    "testing": testing.run, "review": review.run,
                    "documentation": documentation.run}
        fn = dispatch[task["agent"]]
        # The coding agent edits shared workspace files; run it under a lock
        # even when its tasks were scheduled in the same parallel level.
        import contextlib
        lock = self._coding_lock if task["agent"] == "coding" else contextlib.nullcontext()
        with lock:
            return self._run_task_attempts(wf_id, ctx, task, fn)

    def _run_task_attempts(self, wf_id, ctx, task, fn):
        last_error = ""
        while task["attempts"] < MAX_ATTEMPTS:
            task["attempts"] += 1
            task["status"] = "running"
            try:
                out = fn(ctx)
            except Exception as e:
                out = {"agent": task["agent"], "failed": True, "note": f"{type(e).__name__}: {e}"}
            task["output"] = out
            if not out.get("failed"):
                task["status"] = "done"
                self._absorb_output(ctx, task, out)
                self.store.audit(wf_id, task["agent"], f"task_done:{task['id']}",
                                 (out.get("note") or out.get("summary") or "ok")[:400])
                return
            last_error = out.get("note", "unknown failure")
            self.store.audit(wf_id, task["agent"], f"task_failed_attempt_{task['attempts']}:{task['id']}",
                             f"{last_error[:300]} — failure analysis recorded; retrying" if task["attempts"] < MAX_ATTEMPTS else last_error[:300])
            time.sleep(1)
        task["status"] = "failed"
        task["error"] = last_error

    def _absorb_output(self, ctx, task, out):
        with self._lock:
            if task["agent"] == "coding":
                ctx["change_summary"] = "; ".join(out.get("changes", []))
            if task["agent"] == "testing":
                ctx["test_summary"] = out.get("summary", "")
            if task["agent"] == "review":
                ctx["review_note"] = out.get("note", "")

    def _merge(self, wf_id: str) -> list[str]:
        """Copy only changed, allow-listed files from the workspace back to source."""
        ws = WORKSPACE_BASE / wf_id / "url-shortener"
        merged = []
        allowed = ("src/main/java", "src/main/resources", "src/test/java")
        for path in sorted(ws.rglob("*")):
            if not path.is_file() or "target" in path.parts:
                continue
            rel = path.relative_to(ws)
            if not str(rel).startswith(allowed):
                continue
            dest = self.source_dir / rel
            if not dest.exists() or dest.read_bytes() != path.read_bytes():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, dest)
                merged.append(str(rel))
        return merged
