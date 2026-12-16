DEFAULT_TOPOLOGY = {
    "nodes": {
        "web": {
            "kind": "service",
            "depends_on": ["gateway"],
            "endpoints": ["/checkout"],
            "request_share": 1.0,
        },
        "gateway": {
            "kind": "service",
            "depends_on": ["orders", "inventory"],
            "endpoints": ["/checkout"],
            "request_share": 1.0,
        },
        "orders": {
            "kind": "service",
            "depends_on": ["payments"],
            "endpoints": ["/checkout"],
            "request_share": 0.6,
        },
        "payments": {
            "kind": "service",
            "depends_on": ["postgres"],
            "endpoints": ["/checkout"],
            "request_share": 0.6,
        },
        "inventory": {
            "kind": "service",
            "depends_on": ["redis"],
            "endpoints": ["/checkout"],
            "request_share": 0.4,
        },
        "postgres": {"kind": "datastore", "depends_on": [], "request_share": 0.6},
        "redis": {"kind": "datastore", "depends_on": [], "request_share": 0.4},
    }
}


def load_topology(extra_edges=None) -> dict:
    import copy

    topology = copy.deepcopy(DEFAULT_TOPOLOGY)
    for edge in extra_edges or []:
        try:
            source, target = edge[0], edge[1]
        except (IndexError, TypeError):
            continue
        topology["nodes"].setdefault(
            source,
            {"kind": "service", "depends_on": [], "request_share": 1.0},
        )
        topology["nodes"].setdefault(
            target,
            {"kind": "service", "depends_on": [], "request_share": 1.0},
        )
        deps = topology["nodes"][source]["depends_on"]
        if target not in deps:
            deps.append(target)
    return topology


def dependents_of(topology: dict, root: str) -> list[str]:
    """Services that (transitively) depend on root."""
    nodes = topology["nodes"]
    reverse: dict[str, list[str]] = {name: [] for name in nodes}
    for name, spec in nodes.items():
        for dep in spec.get("depends_on", []):
            reverse.setdefault(dep, []).append(name)

    seen: set[str] = {root}
    order: list[str] = []
    queue = [root]
    while queue:
        current = queue.pop(0)
        for dependent in reverse.get(current, []):
            if dependent not in seen:
                seen.add(dependent)
                order.append(dependent)
                queue.append(dependent)
    return order


def blast_radius(topology: dict, root: str) -> dict:
    nodes = topology["nodes"]
    affected = dependents_of(topology, root)
    endpoints = sorted(
        {
            endpoint
            for name in [root, *affected]
            for endpoint in nodes.get(name, {}).get("endpoints", [])
        }
    )
    share = nodes.get(root, {}).get("request_share", 1.0)
    return {
        "root": root,
        "affected_services": affected,
        "all_impacted": [root, *affected],
        "endpoints": endpoints,
        "affected_users_pct": round(share * 100),
    }
