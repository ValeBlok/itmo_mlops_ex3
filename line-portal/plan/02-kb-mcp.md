# 02. MCP-сервер базы знаний (kb-mcp)

FastMCP (`mcp==1.26.0`), `host="0.0.0.0", port=8000, stateless_http=True, json_response=True`,
`transport="streamable-http"`, endpoint `/mcp`. В кластере: `http://kb-mcp:8000/mcp`.

## Контракт инструментов (pydantic-модели ответа → structuredContent)

- [ ] `list_sections()` → дерево: раздел → подраздел → листья `{doc_id, title, version, status}`
- [ ] `search_docs(query: str, limit: int = 5, path: str | None, statuses: list[str] | None)`
  - `limit` ≤ 10 (больше → ошибка валидации)
  - по умолчанию `statuses = ["Действует"]`; архив и черновики — только при явном выборе
  - сначала фильтры (path, status, version), потом BM25
  - несколько попаданий в один документ → одна карточка (лучший ранг + до 2–3 отрывков)
  - ответ: `generation`, `cards[{doc_id, version, title, status, path, visibility, rank, snippets[{chunk_id, anchor, section_title, text}]}]`
- [ ] `get_doc(doc_id: str, version: str)` — версия обязательна; полные метаданные, секции, links; нет редакции → явная ошибка (`isError`)

## Требования

- [ ] Ошибки предметной области — понятный текст (`ValueError` → isError), а не трейсбек
- [ ] Пустой/слишком длинный query отклонять
- [ ] Проверка `Origin`, если заголовок присутствует; (опц.) сервисный токен в заголовке
- [ ] `/healthz` (liveness, без зависимостей) и `/readyz` (индекс открыт, `generation` читается) — через custom route FastMCP или отдельный ASGI-маршрут
- [ ] Соединение к SQLite read-only (`file:...?mode=ro`, `uri=True`)
- [ ] Логи в JSON: tool, длительность, число карточек; без текста запроса

## Каркас файлов

```
kb-mcp/
├── app/
│   ├── server.py        # FastMCP + 3 tools
│   ├── models.py        # pydantic-схемы ответов
│   ├── search.py        # фильтры + FTS5 + группировка карточек
│   ├── normalize.py     # общая нормализация (используется и build_index)
│   ├── build_index.py
│   └── validate.py
├── tests/
├── requirements.txt
└── Dockerfile           # build_index на этапе сборки
```

## Проверка (сохранить вывод в report/)

- [ ] `scripts/mcp_check.py`: initialize → `tools/list` → `tools/call search_docs` (К01 → M-05@2.0) → `get_doc M-05 1.1` (статус архив) → `get_doc M-05 9.9` (isError)
- [ ] Ручная проверка 406: без `Accept: application/json, text/event-stream`
