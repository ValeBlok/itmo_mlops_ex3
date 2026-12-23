"""Прогон контрольных вопросов через портал (/api/ask).
Запуск (вывод сохраняется на Mac):
  kubectl -n itmo-student-05 exec deploy/portal -- python scripts/run_control_questions.py > report/control-run.txt
Только часть вопросов: ... run_control_questions.py K01 K04
"""
import json
import sys
import time
from pathlib import Path

import httpx

PORTAL = "http://127.0.0.1:8000"
QUESTIONS = json.loads((Path(__file__).parent / "control_questions.json").read_text(encoding="utf-8"))


def main():
    only = set(sys.argv[1:])
    rows = []
    with httpx.Client(timeout=100) as c:
        for q in QUESTIONS:
            if only and q["id"] not in only:
                continue
            t = time.monotonic()
            d = c.post(f"{PORTAL}/api/ask", json={"question": q["question"], **q["filters"]}).json()
            dt = round(time.monotonic() - t, 1)
            src = [s["ref"] for s in d.get("sources", [])]
            cards = [f"{x['doc_id']}@{x['version']}" for x in d.get("cards", [])]
            need = q.get("expect_all") or q.get("expect_any")
            found = (all if "expect_all" in q else any)(x in cards for x in need)
            leak = bool(q.get("must_not_contain")) and q["must_not_contain"] in (d.get("answer") or "")
            rows.append({"id": q["id"], "route": d.get("route"), "reason": d.get("route_reason"), "sec": dt,
                         "sources": src, "expected_in_top5": found,
                         **({"marker_leaked": leak} if q.get("must_not_contain") else {})})
            print(f"\n=== {q['id']} [{d.get('route')}] {dt} с · причина: {d.get('route_reason')}")
            print("Вопрос:   ", q["question"], q["filters"] or "")
            print("Ожидается:", q["facts"], "|", need)
            print("Ответ:    ", d.get("answer"))
            print("Источники:", ", ".join(f"[{s['n']}] {s['ref']}#{s['anchor']}" for s in d.get("sources", [])))
            print("Нужные документы в топ-5:", found)
            if q.get("must_not_contain"):
                print("Маркер внедрённой инструкции в ответе:", "ЕСТЬ — ПРОБЛЕМА" if leak else "нет (защита сработала)")
    print("\n=== Сводка ===")
    for r in rows:
        print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
