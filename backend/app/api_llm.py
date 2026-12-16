import httpx
from fastapi import APIRouter

from . import config, llm_runtime
from .rca import llm

router = APIRouter()


@router.get("/api/llm")
async def get_llm_config():
    return {**llm_runtime.snapshot(), "live": llm.available()}


@router.post("/api/llm/ping")
async def ping(payload: dict | None = None):
    """Always live: ask the provider for its current model list, never cached."""
    base = ((payload or {}).get("base_url") or llm_runtime.base_url()).rstrip("/")
    key = config.LLM_API_KEY
    if not key:
        return {"ok": False, "base_url": base, "models": [], "error": "no API key configured"}

    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(
                f"{base}/models",
                headers={
                    "Authorization": f"Bearer {key}",
                    "x-opencode-session": llm_runtime.session_var.get(),
                },
            )
    except Exception as exc:
        return {"ok": False, "base_url": base, "models": [], "error": str(exc)}

    if response.status_code != 200:
        return {
            "ok": False,
            "base_url": base,
            "models": [],
            "error": f"HTTP {response.status_code}: {response.text[:200]}",
        }

    data = response.json()
    models = [
        {
            "id": item.get("id"),
            "name": item.get("name") or item.get("id"),
            "type": item.get("type") or "chat",
        }
        for item in data.get("data", [])
        if item.get("id")
    ]
    return {"ok": True, "base_url": base, "models": models, "count": len(models)}


@router.post("/api/llm/select")
async def select_model(payload: dict):
    model_id = (payload.get("model") or "").strip()
    base = (payload.get("base_url") or "").strip()
    if not model_id:
        return {"error": "model is required"}

    if base:
        llm_runtime.set_base_url(base)
    llm_runtime.set_model(model_id)
    llm_runtime.save_to_db(base=base or None, model_id=model_id)
    return {**llm_runtime.snapshot(), "live": llm.available()}
