# Design decisions

## Why Java / Spring Boot for the URL shortener

The assignment evaluates Java/Spring Boot proficiency. The shortener is a
real Spring Boot 3.3 application (not a mock): JPA entities, validation,
global exception handling (`400` invalid URL, `404` unknown, `409` duplicate
code, `410` expired), click analytics, and MockMvc tests. Java 21 is the
deployment target (Render/Dockerfile); the code compiles on Java 17 too and
the local build uses 17 because that is the JDK available in this sandbox.
No Java 21-only APIs are used, so the code is 21-compatible as written.

## Why Python for orchestration (and why no LangGraph dependency)

Python makes stateful workflow code concise, and LangGraph is the natural
choice for production. This prototype implements the same concepts — a
state machine with a dependency graph, topological levels, parallel
execution, bounded retries, and approval gates — in plain Python
(`engine.py`, ~350 lines) with **zero orchestration dependencies**, so the
demo runs with only FastAPI installed. The design maps 1:1 onto LangGraph:
nodes = agents, edges = `depends_on`, conditional edges = the ambiguity
branch and the retry loop, human-in-the-loop = the approval gate. Swapping
in LangGraph later means replacing the executor, not redesigning the agents.

## Why H2 locally, PostgreSQL in production

The shortener defaults to H2 in-memory so anyone can run it with no
database setup (`application.properties`). The `prod` profile uses
PostgreSQL via `DATABASE_URL`/`JDBC_DATABASE_URL` (Render). The JPA
entities are written against standard SQL types only, so the same code
runs on both. This is a deliberate demo trade-off: H2 is for local
development only, never for production data.

## Why an isolated workspace + approval gate

Giving an agent write access to the live tree is how demos become incidents.
The orchestrator copies the source into `agent-orchestrator/workspaces/<id>/`,
edits and tests there, and only copies changed, allow-listed files back
after a human approves. Rejection deletes the workspace. This is the
"controlled autonomy" the assignment asks for: the agent does the work, the
human keeps the merge decision.

## Why deterministic agents instead of LLM-only

An interview demo must work with no API key, no network flakiness, and
reproducible results. The deterministic agents perform the workflow for
real (template edits + real `mvn test` runs). The optional LLM layer only
adds analysis notes. If a key is present the demo is richer; if not, it
still works end to end.

## Why the ambiguity rule treats "Add expiration support" as actionable

The three required scenarios distinguish a *feature request* ("Add URL
expiration support") from a *vague requirement* ("URLs should automatically
expire"). The first names the change; the agent proceeds with a documented
default (30 days, configurable via `app.url.default-expiry-days`) and
records the assumption. The second names no scope, period, or
customisation — the agent pauses and asks. Blocking on the first would
make the brownfield demo unusable; proceeding blindly on the second would
defeat the point of the ambiguous scenario.

## Trade-offs and limitations (stated plainly)

- The coding agent's changes are template-driven, not free-form LLM code
  generation. That is intentional for determinism, and the honest limit of
  this prototype.
- "Parallel" tasks in the same level are executed concurrently, but the
  coding agent is serialised by a lock because both coding tasks edit the
  same workspace files. True file-level parallelism would need per-task
  workspaces + a three-way merge.
- The Postgres persistence branch for the orchestrator is implemented but
  has not been exercised against a live Postgres server (none was
  available in the sandbox). SQLite is the verified path.
- No authentication on the orchestrator API in this prototype: the approval
  endpoints must sit behind restricted access in any shared deployment
  (see README deployment notes).
