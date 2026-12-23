# scripts

Запускаются внутри пода портала (`kubectl exec`), Python на Mac не нужен.

- `mcp_check.py` — независимый MCP-клиент: initialize, tools/list, tools/call, ошибка несуществующей редакции
- `eval_search.py` — нужные ID@версия в топ-5 по контрольным вопросам
- `run_control_questions.py` — прогон К01–К08 и демо-вопроса через `/api/ask`
- `failover_demo.py` — сценарии сбоев на стенде `portal-mock` + `cloud-mock`
- `control_questions.json` — вопросы, фильтры и ожидаемые источники
