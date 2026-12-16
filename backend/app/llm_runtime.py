import contextvars

from . import config

# Runtime overrides chosen from the UI; persisted in the Setting table.
_state = {"base_url": None, "model": None}

# The Go gateway asks for a stable id per conversation (x-opencode-session).
session_var = contextvars.ContextVar("llm_session", default="triage")


def base_url() -> str:
    return _state["base_url"] or config.LLM_BASE_URL


def model() -> str:
    return _state["model"] or config.LLM_MODEL


def api_key() -> str:
    return config.LLM_API_KEY


def set_base_url(value: str | None) -> None:
    _state["base_url"] = (value or "").strip().rstrip("/") or None


def set_model(value: str | None) -> None:
    _state["model"] = (value or "").strip() or None


def snapshot() -> dict:
    key = api_key()
    return {
        "base_url": base_url(),
        "model": model(),
        "has_key": bool(key),
        "key_hint": f"{key[:6]}…{key[-4:]}" if len(key) > 12 else ("set" if key else None),
        "env_base_url": config.LLM_BASE_URL,
        "env_model": config.LLM_MODEL,
    }


def load_from_db() -> None:
    from sqlmodel import Session

    from .db import engine
    from .models import Setting

    with Session(engine) as db:
        base = db.get(Setting, "llm_base_url")
        selected = db.get(Setting, "llm_model")
    set_base_url(base.value if base else None)
    set_model(selected.value if selected else None)


def save_to_db(base: str | None = None, model_id: str | None = None) -> None:
    from sqlmodel import Session

    from .db import engine
    from .models import Setting

    with Session(engine) as db:
        for key, value in (("llm_base_url", base), ("llm_model", model_id)):
            if value is None:
                continue
            row = db.get(Setting, key)
            if row:
                row.value = value
            else:
                row = Setting(key=key, value=value)
            db.add(row)
        db.commit()
