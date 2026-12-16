# 3-minute demo script

## Setup (before the judges arrive)

```bash
make up          # stack running
make seed        # architecture diagram + runbooks loaded
open http://localhost:5173
```

Keep the **Overview** tab open. Optionally open **Live Logs** in a second tab.

## The pitch (30s)

> "When an outage happens, every service screams at once. Engineers waste minutes
> finding which one actually broke first. Triage watches the logs for free,
> pinpoints the first failure in seconds, shows the blast radius, and proposes a
> fix that never runs without approval."

## The demo (2 min)

1. **Overview** is green, logs are streaming, incidents: 0.
2. Click **Payments DB latency** in *Demo controls*.
3. Within seconds the incident feed fills up. Point out that the alerts are on
   `web`, `gateway` and `orders` — the loud ones.
4. Click **Open** on any incident. Note the `T+` timer.
5. Click **Diagnose**.
   - Root cause: **payments** (not the service that alerted).
   - Confidence + evidence: self time ~3s, blamed by its callers.
   - Blast radius: orders → gateway → web.
6. Type context: *"payments v1.4.2 deployed 12 minutes ago"* → **Send & investigate**.
   - The tool timeline runs: health, log search, runbook lookup.
7. In the **Fixes** panel, click **Propose for approval**.
   - Preview modal: exact command, why, expected effect, rollback, risk.
   - Choose **Allow once** → Approve.
   - (Optional) show the sudo variant: pick a fix with `sudo`, enter a password,
     show allow once / always / session / deny.
8. The simulated executor prints its transcript, the injected fault clears, and
   the dashboard goes green again. The audit log records the decision.
9. Open **History**: the session is saved; archive/reopen it.

## Backup lines

- If the live LLM is unavailable: "it falls back to deterministic diagnosis, the
  demo never dies."
- If someone asks about real execution: "the executor is simulated on purpose;
  the permission model, classification and audit trail are fully real."
- Dangerous-command guard: propose `rm -rf /` and show it classified critical
  with an extra confirmation required.
