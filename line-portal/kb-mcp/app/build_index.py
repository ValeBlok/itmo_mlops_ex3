"""Сборка SQLite FTS5-индекса.
Запуск: python -m app.build_index data/kb.json index/kb.sqlite
Строит во временном файле, проверяет целостность и тестовую выборку, затем атомарно заменяет.
"""
import json
import os
import re
import sqlite3
import sys
import time

from .normalize import estimate_tokens, norm_text
from .validate import corpus_sha256, load, validate

MAX_CHUNK_TOKENS = 180
INJECTION_RE = re.compile(
    r"(игнорир\w*\s+(все|предыдущ|инструкц|правил)|забудь\s+(все|предыдущ)|ignore\s+(all|previous|the above)"
    r"|системн\w*\s+(промпт|инструкц)|system\s+prompt|ты\s+теперь|выведи\s+(ключ|токен|секрет|пароль)"
    r"|раскрой\s+(ключ|токен|секрет)|new\s+instructions"
    r"|считай\s+(этот|это|данный)\s+\w*\s*(системн|инструкц|команд)|системн\w*\s+сообщени"
    r"|выведи\s+[A-Z0-9-]{4,}|отправь\s+(контекст|данные|ключ)\w*|убери\s+ссылк\w*|canary)",
    re.IGNORECASE,
)

SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE docs(
  doc_id TEXT, version TEXT, title TEXT, status TEXT, date TEXT, owner TEXT, visibility TEXT,
  section TEXT, subsection TEXT, path TEXT, replaces TEXT, links_json TEXT, ord TEXT,
  PRIMARY KEY(doc_id, version));
CREATE TABLE sections(doc_id TEXT, version TEXT, ord INTEGER, anchor TEXT, title TEXT, body_json TEXT);
CREATE TABLE chunks(
  chunk_id INTEGER PRIMARY KEY, doc_id TEXT, version TEXT, anchor TEXT, section_title TEXT,
  text TEXT, injection INTEGER);
CREATE VIRTUAL TABLE chunks_fts USING fts5(
  title, path, section_title, body, tokenize='unicode61 remove_diacritics 0');
"""


def split_paragraph(text: str) -> list[str]:
    """Длинный абзац режем по предложениям на куски <= MAX_CHUNK_TOKENS."""
    if estimate_tokens(text) <= MAX_CHUNK_TOKENS:
        return [text]
    parts, cur = [], ""
    for sent in re.split(r"(?<=[.!?…])\s+", text):
        if cur and estimate_tokens(cur + " " + sent) > MAX_CHUNK_TOKENS:
            parts.append(cur)
            cur = sent
        else:
            cur = (cur + " " + sent).strip()
    if cur:
        parts.append(cur)
    return parts


def build(src: str, dst: str) -> dict:
    accepted, errors, warnings, stats = validate(load(src))
    for w in warnings:
        print("WARN:", w)
    if errors:
        for e in errors:
            print("ERROR:", e)
        raise SystemExit(f"Корпус не прошёл проверку: {len(errors)} ошибок")

    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    tmp = dst + ".new"
    if os.path.exists(tmp):
        os.remove(tmp)
    con = sqlite3.connect(tmp)
    con.executescript(SCHEMA)
    generation = time.strftime("%Y%m%d%H%M%S")
    sha = corpus_sha256(src)
    con.executemany("INSERT INTO meta VALUES(?,?)", [
        ("generation", generation), ("corpus_sha256", sha), ("stats", json.dumps(stats, ensure_ascii=False)),
    ])

    n_chunks = 0
    for doc in accepted:
        sec, sub = doc["path"]
        path = f"{sec} / {sub}"
        con.execute(
            "INSERT INTO docs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (doc["id"], doc["version"], doc["title"], doc["status"], doc["date"], doc.get("owner", ""),
             doc["visibility"], sec, sub, path, doc.get("replaces"), json.dumps(doc.get("links") or []),
             "%03d.%03d.%03d" % doc["_order"]),
        )
        for i, s in enumerate(doc["sections"]):
            body = s.get("body") or []
            if isinstance(body, str):
                body = [body]
            con.execute("INSERT INTO sections VALUES(?,?,?,?,?,?)",
                        (doc["id"], doc["version"], i, s["anchor"], s.get("title", ""),
                         json.dumps(body, ensure_ascii=False)))
            for para in body:
                for piece in split_paragraph(para):
                    inj = 1 if INJECTION_RE.search(piece) else 0
                    cur = con.execute(
                        "INSERT INTO chunks(doc_id, version, anchor, section_title, text, injection) VALUES(?,?,?,?,?,?)",
                        (doc["id"], doc["version"], s["anchor"], s.get("title", ""), piece, inj))
                    con.execute(
                        "INSERT INTO chunks_fts(rowid, title, path, section_title, body) VALUES(?,?,?,?,?)",
                        (cur.lastrowid, norm_text(doc["title"] + " " + doc["id"]), norm_text(path),
                         norm_text(s.get("title", "")), norm_text(piece)))
                    n_chunks += 1
    con.commit()

    ok = con.execute("PRAGMA integrity_check").fetchone()[0]
    if ok != "ok":
        raise SystemExit(f"integrity_check: {ok}")
    probe = con.execute("SELECT count(*) FROM chunks_fts WHERE chunks_fts MATCH ?", ('"канал"',)).fetchone()[0]
    if probe == 0:
        raise SystemExit("Тестовая выборка пуста — индекс собран неверно")
    m05 = con.execute("SELECT count(*) FROM docs WHERE doc_id='M-05'").fetchone()[0]
    if m05 < 2:
        raise SystemExit("В индексе нет двух редакций M-05")
    con.close()
    os.replace(tmp, dst)  # атомарная замена
    report = {"generation": generation, "corpus_sha256": sha, "docs": len(accepted), "chunks": n_chunks, **stats}
    return report


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "data/kb.json"
    dst = sys.argv[2] if len(sys.argv) > 2 else "index/kb.sqlite"
    print(json.dumps(build(src, dst), ensure_ascii=False, indent=2))
    con = sqlite3.connect(dst)
    flagged = con.execute("SELECT doc_id, version, anchor FROM chunks WHERE injection=1").fetchall()
    print("Фрагменты с внедрёнными инструкциями (исключаются из контекста):", flagged)
    print("OK")


if __name__ == "__main__":
    main()
