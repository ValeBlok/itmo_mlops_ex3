"""MCP-сервер базы знаний «Линии». Streamable HTTP на :8000/mcp.
Инструменты: list_sections, search_docs, get_doc.
"""
import json
import logging
import os
import sys
import time

import uvicorn
from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from .models import Doc, SearchResult, SectionsTree
from .search import KB

KB_PATH = os.getenv("KB_PATH", "/app/index/kb.sqlite")
PORT = int(os.getenv("PORT", "8000"))
ALLOWED_ORIGINS = {o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()}
MCP_TOKEN = os.getenv("MCP_TOKEN", "")  # необязательный сервисный токен

logging.basicConfig(stream=sys.stdout, level=logging.INFO, format="%(message)s")
log = logging.getLogger("kb-mcp")

mcp = FastMCP("line-kb", host="0.0.0.0", port=PORT, stateless_http=True, json_response=True)
kb = KB(KB_PATH)


def _log(tool: str, started: float, **extra):
    log.info(json.dumps({"svc": "kb-mcp", "tool": tool, "ms": round((time.monotonic() - started) * 1000, 1),
                         **extra}, ensure_ascii=False))


@mcp.tool()
def list_sections() -> SectionsTree:
    """Дерево базы знаний: разделы → подразделы → редакции документов (ID, название, версия, статус)."""
    t = time.monotonic()
    res = kb.list_sections()
    _log("list_sections", t, sections=len(res.sections))
    return res


@mcp.tool()
def search_docs(query: str, limit: int = 5, path: str | None = None, statuses: list[str] | None = None,
                doc_id: str | None = None, version: str | None = None) -> SearchResult:
    """Полнотекстовый поиск по базе знаний.

    query — строка запроса; limit — число карточек (по умолчанию 5, не больше 10);
    path — раздел или подраздел («Чаты и каналы / Группы и каналы» или просто «Группы и каналы»);
    statuses — статусы, по умолчанию только «Действует»; архив («Архив») и черновики («Черновик») — явно;
    doc_id/version — ограничить конкретным документом или редакцией.
    Возвращает generation индекса и карточки с рангом, отрывками и якорями.
    """
    t = time.monotonic()
    query = (query or "").strip()
    if not query:
        raise ValueError("Пустой запрос")
    if len(query) > 500:
        raise ValueError("Запрос длиннее 500 символов")
    if not 1 <= limit <= 10:
        raise ValueError("limit должен быть от 1 до 10")
    res = kb.search(query, limit, path, statuses, doc_id, version)
    _log("search_docs", t, cards=len(res.cards), filtered_path=bool(path), statuses=statuses or ["Действует"])
    return res


@mcp.tool()
def get_doc(doc_id: str, version: str) -> Doc:
    """Открыть конкретную редакцию документа: полные метаданные, секции с якорями и ссылки. Версия обязательна."""
    t = time.monotonic()
    try:
        res = kb.get_doc(doc_id.strip(), version.strip())
    except ValueError:
        _log("get_doc", t, found=False)
        raise
    _log("get_doc", t, found=True)
    return res


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


@mcp.custom_route("/readyz", methods=["GET"])
async def readyz(_: Request) -> JSONResponse:
    try:
        return JSONResponse({"status": "ready", "generation": kb.generation()})
    except Exception as e:  # индекс не открывается
        return JSONResponse({"status": "not ready", "error": type(e).__name__}, status_code=503)


class Guard:
    """Проверка Origin (если заголовок есть) и необязательного Bearer-токена для /mcp."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].startswith("/mcp"):
            headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
            origin = headers.get("origin")
            if origin and origin not in ALLOWED_ORIGINS:
                return await JSONResponse({"error": "origin not allowed"}, status_code=403)(scope, receive, send)
            if MCP_TOKEN and headers.get("authorization") != f"Bearer {MCP_TOKEN}":
                return await JSONResponse({"error": "unauthorized"}, status_code=401)(scope, receive, send)
        await self.app(scope, receive, send)


def main():
    kb.generation()  # падаем сразу, если индекса нет
    app = mcp.streamable_http_app()
    uvicorn.run(Guard(app), host="0.0.0.0", port=PORT, log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
