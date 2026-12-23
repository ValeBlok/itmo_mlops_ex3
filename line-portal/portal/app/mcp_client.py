"""MCP-клиент портала: Streamable HTTP → initialize → tools/call."""
import asyncio

from mcp import ClientSession

try:  # имя функции отличается в разных версиях SDK 1.x
    from mcp.client.streamable_http import streamable_http_client as _http_client
except ImportError:  # pragma: no cover
    from mcp.client.streamable_http import streamablehttp_client as _http_client

from . import config


class MCPUnavailable(Exception):
    """Сервер базы знаний недоступен (обрыв, таймаут)."""


class MCPToolError(Exception):
    """Инструмент вернул ошибку (isError) — например, нет такой редакции."""


async def call_tool(name: str, args: dict, timeout: float | None = None) -> dict:
    async def _run():
        async with _http_client(config.MCP_URL) as streams:
            async with ClientSession(streams[0], streams[1]) as session:
                await session.initialize()
                return await session.call_tool(name, args)

    try:
        res = await asyncio.wait_for(_run(), timeout or config.MCP_TIMEOUT)
    except asyncio.TimeoutError as e:
        raise MCPUnavailable("timeout") from e
    except Exception as e:  # noqa: BLE001 — сетевые ошибки приходят как ExceptionGroup и т.п.
        raise MCPUnavailable(type(e).__name__) from e
    if res.isError:
        text = " ".join(getattr(c, "text", "") for c in res.content).strip()
        raise MCPToolError(text or "ошибка инструмента")
    if not isinstance(res.structuredContent, dict):
        raise MCPUnavailable("нет structuredContent в ответе")
    return res.structuredContent
