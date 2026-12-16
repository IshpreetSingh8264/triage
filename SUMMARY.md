# Triage: submission summary

## One line

An AI on-call engineer that finds the first failing microservice, explains why with cited evidence, shows the blast radius, and proposes a fix that cannot run without approval.

## Problem statement

**PS5: An AI that finds out why a system crashed.**

Modern apps are many small services calling each other. When one fails, errors spread and every service starts logging warnings at once. The engineer on call has to work out, under pressure, which service actually broke first. They search thousands of log lines, open architecture diagrams, and dig through old runbooks. Every minute spent searching is a minute the product is down.

## What Triage does

- **Reads every service at once.** Five demo services plus Postgres and Redis write structured JSON logs with trace and span ids. The monitor tails all of them concurrently.
- **Costs nothing while idle.** The monitor is a regex loop. It clusters matching lines and opens incidents without a single LLM call.
- **Finds the first failure, not the loudest.** The RCA engine rebuilds span trees per trace, computes self time (span latency minus downstream latency), and blames the deepest service that owns both the errors and the latency. Upstream callers that only echo "downstream failed" are rejected with a reason.
- **Grounds the explanation.** The LLM gets a pre-computed evidence pack (never raw logs) and must attach citation ids to every claim. Uncited claims are rejected. Architecture PDFs, diagrams and runbooks are parsed in (text, OCR, topology edges, BM25 retrieval) and quoted as evidence.
- **Shows the blast radius.** The dependency graph comes from the architecture docs plus compose dependencies, so the UI can show which services and what share of traffic are affected.
- **Never runs a fix alone.** A proposed command is classified server side (allowlist, unknown, destructive regex), previewed, and needs a decision: allow once, always, in session, or deny. sudo passwords are used for the run and never stored or logged. Every decision is audited. The executor in the demo is simulated, so it never touches the host.

Identical errors are tracked as durable **error groups** (count, first/last seen, status, resolved at/by). The agent can query them, so it does not re-report errors that were already solved, and a **Diagnose whole system** action investigates all open groups in one run.

## Demo

```bash
./run.sh
```

- Dashboard: http://localhost:5173
- Injector (break the system on purpose): http://localhost:5173/injector.html
- Backend API: http://localhost:8090

Inject a fault (for example Payments DB latency), open the incident, and hit Diagnose. The alert is on `web`, the root cause is `payments`, and the Why panel shows the differential.

## How it is built

- `services/` five FastAPI microservices (one image, one per service), structured logging, trace propagation, fault injection
- `monitor/` zero-LLM cron loop: tail, regex rules, clustering, incident delivery
- `backend/` FastAPI: RCA engine, agent with tools, grounded LLM adapter, approvals and simulated executor, docs ingestion, error groups, recovery tracking, SQLite
- `frontend/` React, Vite, Tailwind dashboard plus a standalone injector page
- Docker Compose for the whole stack (11 containers)

## Results

- 7/7 RCA scenarios in the eval suite, with exact blast radius, affected-user percentage, and loudest-service checks
- 25 backend tests (unit plus in-process ASGI integration tests)
- The LLM is real and pluggable: any OpenAI-compatible endpoint, with a live model picker in Settings
- Works without a key: the deterministic engine still diagnoses

## Repo

https://github.com/IshpreetSingh8264/triage
