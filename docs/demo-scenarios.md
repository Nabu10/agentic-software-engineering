# Demo scenarios

All three scenarios are seeded in the dashboard (scenario buttons) and via
the API (`POST /api/workflows {"scenario": "<name>"}`).

## Scenario 1 — Greenfield

**Input:** "Build a URL shortener with URL creation, redirection, and click analytics."

**Expected flow:**
1. Requirement Agent: scenario = greenfield, no ambiguity.
2. Planning Agent: 7 tasks (scaffold → architecture → db-changes +
   api-implementation → unit-tests → security-review → documentation).
3. Coding Agent (workspace): adds the analytics-summary endpoint
   `GET /api/urls/{code}/analytics/summary` + `AnalyticsSummaryTest`.
4. Testing Agent: real `mvn test` in the workspace.
5. Review Agent: static gate passes (no secrets, tests present).
6. Human approval gate → approve merges 3 files; reject rolls back.

## Scenario 2 — Brownfield

**Input:** "Add URL expiration support to the existing application."

**Expected flow:**
1. Requirement Agent: scenario = brownfield. This is a concrete feature
   request, so it proceeds with the documented assumption "default
   expiration 30 days (configurable via `app.url.default-expiry-days`)".
2. Coding Agent (workspace): default expiry on create (30 days when no
   `expiresAt` is supplied), `DELETE /api/urls/expired` purge endpoint,
   `ExpirationDefaultsTest`.
3. Testing Agent: real `mvn test` (11 tests in the workspace run).
4. Review Agent passes; approval gate → approve merges 4 files:
   `UrlService.java`, `UrlController.java`, `application.properties`,
   `ExpirationDefaultsTest.java`.

**Verified live 2026-12-07:** workflow reached `AWAITING_APPROVAL`,
approved → `MERGED`, then `mvn test` on the merged tree: 11/11 passed.

## Scenario 3 — Ambiguous

**Input:** "URLs should automatically expire."

**Expected flow:**
1. Requirement Agent: **ambiguous** — the requirement names no default
   period and no customisation rule.
2. Workflow pauses in `NEEDS_CLARIFICATION`; the dashboard shows:
   "What should the default expiration period be (e.g. 7, 30, 90 days)?
   Should users be allowed to customise it per URL?"
3. Human answers (e.g. default 30 days, customisable: yes) via
   `POST /api/workflows/{id}/clarify`.
4. Workflow resumes as a brownfield expiration change and proceeds
   exactly like Scenario 2.

**Verified live 2026-12-07:** paused in `NEEDS_CLARIFICATION`, resumed
after clarification, reached `AWAITING_APPROVAL`.

## 5–7 minute demo script

| Time | Show |
|---|---|
| 0–1 min | Architecture: two systems, isolated workspace, approval gate |
| 1–2 min | Submit the brownfield requirement (or pick the seeded scenario) |
| 2–3 min | Agents planning + executing: dependency levels, parallel tasks |
| 3–4 min | Generated code diff + real test run in the workspace |
| 4–5 min | Failure handling: retry bound (3 attempts) + review gate findings |
| 5–6 min | Ambiguous scenario: pause, clarification, resume |
| 6–7 min | Human approval → merge → final engineering summary + docs |
