# 00. Подготовка

## Известно

- Namespace: `itmo-student-05`, домен `<app>.itmo-student-05.mlops.goctf.online`
- kubeconfig — в переменной `KUBECONFIG` (проверять в каждом новом терминале: `echo $KUBECONFIG`)
- Docker Hub: залогинены
- Узлы считаем amd64 → образы собираем с `--platform linux/amd64`
- llm7 без ключа работает, но анонимный лимит общий по IP и быстро кончается (`quota_exceeded`, `retry_after: 3600`)

## Осталось выяснить

- [x] Логин Docker Hub: `valyadocker`
- [ ] Ключ llm7: dash.llm7.io просит карту — уточнить у преподавателя
- [ ] Есть ли у подов выход в интернет (у Константина прямой доступ к llm7 из пода падал по таймауту)
- [x] PVC создавать можно
- [ ] Имя Gateway (у преподавателя или `kubectl get gateway -A`); если нет — показываем портал через port-forward
