"""Оценка поиска: нужные пары ID@версия в первых 5 уникальных карточках.
Запуск: kubectl -n itmo-student-05 exec deploy/portal -- python scripts/eval_search.py
"""
import asyncio
import json
import os
from pathlib import Path

from mcp import ClientSession

try:
    from mcp.client.streamable_http import streamable_http_client as http_client
except ImportError:  # pragma: no cover
    from mcp.client.streamable_http import streamablehttp_client as http_client

URL = os.getenv("MCP_URL", "http://kb-mcp:8000/mcp")
QUESTIONS = json.loads((Path(__file__).parent / "control_questions.json").read_text(encoding="utf-8"))


def statuses(f: dict) -> list[str]:
    st = ["Действует"]
    if f.get("archive"):
        st.append("Архив")
    if f.get("drafts"):
        st.append("Черновик")
    return st


async def main():
    passed = 0
    async with http_client(URL) as streams:
        async with ClientSession(streams[0], streams[1]) as s:
            await s.initialize()
            for q in QUESTIONS:
                args = {"query": q["question"], "limit": 5, "statuses": statuses(q["filters"])}
                if q["filters"].get("path"):
                    args["path"] = q["filters"]["path"]
                r = await s.call_tool("search_docs", args)
                refs = [f"{c['doc_id']}@{c['version']}" for c in r.structuredContent["cards"]][:5]
                if "expect_all" in q:
                    ok = all(x in refs for x in q["expect_all"])
                    need = q["expect_all"]
                else:
                    ok = any(x in refs for x in q["expect_any"])
                    need = ["любой из"] + q["expect_any"]
                passed += ok
                print(f"{'PASS' if ok else 'FAIL'} {q['id']:5} нужно {need} → топ-5 {refs}")
    print(f"\nНайдено: {passed}/{len(QUESTIONS)}")


if __name__ == "__main__":
    asyncio.run(main())
