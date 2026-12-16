from collections import defaultdict
from datetime import datetime


def parse_ts(value) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    if not value:
        return 0.0
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _span(entry):
    return entry.get("span_id") or "unknown"


def _reasons(service, data, top_service, error_lines):
    reasons = []
    if data["traces"]:
        reasons.append(f"blamed in {data['traces']} failing trace(s)")
    if data["max_self_ms"] > 200:
        reasons.append(f"self time up to {data['max_self_ms']:.0f}ms")
    if data["downstream_blamed"]:
        callers = ", ".join(sorted(data["downstream_blamed"]))
        reasons.append(f"reported failing by its callers ({callers})")
    if data["own_errors"]:
        reasons.append(f"{data['own_errors']} error(s) originating in this service")
    if data["samples"]:
        reasons.append(f"error sample: {data['samples'][0]}")

    if service != top_service and error_lines:
        if data["max_self_ms"] < 200:
            reasons.append(
                f"rejected: self time only {data['max_self_ms']:.0f}ms, its latency comes from downstream"
            )
        if data["downstream_blamed"]:
            targets = ", ".join(sorted(data["downstream_blamed"]))
            reasons.append(f"rejected: its errors name {targets} as the failing dependency")
    return reasons


def analyze(entries: list[dict]) -> dict:
    """Attribute failures to services using span trees, self-time and error causality."""
    traces = defaultdict(list)
    error_lines = defaultdict(int)
    for entry in entries:
        trace = entry.get("trace_id")
        if trace:
            traces[trace].append(entry)
        if entry.get("level") == "ERROR":
            error_lines[entry.get("service", "?")] += 1

    stats = defaultdict(
        lambda: {
            "blame": 0.0,
            "traces": 0,
            "own_errors": 0,
            "self_times": [],
            "max_self_ms": 0.0,
            "first_seen": None,
            "samples": [],
            "downstream_blamed": defaultdict(int),
        }
    )
    for service in error_lines:
        stats[service]  # ensure every loud service is represented

    analyzed = 0
    for trace_id, lines in traces.items():
        if not any(line.get("level") == "ERROR" for line in lines):
            continue
        analyzed += 1

        spans = {}
        for entry in lines:
            key = _span(entry)
            span = spans.setdefault(
                key,
                {
                    "service": entry.get("service", "?"),
                    "errors": [],
                    "downstream": [],
                    "latency_ms": None,
                    "ts": [],
                },
            )
            span["ts"].append(parse_ts(entry.get("ts")))
            if entry.get("level") == "ERROR":
                span["errors"].append(entry)
            if entry.get("downstream"):
                span["downstream"].append(
                    {
                        "target": entry["downstream"],
                        "latency_ms": float(entry.get("latency_ms") or 0),
                    }
                )
            if entry.get("msg") == "checkout completed" and entry.get("latency_ms"):
                span["latency_ms"] = float(entry["latency_ms"])

        services_in_trace = {span["service"] for span in spans.values()}
        trace_blame = defaultdict(float)

        for span in spans.values():
            service = span["service"]
            for err in span["errors"]:
                message = err.get("msg", "")
                if message.startswith("downstream call failed"):
                    target = err.get("downstream")
                    if not target:
                        continue
                    trace_blame[target] += 2.0 if target in services_in_trace else 3.0
                    stats[target]["downstream_blamed"][service] += 1
                else:
                    trace_blame[service] += 3.0
                    stats[service]["own_errors"] += 1
                    if len(stats[service]["samples"]) < 3:
                        stats[service]["samples"].append(message[:160])

            if span["latency_ms"]:
                downstream_ms = sum(call["latency_ms"] for call in span["downstream"])
                self_ms = max(0.0, span["latency_ms"] - downstream_ms)
                stats[service]["self_times"].append(self_ms)
                stats[service]["max_self_ms"] = max(
                    stats[service]["max_self_ms"], self_ms
                )
                if self_ms > 200:
                    trace_blame[service] += min(3.0, self_ms / 1000.0)

        for service, score in trace_blame.items():
            stats[service]["blame"] += score
            stats[service]["traces"] += 1
            first = min(
                (
                    ts
                    for span in spans.values()
                    if span["service"] == service
                    for ts in span["ts"]
                    if ts
                ),
                default=None,
            )
            if first and (
                stats[service]["first_seen"] is None
                or first < stats[service]["first_seen"]
            ):
                stats[service]["first_seen"] = first

    loudest_service = max(error_lines, key=error_lines.get) if error_lines else None

    ranked = sorted(stats.items(), key=lambda item: item[1]["blame"], reverse=True)
    top_score = ranked[0][1]["blame"] if ranked else 0.0
    top_service = ranked[0][0] if ranked and top_score > 0 else None

    ranking = []
    for service, data in ranked:
        self_times = data["self_times"]
        avg_self = sum(self_times) / len(self_times) if self_times else 0.0
        reasons = _reasons(service, data, top_service, error_lines.get(service, 0))
        if service == top_service:
            verdict = "root candidate"
        elif data["max_self_ms"] < 200 and data["downstream_blamed"]:
            verdict = "cascade noise"
        elif data["blame"] > 0:
            verdict = "contributor"
        else:
            verdict = "loud but not causal"
        ranking.append(
            {
                "service": service,
                "score": round(data["blame"] / top_score, 3) if top_score else 0,
                "blame": round(data["blame"], 2),
                "first_seen": data["first_seen"],
                "reasons": reasons,
                "error_lines": error_lines.get(service, 0),
                "traces_blamed": data["traces"],
                "own_errors": data["own_errors"],
                "max_self_ms": round(data["max_self_ms"], 1),
                "avg_self_ms": round(avg_self, 1),
                "verdict": verdict,
            }
        )

    return {
        "trace_count": len(traces),
        "error_traces": analyzed,
        "loudest": {
            "service": loudest_service,
            "error_lines": error_lines.get(loudest_service, 0) if loudest_service else 0,
        },
        "top_suspect": top_service,
        "ranking": ranking,
    }
