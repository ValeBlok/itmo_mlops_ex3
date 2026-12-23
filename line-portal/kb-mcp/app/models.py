"""Схемы ответов MCP-инструментов (по ним SDK формирует outputSchema и structuredContent)."""
from pydantic import BaseModel


class Snippet(BaseModel):
    chunk_id: int
    anchor: str
    section_title: str
    text: str
    injection: bool = False  # фрагмент с внедрённой инструкцией: в контекст модели не передаётся


class Card(BaseModel):
    doc_id: str
    version: str
    title: str
    status: str
    date: str
    path: str
    visibility: str
    rank: int
    score: float
    snippets: list[Snippet]


class SearchResult(BaseModel):
    generation: str
    query_terms: int
    cards: list[Card]


class Section(BaseModel):
    anchor: str
    title: str
    paragraphs: list[str]


class Doc(BaseModel):
    doc_id: str
    version: str
    title: str
    status: str
    date: str
    owner: str
    visibility: str
    path: str
    replaces: str | None
    replaced_by: list[str]
    other_versions: list[str]
    links: list[str]
    sections: list[Section]
    generation: str


class Leaf(BaseModel):
    doc_id: str
    title: str
    version: str
    status: str


class Subsection(BaseModel):
    id: str
    title: str
    path: str
    documents: list[Leaf]


class SectionNode(BaseModel):
    id: str
    title: str
    subsections: list[Subsection]


class SectionsTree(BaseModel):
    generation: str
    sections: list[SectionNode]
