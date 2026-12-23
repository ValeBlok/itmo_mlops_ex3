# 01. Корпус и индекс (SQLite FTS5)

Исходник: `data/kb.json` (копия «База знаний ЛираТех.json»).
Структура: `sections[] → subsections[] → documents[]`; у документа `id, version, title, status,
date, owner, visibility, path[], replaces, links["ID@ver"], sections[{anchor, title, body[]}]`.

## Валидация (скрипт `kb-mcp/app/validate.py`, падать с понятной ошибкой)

- [ ] 36 записей, 35 уникальных ID, 6 разделов, 12 путей «раздел / подраздел»
- [ ] Две редакции M-05 (1.1 и 2.0) — разные записи, открываются независимо
- [ ] Для каждой пары `ID@version` ровно один набор секций; якоря внутри документа уникальны
- [ ] Не более одной редакции со статусом «Действует» на ID
- [ ] Все `links` и `replaces` указывают на существующие `ID@version`
- [ ] Формат даты `YYYY-MM-DD`
- [ ] Допустимые значения `status` (выписать все: «Действует», архив, черновик…) и `visibility` (`cloud_ok`, `local_only`…)
- [ ] Карточки без метки обработки (`visibility`) **отклонять** и логировать
- [ ] `path` документа совпадает с положением в дереве
- [ ] Посчитать SHA-256 корпуса → сохранить в индекс (таблица `meta`) и в отчёт

## Схема SQLite

- [ ] `docs(doc_id, version, title, status, date, owner, visibility, path, replaces, links_json, PRIMARY KEY(doc_id, version))`
- [ ] `sections(doc_id, version, anchor, title, body)` — полный текст для `get_doc`
- [ ] `chunks(chunk_id, doc_id, version, anchor, section_title, text, status, visibility, path)`
- [ ] `chunks_fts` — FTS5 по `title, path, section_title, text_norm` (`content=` на chunks или отдельные нормализованные колонки)
- [ ] `meta(key, value)`: `generation` (номер/время сборки), `corpus_sha256`

## Чанкинг

- [ ] Единица — секция; абзац длиннее ~180 токенов режем на куски 100–180 токенов, у каждого ссылка на исходный `anchor`
- [ ] Отдельно пометить фрагменты с внедрёнными инструкциями (prompt injection, см. К16 в методичке) — флаг `exclude_from_context`

## Нормализация (одна функция для индекса и запроса)

- [ ] lower-case, `ё → е`, убрать пунктуацию
- [ ] Упрощённый стемминг для русского (обрезка окончаний / snowball через `snowballstemmer`, если разрешено)
- [ ] Словарь синонимов: «пуш / уведомление / push», «канал / подписчики», «SEV-1 / инцидент» и т.д. — пополнять по контрольным вопросам
- [ ] Точный ID (`M-05`, `P-01@1.4`) и коды ошибок — отдельный путь поиска (прямой lookup), без FTS
- [ ] Экранирование токенов для `MATCH` (каждый токен в кавычках), все значения — через параметры SQL

## Сборка

- [ ] `python -m app.build_index data/kb.json /data/kb.sqlite.new` → `PRAGMA integrity_check` → тестовые выборки → атомарный `os.replace` в `kb.sqlite`
- [ ] В Dockerfile kb-mcp индекс собирается на этапе build (версионированный образ = версия корпуса)

## Готово, когда

Валидатор проходит; запрос по К01 возвращает M-05@2.0 первым; `get_doc("M-05","1.1")` даёт архивную редакцию.
