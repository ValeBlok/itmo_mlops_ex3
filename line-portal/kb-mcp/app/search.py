"""Доступ к SQLite-индексу: фильтры → BM25 → группировка по документу."""
import json
import os
import sqlite3

from .models import Card, Doc, Leaf, SearchResult, Section, SectionNode, SectionsTree, Snippet, Subsection
from .normalize import find_ids, fts_phrase_query, fts_query

ACTIVE = "Действует"
SNIPPETS_PER_CARD = 3
# веса колонок BM25: название, путь, заголовок секции, текст
W_TITLE, W_PATH, W_SECTION, W_BODY = 4.0, 0.3, 3.0, 1.0
PHRASE_WEIGHT = float(os.getenv("PHRASE_WEIGHT", "2.0"))
# секции-разборы примеров: похожие слова и числа, но не само правило
EXAMPLE_SECTIONS = {"ситуация на практике"}
EXAMPLE_WEIGHT = float(os.getenv("EXAMPLE_WEIGHT", "0.6"))


class KB:
    def __init__(self, path: str):
        self.path = path

    def _con(self) -> sqlite3.Connection:
        con = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        return con

    def generation(self) -> str:
        with self._con() as con:
            return con.execute("SELECT value FROM meta WHERE key='generation'").fetchone()[0]

    # ---------- search_docs ----------
    def search(self, query: str, limit: int, path: str | None, statuses: list[str] | None,
               doc_id: str | None = None, version: str | None = None) -> SearchResult:
        statuses = statuses or [ACTIVE]
        where, params = [], []
        where.append("d.status IN (%s)" % ",".join("?" * len(statuses)))
        params += statuses
        if path:
            where.append("(d.path = ? OR d.section = ? OR d.subsection = ?)")
            params += [path, path, path]
        if doc_id:
            where.append("d.doc_id = ?")
            params.append(doc_id)
        if version:
            where.append("d.version = ?")
            params.append(version)
        where_sql = " AND ".join(where)

        exact: list[dict] = []
        scored: dict[int, dict] = {}  # chunk_id → строка с итоговым баллом (больше = лучше)
        with self._con() as con:
            # 1) точные ID из запроса (M-05, M-05@2.0) — отдельно от FTS
            for exact_id, exact_ver in find_ids(query):
                if exact_ver:  # явная редакция = явный выбор, статус-фильтр не применяем
                    sql = ("SELECT c.*, d.*, 1000.0 AS score FROM chunks c JOIN docs d "
                           "ON d.doc_id=c.doc_id AND d.version=c.version WHERE d.doc_id=? AND d.version=?")
                    exact += [dict(r) for r in con.execute(sql, (exact_id, exact_ver))]
                else:
                    sql = ("SELECT c.*, d.*, 1000.0 AS score FROM chunks c JOIN docs d "
                           f"ON d.doc_id=c.doc_id AND d.version=c.version WHERE d.doc_id=? AND {where_sql}")
                    exact += [dict(r) for r in con.execute(sql, (exact_id, *params))]
            # 2) полнотекстовый поиск: сначала фильтры, затем ранжирование BM25
            base_sql = f"""
                SELECT c.*, d.*, -bm25(chunks_fts, {W_TITLE}, {W_PATH}, {W_SECTION}, {W_BODY}) AS score
                FROM chunks_fts
                JOIN chunks c ON c.chunk_id = chunks_fts.rowid
                JOIN docs d ON d.doc_id = c.doc_id AND d.version = c.version
                WHERE chunks_fts MATCH ? AND {where_sql}
                ORDER BY score DESC LIMIT 300"""
            match = fts_query(query)
            if match:
                for r in con.execute(base_sql, (match, *params)):
                    scored[r["chunk_id"]] = dict(r)
            # 3) бонус за фразу: соседние слова запроса стоят рядом и в тексте («публичные каналы»)
            phrase = fts_phrase_query(query)
            if phrase and scored:
                for r in con.execute(base_sql, (phrase, *params)):
                    if r["chunk_id"] in scored:
                        scored[r["chunk_id"]]["score"] += PHRASE_WEIGHT * r["score"]
            generation = con.execute("SELECT value FROM meta WHERE key='generation'").fetchone()[0]
        for d in scored.values():  # разборы примеров менее авторитетны, чем правила
            if d["section_title"].strip().lower() in EXAMPLE_SECTIONS:
                d["score"] *= EXAMPLE_WEIGHT
        rows = exact + sorted(scored.values(), key=lambda d: d["score"], reverse=True)

        # 3) несколько попаданий в один документ → одна карточка
        cards: dict[tuple[str, str], dict] = {}
        for r in rows:
            key = (r["doc_id"], r["version"])
            card = cards.get(key)
            if card is None:
                if len(cards) >= limit:
                    continue
                card = cards[key] = {
                    "doc_id": r["doc_id"], "version": r["version"], "title": r["title"],
                    "status": r["status"], "date": r["date"], "path": r["path"],
                    "visibility": r["visibility"], "score": round(float(r["score"]), 3), "snippets": [],
                    "_seen": set(),
                }
            if r["chunk_id"] in card["_seen"] or len(card["snippets"]) >= SNIPPETS_PER_CARD:
                continue
            card["_seen"].add(r["chunk_id"])
            card["snippets"].append(Snippet(
                chunk_id=r["chunk_id"], anchor=r["anchor"], section_title=r["section_title"],
                text=r["text"], injection=bool(r["injection"])))

        out = []
        for rank, c in enumerate(cards.values(), start=1):
            c.pop("_seen")
            out.append(Card(rank=rank, **c))
        return SearchResult(generation=generation, query_terms=len(match.split(" OR ")) if match else 0, cards=out)

    # ---------- get_doc ----------
    def get_doc(self, doc_id: str, version: str) -> Doc:
        with self._con() as con:
            d = con.execute("SELECT * FROM docs WHERE doc_id=? AND version=?", (doc_id, version)).fetchone()
            if d is None:
                versions = [r[0] for r in con.execute(
                    "SELECT version FROM docs WHERE doc_id=? ORDER BY version", (doc_id,))]
                hint = f" Доступные редакции: {', '.join(versions)}." if versions else " Такого ID нет."
                raise ValueError(f"Редакция {doc_id}@{version} не найдена.{hint}")
            secs = con.execute(
                "SELECT anchor, title, body_json FROM sections WHERE doc_id=? AND version=? ORDER BY ord",
                (doc_id, version)).fetchall()
            ref = f"{doc_id}@{version}"
            replaced_by = [f"{r[0]}@{r[1]}" for r in con.execute(
                "SELECT doc_id, version FROM docs WHERE replaces=?", (ref,))]
            others = [f"{doc_id}@{r[0]}" for r in con.execute(
                "SELECT version FROM docs WHERE doc_id=? AND version<>? ORDER BY version", (doc_id, version))]
            generation = con.execute("SELECT value FROM meta WHERE key='generation'").fetchone()[0]
        return Doc(
            doc_id=d["doc_id"], version=d["version"], title=d["title"], status=d["status"], date=d["date"],
            owner=d["owner"] or "", visibility=d["visibility"], path=d["path"], replaces=d["replaces"],
            replaced_by=replaced_by, other_versions=others, links=json.loads(d["links_json"]),
            sections=[Section(anchor=s["anchor"], title=s["title"], paragraphs=json.loads(s["body_json"]))
                      for s in secs],
            generation=generation,
        )

    # ---------- list_sections ----------
    def list_sections(self) -> SectionsTree:
        with self._con() as con:
            rows = con.execute(
                "SELECT doc_id, version, title, status, section, subsection, path FROM docs ORDER BY ord").fetchall()
            generation = con.execute("SELECT value FROM meta WHERE key='generation'").fetchone()[0]
        sections: list[SectionNode] = []
        for r in rows:
            if not sections or sections[-1].title != r["section"]:
                sections.append(SectionNode(id=f"S{len(sections) + 1}", title=r["section"], subsections=[]))
            sec = sections[-1]
            if not sec.subsections or sec.subsections[-1].title != r["subsection"]:
                sec.subsections.append(Subsection(
                    id=f"{sec.id}.{len(sec.subsections) + 1}", title=r["subsection"], path=r["path"], documents=[]))
            sec.subsections[-1].documents.append(
                Leaf(doc_id=r["doc_id"], title=r["title"], version=r["version"], status=r["status"]))
        return SectionsTree(generation=generation, sections=sections)
