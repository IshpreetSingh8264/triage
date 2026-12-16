import asyncio
import json
import re
import time

from sqlmodel import Session as DbSession, select

from . import config
from .db import engine
from .llm_runtime import session_var
from .models import ChatSession, Doc, Incident, Setting
from .rca.evidence import build_evidence, evidence_json
from .rca.fixes import suggest_fixes
from .rca.llm import available, chat_json, parse_json
from .rca.logs_reader import read_entries
from .rca.retrieval import retrieve
from .rca.topology import blast_radius, load_topology
from .store import add_message, message_dict
from .ws import hub

CITE_RE = re.compile(r"\[([a-z]+:[^\]\s]+)\]")

SYSTEM_PROMPT = """You are a senior SRE doing root-cause analysis of an outage.
You receive a structured evidence pack: an incident alert, error templates per
service, a span-tree analysis that ranks suspects by first-failure attribution,
self time and error causality, and a citation_catalog.

Answer with JSON only, in this exact shape:
{
  "root_cause_service": "<one service from the topology>",
  "confidence": <0..1>,
  "summary": "<2-4 sentences: what broke, why, and how it cascaded>",
  "evidence": ["<short bullet citing concrete numbers> [citation-id]"],
  "blast_radius_explanation": "<who is affected and why>",
  "fixes": [
    {"title": "...", "command": "...", "why": "...", "risk": "low|medium|high",
     "rollback": "...", "requires_sudo": false, "expected_effect": "..."}
  ],
  "caveats": ["<what you are not sure about>"]
}

Rules:
- Use only the evidence provided; never invent hosts or services.
- EVERY evidence bullet must end with at least one citation id in square
  brackets, taken from citation_catalog (svc:<name>, log:<n>, trace:<id>,
  runbook:<doc_id>). Bullets without a valid citation are rejected.
- The suspect ranking is computed from span trees: prefer the top-ranked
  service unless the evidence clearly contradicts it.
- Keep fixes to commands a human can review before running."""


def _normalize(diagnosis: dict, evidence: dict, topology: dict, source: str) -> dict:
    suspects = evidence.get("suspects") or []
    top = next((item for item in suspects if (item.get("blame") or 0) > 0), None)
    llm_root = diagnosis.get("root_cause_service")
    root = llm_root
    override_rejected = None
    if source == "llm" and llm_root and top:
        by_name = {item["service"]: item for item in suspects}
        chosen = by_name.get(llm_root)
        if not chosen or (chosen.get("score") or 0) < 0.75 * (top.get("score") or 0):
            # The model may refine the root cause, but it cannot overrule a
            # clearly stronger span-tree signal.
            override_rejected = llm_root
            root = top["service"]
    if not root or root not in topology["nodes"]:
        root = top["service"] if top else "unknown"

    catalog = evidence.get("citation_catalog") or {}
    heuristic_conf = float((evidence.get("confidence") or {}).get("score", 0.3))
    llm_conf = diagnosis.get("confidence")
    if source == "llm" and isinstance(llm_conf, (int, float)):
        confidence = round(0.5 * float(llm_conf) + 0.5 * heuristic_conf, 2)
        confidence_source = "blended: model estimate + deterministic factors"
    else:
        confidence = round(heuristic_conf, 2)
        confidence_source = "deterministic factors"
    confidence = max(0.0, min(1.0, confidence))

    kept, rejected, citations = [], [], {}
    for item in diagnosis.get("evidence") or []:
        if not isinstance(item, str):
            continue
        valid = [cid for cid in CITE_RE.findall(item) if cid in catalog]
        if valid:
            kept.append(item)
            for cid in valid:
                citations[cid] = catalog[cid]
        else:
            rejected.append(item)

    if not kept:
        fallback_reasons = top["reasons"][:3] if top else ["no failing traces in the window"]
        kept = [
            f"{reason} [svc:{root}]" if f"svc:{root}" in catalog else reason
            for reason in fallback_reasons
        ]
        if f"svc:{root}" in catalog:
            citations[f"svc:{root}"] = catalog[f"svc:{root}"]

    blast = blast_radius(topology, root) if root in topology["nodes"] else {}
    fixes = diagnosis.get("fixes") or []
    if not fixes and root != "unknown":
        fixes = suggest_fixes(root, evidence.get("error_templates", {}))
    if root == "unknown":
        fixes = []

    loudest = (evidence.get("loudest") or {}).get("service")
    fallback_summary = (
        f"No clear root cause in this incident window. The loudest service was {loudest or 'unknown'}, "
        "but no service owns the first failure or the self time. Add context (deploy time, config change) "
        "or widen the window."
        if root == "unknown"
        else f"Most likely root cause: {root}. "
        + (f"Evidence: {'; '.join(top['reasons'])}." if top else "")
    )

    return {
        "root_cause_service": root,
        "confidence": confidence,
        "confidence_source": confidence_source,
        "confidence_factors": (evidence.get("confidence") or {}).get("factors", {}),
        "confidence_heuristic": heuristic_conf,
        "confidence_llm": llm_conf if isinstance(llm_conf, (int, float)) else None,
        "summary": diagnosis.get("summary") or fallback_summary,
        "evidence": kept,
        "citations": citations,
        "rejected_claims": rejected,
        "loudest": evidence.get("loudest"),
        "blast_radius": {
            **blast,
            "explanation": diagnosis.get("blast_radius_explanation")
            or (
                f"{root} failing affects {', '.join(blast.get('affected_services') or []) or 'no dependents'} "
                f"({blast.get('affected_users_pct', 0)}% of checkout traffic)."
            ),
        },
        "fixes": fixes,
        "caveats": (
            ([f"the model suggested {override_rejected}, but the span evidence points to {root}"] if override_rejected else [])
            + (diagnosis.get("caveats") or [])
        ),
        "llm_override_rejected": override_rejected,
        "source": source,
        "suspects": suspects,
    }


async def run_diagnosis(session_id: str):
    started = time.perf_counter()
    session_var.set(session_id)
    await hub.broadcast(
        {"type": "diagnosis", "status": "running", "session_id": session_id}
    )
    try:
        with DbSession(engine) as db:
            chat = db.get(ChatSession, session_id)
            incident = (
                db.get(Incident, chat.incident_id)
                if chat and chat.incident_id
                else None
            )
        if not chat:
            raise ValueError("session not found")

        with DbSession(engine) as db:
            docs = db.exec(select(Doc)).all()

        extra_edges = []
        for doc in docs:
            try:
                parsed = json.loads(doc.topology_json or "{}")
            except ValueError:
                continue
            extra_edges.extend(parsed.get("edges") or [])

        since = (
            incident.first_seen - 15 if incident else time.time() - 300
        )
        until = incident.last_seen + 15 if incident else None
        entries = await asyncio.to_thread(
            read_entries, config.LOG_DIR, since, until
        )
        topology = load_topology(extra_edges)
        evidence = build_evidence(incident, entries, topology)

        query = " ".join(
            [
                incident.title if incident else "",
                evidence.get("top_suspect") or "",
                " ".join(
                    msg
                    for msg, _ in evidence.get("error_templates", {})
                    .get(evidence.get("top_suspect"), [])[:3]
                ),
                " ".join(
                    msg
                    for svc, items in evidence.get("error_templates", {}).items()
                    if svc != evidence.get("top_suspect")
                    for msg, _ in items[:1]
                ),
            ]
        )
        evidence["runbook_matches"] = await asyncio.to_thread(
            retrieve, query, docs, 3
        )
        for match in evidence["runbook_matches"]:
            evidence["citation_catalog"][f"runbook:{match['doc_id']}"] = {
                "kind": "runbook",
                "label": match["name"],
                "detail": {"score": match["score"], "text": match["text"][:600]},
            }

        from .groups import list_groups

        open_groups = await asyncio.to_thread(list_groups, "open", 10)
        evidence["error_groups"] = [
            {
                "id": group.id,
                "service": group.service,
                "template": group.template[:120],
                "count": group.count,
                "status": group.status,
                "first_seen": group.first_seen,
                "last_seen": group.last_seen,
            }
            for group in open_groups
        ]
        for group in open_groups:
            evidence["citation_catalog"][f"group:{group.id}"] = {
                "kind": "group",
                "label": f"{group.service}: {group.template[:60]}",
                "detail": {
                    "count": group.count,
                    "status": group.status,
                    "first_seen": group.first_seen,
                    "last_seen": group.last_seen,
                },
            }

        evidence_message = add_message(
            session_id, "assistant", "evidence", "Evidence pack", evidence
        )
        await hub.broadcast(
            {
                "type": "message",
                "session_id": session_id,
                "message": message_dict(evidence_message),
            }
        )

        source = "heuristic"
        diagnosis = {}
        if available():
            raw = await chat_json(SYSTEM_PROMPT, evidence_json(evidence))
            diagnosis = parse_json(raw)
            source = "llm" if diagnosis else "heuristic"

        result = _normalize(diagnosis, evidence, topology, source)
        result["duration_ms"] = round((time.perf_counter() - started) * 1000)
        if incident:
            result["time_since_failure_s"] = round(time.time() - incident.first_seen, 1)
        message = add_message(
            session_id, "assistant", "diagnosis", result["summary"], result
        )
        await hub.broadcast(
            {
                "type": "message",
                "session_id": session_id,
                "message": message_dict(message),
            }
        )
        await hub.broadcast(
            {
                "type": "diagnosis",
                "status": "done",
                "session_id": session_id,
                "diagnosis": result,
            }
        )

        with DbSession(engine) as db:
            value = json.dumps(
                {
                    "session_id": session_id,
                    "root": result["root_cause_service"],
                    "duration_ms": result["duration_ms"],
                    "time_since_failure_s": result.get("time_since_failure_s"),
                    "confidence": result["confidence"],
                }
            )
            setting = db.get(Setting, "last_diagnosis")
            if setting:
                setting.value = value
            else:
                setting = Setting(key="last_diagnosis", value=value)
            db.add(setting)
            db.commit()
    except Exception as exc:
        import traceback

        traceback.print_exc()
        await hub.broadcast(
            {
                "type": "diagnosis",
                "status": "error",
                "session_id": session_id,
                "error": str(exc),
            }
        )
