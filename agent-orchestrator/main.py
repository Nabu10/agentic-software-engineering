"""FastAPI entrypoint for the AI Engineering Orchestrator.

Run:  uvicorn main:app --host 0.0.0.0 --port 8000
Env:  ORCHESTRATOR_SOURCE_DIR (default ../url-shortener)
      ORCHESTRATOR_DB (default ./orchestrator.db), DATABASE_URL (Postgres)
      OPENAI_API_KEY / ANTHROPIC_API_KEY (optional, LLM-assisted mode)
      ORCHESTRATOR_TEST_COMMAND (optional stub for the testing agent)
"""
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from engine import SCENARIOS, WorkflowEngine

app = FastAPI(title="AI Engineering Orchestrator",
              description="Agentic SDLC orchestrator: requirement -> plan -> code -> test -> review -> human approval -> merge.")
app.add_middleware(CORSMiddleware, allow_origins=os.environ.get(
    "CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:3000").split(","),
    allow_methods=["*"], allow_headers=["*"])

engine = WorkflowEngine()


class CreateWorkflow(BaseModel):
    requirement: str | None = None
    scenario: str | None = None


class Clarify(BaseModel):
    answers: dict


class Reject(BaseModel):
    reason: str = ""


@app.get("/health")
def health():
    return {"status": "ok", "store": engine.store.backend,
            "llm": bool(os.environ.get("OPENAI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY"))}


@app.get("/api/scenarios")
def scenarios():
    return SCENARIOS


@app.post("/api/workflows", status_code=201)
def create_workflow(body: CreateWorkflow):
    requirement = body.requirement
    if not requirement and body.scenario in SCENARIOS:
        requirement = SCENARIOS[body.scenario]
    if not requirement:
        raise HTTPException(400, "provide requirement text or a known scenario")
    if body.scenario and body.scenario not in SCENARIOS:
        raise HTTPException(400, f"unknown scenario: {body.scenario}")
    return engine.create(requirement, body.scenario)


@app.get("/api/workflows")
def list_workflows():
    return engine.list_workflows()


@app.get("/api/workflows/{wf_id}")
def get_workflow(wf_id: str):
    wf = engine.get(wf_id)
    if not wf:
        raise HTTPException(404, "workflow not found")
    return wf


@app.post("/api/workflows/{wf_id}/clarify")
def clarify(wf_id: str, body: Clarify):
    wf = engine.clarify(wf_id, body.answers)
    if not wf:
        raise HTTPException(409, "workflow is not awaiting clarification")
    return wf


@app.post("/api/workflows/{wf_id}/approve")
def approve(wf_id: str):
    wf = engine.approve(wf_id)
    if not wf:
        raise HTTPException(409, "workflow is not awaiting approval")
    return wf


@app.post("/api/workflows/{wf_id}/reject")
def reject(wf_id: str, body: Reject | None = None):
    wf = engine.reject(wf_id, (body.reason if body else ""))
    if not wf:
        raise HTTPException(409, "workflow is not awaiting approval")
    return wf
