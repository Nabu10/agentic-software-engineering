# Agentic Software Engineering Platform

> **Schwab Internal — keep this repository PRIVATE.** Do not publish the
> assignment document or any confidential material. Ask the recruiter how
> reviewers should access the code.

An AI-powered platform that takes software requirements and turns them into
tested, reviewable engineering changes — demonstrating **stateful
orchestration** (dependency graphs, parallel execution, bounded retries,
human approval gates, rollback, audit logs), not just chained LLM calls.

The **URL shortener** is the application being developed (Java 21 +
Spring Boot + PostgreSQL). The **AI Engineering Orchestrator** is the system
demonstrating how software can be developed with AI agents (Python +
FastAPI). A React dashboard visualises the whole run.

```
Requirement ──▶ Requirement Agent ──▶ Planning Agent (dependency graph)
      │                                     │
      │                              Architecture Agent
      │                                     │
      │                    ┌──── parallel levels ────┐
      │                    ▼                         ▼
      │              Coding Agent ──▶ Testing Agent (real mvn test)
      │                    │                         │
      │              Review Agent (secrets / safety gate)
      │                    │
      │              HUMAN APPROVAL ──▶ merge  /  reject ──▶ rollback
      │                    │
      └──────── Documentation Agent (engineering summary)
```

## Repository layout

```
agentic-software-engineering/
├── url-shortener/          Java 21 + Spring Boot URL shortener (the app under development)
├── agent-orchestrator/     Python + FastAPI orchestrator (agents/, engine.py, main.py)
├── frontend/               React + Vite dashboard
├── docs/                   architecture.md, design-decisions.md, testing.md, demo-scenarios.md
├── docker-compose.yml      Local run: Postgres + shortener + orchestrator + frontend
├── BUILD_REPORT.md         What was built and verified in this workspace
└── README.md
```

## URL shortener API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/urls` | Create short URL (`originalUrl`, optional `customCode`, `expiresAt`) |
| GET | `/api/urls` | List URLs |
| GET | `/api/urls/{code}` | URL details |
| GET | `/{code}` | 302 redirect (records a click; 410 if expired) |
| GET | `/api/urls/{code}/analytics` | Click count + click events |
| GET | `/api/urls/{code}/analytics/summary` | Click count + last click |
| DELETE | `/api/urls/{code}` | Deactivate URL |
| DELETE | `/api/urls/expired` | Purge (deactivate) expired URLs |

## Run locally

Prerequisites: Java 17+ (21 for deployment), Python 3.11+, Node 20+.
No Docker or Postgres needed for the default local run (H2 in-memory).

```bash
# 1. URL shortener (port 8080)
cd url-shortener
mvn test                                  # or: mvn -o -Dmaven.repo.local=~/.m2/repository test (offline)
mvn spring-boot:run                       # http://localhost:8080

# 2. Orchestrator (port 8000)
cd agent-orchestrator
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000

# 3. Dashboard (port 5173)
cd frontend
npm install && npm run dev               # http://localhost:5173
```

Optional LLM-assisted mode (agents work without it):

```bash
export OPENAI_API_KEY=...        # or ANTHROPIC_API_KEY=...
```

## Try the three required scenarios

In the dashboard, use the seeded scenario buttons — or via curl:

```bash
curl -X POST localhost:8000/api/workflows -d '{"scenario":"greenfield"}'
curl -X POST localhost:8000/api/workflows -d '{"scenario":"brownfield"}'
curl -X POST localhost:8000/api/workflows -d '{"scenario":"ambiguous"}'
# ambiguous pauses in NEEDS_CLARIFICATION; resume with:
curl -X POST localhost:8000/api/workflows/<id>/clarify \
  -d '{"answers": {"default_expiration": "30 days", "customizable": true}}'
# when a workflow is AWAITING_APPROVAL:
curl -X POST localhost:8000/api/workflows/<id>/approve
curl -X POST localhost:8000/api/workflows/<id>/reject -d '{"reason": "..."}'
```

See `docs/demo-scenarios.md` for expected outputs and the 5–7 min demo script.

## Deploy to Render

Services (all in the free/low-cost tier; check Render's current pricing first):

1. **PostgreSQL** — Render → New → PostgreSQL. Note the connection string.
2. **URL shortener** — New → Web Service, root directory `url-shortener`,
   build `./mvnw clean package -DskipTests` (or `mvn clean package -DskipTests`),
   start `java -jar target/*.jar`. Env: `SPRING_PROFILES_ACTIVE=prod`,
   `DATABASE_URL=<render postgres URL>`, `PORT` (Render sets it).
   The app listens on `$PORT` and uses the Postgres profile.
3. **Orchestrator** — New → Web Service, root directory `agent-orchestrator`,
   build `pip install -r requirements.txt`,
   start `uvicorn main:app --host 0.0.0.0 --port $PORT`. Env:
   `DATABASE_URL=<same postgres>`, `OPENAI_API_KEY` (optional),
   `ORCHESTRATOR_SOURCE_DIR` — point it at a checkout of this repo, or
   leave unset when the service runs from the repo root.
   Note: the orchestrator runs `mvn test` inside its workspace, so the
   Render service needs Java + Maven available (use the Docker deployment
   below, or a service with a Java toolchain).
4. **Frontend** — New → Static Site, root directory `frontend`,
   build `npm install && npm run build`, publish directory `dist`.
   Env: `VITE_ORCHESTRATOR_URL=<orchestrator URL>`,
   `VITE_SHORTENER_URL=<shortener URL>`.

Alternatively deploy with Docker (see `Dockerfile`s + `docker-compose.yml`).

**Security notes for deployment:** never commit API keys, passwords, or
database credentials (see `.gitignore`); set them as Render environment
variables. Restrict access to the orchestrator's approve/reject endpoints —
this prototype ships no auth; put the service behind Render's private
networking or an auth proxy before sharing the URL.

## Tests

- Java: `cd url-shortener && mvn test` — 11 tests, 0 failures.
- Python: `cd agent-orchestrator && .venv/bin/python -m pytest tests/ -q` — 11 passed.
- Frontend: `cd frontend && npm run build` — succeeds.

Details in `docs/testing.md`.

## Confidentiality

This project was built for a Schwab interview assignment marked
**Schwab Internal**. Keep the repository private, do not publish the
assignment document, and ask the recruiter how reviewers should access it.
