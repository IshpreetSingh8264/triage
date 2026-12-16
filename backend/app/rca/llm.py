from openai import AsyncOpenAI

from .. import config
from ..llm_runtime import base_url, model, session_var

_client = None
_client_base = None


def available() -> bool:
    return bool(base_url() and config.LLM_API_KEY and model())


def client() -> AsyncOpenAI:
    global _client, _client_base
    current = base_url()
    if _client is None or _client_base != current:
        _client = AsyncOpenAI(base_url=current, api_key=config.LLM_API_KEY)
        _client_base = current
    return _client


def _headers() -> dict:
    # The Go gateway asks for a stable id per conversation.
    return {"x-opencode-session": session_var.get()}


async def chat(messages: list[dict], tools: list[dict] | None = None, temperature=0.2):
    kwargs = {
        "model": model(),
        "messages": messages,
        "temperature": temperature,
        "extra_headers": _headers(),
    }
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"
    response = await client().chat.completions.create(**kwargs)
    return response.choices[0].message


async def chat_stream(messages: list[dict], tools: list[dict] | None = None, on_token=None, temperature=0.2):
    """Stream a completion, calling on_token(text) for every content delta.

    Returns (content, tool_calls) where tool_calls is a list of accumulated
    {id, name, arguments} dicts.
    """
    kwargs = {
        "model": model(),
        "messages": messages,
        "temperature": temperature,
        "stream": True,
        "extra_headers": _headers(),
    }
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"

    stream = await client().chat.completions.create(**kwargs)
    content = ""
    calls: dict[int, dict] = {}
    async for chunk in stream:
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta
        if delta.content:
            content += delta.content
            if on_token:
                await on_token(delta.content)
        for call in delta.tool_calls or []:
            entry = calls.setdefault(call.index, {"id": "", "name": "", "arguments": ""})
            if call.id:
                entry["id"] = call.id
            if call.function:
                if call.function.name:
                    entry["name"] += call.function.name
                if call.function.arguments:
                    entry["arguments"] += call.function.arguments
    return content, list(calls.values())


async def chat_json(system: str, user: str) -> str:
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    try:
        response = await client().chat.completions.create(
            model=model(),
            messages=messages,
            temperature=0.1,
            response_format={"type": "json_object"},
            extra_headers=_headers(),
        )
    except Exception:
        response = await client().chat.completions.create(
            model=model(),
            messages=messages,
            temperature=0.1,
            extra_headers=_headers(),
        )
    return response.choices[0].message.content or ""


def parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        text = text[start : end + 1]
    try:
        return __import__("json").loads(text)
    except ValueError:
        return {}
