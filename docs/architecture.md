# Architecture

## What this is

The **Agentic Software Engineering Platform** demonstrates AI agents
participating in the full software development lifecycle — not by chaining LLM
calls, but with stateful orchestration: a dependency graph, parallel
execution, bounded retries, a security review, a human approval gate, and a
complete audit log.

Two systems, one repository:

| System | Stack | Role |
|---|---|---|
| URL shortener | Java 17/21, Spring Boot 3.3, JPA, PostgreSQL (H2 locally) | The application being developed |
| AI Engineering Orchestrator | Python 3.12, FastAPI, plain-Python workflow engine | The system that develops the application |
| Dashboard | React + Vite | Requirement input, live agent status, approval gate |

```
                         +------------------+
                         |  React dashboard |
                         |  (Render static) |
                         +--------+---------+
                                  | REST
                +-----------------+-----------------+
                |                                   |
   +----------------------+            +------------------------+
   | AI Orchestrator      |            | URL Shortener          |
   | FastAPI + engine     |            | Spring Boot + JPA      |
   | agents/  workflows/  |            | H2 local / Postgres    |
   | SQLite audit log     |            | on Render              |
   +----------+-----------+            +------------------------+
              |
   Isolated workspace copy of url-shortener
   (code edits + mvn test happen HERE, never in the live tree)
              |
   Human approval gate  --->  merge changed files back
                         --->  or reject: workspace discarded (rollback)
```

## Orchestrator workflow states

```
CREATED -> ANALYZING -> NEEDS_CLARIFICATION -> (clarify) -> ANALYZING
        -> PLANNED -> EXECUTING -> AWAITING_APPROVAL -> MERGED
                                              \-> ROLLED_BACK (reject)
EXECUTING -> FAILED (task exhausts retries)
```

## Agents

| Agent | Module | Responsibility |
|---|---|---|
| Requirement | `agents/requirement.py` | Parse intent, classify scenario, detect ambiguity |
| Planning | `agents/planning.py` | Build task dependency graph, compute parallel levels |
| Architecture | `agents/architecture.py` | Impacted modules, API changes, data-model deltas |
| Coding | `agents/coding.py` | Apply real edits to the isolated workspace (idempotent) |
| Testing | `agents/testing.py` | Run the real Maven suite in the workspace, analyse failures |
| Review | `agents/review.py` | Static gate: secrets, destructive ops, allow-listed paths, tests present |
| Documentation | `agents/documentation.py` | Engineering summary for the workflow |

## Dependency graph (brownfield example)

```
Level 0: architecture
Level 1: db-changes ─┐ (parallelisable; serialised by a lock in practice
         api-implementation ─┘ because both edit the same workspace files)
Level 2: unit-tests
Level 3: security-review
Level 4: documentation
```

Levels are computed by topological sort (`planning.levels()`); tasks in one
level run via a thread pool. A cycle or unknown dependency raises `ValueError`
before anything executes.

## Deterministic vs LLM mode

- **Deterministic (default, no key needed):** agents use templates + real code
  edits + real test runs. This is what the demo runs.
- **LLM-assisted (optional):** if `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` is
  set, agents additionally ask the model for a short analysis note
  (`agents/llm.py`). The LLM never writes code unsupervised and never
  bypasses the approval gate. If the call fails, the deterministic path is used.

## Safety invariants

1. Agents only ever edit an **isolated workspace copy** of the source tree.
2. **Nothing merges without human approval** (`POST /approve`).
3. Rejecting **discards the workspace** (rollback) — the live tree is untouched.
4. The review agent blocks secrets, destructive operations, and changes
   outside `src/main/java`, `src/main/resources`, `src/test/java`.
5. Every state transition and agent action is appended to the **audit log**
   (SQLite locally, Postgres when `DATABASE_URL` is set).

## Persistence

- Workflows + audit log: SQLite file `agent-orchestrator/orchestrator.db`
  locally; Postgres via `DATABASE_URL` when configured (same schema).
- URL data: `short_urls` + `click_events` tables (JPA, `ddl-auto=update` on
  Postgres, `create-drop` on H2 dev).
