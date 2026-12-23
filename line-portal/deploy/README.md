# deploy

| Файл | Что внутри |
|---|---|
| `llm-local.yaml` | PVC 5Gi + Ollama (qwen2.5:1.5b скачивается initContainer'ом) + Service `llm-local:11434` |
| `kb-mcp.yaml` | MCP-сервер базы знаний, Service `kb-mcp:8000` (`/mcp`) |
| `portal.yaml` | ConfigMap + портал (облако = llm7.io, ключ из Secret `llm7`, необязателен) + Service `portal:8000` |
| `test-stand.yaml` | Имитатор облака `cloud-mock` + второй портал `portal-mock` (облако = имитатор) |
| `httproute.yaml` | Необязательно: публикация через Gateway API (нужно имя Gateway) |

Порядок применения и проверки — в [../STEPS.md](../STEPS.md).
