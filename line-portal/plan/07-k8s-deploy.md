# 07. Развёртывание в выданном кластере

Namespace: `itmo-student-05` (или выданный). Все Service — ClusterIP. Наружу — только портал через Gateway API.

## Образы (Docker Hub)

- [ ] `docker.io/valyadocker/line-kb-mcp:<tag>`, `line-portal:<tag>`, `line-cloud-mock:<tag>`
- [ ] Сборка под архитектуру кластера: `docker buildx build --platform linux/amd64 ... --push`
- [ ] Неизменяемые теги (`:1`, `:2`… или git sha), не `latest`; при смене сборки менять тег в манифесте
- [ ] В образы не попадают секреты и `.env`
- [ ] Приватные репозитории → `imagePullSecret` (`kubectl create secret docker-registry`)

## Манифесты (`deploy/`)

- [ ] `namespace.yaml` (если создаём сами)
- [ ] `llm-local.yaml` — PVC + Deployment (initContainer pull) + Service :11434 (см. 03)
- [ ] `kb-mcp.yaml` — Deployment + Service :8000; `100m/128Mi` → `300m/256Mi`; readiness = индекс открыт
- [ ] `portal.yaml` — Deployment + Service :8000; `100m/128Mi` → `300m/256Mi`; env из ConfigMap + `secretKeyRef`
- [ ] `portal-config.yaml` — ConfigMap (облако llm7) и `portal-config-mock.yaml` (облако = cloud-mock)
- [ ] `cloud-mock.yaml` — Deployment + Service :8000
- [ ] `httproute.yaml` — HTTPRoute `portal.itmo-student-05.mlops.goctf.online` → `svc/portal:8000`, `parentRefs` на существующий Gateway
- [ ] (опц.) `networkpolicy.yaml` — к kb-mcp и llm-local пускать только portal
- [ ] У всех: `automountServiceAccountToken: false`, liveness без сетевых зависимостей, securityContext non-root где возможно

## Секрет llm7

```bash
printf 'LLM7 token: '; IFS= read -rs LLM7_API_KEY; printf '\n'
printf '%s' "$LLM7_API_KEY" | kubectl -n itmo-student-05 create secret generic llm7 \
  --from-file=LLM7_API_KEY=/dev/stdin --dry-run=client -o yaml | kubectl -n itmo-student-05 apply --server-side -f -
unset LLM7_API_KEY
```
- [ ] После изменения Secret — `kubectl rollout restart deploy/portal`

## Порядок выкатки

1. [ ] llm-local → `rollout status` → проверка генерации
2. [ ] kb-mcp → `scripts/mcp_check.py` через port-forward
3. [ ] cloud-mock
4. [ ] portal + HTTPRoute → открыть `https://portal.itmo-student-05.mlops.goctf.online`
5. [ ] Запасной путь демонстрации: `kubectl port-forward svc/portal 8080:8000`

## Уборка

- [ ] Удалять только свои объекты: `kubectl delete -f deploy/` (не трогать чужое в общем кластере)
