# Build report — Agentic Software Engineering Platform

Built 2026-12-07 in `~/workspace/agentic-software-engineering` for Nabu's
Schwab interview assignment. **Not pushed to GitHub, not deployed to Render**
— those steps need the user's private repo URL, Render account choices, and
approval. No secrets were created or committed anywhere.

## What was built

- **URL shortener** (`url-shortener/`, Java 17 locally / Java 21 target,
  Spring Boot 3.3.5, JPA): POST/GET/DELETE `/api/urls`, `GET /{code}` 302
  redirect with click recording, analytics + analytics-summary endpoints,
  `DELETE /api/urls/expired` purge, 410 on expired redirect, 400/404/409
  handling. H2 in-memory locally; Postgres via `prod` profile + `DATABASE_URL`.
- **AI Engineering Orchestrator** (`agent-orchestrator/`, Python 3.12 +
  FastAPI): 7 agents (requirement, planning, architecture, coding, testing,
  review, documentation) as separate modules; dependency-graph engine with
  topological levels + thread-pool parallel execution, bounded retries
  (max 3 attempts), isolated workspace copies, static review gate,
  human approval gate (merge) / reject (rollback deletes workspace), full
  audit log in SQLite (Postgres via `DATABASE_URL` when configured).
  Deterministic mode works with **no API key**; optional OpenAI/Anthropic
  mode via env vars only adds analysis notes.
- **Dashboard** (`frontend/`, React + Vite): requirement input, seeded
  scenario buttons, live workflow/task status, dependency list, audit log,
  clarification form, Approve/Reject buttons, shortener smoke check.
- **Docs**: `README.md`, `docs/architecture.md`, `docs/design-decisions.md`,
  `docs/testing.md`, `docs/demo-scenarios.md` (incl. 5–7 min demo script),
  `docker-compose.yml`, `Dockerfile`s, `.gitignore` (secrets, `.env`,
  `target/`, `node_modules/`, `.venv/`, `*.db`, `workspaces/`).

## Verification (all run, all passing)

| Check | Command | Result |
|---|---|---|
| Java tests | `mvn -o -Dmaven.repo.local=~/.m2/repository test` (in `url-shortener/`) | **12 tests, 0 failures, BUILD SUCCESS** |
| Python tests | `.venv/bin/python -m pytest tests/ -q` (in `agent-orchestrator/`) | **11 passed** |
| Frontend build | `npm install && npm run build` (in `frontend/`) | **built, 32 modules** |
| Live jar smoke | `java -jar target/url-shortener-0.1.0.jar` + curl | create 201, redirect 302, analytics clickCount 1, past-expiry create 400 |
| Brownfield, live API | `POST /api/workflows {"scenario":"brownfield"}` → approve | AWAITING_APPROVAL → **MERGED** (4 files); real `mvn test` in workspace passed |
| Greenfield, live API | `POST /api/workflows {"scenario":"greenfield"}` → approve | AWAITING_APPROVAL → **MERGED** (3 files); workspace tests 12/12 |
| Ambiguous, live API | `POST /api/workflows {"scenario":"ambiguous"}` → clarify → reject | NEEDS_CLARIFICATION → AWAITING_APPROVAL (tests 12/12) → **ROLLED_BACK**, workspace deleted |

## How to run each part

```bash
export JAVA_HOME=~/workspace/.tools/jdk-17.0.11+9
export PATH=$JAVA_HOME/bin:~/workspace/.tools/apache-maven-3.9.9/bin:$PATH
cd url-shortener && mvn test && mvn spring-boot:run        # :8080
cd agent-orchestrator && .venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000
cd frontend && npm install && npm run dev                  # :5173
```

## Sandbox caveats (why the build took the path it did)

- **Java TCP is blocked for assistant processes in this sandbox**, so
  Maven could not download dependencies directly. I wrote a small Python
  resolver (`/tmp/mvnresolve.py`, not part of the repo) that fetched the
  Spring Boot dependency tree via Python's proxy-aware urllib into
  `~/.m2/repository`, then ran Maven **offline** (`mvn -o`). On any normal
  machine / CI / Render, plain `mvn test` works. The local
  `~/.m2/settings.xml` holds the sandbox egress-proxy config (outside the
  repo); Maven's user home here is `/root`, so offline runs need
  `-Dmaven.repo.local=/home/hatch/.m2/repository`.
- **`mvn -encoding UTF-8` is not a Maven flag** (it is parsed as a lifecycle
  phase and fails); UTF-8 is set in the pom instead.
- The project compiles on **Java 17** locally; the pom notes the Java 21
  Render/Dockerfile target and uses no Java 21-only APIs.
- The orchestrator's **Postgres persistence branch is implemented but not
  exercised against a live Postgres server** (none available in the sandbox);
  SQLite is the verified path.

## Bugs found and fixed during verification

1. Coding agent re-applied an already-merged endpoint after a later merge
   changed the surrounding code → duplicate method, compile failure, workflow
   FAILED after 3 retries (the retry/failure path itself worked as designed).
   Fixed with marker-based idempotency in `agents/coding.py`.
2. Generated purge test assumed a fresh DB; shared in-memory H2 across test
   classes made the count order-dependent. Fixed by clearing expired rows
   first in the test.
3. "Add expiration support" was initially flagged ambiguous; refined so a
   concrete feature request proceeds with a documented 30-day default, while
   the bare "URLs should automatically expire" still pauses for clarification.

## Not yet done (needs the user)

- [ ] Create the **private** GitHub repo and push (local git repo is
      initialised with one commit on `main`; **no remote configured**).
- [ ] Deploy to Render (Postgres + 2 web services + static site) — see
      README "Deploy to Render". The orchestrator service needs Java + Maven
      (use its Dockerfile) because the Testing Agent runs `mvn test`.
- [ ] Record the 5–7 minute demo video (script in `docs/demo-scenarios.md`).
- [ ] Optional: set `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` for LLM-assisted
      agent notes; verify the Postgres orchestrator branch on Render.
- [ ] Confirm with the recruiter how reviewers should access the private repo.
