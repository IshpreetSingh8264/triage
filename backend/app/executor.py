import re
import time

from .faults import read_faults, set_fault
from .rca.topology import load_topology

DANGEROUS_PATTERNS = [
    (r"\brm\b[^\n]*(?:-[a-zA-Z-]*[rR]|--recursive)", "recursive delete"),
    (r"\brm\b[^\n]*(?:-[a-zA-Z-]*f|--force)", "forced delete"),
    (r"\brm\b[^\n]*\s(?:/\S*|~/?\S*|\$HOME\S*)", "delete of an absolute or home path"),
    (r"\bfind\b[^\n]*\s-delete\b", "find -delete"),
    (r"\bfind\b[^\n]*-exec\s+(?:rm|shred|dd|truncate)\b", "find -exec destructive command"),
    (r"\bfind\b[^\n]*\|\s*xargs\s+(?:rm|shred|dd|truncate)\b", "find piped into a destructive command"),
    (r"\btruncate\b[^\n]*\s/dev/", "truncate a device"),
    (r"\bshred\b", "shred a file"),
    (r"\bmkfs(\.\w+)?\b", "format a filesystem"),
    (r"\bdd\b.*of=/dev/", "raw write to a block device"),
    (r">\s*/dev/(sd|nvme|hd|vd)", "redirect into a disk device"),
    (r"\b(shutdown|reboot|halt|poweroff)\b", "shut down the host"),
    (r"\bkill\s+-9\s+1\b", "kill init"),
    (r"\bchmod\b[^\n]*(?:-R|--recursive)[^\n]*\s/\s*$", "recursive chmod on /"),
    (r"chmod\s+-R\s+777\s+/(?:\s|$)", "world-writable root"),
    (r"\bmv\b\s+(?:-\S+\s+)*/(?:etc|usr|bin|sbin|lib|lib64|boot|dev|proc|sys|root|home|var|opt)\b", "move a system path"),
    (r"\biptables\s+-F\b", "flush firewall rules"),
    (r"curl[^|]*\|\s*(ba)?sh", "piping a download into a shell"),
    (r"\buserdel\b", "delete a user"),
    (r":\(\)\s*\{\s*:\|:&\s*\};:", "fork bomb"),
]

# Commands the demo executor knows how to simulate, with their intrinsic risk.
COMMAND_REGISTRY = [
    {
        "pattern": r"^docker compose restart (?P<svc>[a-z0-9-]+)$",
        "risk": "low",
        "requires_sudo": False,
        "description": "Restart one service container",
    },
    {
        "pattern": r"^docker compose up -d --no-deps --force-recreate (?P<svc>[a-z0-9-]+)$",
        "risk": "medium",
        "requires_sudo": False,
        "description": "Recreate one service from its current image",
    },
    {
        "pattern": r"^docker compose exec redis redis-cli FLUSHDB$",
        "risk": "high",
        "requires_sudo": False,
        "description": "Flush the Redis database (data loss in cache)",
    },
    {
        "pattern": r"^sudo sysctl -w net\.core\.somaxconn=(?P<val>\d+)$",
        "risk": "high",
        "requires_sudo": True,
        "description": "Change a kernel networking parameter",
    },
]


def classify(command: str) -> dict:
    command = (command or "").strip()
    dangerous = [
        label for pattern, label in DANGEROUS_PATTERNS if re.search(pattern, command)
    ]
    registry_match = None
    for spec in COMMAND_REGISTRY:
        if re.match(spec["pattern"], command):
            registry_match = spec
            break

    if dangerous:
        risk = "critical"
    elif registry_match:
        risk = registry_match["risk"]
    else:
        risk = "high"

    return {
        "command": command,
        "risk": risk,
        "dangerous": bool(dangerous),
        "dangerous_reasons": dangerous,
        "allowlisted": registry_match is not None,
        "requires_sudo": command.startswith("sudo ")
        or bool(registry_match and registry_match["requires_sudo"]),
        "description": registry_match["description"] if registry_match else None,
    }


def _target(command: str, fallback: str = "") -> str:
    match = re.match(r"^docker compose restart (?P<svc>[a-z0-9-]+)$", command)
    if match:
        return match.group("svc")
    match = re.match(
        r"^docker compose up -d --no-deps --force-recreate (?P<svc>[a-z0-9-]+)$",
        command,
    )
    if match:
        return match.group("svc")
    if "redis" in command:
        return "redis"
    return fallback


def apply_effect(command: str, target_service: str = "") -> tuple[str, str | None]:
    """Demo executor side effect: clear the injected fault so recovery is visible."""
    service = _target(command, target_service)
    if not service:
        return "no side effect", None
    currents = read_faults()
    if service in currents:
        set_fault(service, "clear")
        return f"cleared injected fault on {service}", service
    return f"no active fault on {service}", None


def simulate(command: str, password: str | None = None, target_service: str = "") -> dict:
    """Pretend to run the command. Never touches the host."""
    classification = classify(command)
    if classification["requires_sudo"] and not password:
        return {
            "status": "password_required",
            "prompt": "[sudo] password for engineer:",
            "command": command,
        }

    started = time.time()
    lines = []
    if classification["requires_sudo"]:
        lines.append("[sudo] password accepted (simulated; not stored)")

    target = _target(command, target_service)
    if "restart" in command:
        lines.append(f"Container triage-{target}-1  Restarting")
        lines.append(f"Container triage-{target}-1  Started")
    elif "force-recreate" in command:
        lines.append(f"Container triage-{target}-1  Recreated")
        lines.append(f"Container triage-{target}-1  Started")
    elif "FLUSHDB" in command:
        lines.append("OK")
    elif "sysctl" in command:
        match = re.search(r"net\.core\.somaxconn=(\d+)", command)
        lines.append(f"net.core.somaxconn = {match.group(1) if match else '2048'}")
    else:
        lines.append("(simulated) command completed")

    effect, cleared_service = apply_effect(command, target_service)
    lines.append(f"[executor] {effect}")

    return {
        "status": "executed",
        "command": command,
        "exit_code": 0,
        "stdout": "\n".join(lines),
        "duration_ms": int((time.time() - started) * 1000),
        "effect": effect,
        "cleared_service": cleared_service,
        "simulated": True,
    }


def topology_services() -> list[str]:
    return list(load_topology()["nodes"].keys())
