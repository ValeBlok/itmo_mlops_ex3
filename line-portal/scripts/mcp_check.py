"""Независимая проверка MCP-сервера: initialize → tools/list → tools/call.
Запуск: kubectl -n itmo-student-05 exec deploy/portal -- python scripts/mcp_check.py
"""
import asyncio
import json
import os

from mcp import ClientSession

try:
    from mcp.client.streamable_http import streamable_http_client as http_client
except ImportError:  # pragma: no cover
    from mcp.client.streamable_http import streamablehttp_client as http_client

URL = os.getenv("MCP_URL", "http://kb-mcp:8000/mcp")


def show(title, obj):
    print(f"\n=== {title} ===")
    print(json.dumps(obj, ensure_ascii=False, indent=2)[:3000])


async def main():
    ok = True
    async with http_client(URL) as streams:
        async with ClientSession(streams[0], streams[1]) as s:
            init = await s.initialize()
            show("initialize", {"server": init.serverInfo.name, "protocol": init.protocolVersion})

            tools = (await s.list_tools()).tools
            show("tools/list", [{"name": t.name, "inputSchema": t.inputSchema} for t in tools])
            names = {t.name for t in tools}
            ok &= {"search_docs", "get_doc", "list_sections"} <= names

            r = await s.call_tool("search_docs", {"query": "Сколько активных подписчиков помещается в закрытый канал?"})
            refs = [f"{c['doc_id']}@{c['version']}" for c in r.structuredContent["cards"]]
            show("tools/call search_docs (K01)", {"isError": r.isError, "cards": refs})
            ok &= "M-05@2.0" in refs
            print("K01 → M-05@2.0 в выдаче:", "M-05@2.0" in refs)

            r = await s.call_tool("get_doc", {"doc_id": "M-05", "version": "1.1"})
            d = r.structuredContent
            show("tools/call get_doc M-05 1.1", {"isError": r.isError, "status": d["status"], "title": d["title"],
                                                 "sections": [x["anchor"] for x in d["sections"]]})
            ok &= d["status"] == "Архив"

            r = await s.call_tool("get_doc", {"doc_id": "M-05", "version": "9.9"})
            show("tools/call get_doc M-05 9.9 (ожидается ошибка)",
                 {"isError": r.isError, "message": " ".join(getattr(c, "text", "") for c in r.content)})
            ok &= r.isError

            r = await s.call_tool("list_sections", {})
            tree = r.structuredContent
            n_sec = len(tree["sections"])
            n_sub = sum(len(x["subsections"]) for x in tree["sections"])
            n_docs = sum(len(ss["documents"]) for x in tree["sections"] for ss in x["subsections"])
            show("tools/call list_sections", {"sections": n_sec, "subsections": n_sub, "documents": n_docs,
                                              "generation": tree["generation"]})
            ok &= (n_sec, n_sub) == (6, 12)

    print("\nИТОГ:", "OK" if ok else "FAILED")


if __name__ == "__main__":
    asyncio.run(main())
