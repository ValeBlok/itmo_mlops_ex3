"""Проверка корпуса до индексации. Запуск: python -m app.validate data/kb.json"""
import hashlib
import json
import re
import sys
from collections import Counter

EXPECTED = {"records": 36, "unique_ids": 35, "sections": 6, "paths": 12}
STATUSES = {"Действует", "Архив", "Черновик"}
VISIBILITY = {"cloud_ok", "local_only"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REQUIRED = ["id", "version", "title", "status", "date", "path", "sections"]


def corpus_sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def load(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def iter_docs(kb: dict):
    for s_ord, sec in enumerate(kb["sections"]):
        for ss_ord, sub in enumerate(sec["subsections"]):
            for d_ord, doc in enumerate(sub["documents"]):
                yield sec["title"], sub["title"], (s_ord, ss_ord, d_ord), doc


def validate(kb: dict) -> tuple[list[dict], list[str], list[str], dict]:
    """Возвращает (принятые документы, ошибки, предупреждения, статистика)."""
    errors, warnings, accepted = [], [], []
    keys = Counter()
    active = Counter()
    raw = list(iter_docs(kb))

    for sec, sub, order, doc in raw:
        ref = f"{doc.get('id')}@{doc.get('version')}"
        missing = [k for k in REQUIRED if not doc.get(k)]
        if missing:
            errors.append(f"{ref}: нет полей {missing}")
            continue
        if not doc.get("visibility"):
            warnings.append(f"{ref}: нет метки обработки (visibility) — карточка отклонена")
            continue
        if doc["visibility"] not in VISIBILITY:
            warnings.append(f"{ref}: неизвестная visibility={doc['visibility']!r} — карточка отклонена")
            continue
        if doc["status"] not in STATUSES:
            errors.append(f"{ref}: неизвестный статус {doc['status']!r}")
        if not DATE_RE.match(str(doc["date"])):
            errors.append(f"{ref}: дата не в формате YYYY-MM-DD: {doc['date']!r}")
        if list(doc["path"]) != [sec, sub]:
            errors.append(f"{ref}: path {doc['path']} не совпадает с деревом [{sec}, {sub}]")
        anchors = [s.get("anchor") for s in doc["sections"]]
        if len(anchors) != len(set(anchors)) or not all(anchors):
            errors.append(f"{ref}: пустые или повторяющиеся якоря {anchors}")
        keys[ref] += 1
        if doc["status"] == "Действует":
            active[doc["id"]] += 1
        doc = dict(doc, _order=order)
        accepted.append(doc)

    for ref, n in keys.items():
        if n > 1:
            errors.append(f"{ref}: пара ID@версия встречается {n} раз")
    for doc_id, n in active.items():
        if n > 1:
            errors.append(f"{doc_id}: {n} действующих редакций (допустима одна)")

    known = set(keys)
    for doc in accepted:
        ref = f"{doc['id']}@{doc['version']}"
        for link in doc.get("links") or []:
            if link not in known:
                errors.append(f"{ref}: ссылка на несуществующую редакцию {link}")
        rep = doc.get("replaces")
        if rep and rep not in known:
            errors.append(f"{ref}: replaces={rep} не найден")

    stats = {
        "records": len(raw),
        "accepted": len(accepted),
        "unique_ids": len({d.get("id") for _, _, _, d in raw}),
        "sections": len(kb["sections"]),
        "paths": len({(s, ss) for s, ss, _, _ in raw}),
        "statuses": dict(Counter(d.get("status") for _, _, _, d in raw)),
        "visibility": dict(Counter(d.get("visibility") for _, _, _, d in raw)),
    }
    for k, v in EXPECTED.items():
        if stats[k] != v:
            warnings.append(f"ожидалось {k}={v}, получено {stats[k]}")
    if "M-05@1.1" not in known or "M-05@2.0" not in known:
        errors.append("нет двух редакций M-05 (1.1 и 2.0)")
    return accepted, errors, warnings, stats


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "data/kb.json"
    accepted, errors, warnings, stats = validate(load(path))
    print(json.dumps({"corpus_sha256": corpus_sha256(path), **stats}, ensure_ascii=False, indent=2))
    for w in warnings:
        print("WARN:", w)
    for e in errors:
        print("ERROR:", e)
    print("OK" if not errors else f"FAILED: {len(errors)} ошибок")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
