"""Серверная HTML-страница конкретной редакции: /docs/M-05/2.0#s01"""
from html import escape

STYLE = """
<style>
body{font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:860px;margin:24px auto;padding:0 16px;color:#1d1d1f}
a{color:#0b62d6} .meta{color:#555;font-size:14px} .banner{padding:10px 14px;border-radius:8px;margin:12px 0;font-weight:600}
.archive{background:#fff3cd;border:1px solid #e0c36c} .draft{background:#fde2e1;border:1px solid #e6a3a0}
section{padding:6px 10px;border-radius:8px} section:target{background:#e8f1ff}
.tag{display:inline-block;padding:2px 8px;border-radius:10px;background:#eee;font-size:13px}
</style>"""


def _ref_link(ref: str) -> str:
    doc_id, _, ver = ref.partition("@")
    return f'<a href="/docs/{escape(doc_id)}/{escape(ver)}">{escape(ref)}</a>'


def render_doc(d: dict) -> str:
    banner = ""
    if d["status"] == "Архив":
        banner = '<div class="banner archive">АРХИВ — историческая редакция, не действует.</div>'
    elif d["status"] == "Черновик":
        banner = '<div class="banner draft">ЧЕРНОВИК — гипотеза, решение не принято.</div>'
    rel = []
    if d.get("replaces"):
        rel.append("Заменяет: " + _ref_link(d["replaces"]))
    if d.get("replaced_by"):
        rel.append("Заменена: " + ", ".join(_ref_link(r) for r in d["replaced_by"]))
    if d.get("other_versions"):
        rel.append("Другие редакции: " + ", ".join(_ref_link(r) for r in d["other_versions"]))
    if d.get("links"):
        rel.append("Связанные: " + ", ".join(_ref_link(r) for r in d["links"]))
    toc = " · ".join(f'<a href="#{escape(s["anchor"])}">{escape(s["anchor"])}</a>' for s in d["sections"])
    secs = "".join(
        f'<section id="{escape(s["anchor"])}"><h3>{escape(s["anchor"])}. {escape(s["title"])}</h3>'
        + "".join(f"<p>{escape(p)}</p>" for p in s["paragraphs"]) + "</section>"
        for s in d["sections"])
    return f"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
<title>{escape(d['doc_id'])}@{escape(d['version'])} — {escape(d['title'])}</title>{STYLE}</head><body>
<p><a href="/">← к порталу</a></p>
<h1>{escape(d['title'])}</h1>
<p class="meta"><span class="tag">{escape(d['doc_id'])}@{escape(d['version'])}</span>
 <span class="tag">{escape(d['status'])}</span> {escape(d['path'])} · {escape(d['date'])} · владелец: {escape(d['owner'])}
 · видимость: {escape(d['visibility'])} · индекс {escape(d['generation'])}</p>
{banner}
<p class="meta">{'<br>'.join(rel)}</p>
<p class="meta">Секции: {toc}</p>
{secs}
</body></html>"""


def render_error(msg: str) -> str:
    return (f'<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>Ошибка</title>{STYLE}</head>'
            f'<body><p><a href="/">← к порталу</a></p><h2>{escape(msg)}</h2></body></html>')
