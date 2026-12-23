# 08. Наблюдаемость

## Структурированный журнал портала (JSON, одна строка на запрос)

- [ ] `request_id` (генерировать, отдавать в ответе и заголовке `X-Request-ID`)
- [ ] `route`: `cloud` | `local` | `search_only`
- [ ] `route_reason`: `ok`, `cloud_429`, `cloud_quota`, `cloud_5xx`, `cloud_timeout`, `cloud_broken`, `cloud_auth_config`,
      `cloud_paused`, `probe_ok`, `probe_failed`, `local_only_visibility`, `private_mode`, `no_evidence`, `local_busy`, `local_failed`, `bad_citations`
- [ ] `breaker_state` до/после, `retry_after_s`
- [ ] Задержки: `t_mcp_ms`, `t_cloud_ms`, `t_local_ms`, `t_total_ms`
- [ ] Счётчики: `mcp_calls`, `cloud_calls`, `local_calls`
- [ ] `index_generation`, список `doc_id@version` в контексте
- [ ] **Не логировать**: токены/ключи, текст вопроса, текст ответа, текст отрывков

## Также

- [ ] kb-mcp: JSON-лог вызовов tools (имя, длительность, число результатов)
- [ ] cloud-mock: режим и код ответа
- [ ] Ключ маскировать во всех исключениях (проверить, что httpx не пишет заголовки в лог)
- [ ] Замер CPU/памяти до и во время серии CPU-генераций (`kubectl top pods` или cAdvisor) → в отчёт
