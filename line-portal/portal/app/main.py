"""Портал базы знаний «Линии»: поиск, дерево, редакции, ответы с маршрутом cloud → local → search_only."""
import asyncio
import json
import logging
import sys
import time
import uuid
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.routing import Route

from . import config, rag
from .llm import LLMError, chat
from .mcp_client import MCPToolError, MCPUnavailable, call_tool
from .pages import render_doc, render_error
from .routing import LocalBusy, breaker, local_gate

logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(message)s")
log = logging.getLogger("portal")
logging.getLogger("httpx").setLevel(logging.WARNING)  # в журнале только наши JSON-строки
STATIC = Path(__file__).resolve().parent.parent / "static"


def jlog(event: dict):
    log.info(json.dumps({"svc": config.INSTANCE, **event}, ensure_ascii=False))


def statuses_from(params) -> list[str]:
    st = [config.STATUS_ACTIVE]
    if str(params.get("archive", "")).lower() in ("1", "true", "on"):
        st.append(config.STATUS_ARCHIVE)
    if str(params.get("drafts", "")).lower() in ("1", "true", "on"):
        st.append(config.STATUS_DRAFT)
    return st


def card_public(card: dict) -> dict:
    first = card["snippets"][0] if card.get("snippets") else None
    anchor = first["anchor"] if first else ""
    return {
        "doc_id": card["doc_id"], "version": card["version"], "title": card["title"], "status": card["status"],
        "path": card["path"], "rank": card["rank"],
        "excerpt": first["text"] if first and not first.get("injection") else (first or {}).get("section_title", ""),
        "url": f"/docs/{card['doc_id']}/{card['version']}" + (f"#{anchor}" if anchor else ""),
    }


# ---------------- страницы и простые API ----------------

async def index(_: Request):
    return FileResponse(STATIC / "index.html")


async def api_search(request: Request):
    q = request.query_params.get("q", "").strip()
    if not q or len(q) > 500:
        return JSONResponse({"error": "Введите запрос длиной от 1 до 500 символов"}, status_code=400)
    args = {"query": q, "limit": 5, "statuses": statuses_from(request.query_params)}
    if request.query_params.get("path"):
        args["path"] = request.query_params["path"]
    try:
        res = await call_tool("search_docs", args)
    except MCPToolError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    except MCPUnavailable:
        return JSONResponse({"error": "База знаний недоступна"}, status_code=503)
    return JSONResponse({"generation": res["generation"], "cards": [card_public(c) for c in res["cards"]]})


async def api_sections(_: Request):
    try:
        return JSONResponse(await call_tool("list_sections", {}))
    except (MCPToolError, MCPUnavailable) as e:
        return JSONResponse({"error": f"База знаний недоступна: {e}"}, status_code=503)


async def api_doc(request: Request):
    try:
        return JSONResponse(await call_tool("get_doc", dict(request.path_params)))
    except MCPToolError as e:
        return JSONResponse({"error": str(e)}, status_code=404)
    except MCPUnavailable:
        return JSONResponse({"error": "База знаний недоступна"}, status_code=503)


async def doc_page(request: Request):
    try:
        doc = await call_tool("get_doc", dict(request.path_params))
    except MCPToolError as e:
        return HTMLResponse(render_error(str(e)), status_code=404)
    except MCPUnavailable:
        return HTMLResponse(render_error("База знаний недоступна"), status_code=503)
    return HTMLResponse(render_doc(doc))


async def api_status(_: Request):
    return JSONResponse({
        "instance": config.INSTANCE,
        "cloud": {"enabled": config.CLOUD_ENABLED, "base_url": config.CLOUD_BASE_URL, "model": config.CLOUD_MODEL,
                  "key_configured": bool(config.CLOUD_API_KEY), **breaker.snapshot()},
        "local": {"base_url": config.LOCAL_BASE_URL, "model": config.LOCAL_MODEL},
        "admin_enabled": config.ADMIN_ENABLED,
    })


async def admin_reset(_: Request):
    if not config.ADMIN_ENABLED:
        return JSONResponse({"error": "disabled"}, status_code=404)
    await breaker.reset()
    return JSONResponse(breaker.snapshot())


async def healthz(_: Request):
    return JSONResponse({"status": "ok"})


async def readyz(_: Request):
    # Готовность = приложение запущено и конфигурация загружена. Облако и модель не проверяем,
    # чтобы таймаут llm7 не выводил портал из балансировки.
    ok = bool(config.MCP_URL and config.LOCAL_BASE_URL)
    return JSONResponse({"status": "ready" if ok else "bad config"}, status_code=200 if ok else 503)


# ---------------- вопрос → ответ ----------------

def search_only_answer(excerpts: list[rag.Excerpt], why: str) -> str:
    if not excerpts:
        return ("В базе не нашлось материалов, которые подтверждают ответ. "
                "Попробуйте уточнить запрос или включить архив и черновики.")
    return f"Ответ модели недоступен ({why}). Ниже — найденные фрагменты, проверьте их по ссылкам."


async def api_ask(request: Request):
    rid = uuid.uuid4().hex[:12]
    t0 = time.monotonic()
    ev = {"request_id": rid, "event": "ask", "mcp_calls": 0, "cloud_calls": 0, "local_calls": 0}
    timings: dict[str, float] = {}

    def ms(start: float) -> float:
        return round((time.monotonic() - start) * 1000, 1)

    try:
        body = await request.json()
    except (ValueError, json.JSONDecodeError):
        return JSONResponse({"error": "Ожидается JSON"}, status_code=400)
    question = str(body.get("question", "")).strip()
    if len(question) < 3 or len(question) > 500:
        return JSONResponse({"error": "Вопрос должен быть длиной от 3 до 500 символов", "request_id": rid},
                            status_code=400)

    args = {"query": question, "limit": 5, "statuses": statuses_from(body)}
    if body.get("path"):
        args["path"] = body["path"]
    if body.get("doc_id"):
        args["doc_id"] = body["doc_id"]
    if body.get("version"):
        if not body.get("doc_id"):
            return JSONResponse({"error": "Для выбора редакции укажите doc_id"}, status_code=400)
        args["version"] = body["version"]
        args["statuses"] = [config.STATUS_ACTIVE, config.STATUS_ARCHIVE, config.STATUS_DRAFT]
    private = bool(body.get("private"))

    # 1. Поиск — один раз на запрос; результат — снимок для обоих маршрутов
    t = time.monotonic()
    try:
        ev["mcp_calls"] += 1
        sr = await call_tool("search_docs", args)
    except MCPToolError as e:
        return JSONResponse({"error": str(e), "request_id": rid}, status_code=400)
    except MCPUnavailable as e:
        ev.update(route="search_only", route_reason="kb_unavailable", detail=str(e), t_total_ms=ms(t0))
        jlog(ev)
        return JSONResponse({"request_id": rid, "route": "search_only", "route_reason": "kb_unavailable",
                             "answer": "База знаний временно недоступна. Повторите запрос позже.",
                             "sources": [], "excerpts": [], "cards": []}, status_code=503)
    timings["mcp_ms"] = ms(t)
    cards = sr["cards"]
    excerpts = rag.select_excerpts(cards, question)
    ev.update(index_generation=sr["generation"], cards=len(cards),
              context=[f"{e.ref}#{e.anchor}" for e in excerpts])

    route, reasons, answer, cited = "search_only", [], None, []

    if not excerpts:
        reasons.append("no_evidence")
    else:
        messages = rag.build_messages(question, excerpts)
        local_only = any(e.visibility != "cloud_ok" for e in excerpts)

        # 2. Облако (если разрешено)
        if local_only:
            reasons.append("local_only_visibility")
        elif private:
            reasons.append("private_mode")
        elif not config.CLOUD_ENABLED:
            reasons.append("cloud_disabled")
        else:
            allowed, probe, why = await breaker.acquire()
            if not allowed:
                reasons.append(why)
            else:
                t = time.monotonic()
                try:
                    ev["cloud_calls"] += 1
                    text = await chat(config.CLOUD_BASE_URL, config.CLOUD_API_KEY, config.CLOUD_MODEL,
                                      messages, config.CLOUD_TIMEOUT)
                    await breaker.success()
                    ok, cited, check, text = rag.check_answer(text, excerpts)
                    if ok:
                        route, answer = "cloud", text
                        reasons.append("probe_ok" if probe else "ok")
                        if check == "server_citations":
                            reasons.append("server_citations")
                    else:
                        reasons.append(f"cloud_{check}")
                except LLMError as e:
                    await breaker.failure(e)
                    reasons.append(f"cloud_{e.kind}" + (":probe_failed" if probe else ""))
                    ev["cloud_status"] = e.status
                    ev["retry_after_s"] = e.retry_after
                except asyncio.CancelledError:
                    if probe:
                        await breaker.release_probe()
                    raise
                timings["cloud_ms"] = ms(t)

        # 3. Локальная модель с тем же контекстом
        if route == "search_only":
            t = time.monotonic()
            remaining = max(1.0, config.LOCAL_TIMEOUT - (time.monotonic() - t0))
            try:
                async with local_gate.enter(remaining):
                    ev["local_calls"] += 1
                    left = max(1.0, config.LOCAL_TIMEOUT - (time.monotonic() - t0))
                    text = await chat(config.LOCAL_BASE_URL, "", config.LOCAL_MODEL, messages, left)
                ok, cited, check, text = rag.check_answer(text, excerpts)
                if ok:
                    route, answer = "local", text
                    if check == "server_citations":
                        reasons.append("server_citations")
                else:
                    reasons.append(f"local_{check}")
            except LocalBusy:
                reasons.append("local_busy")
            except LLMError as e:
                reasons.append(f"local_{e.kind}")
            timings["local_ms"] = ms(t)

    if route == "search_only":
        answer = search_only_answer(excerpts, ", ".join(reasons))
        sources = [e.public() for e in excerpts]
    else:
        answer = rag.add_status_notes(answer, excerpts, cited)
        sources = [e.public() for e in excerpts if e.n in cited] or [e.public() for e in excerpts]

    timings["total_ms"] = ms(t0)
    ev.update(route=route, route_reason=";".join(reasons), breaker=breaker.snapshot()["state"],
              **{f"t_{k}": v for k, v in timings.items()})
    jlog(ev)
    return JSONResponse({
        "request_id": rid, "route": route, "route_reason": ";".join(reasons), "answer": answer,
        "sources": sources, "excerpts": [e.public() for e in excerpts] if route == "search_only" else [],
        "cards": [card_public(c) for c in cards], "timings": timings,
        "calls": {k: ev[k] for k in ("mcp_calls", "cloud_calls", "local_calls")},
        "index_generation": sr["generation"], "cloud_state": breaker.snapshot(),
    })


app = Starlette(routes=[
    Route("/", index),
    Route("/api/search", api_search),
    Route("/api/sections", api_sections),
    Route("/api/doc/{doc_id}/{version}", api_doc),
    Route("/docs/{doc_id}/{version}", doc_page),
    Route("/api/ask", api_ask, methods=["POST"]),
    Route("/api/status", api_status),
    Route("/api/admin/reset", admin_reset, methods=["POST"]),
    Route("/healthz", healthz),
    Route("/readyz", readyz),
])
