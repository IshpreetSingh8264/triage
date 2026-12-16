def suggest_fixes(suspect: str, error_templates: dict) -> list[dict]:
    text = " ".join(
        f"{msg} {count}"
        for service in error_templates.values()
        for msg, count in service
    ).lower()

    fixes = []
    if "database" in text or "postgres" in text or "deadlock" in text:
        fixes.append(
            {
                "title": f"Restart {suspect} and recycle its DB connections",
                "command": f"docker compose restart {suspect}",
                "why": "The errors point at exhausted or stuck database connections.",
                "risk": "low",
                "rollback": "No data is changed; connections are re-established.",
                "requires_sudo": False,
                "expected_effect": "Connection pool is recreated; DB errors stop within ~10s.",
            }
        )
    if "timeout" in text or "timed out" in text:
        fixes.append(
            {
                "title": f"Raise the socket backlog for {suspect}",
                "command": "sudo sysctl -w net.core.somaxconn=2048",
                "why": "Timeouts under load often come from a saturated accept backlog.",
                "risk": "high",
                "rollback": "Re-run with the previous value to revert.",
                "requires_sudo": True,
                "expected_effect": "Kernel accepts more pending connections; timeouts should drop.",
            }
        )
    fixes.append(
        {
            "title": f"Restart {suspect}",
            "command": f"docker compose restart {suspect}",
            "why": "Clears a stuck process and reconnects dependencies.",
            "risk": "low",
            "rollback": "Service comes back with the same image.",
            "requires_sudo": False,
            "expected_effect": f"{suspect} restarts; error rate should return to baseline.",
        }
    )
    fixes.append(
        {
            "title": "Fail over the shared cache",
            "command": "docker compose exec redis redis-cli FLUSHDB",
            "why": "Corrupt or oversized cache entries can cascade into upstream errors.",
            "risk": "high",
            "rollback": "Cache repopulates on demand; data loss is limited to the cache.",
            "requires_sudo": False,
            "expected_effect": "Cache is emptied and repopulates from the services.",
        }
    )
    return fixes
