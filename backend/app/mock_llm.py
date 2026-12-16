"""Deterministic OpenAI-compatible mock used to test the LLM plumbing.

Run with: uvicorn app.mock_llm:app --port 9999
It is NOT a model: it returns canned tool calls and canned diagnoses so the
agent loop, streaming and JSON parsing can be tested without an API key.
"""
import json
import time

from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse

app = FastAPI(title="mock LLM")


def _completion(model: str, message: dict, finish: str) -> dict:
    return {
        "id": f"chatcmpl-mock-{int(time.time() * 1000)}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [{"index": 0, "message": message, "finish_reason": finish}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
    }


def _stream(model: str, message: dict, finish: str):
    async def generator():
        base = {
            "id": f"chatcmpl-mock-{int(time.time() * 1000)}",
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": model,
        }
        content = message.get("content") or ""
        for word in content.split(" "):
            chunk = {
                **base,
                "choices": [
                    {"index": 0, "delta": {"content": word + " "}, "finish_reason": None}
                ],
            }
            yield f"data: {json.dumps(chunk)}\n\n"
        for index, call in enumerate(message.get("tool_calls") or []):
            delta = {"tool_calls": [{**call, "index": index}]}
            chunk = {
                **base,
                "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
            }
            yield f"data: {json.dumps(chunk)}\n\n"
        chunk = {
            **base,
            "choices": [{"index": 0, "delta": {}, "finish_reason": finish}],
        }
        yield f"data: {json.dumps(chunk)}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(generator(), media_type="text/event-stream")


@app.get("/v1/models")
async def models():
    return {"object": "list", "data": [{"id": "mock-gpt", "object": "model"}]}


@app.post("/v1/chat/completions")
async def completions(request: Request):
    body = await request.json()
    messages = body.get("messages", [])
    tools = body.get("tools")
    model = body.get("model", "mock-gpt")

    if tools:
        step = len([m for m in messages if m.get("role") == "tool"])
        if step == 0:
            message = {
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "get_service_health", "arguments": "{}"},
                }],
            }
            finish = "tool_calls"
        elif step == 1:
            message = {
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": "call_2",
                    "type": "function",
                    "function": {"name": "search_logs", "arguments": json.dumps({"minutes": 10, "limit": 5})},
                }],
            }
            finish = "tool_calls"
        elif step == 2:
            message = {
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": "call_3",
                    "type": "function",
                    "function": {"name": "read_runbook_section", "arguments": json.dumps({"query": "timeout database payments"})},
                }],
            }
            finish = "tool_calls"
        else:
            message = {
                "role": "assistant",
                "content": (
                    "**Mock investigation**\n\n"
                    "The tools show one service with an injected fault and two upstream "
                    "services erroring on its account. I would propose a restart of the "
                    "faulty service and let the engineer approve it."
                ),
            }
            finish = "stop"
    else:
        message = {
            "role": "assistant",
            "content": json.dumps({
                "root_cause_service": "payments",
                "confidence": 0.82,
                "summary": (
                    "Mock LLM diagnosis: the span analysis points at payments as the "
                    "earliest failing service; upstream errors are cascade noise."
                ),
                "evidence": [
                    "payments has the highest self time [svc:payments]",
                    "orders only fails while calling payments [svc:orders]",
                    "this bullet is uncited on purpose and must be rejected",
                ],
                "blast_radius_explanation": "orders, gateway and web all sit above payments.",
                "fixes": [{
                    "title": "Restart payments",
                    "command": "docker compose restart payments",
                    "why": "recycle stuck DB connections",
                    "risk": "low",
                    "rollback": "same image restarts",
                    "requires_sudo": False,
                    "expected_effect": "payments reconnects and errors stop",
                }],
                "caveats": ["mock model: plumbing test, not real reasoning"],
            }),
        }
        finish = "stop"

    if body.get("stream"):
        return _stream(model, message, finish)
    return _completion(model, message, finish)
