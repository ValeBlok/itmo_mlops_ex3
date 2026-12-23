# line-portal — ДЗ №3: поиск по базе знаний «ЛираТех» (MCP + RAG + Ollama + llm7.io)

Внутренний портал: поиск документов, дерево разделов, открытие точной редакции,
ответ на вопрос с источниками. Облако llm7.io — основной маршрут, Ollama на CPU — резерв,
при недоступности обеих моделей — `search_only`.

## Принятые решения

| Вопрос | Решение |
|---|---|
| Кластер | Выданный кластер курса, доступ через Gateway API: `<app>.itmo-student-05.mlops.goctf.online` (XX=05) |
| Namespace | `itmo-student-05`, kubeconfig из переменной `KUBECONFIG` |
| Локальная LLM | **Ollama** (официальный образ), модель qwen2.5:1.5b, веса на PVC (скачивает initContainer) |
| Хранилище БЗ | **SQLite FTS5 + BM25**, индекс собирается при сборке образа kb-mcp |
| Реестр образов | **Docker Hub** (`docker.io/<user>/line-*`) |
| Язык | Python 3.11+, FastAPI, `mcp==1.26.0` (FastMCP, Streamable HTTP), httpx |
| Фронт | Одна HTML-страница, отдаётся порталом |

## Архитектура

```
Браузер ──HTTPRoute──▶ portal (FastAPI, :8000)
                         │  MCP Streamable HTTP
                         ├──────────────▶ kb-mcp (:8000/mcp, SQLite FTS5)
                         │  POST /chat/completions
                         ├──────────────▶ llm7.io (облако, основной маршрут)
                         │                  └─ или cloud-mock (испытания сбоев)
                         └──────────────▶ llm-local (Ollama, :11434/v1)
```

## Структура

```
line-portal/
├── plan/          ← ЧТО ДЕЛАТЬ: пошаговые чек-листы (начинать с 00)
├── data/          ← исходный корпус (JSON)
├── kb-mcp/        ← MCP-сервер базы знаний + сборка индекса
├── portal/        ← backend портала (MCP-клиент, RAG, маршрутизация) + index.html
├── cloud-mock/    ← имитатор llm7.io для синтетических сбоев
├── llm-local/     ← не используется (модель скачивается в кластере на PVC)
├── deploy/        ← манифесты Kubernetes
├── scripts/       ← независимый MCP-клиент, оценка поиска, демо отказов
└── report/        ← отчёт для сдачи: логи, скриншоты, SHA-256, digest корпуса
```

## Порядок работы

1. [plan/00-prereqs.md](plan/00-prereqs.md) — доступы, инструменты, открытые вопросы
2. [plan/01-corpus-and-index.md](plan/01-corpus-and-index.md) — валидация корпуса, SQLite FTS5
3. [plan/02-kb-mcp.md](plan/02-kb-mcp.md) — MCP-сервер: `list_sections`, `search_docs`, `get_doc`
4. [plan/03-llm-local-ollama.md](plan/03-llm-local-ollama.md) — Ollama на CPU в k8s
5. [plan/04-portal-rag.md](plan/04-portal-rag.md) — портал, RAG, ссылки на редакции
6. [plan/05-routing-fallback.md](plan/05-routing-fallback.md) — облако → CPU → search_only, пауза и пробный запрос
7. [plan/06-cloud-mock.md](plan/06-cloud-mock.md) — имитатор сбоев облака
8. [plan/07-k8s-deploy.md](plan/07-k8s-deploy.md) — манифесты, секреты, Gateway API
9. [plan/08-observability.md](plan/08-observability.md) — структурированный журнал
10. [plan/09-testing.md](plan/09-testing.md) — контрольные вопросы К01–К08, сценарии сбоев
11. [plan/10-report.md](plan/10-report.md) — что сохранить для сдачи
