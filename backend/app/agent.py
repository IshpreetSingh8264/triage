import asyncio
import json
import math
import time
from collections import defaultdict

from sqlmodel import Session as DbSession, select

from . import config
from .approvals_service import create_approval
from .db import engine
from .faults import read_faults
from .groups import list_groups
from .llm_runtime import session_var
from .models import ChatSession, Doc, Incident, Message
from .rca.llm import available, chat_stream
from .rca.logs_reader import read_entries
from .rca.retrieval import retrieve
from .rca.topology import blast_radius, load_topology
from .rca.traces import parse_ts
from .store import add_message, message_dict
from .ws import hub

MAX_STEPS = 8

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "search_logs",
            "description": "Search recent log lines, optionally for one service and a text pattern.",
            "parameters": {
                "type": "object",
                "properties": {
                    "service": {"type": "string"},
                    "pattern": {"type": "string"},
                    "minutes": {"type": "integer", "default": 10},
                    "limit": {"type": "integer", "default": 30},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_service_health",
            "description": "Health of every service: injected faults, error rate and p95 latency.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_topology",
            "description": "The service dependency graph.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_runbook",
            "description": "Retrieve the most relevant runbook excerpts for a query.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_deploy_history",
            "description": "Recent deploy metadata per service (simulated in the demo).",
            "parameters": {
                "type": "object",
                "properties": {"service": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_metrics",
            "description": "Error count, error rate and p95 latency per service over the last 10 minutes.",
            "parameters": {
                "type": "object",
                "properties": {"service": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_trace",
            "description": "Reconstruct one trace by id: spans, services, error counts and max latency per span.",
            "parameters": {
                "type": "object",
                "properties": {"trace_id": {"type": "string"}},
                "required": ["trace_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_runbook_section",
            "description": "Retrieve the most relevant runbook section, optionally restricted to one document name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "name": {"type": "string"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_blast_radius",
            "description": "Which services depend on a given service (transitive), plus affected endpoints and traffic share.",
            "parameters": {
                "type": "object",
                "properties": {"service": {"type": "string"}},
                "required": ["service"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_fault_history",
            "description": "Currently injected faults plus the most recent incidents recorded in the database.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_error_groups",
            "description": "Tracked error signatures with counts and resolution history (open/recovered/resolved). Use this so already-solved errors are not re-reported.",
            "parameters": {
                "type": "object",
                "properties": {
                    "status": {"type": "string"},
                    "limit": {"type": "integer"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_fix",
            "description": "Create a fix proposal for the engineer to approve. Nothing runs until they approve.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "command": {"type": "string"},
                    "why": {"type": "string"},
                    "target_service": {"type": "string"},
                    "expected_effect": {"type": "string"},
                    "rollback": {"type": "string"},
                },
                "required": ["title", "command", "target_service"],
            },
        },
    },
]


def _entries(minutes=10):
    return read_entries(config.LOG_DIR, time.time() - minutes * 60)


def tool_search_logs(service="", pattern="", minutes=10, limit=30):
    entries = _entries(minutes)
    out = []
    for entry in reversed(entries):
        if service and entry.get("service") != service:
            continue
        if pattern and pattern.lower() not in json.dumps(entry).lower():
            continue
        out.append(
            {
                "ts": entry.get("ts"),
                "service": entry.get("service"),
                "level": entry.get("level"),
                "msg": entry.get("msg"),
            }
        )
        if len(out) >= limit:
            break
    return {"matches": out, "count": len(out)}


def _metrics(minutes=2):
    entries = _entries(minutes)
    stats = defaultdict(
        lambda: {"requests": 0, "errors": 0, "latencies": []}
    )
    for entry in entries:
        service = entry.get("service", "?")
        if entry.get("msg") == "checkout completed":
            stats[service]["requests"] += 1
            if entry.get("latency_ms"):
                stats[service]["latencies"].append(float(entry["latency_ms"]))
        if entry.get("level") == "ERROR":
            stats[service]["errors"] += 1
    out = {}
    for service, data in stats.items():
        latencies = sorted(data["latencies"])
        if latencies:
            index = min(len(latencies) - 1, max(0, math.ceil(0.95 * len(latencies)) - 1))
            p95 = latencies[index]
        else:
            p95 = 0.0
        total = data["requests"] + data["errors"]
        error_rate = min(1.0, data["errors"] / total) if total else 0.0
        out[service] = {
            "requests": data["requests"],
            "errors": data["errors"],
            "error_rate": round(error_rate, 2),
            "p95_latency_ms": round(p95, 1),
        }
    return out


def tool_get_metrics(service=""):
    metrics = _metrics(10)
    if service:
        return {service: metrics.get(service, {})}
    return metrics


def tool_get_service_health():
    faults = read_faults()
    metrics = _metrics(2)
    entries = _entries(2)
    now = time.time()
    last_error = {}
    for entry in entries:
        if entry.get("level") != "ERROR":
            continue
        service = entry.get("service")
        last_error[service] = max(last_error.get(service, 0), parse_ts(entry.get("ts")))

    health = {}
    for service in load_topology()["nodes"]:
        m = metrics.get(service, {})
        quiet_for = now - last_error.get(service, 0)
        if service in faults:
            status = "fault_injected"
        elif m.get("error_rate", 0) > 0.2:
            status = "erroring" if quiet_for < 30 else "recovering"
        elif service in last_error and quiet_for < 120:
            status = "recovering"
        elif m.get("p95_latency_ms", 0) > 1000:
            status = "degraded"
        else:
            status = "healthy"
        health[service] = {
            "status": status,
            "injected_fault": faults.get(service),
            **m,
        }
    return health


def tool_get_topology():
    topology = load_topology()
    return {
        name: spec.get("depends_on", [])
        for name, spec in topology["nodes"].items()
    }


def tool_read_runbook(query=""):
    with DbSession(engine) as db:
        docs = db.exec(select(Doc)).all()
    return {"matches": retrieve(query, docs, k=3)}


def tool_get_deploy_history(service=""):
    faults = read_faults()
    history = {}
    for name in load_topology()["nodes"]:
        if service and name != service:
            continue
        if name in faults:
            history[name] = {
                "version": "v1.4.2",
                "deployed_minutes_ago": 12,
                "status": "recent",
                "note": "simulated deploy metadata",
            }
        else:
            history[name] = {
                "version": "v1.4.1",
                "deployed_hours_ago": 30,
                "status": "stable",
                "note": "simulated deploy metadata",
            }
    return history


def tool_get_trace(trace_id=""):
    entries = _entries(15)
    lines = [e for e in entries if trace_id and e.get("trace_id") == trace_id]
    spans = {}
    for entry in lines:
        key = entry.get("span_id") or "?"
        span = spans.setdefault(
            key,
            {
                "service": entry.get("service"),
                "parent": entry.get("parent_span_id"),
                "errors": 0,
                "max_latency_ms": 0.0,
            },
        )
        if entry.get("level") == "ERROR":
            span["errors"] += 1
        span["max_latency_ms"] = max(
            span["max_latency_ms"], float(entry.get("latency_ms") or 0)
        )
    return {
        "trace_id": trace_id,
        "line_count": len(lines),
        "spans": list(spans.values()),
        "lines": [
            {
                "ts": e.get("ts"),
                "service": e.get("service"),
                "level": e.get("level"),
                "msg": e.get("msg"),
            }
            for e in lines[:40]
        ],
    }


def tool_read_runbook_section(query="", name=""):
    with DbSession(engine) as db:
        docs = db.exec(select(Doc)).all()
    if name:
        docs = [doc for doc in docs if name.lower() in doc.name.lower()]
    return {"query": query, "matches": retrieve(query, docs, k=2)}


def tool_get_blast_radius(service=""):
    topology = load_topology()
    if service not in topology["nodes"]:
        return {
            "error": f"unknown service {service}",
            "services": list(topology["nodes"]),
        }
    return blast_radius(topology, service)


def tool_get_fault_history():
    with DbSession(engine) as db:
        incidents = db.exec(
            select(Incident).order_by(Incident.created_at.desc()).limit(8)
        ).all()
    return {
        "active_faults": read_faults(),
        "recent_incidents": [
            {
                "service": item.service,
                "title": item.title,
                "count": item.count,
                "status": item.status,
                "created_at": item.created_at.isoformat(),
            }
            for item in incidents
        ],
    }


def tool_get_error_groups(status="open", limit=20):
    groups = list_groups(status=status or None, limit=int(limit))
    return [
        {
            "service": group.service,
            "template": group.template[:120],
            "count": group.count,
            "status": group.status,
            "first_seen": group.first_seen,
            "last_seen": group.last_seen,
            "resolved_at": group.resolved_at.isoformat() if group.resolved_at else None,
            "resolved_by": group.resolved_by,
        }
        for group in groups
    ]


async def execute_tool(name: str, args: dict, session_id: str):
    if name == "propose_fix":
        approval = await create_approval(session_id, args)
        if not approval:
            return {"error": "could not create approval"}
        return {
            "approval_id": approval.id,
            "status": "pending_engineer_approval",
            "risk": approval.risk,
            "requires_sudo": approval.requires_sudo,
            "message": "Nothing will run until the engineer approves it in the UI.",
        }

    funcs = {
        "search_logs": tool_search_logs,
        "get_service_health": tool_get_service_health,
        "get_topology": tool_get_topology,
        "read_runbook": tool_read_runbook,
        "read_runbook_section": tool_read_runbook_section,
        "get_deploy_history": tool_get_deploy_history,
        "get_metrics": tool_get_metrics,
        "get_trace": tool_get_trace,
        "get_blast_radius": tool_get_blast_radius,
        "get_fault_history": tool_get_fault_history,
        "get_error_groups": tool_get_error_groups,
    }
    func = funcs.get(name)
    if not func:
        return {"error": f"unknown tool {name}"}
    try:
        return await asyncio.to_thread(func, **args)
    except Exception as exc:
        return {"error": str(exc)}


def _system_prompt(
    chat_session: ChatSession, incident: Incident | None, diagnosis: dict
) -> str:
    topology = tool_get_topology()
    return f"""You are the on-call investigation agent for a microservice system.
Investigate step by step with the provided tools, then give a concise, evidence-based
answer: what is the root cause, what is affected, and which fix should be approved.

Topology (service -> dependencies): {json.dumps(topology)}
Open incident: {json.dumps(incident.model_dump(mode="json") if incident else None, default=str)[:1500]}
Latest diagnosis: {json.dumps(diagnosis, default=str)[:3500]}

Rules:
- Never claim a fact you did not get from a tool result.
- Prefer the root cause over the loudest error.
- Only call propose_fix when you have a concrete, justified command.
- Nothing executes without engineer approval; say so when you propose a fix.
- Finish with a short markdown summary."""


async def run_investigation(session_id: str, max_steps: int | None = None):
    session_var.set(session_id)
    await hub.broadcast(
        {"type": "agent", "status": "running", "session_id": session_id}
    )
    try:
        with DbSession(engine) as db:
            chat_session = db.get(ChatSession, session_id)
            if not chat_session:
                raise ValueError("session not found")
            incident = (
                db.get(Incident, chat_session.incident_id)
                if chat_session.incident_id
                else None
            )
            history = db.exec(
                select(Message)
                .where(Message.session_id == session_id)
                .order_by(Message.created_at)
            ).all()

        latest_context = ""
        diagnosis = {}
        for message in reversed(history):
            if message.role == "user" and not latest_context:
                latest_context = message.content
            if message.kind == "diagnosis" and not diagnosis:
                diagnosis = json.loads(message.data_json or "{}")

        system = _system_prompt(chat_session, incident, diagnosis)
        user = (
            "Investigate the incident"
            + (f". Extra context from the engineer: {latest_context}" if latest_context else ".")
        )

        steps = 0
        if available():
            messages = [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ]
            final_text = None
            budget = max(1, min(16, max_steps or config.AGENT_MAX_STEPS))
            for step in range(budget):
                steps = step + 1
                content, tool_calls = await chat_stream(
                    messages,
                    tools=TOOL_SCHEMAS,
                    on_token=lambda text: hub.broadcast(
                        {"type": "token", "session_id": session_id, "text": text}
                    ),
                )
                if tool_calls:
                    messages.append(
                        {
                            "role": "assistant",
                            "content": content or "",
                            "tool_calls": [
                                {
                                    "id": call["id"],
                                    "type": "function",
                                    "function": {
                                        "name": call["name"],
                                        "arguments": call["arguments"],
                                    },
                                }
                                for call in tool_calls
                            ],
                        }
                    )
                    for call in tool_calls:
                        try:
                            args = json.loads(call["arguments"] or "{}")
                        except ValueError:
                            args = {}
                        result = await execute_tool(call["name"], args, session_id)
                        await _emit_step(
                            session_id, steps, call["name"], args, result
                        )
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": call["id"],
                                "content": json.dumps(result, default=str)[:6000],
                            }
                        )
                else:
                    final_text = content or "Investigation finished."
                    break
            if final_text is None:
                final_text = (
                    "Investigation reached the step limit. See the tool results above."
                )
        else:
            final_text = await _heuristic_investigation(session_id)

        message = add_message(
            session_id,
            "assistant",
            "investigation",
            final_text,
            {
                "steps": steps,
                "mode": "llm" if available() else "heuristic",
                "max_steps": max_steps or config.AGENT_MAX_STEPS,
            },
        )
        await hub.broadcast(
            {
                "type": "message",
                "session_id": session_id,
                "message": message_dict(message),
            }
        )
        await hub.broadcast(
            {"type": "agent", "status": "done", "session_id": session_id}
        )
    except Exception as exc:
        import traceback

        traceback.print_exc()
        await hub.broadcast(
            {
                "type": "agent",
                "status": "error",
                "session_id": session_id,
                "error": str(exc),
            }
        )
        reply = add_message(
            session_id,
            "assistant",
            "text",
            f"Investigation failed: {exc}",
        )
        await hub.broadcast(
            {
                "type": "message",
                "session_id": session_id,
                "message": message_dict(reply),
            }
        )


async def _emit_step(session_id, n, tool, args, result):
    preview = json.dumps(result, default=str)[:1200]
    message = add_message(
        session_id,
        "assistant",
        "tool",
        f"{tool}({json.dumps(args, default=str)[:200]})",
        {"tool": tool, "args": args, "result": json.loads(preview) if _is_json(preview) else preview},
    )
    await hub.broadcast(
        {
            "type": "agent",
            "status": "step",
            "session_id": session_id,
            "step": {"n": n, "tool": tool, "args": args, "result_preview": preview},
        }
    )
    await hub.broadcast(
        {
            "type": "message",
            "session_id": session_id,
            "message": message_dict(message),
        }
    )


def _is_json(text):
    try:
        json.loads(text)
        return True
    except ValueError:
        return False


async def _heuristic_investigation(session_id: str) -> str:
    health = await asyncio.to_thread(tool_get_service_health)
    unhealthy = {
        name: data
        for name, data in health.items()
        if data["status"] != "healthy"
    }
    priority = {"fault_injected": 0, "erroring": 1, "degraded": 2}
    suspect = min(
        unhealthy,
        key=lambda name: (
            priority.get(unhealthy[name]["status"], 9),
            -unhealthy[name].get("error_rate", 0),
        ),
        default=None,
    )
    lines = ["**Investigation (heuristic mode)**", ""]
    if suspect:
        logs = await asyncio.to_thread(
            tool_search_logs, suspect, "error", 10, 5
        )
        runbook = await asyncio.to_thread(
            tool_read_runbook, f"{suspect} error timeout"
        )
        deploys = await asyncio.to_thread(tool_get_deploy_history, suspect)
        await _emit_step(session_id, 1, "get_service_health", {}, health)
        await _emit_step(session_id, 2, "search_logs", {"service": suspect}, logs)
        await _emit_step(
            session_id, 3, "read_runbook", {"query": suspect}, runbook
        )
        await _emit_step(
            session_id, 4, "get_deploy_history", {"service": suspect}, deploys
        )
        lines.append(
            f"Unhealthy services: {', '.join(f'{k} ({v['status']})' for k, v in unhealthy.items())}"
        )
        lines.append(f"Most suspicious: **{suspect}**")
        if runbook["matches"]:
            lines.append(
                f"Runbook match: {runbook['matches'][0]['name']} — "
                f"{runbook['matches'][0]['text'][:300]}…"
            )
        lines.append(
            "Add an LLM endpoint (LLM_BASE_URL / LLM_API_KEY / LLM_MODEL) for full agent reasoning."
        )
    else:
        lines.append("All services look healthy in the last 10 minutes.")
    return "\n".join(lines)
