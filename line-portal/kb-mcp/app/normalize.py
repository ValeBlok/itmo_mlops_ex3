"""Общая нормализация текста: одна и та же функция для индексации и для запроса."""
import re

_WORD = re.compile(r"[0-9a-zа-я]+(?:[-.][0-9a-zа-я]+)*", re.IGNORECASE)

# Русские окончания (от длинных к коротким). Упрощённый стемминг: отрезаем одно окончание,
# если после этого остаётся основа не короче 4 символов.
_ENDINGS = sorted(
    """
    ями ами ого его ому ему ыми ими ией ией ия ие ий ый ой ая яя ое ее ые ие ую юю ых их
    ов ев ей ам ям ах ях ом ем ым ую ия ья ье ьи ью иями ость ости остью остей ения ение ений ениям
    ывает ивает ывают ивают ывать ивать овать евать ует уют ать ять ить еть ут ют ат ят ет ит ем им ешь ишь ете ите ал ял ил ыл ла ли ло ся сь
    а я о е ы и у ю ь
    """.split(),
    key=len,
    reverse=True,
)

STOPWORDS = {
    "и", "в", "во", "на", "не", "ли", "что", "как", "а", "но", "по", "к", "ко", "с", "со", "о", "об",
    "от", "до", "за", "из", "у", "же", "бы", "это", "то", "так", "для", "при", "или", "его", "ее",
    "их", "мы", "вы", "он", "она", "они", "там", "тут", "сейчас", "ещё", "еще", "уже", "есть",
    "был", "была", "были", "быть", "кто", "где", "когда", "какой", "какая", "какие", "каком",
    "сколько", "почему", "зачем", "чем", "ну", "да", "нет", "все", "всё", "весь",
}

# Синонимы: все слова группы приводятся к первому слову группы.
SYNONYM_GROUPS = [
    ["уведомление", "пуш", "push", "нотификация", "оповещение"],
    ["подписчик", "участник", "читатель"],
    ["приглашение", "инвайт"],
    ["сбой", "инцидент", "авария", "падение"],
    ["удержание", "retention"],
    ["активация", "activation"],
    ["расход", "трата", "затрата"],
    ["трафик", "скачивание", "загрузка"],
    ["видеозвонок", "звонок", "созвон"],
    ["браузер", "веб", "web", "firefox", "chrome"],
    ["комитет", "заседание", "голосование"],
]


def stem(word: str) -> str:
    if word.isdigit() or len(word) <= 4 or not re.search("[а-я]", word):
        return word
    for end in _ENDINGS:
        if word.endswith(end) and len(word) - len(end) >= 4:
            return word[: -len(end)]
    return word


_SYN: dict[str, str] = {}
for _group in SYNONYM_GROUPS:
    _canon = stem(_group[0].lower())
    for _w in _group:
        _SYN[stem(_w.lower())] = _canon


_THOUSANDS = re.compile(r"(\d)[\s\u00a0\u202f](?=\d{3}(?!\d))")


def tokens(text: str, drop_stopwords: bool = False) -> list[str]:
    text = text.lower().replace("ё", "е")
    text = _THOUSANDS.sub(r"\1", text)  # «20 000» → «20000» (одно число, а не «20» + «000»)
    out = []
    for w in _WORD.findall(text):
        w = w.replace(".", "").replace("-", "")
        if not w or (drop_stopwords and w in STOPWORDS):
            continue
        s = stem(w)
        out.append(_SYN.get(s, s))
    return out


def norm_text(text: str) -> str:
    """Нормализованный текст для колонок FTS."""
    return " ".join(tokens(text))


def fts_query(query: str) -> str:
    """Безопасное выражение MATCH: каждый токен в кавычках, объединение через OR."""
    seen = []
    for t in tokens(query, drop_stopwords=True):
        if t not in seen:
            seen.append(t)
    return " OR ".join('"' + t.replace('"', '""') + '"' for t in seen)


ID_RE = re.compile(r"\b([A-ZА-Я])-?(\d{2})(?:@(\d+\.\d+))?\b")


def find_ids(query: str) -> list[tuple[str, str | None]]:
    """Точные ID вида M-05 или M-05@2.0 (латиница и кириллица в префиксе)."""
    cyr2lat = str.maketrans("АВЕКМНОРСТХ", "ABEKMHOPCTX")
    res = []
    for letter, num, ver in ID_RE.findall(query.upper()):
        res.append((f"{letter.translate(cyr2lat)}-{num}", ver or None))
    return res


def estimate_tokens(text: str) -> int:
    """Грубая оценка числа токенов для русского текста (с запасом)."""
    return max(1, len(text) // 3)


def fts_phrase_query(query: str) -> str:
    """Пары соседних слов запроса как фразы FTS5: «"публичн канал" OR ...»."""
    toks = tokens(query, drop_stopwords=True)
    pairs: list[str] = []
    for a, b in zip(toks, toks[1:]):
        p = '"' + f"{a} {b}".replace('"', '""') + '"'
        if a != b and p not in pairs:
            pairs.append(p)
    return " OR ".join(pairs)
