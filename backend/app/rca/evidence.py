import json
import math
from datetime import datetime, timezone

from .logs_reader import error_templates
from .topology import blast_radius
from .traces import analyze


def _finite(value):
    """Replace NaN/Infinity recursively: strict JSON parsers reject them."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: _finite(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(item) for item in value]
    return value


def _confidence(report: dict) -> dict:
    ranking = [item for item in report["ranking"] if item["blame"] > 0]
    if not ranking:
        return {"score": 0.1, "factors": {"self_time_share": 0, "trace_agreement": 0, "error_density": 0}}

    top = ranking[0]
    total_self = sum(item["max_self_ms"] for item in ranking) or 1
    self_share = top["max_self_ms"] / total_self
    trace_agreement = top["traces_blamed"] / max(1, report["error_traces"])
    total_errors = sum(item["error_lines"] for item in ranking) or 1
    error_density = top["error_lines"] / total_errors

    score = 0.2 + 0.4 * self_share + 0.25 * trace_agreement + 0.15 * error_density
    return {
        "score": round(min(0.95, score), 2),
        "factors": {
            "self_time_share": round(self_share, 2),
            "trace_agreement": round(trace_agreement, 2),
            "error_density": round(error_density, 2),
        },
    }


def _citation_catalog(entries, report) -> dict:
    catalog = {}
    for item in report["ranking"]:
        catalog[f"svc:{item['service']}"] = {
            "kind": "service",
            "label": item["service"],
            "detail": {
                "verdict": item["verdict"],
                "score": item["score"],
                "max_self_ms": item["max_self_ms"],
                "error_lines": item["error_lines"],
                "reasons": item["reasons"],
            },
        }

    error_entries = [entry for entry in entries if entry.get("level") == "ERROR"][:20]
    for index, entry in enumerate(error_entries, 1):
        catalog[f"log:{index}"] = {
            "kind": "log",
            "label": f"{entry.get('service')} · {(entry.get('msg') or '')[:70]}",
            "detail": {
                "ts": entry.get("ts"),
                "service": entry.get("service"),
                "msg": entry.get("msg"),
                "error_type": entry.get("error_type"),
                "trace_id": entry.get("trace_id"),
                "span_id": entry.get("span_id"),
            },
        }

    by_trace = {}
    for entry in error_entries:
        trace_id = entry.get("trace_id")
        if trace_id:
            by_trace.setdefault(trace_id, []).append(entry)
    for trace_id, lines in list(by_trace.items())[:5]:
        catalog[f"trace:{trace_id}"] = {
            "kind": "trace",
            "label": f"trace {trace_id[:10]}… · {len(lines)} errors",
            "detail": {
                "trace_id": trace_id,
                "services": sorted({line.get("service") for line in lines}),
                "first_error": lines[0].get("msg"),
            },
        }
    return catalog


def build_evidence(incident, entries: list[dict], topology: dict) -> dict:
    report = analyze(entries)
    ranking = report["ranking"]
    top = next(
        (item for item in ranking if item["service"] == report["top_suspect"]), None
    )
    blast = blast_radius(topology, top["service"]) if top else None
    confidence = _confidence(report)

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "incident": {
            "id": incident.id if incident else None,
            "service": incident.service if incident else None,
            "title": incident.title if incident else None,
            "severity": incident.severity if incident else None,
            "sample": incident.sample if incident else None,
            "first_seen": incident.first_seen if incident else None,
        },
        "window": {
            "entries": len(entries),
            "error_entries": sum(1 for e in entries if e.get("level") == "ERROR"),
            "services_seen": sorted({e.get("service") for e in entries if e.get("service")}),
        },
        "error_templates": error_templates(entries),
        "trace_analysis": report,
        "suspects": ranking,
        "top_suspect": top["service"] if top else None,
        "loudest": report["loudest"],
        "confidence": confidence,
        "blast_radius": blast,
        "topology": {
            name: spec.get("depends_on", [])
            for name, spec in topology["nodes"].items()
        },
        "citation_catalog": _citation_catalog(entries, report),
    }


def _compact_evidence(evidence: dict) -> dict:
    catalog = {}
    for cid, item in (evidence.get("citation_catalog") or {}).items():
        detail = item.get("detail") or {}
        catalog[cid] = {
            "kind": item.get("kind"),
            "label": str(item.get("label") or "")[:140],
            "detail": (
                {
                    key: (str(value)[:200] if isinstance(value, str) else value)
                    for key, value in list(detail.items())[:8]
                }
                if isinstance(detail, dict)
                else str(detail)[:200]
            ),
        }

    suspects = [
        {
            "service": item.get("service"),
            "score": item.get("score"),
            "blame": item.get("blame"),
            "error_lines": item.get("error_lines"),
            "traces_blamed": item.get("traces_blamed"),
            "max_self_ms": item.get("max_self_ms"),
            "verdict": item.get("verdict"),
            "reasons": [str(reason)[:180] for reason in (item.get("reasons") or [])[:4]],
        }
        for item in (evidence.get("suspects") or [])[:8]
    ]

    error_templates = {
        service: [[str(msg)[:140], count] for msg, count in items[:3]]
        for service, items in list((evidence.get("error_templates") or {}).items())[:6]
    }

    runbooks = [
        {
            "doc_id": match.get("doc_id"),
            "name": match.get("name"),
            "score": match.get("score"),
            "text": str(match.get("text") or "")[:400],
        }
        for match in (evidence.get("runbook_matches") or [])[:3]
    ]

    report = evidence.get("trace_analysis") or {}
    return {
        "generated_at": evidence.get("generated_at"),
        "incident": evidence.get("incident"),
        "window": evidence.get("window"),
        "loudest": evidence.get("loudest"),
        "top_suspect": evidence.get("top_suspect"),
        "confidence": evidence.get("confidence"),
        "blast_radius": evidence.get("blast_radius"),
        "topology": evidence.get("topology"),
        "trace_analysis": {
            "trace_count": report.get("trace_count"),
            "error_traces": report.get("error_traces"),
            "loudest": report.get("loudest"),
            "top_suspect": report.get("top_suspect"),
        },
        "suspects": suspects,
        "error_templates": error_templates,
        "error_groups": [
            {
                key: item.get(key)
                for key in ("id", "service", "template", "count", "status")
            }
            for item in (evidence.get("error_groups") or [])[:8]
        ],
        "runbook_matches": runbooks,
        "citation_catalog": catalog,
    }


def evidence_json(evidence: dict, limit: int = 16000) -> str:
    """Serialize a compact evidence pack that is always valid JSON.

    Sections are capped and, if still too large, trimmed one at a time; the
    citation catalog ids are never cut, so citation validation cannot silently
    fail because of truncation.
    """
    compact = _finite(_compact_evidence(evidence))
    text = json.dumps(compact, default=str, allow_nan=False)
    if len(text) <= limit:
        return text

    compact["runbook_matches"] = [
        {
            "doc_id": match["doc_id"],
            "name": match["name"],
            "score": match["score"],
            "text": match["text"][:120],
        }
        for match in compact["runbook_matches"]
    ]
    text = json.dumps(compact, default=str, allow_nan=False)
    if len(text) <= limit:
        return text

    for suspect in compact["suspects"]:
        suspect["reasons"] = suspect["reasons"][:2]
    compact["error_templates"] = {}
    text = json.dumps(compact, default=str, allow_nan=False)
    if len(text) <= limit:
        return text

    for item in compact["citation_catalog"].values():
        item["detail"] = {}
    text = json.dumps(compact, default=str, allow_nan=False)
    if len(text) <= limit:
        return text

    compact["suspects"] = compact["suspects"][:1]
    compact["topology"] = {}
    return json.dumps(compact, default=str, allow_nan=False)
