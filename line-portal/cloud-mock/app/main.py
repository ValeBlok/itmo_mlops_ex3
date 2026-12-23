"""Имитатор llm7.io для синтетических сбоев. Реальный токен сюда не передаётся.

POST /control {"mode": "ok|429|quota|503|delay|broken|401", "retry_after": 15, "retry_after_date": false, "delay_s": 12}
GET  /control            — текущий режим и счётчики
GET  /last-request       — последний входящий запрос (ключ замаскирован)
POST /v1/chat/completions, GET /v1/models
"""
import asyncio
import json
import logging
import sys
import time
from email.utils import formatdate

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(message)s")
log = logging.getLogger("cloud-mock")

MODES = {"ok", "429", "quota", "503", "delay", "broken", "401"}
state = {"mode": "ok", "retry_after": 15, "retry_after_date": False, "delay_s": 12}
counters = {"requests": 0}
last_request: dict = {}


def _completion(text: str) -> dict:
    return {"id": f"mock-{counters['requests']}", "object": "chat.completion", "created": int(time.time()),
            "model": "mock", "choices": [{"index": 0, "finish_reason": "stop",
                                          "message": {"role": "assistant", "content": text}}]}


async def chat(request: Request):
    global last_request
    counters["requests"] += 1
    raw = await request.body()
    try:
        body = json.loads(raw)
    except ValueError:
        body = {"_raw": raw[:200].decode(errors="replace")}
    auth = request.headers.get("authorization", "")
    last_request = {"n": counters["requests"], "at": time.strftime("%H:%M:%S"),
                    "authorization": (auth[:13] + "…") if auth else "", "body": body}
    mode = state["mode"]
    log.info(json.dumps({"svc": "cloud-mock", "n": counters["requests"], "mode": mode}))

    if mode == "ok":
        return JSONResponse(_completion("Ответ имитатора облака по переданным материалам [1]."))
    if mode == "429":
        ra = state["retry_after"]
        header = formatdate(time.time() + ra, usegmt=True) if state["retry_after_date"] else str(ra)
        return JSONResponse({"error": {"message": "Rate limit exceeded", "type": "rate_limit", "code": "rate_limited"}},
                            status_code=429, headers={"Retry-After": header})
    if mode == "quota":
        return JSONResponse({"error": {"message": "Your free token allowance has been reached.",
                                       "type": "insufficient_quota", "code": "quota_exceeded",
                                       "retry_after": state["retry_after"]}}, status_code=429)
    if mode == "503":
        return JSONResponse({"error": {"message": "Service unavailable", "type": "server_error"}}, status_code=503)
    if mode == "delay":
        await asyncio.sleep(state["delay_s"])
        return JSONResponse(_completion("Слишком поздний ответ [1]."))
    if mode == "broken":
        return Response("{not json", media_type="application/json")
    if mode == "401":
        return JSONResponse({"error": {"message": "Invalid API key", "type": "invalid_request_error",
                                       "code": "invalid_api_key"}}, status_code=401)
    return JSONResponse({"error": "unknown mode"}, status_code=500)


async def models(_: Request):
    return JSONResponse({"object": "list", "data": [{"id": "mock", "object": "model"}]})


async def control(request: Request):
    if request.method == "POST":
        data = await request.json()
        mode = str(data.get("mode", state["mode"]))
        if mode not in MODES:
            return JSONResponse({"error": f"mode must be one of {sorted(MODES)}"}, status_code=400)
        state["mode"] = mode
        for k in ("retry_after", "delay_s"):
            if k in data:
                state[k] = float(data[k])
        if "retry_after_date" in data:
            state["retry_after_date"] = bool(data["retry_after_date"])
        log.info(json.dumps({"svc": "cloud-mock", "control": state}))
    return JSONResponse({**state, **counters})


async def get_last(_: Request):
    return JSONResponse(last_request)


async def healthz(_: Request):
    return JSONResponse({"status": "ok"})


app = Starlette(routes=[
    Route("/v1/chat/completions", chat, methods=["POST"]),
    Route("/v1/models", models),
    Route("/control", control, methods=["GET", "POST"]),
    Route("/last-request", get_last),
    Route("/healthz", healthz),
])
