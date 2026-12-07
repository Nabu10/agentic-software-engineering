# Testing

## URL shortener (Java, JUnit 5 + MockMvc)

Run from `url-shortener/`:

```bash
export JAVA_HOME=~/workspace/.tools/jdk-17.0.11+9
export PATH=$JAVA_HOME/bin:~/workspace/.tools/apache-maven-3.9.9/bin:$PATH
mvn test          # online: resolves from Maven Central
mvn -o -Dmaven.repo.local=~/.m2/repository test   # offline, sandbox
```

Coverage (`UrlShortenerApplicationTests`, 9 tests):

| Test | Verifies |
|---|---|
| createAndGet | POST create + GET details, clickCount 0 |
| duplicateCustomCodeIsConflict | Same custom code twice → 409 |
| invalidUrlIsBadRequest | `not-a-url`, `ftp://…` → 400 |
| redirectIncrementsClickCountAndAnalytics | 302 + Location, clickCount 1, event recorded with user-agent |
| expiredUrlReturns410 | Expired row → 410 on redirect |
| expiredUrlReturns410 (past expiry) | Creating with a past `expiresAt` → 400 |
| unknownCodeIs404 | Unknown code → 404 (details + redirect) |
| deleteDeactivates | DELETE → 204, then GET → 404 |
| listReturnsCreated | GET /api/urls lists created URLs |

`ExpirationDefaultsTest` (2 tests, added by the Coding Agent in the
brownfield workflow): default 30-day expiry applied on create; purge
endpoint deactivates only expired rows.

`AnalyticsSummaryTest` (1 test, added by the Coding Agent in the greenfield
workflow): summary endpoint reflects clicks.

**Verified:** `mvn test` → **11 tests, 0 failures** (after the brownfield
merge; greenfield merge adds the 12th — see BUILD_REPORT.md).

## Orchestrator (Python, pytest)

Run from `agent-orchestrator/`:

```bash
.venv/bin/python -m pytest tests/ -q
```

**Verified: 11 passed.** Coverage:

| Test | Verifies |
|---|---|
| test_levels_topological_and_parallel | Topological order; db-changes + api-implementation share a level |
| test_levels_rejects_cycle | Cycle → ValueError before execution |
| test_ambiguous_expiration_detected | "URLs should automatically expire" → clarification asked |
| test_expiration_with_period_is_not_ambiguous | "…after 30 days" → proceeds |
| test_add_expiration_support_proceeds_with_documented_default | Feature request proceeds with documented 30-day default |
| test_retry_bound_is_three | Failing test command retried exactly 3 times, then task fails |
| test_approval_gate_blocks_merge_until_approved | Source untouched while awaiting approval; merged after approve |
| test_reject_rolls_back | Reject → ROLLED_BACK, workspace deleted, source untouched |
| test_audit_log_complete | Audit covers all 7 agents + created/awaiting_approval |
| test_ambiguous_workflow_pauses_then_resumes | NEEDS_CLARIFICATION → clarify → AWAITING_APPROVAL |
| test_api_create_and_clarify_flow | FastAPI endpoints end to end, incl. 409 on double-approve |

Note: the orchestrator tests stub the Java test run
(`ORCHESTRATOR_TEST_COMMAND=true`) so they run in seconds. The **real**
Maven run inside a workflow was verified separately through the live API
(see BUILD_REPORT.md — brownfield + greenfield runs, real `mvn test`).

## Frontend

```bash
cd frontend && npm install && npm run build
```

**Verified:** Vite production build succeeds (32 modules, `dist/` output).

## Smoke test (live jar)

```bash
cd url-shortener && PORT=18080 java -jar target/url-shortener-0.1.0.jar
curl -X POST localhost:18080/api/urls -d '{"originalUrl":"https://example.com","customCode":"smoke1"}'
curl -i localhost:18080/smoke1            # 302 -> https://example.com
curl localhost:18080/api/urls/smoke1/analytics   # clickCount 1
```

**Verified 2026-12-07:** create 201, redirect 302, analytics clickCount 1,
past-expiry create 400.
