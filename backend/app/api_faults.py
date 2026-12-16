from fastapi import APIRouter

from .faults import read_faults, set_fault, write_faults
from .ws import hub

router = APIRouter()


@router.get("/api/faults")
async def list_faults():
    return read_faults()


@router.post("/api/faults")
async def create_fault(payload: dict):
    service = payload.get("service")
    mode = payload.get("mode", "error")
    if not service:
        return {"error": "service is required"}
    faults = set_fault(service, mode, payload.get("value"))
    await hub.broadcast({"type": "faults", "faults": faults})
    return faults


@router.delete("/api/faults/{service}")
async def clear_fault(service: str):
    faults = set_fault(service, "clear")
    await hub.broadcast({"type": "faults", "faults": faults})
    return faults


@router.put("/api/faults")
async def replace_faults(payload: dict):
    faults = write_faults(payload)
    await hub.broadcast({"type": "faults", "faults": faults})
    return faults


@router.get("/api/services")
async def services_health():
    from .agent import tool_get_service_health, tool_get_topology

    return {"health": tool_get_service_health(), "topology": tool_get_topology()}
