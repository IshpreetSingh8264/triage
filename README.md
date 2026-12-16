# Triage · AI on-call engineer

An AI assistant for the engineer on call: it watches a live microservice system,
finds **which service actually failed first** (not the loudest one), shows the
**blast radius**, and proposes **approval-gated fixes** with a preview of exactly
what will run.

Built for the Kaya hackathon problem statement *"PS5: An AI that finds out why a
system crashed"*.

## What it does

| Requirement | Where it lives |
| --- | --- |
| Live log streams from several services | 5 FastAPI services write structured JSON to a shared volume; backend and monitor tail them concurrently |
| Reads architecture diagrams and runbooks (PDF/images) | `backend/app/docs_api.py` (PDF text via PyMuPDF, topology edge extraction), BM25 retrieval in `backend/app/rca/retrieval.py` |
| Finds the first service that failed | `backend/app/rca/traces.py` — span trees, self-time attribution, caller→callee error causality |
| Blast radius | `backend/app/rca/topology.py` + parsed doc edges |
| One-click fix / rollback, previewed | `backend/app/executor.py`, `backend/app/api_approvals.py` |
| Never runs a fix without approval | Every command needs an explicit decision: allow once / always / session / deny |
| Demo system of 4+ services, broken on purpose | 5 services + Postgres + Redis, fault injection API and UI |
| Time from failure to diagnosis | shown per diagnosis (`time_since_failure_s`, `duration_ms`) and scored by `evals/` |

The monitor loop is **regex-based and costs zero LLM tokens**. The LLM is only
called when a human clicks *Diagnose* or *Investigate*.

## Architecture

```
                     ┌──────────────────── docker compose ────────────────────┐
  user browser ─────▶│ frontend (React/Vite/Tailwind → nginx)                  │
                     │        │ /api, /ws                                    │
                     │        ▼                                             │
                     │ backend (FastAPI) ── SQLite: incidents, sessions,     │
                     │   │  RCA engine        messages, approvals, docs      │
                     │   │  agent loop                                       │
                     │   ▼                                                  │
                     │ monitor (cron loop, regex, zero LLM) ◀── shared log volume
                     │                                                       │
                     │ demo system:  web → gateway → orders → payments → postgres
                     │                                  └──▶ inventory → redis
                     │ injector: fault file written by backend / UI          │
                     └───────────────────────────────────────────────────────┘
```

- **Trace propagation:** every service forwards `x-trace-id` / `x-span-id`, so a
  single checkout is one trace across five services.
- **First-failure attribution:** the RCA engine builds a span tree per trace,
  computes self time (`span latency − downstream latency`), and blames the
  deepest service that both owns errors and owns the latency. Upstream callers
  that merely report "downstream failed" are discounted.
- **Grounded LLM:** the model receives the pre-computed evidence pack, never raw
  logs, and must cite it. Without an API key the deterministic diagnosis still
  works.

## Quickstart

One command sets everything up (first run) and starts it (every run):

```bash
./run.sh
```

That is idempotent: on a fresh machine it checks Docker, creates
`backend/backend.env` from the example if missing, builds and starts the whole
stack, and seeds the demo docs. On a machine where it already exists it simply
starts it and prints the links.

```text
Dashboard   http://localhost:5173
Injector    http://localhost:5173/injector.html
Backend API http://localhost:8090
Demo app    http://localhost:8001/checkout
```

Other commands:

```bash
./run.sh up        # setup + start (default)
./run.sh down      # stop (keeps data)
./run.sh restart
./run.sh logs
./run.sh status
NO_BUILD=1 ./run.sh up   # skip the image build
```

Requirements: Docker Engine (or Docker Desktop) with the Compose plugin,
`bash` and `curl`. If Docker is missing on Linux, the script offers to install
it with the right package manager; on macOS it points you at Docker Desktop.

Open the **Injector** and click a scenario (for example *Payments DB latency*),
then open the incident in the dashboard and hit **Diagnose**.

`make up` / `make evals` still work as shortcuts.

### LLM configuration

The client is OpenAI-compatible; put your provider in `backend/backend.env`:

```
LLM_BASE_URL=https://opencode.ai/inference/go/v1
LLM_API_KEY=...
LLM_MODEL=subq-savant-1.4-free
```

OpenCode Go serves at `https://opencode.ai/inference/go/v1` and asks for an
`x-opencode-session` header (the app sends the session id automatically).
Restart the backend after editing the file (`docker compose up -d --force-recreate backend`).

You can also change the model at runtime: **Settings → Model** pings the
provider for its live model list (nothing is hardcoded) and applies the
selection without a restart. Without a key, everything still works in
deterministic mode.

## Error groups and system-wide triage

Identical errors are tracked as one durable **error group** (service + rule +
normalized template) with a count, first/last seen, status and resolution time,
instead of spawning endless incidents. Groups are resolved by a manual
**Resolve**, by auto-recovery, or by an executed fix, and reopen if the same
error returns. The agent sees this history through `get_error_groups`, so it
does not re-report solved errors.

**History → Diagnose whole system** runs one LLM investigation over every open
group, in a normal session you can reopen later.

## Demo walkthrough

See [`demo/DEMO.md`](demo/DEMO.md) for the 3-minute script.

## Evaluations

```bash
python3 evals/run_evals.py
```

Seven injected-fault scenarios, scored on root-cause accuracy, exact blast radius,
affected-user percentage and loudest-service sanity:

```
scenario               root  blast  users  loudest    t+fail  compute
---------------------------------------------------------------------
payments-db-latency    ok    ok     ok     ok          10.9s    1.05s
inventory-crash        ok    ok     ok     ok           0.9s    1.01s
payments-bad-deploy    ok    ok     ok     ok           6.1s    1.04s
redis-down             ok    ok     ok     ok           1.1s    1.06s
gateway-latency        ok    ok     ok     ok           5.2s    1.01s
shadow-error           ok    ok     ok     ok          10.3s    1.01s
simultaneous-errors    ok    ok     ok     ok          20.5s    1.01s

accuracy: 7/7
median compute time: 1.01s  (includes the runner's 1s status poll)
median time from failure to diagnosis: 6.1s
```

That table is the deterministic engine (no LLM key). With the LLM configured,
each diagnosis adds roughly 60–110 s of model latency. The model may refine the
root cause but cannot override a span-tree suspect with less than 75% of the top
score; that guard is unit-tested in `backend/tests/test_diagnose.py`.

`shadow-error` injects a noisy-but-harmless error into `web` alongside a real
`payments` fault: the loudest service is not the root cause. `simultaneous-errors`
injects two independent faults and asserts the root is one of them and the blast
radius contains both affected paths.

## Safety model

- Commands are classified server-side into an allowlist, unknown, or destructive
  regex matches (`rm -rf /`, `mkfs`, `dd of=/dev/*`, fork bombs, …).
- Destructive commands need an extra explicit confirmation even after approval.
- The four permission scopes are persisted and revocable; `allow_always` rules
  are listed in the Approvals tab.
- sudo passwords are sent to the simulated executor over the local API and are never
  stored, logged, or written to the audit trail.
- A global executor pause switch exists in the UI.
- **The executor in this demo is simulated**: it prints realistic transcripts
  and clears the injected fault so recovery is visible, but it never runs host
  commands.

## Layout

```
services/    5 demo microservices (shared image, one per SERVICE_NAME)
monitor/     zero-LLM cron loop: tail → regex → cluster → incident
backend/     FastAPI: incidents, sessions, RCA, agent, approvals, docs
frontend/    React + Vite + Tailwind dashboard
evals/       scenario runner + scoring
demo/        demo script and generated demo docs
```

## Notes / limitations

- The simulated executor is intentional for the demo (see Safety model).
- Image diagrams are OCR'd (tesseract); text-based PDF diagrams are parsed out of
  the box. If OCR finds nothing, the Docs tab offers a paste-text fallback.
- `docker-compose.mock-llm.yml` starts a deterministic mock model to test the LLM
  plumbing without an API key (`make mock-llm-up`).
