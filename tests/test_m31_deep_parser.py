"""M31: символьный Deep Parser длинных текстов.

Проверяем три сложные конструкции (относительное придаточное, причина,
кореференция), сегментацию, дедупликацию и отсутствие сетевых вызовов.
"""

import requests

from griga.config import Config
from griga.graph.graph import KnowledgeGraph
from griga.graph.relations import RelationType
from griga.interfaces.cli import _run_ingest
from griga.perception import apply_parse
from griga.perception.deep_parser import DeepParser


class MemoryStorage:
    """Мини-хранилище графа для тестов без PostgreSQL."""

    def __init__(self):
        self.nodes = {}
        self.edges = {}

    def load_all_nodes(self, owner_id=None, *, include_global=True):
        return list(self.nodes.values())

    def load_all_edges(self, owner_id=None, *, include_global=True):
        return list(self.edges.values())

    def save_node(self, node):
        self.nodes[node.id] = node
        return node.id

    def save_edge(self, edge):
        self.edges[edge.id] = edge
        return edge.id


def _parser() -> DeepParser:
    return DeepParser(Config())


def _statements(parser, text):
    return parser.parse_deep(text).statements


def test_relative_clause_links_head_and_object():
    """«специалист, который передаёт знания» → специалист → знание."""
    result = _parser().parse_deep(
        "Преподаватель — это специалист, который передает знания."
    )

    assert any(
        stmt.subject.lemma == "специалист"
        and stmt.object.lemma == "знание"
        and stmt.label == "передавать"
        for stmt in result.statements
    ), [stmt for stmt in result.statements]


def test_relative_clause_keeps_source_sentence():
    result = _parser().parse_deep(
        "Преподаватель — это специалист, который передает знания."
    )
    stmt = next(
        stmt
        for stmt in result.statements
        if stmt.subject.lemma == "специалист"
        and stmt.object.lemma == "знание"
    )

    assert "который" in stmt.source_text


def test_causal_clause_writes_causes_from_cause_to_effect():
    """«потому что шёл дождь» → дождь --CAUSES--> промокнуть."""
    result = _parser().parse_deep("Я промок, потому что шел дождь.")
    causal = [
        stmt
        for stmt in result.statements
        if stmt.relation is RelationType.CAUSES
    ]

    assert len(causal) == 1, causal
    assert causal[0].subject.lemma == "дождь"
    assert "промок" in causal[0].object.lemma


def test_causal_clause_does_not_create_fake_profession():
    result = _parser().parse_deep("Я промок, потому что шел дождь.")

    assert not any(
        stmt.relation is RelationType.WORKS_AS for stmt in result.statements
    )


def test_pronoun_resolves_to_previous_noun():
    """«Он был чёрным» — факт о коте, а не о собеседнике."""
    result = _parser().parse_deep("Я увидел кота. Он был черным.")

    assert any(
        stmt.subject.lemma == "кот"
        and stmt.relation is RelationType.HAS_PROPERTY
        and stmt.object.lemma == "черный"
        for stmt in result.statements
    ), [stmt for stmt in result.statements]
    assert not any(
        stmt.subject.lemma == "он" for stmt in result.statements
    )


def test_sentence_split_does_not_break_abbreviations():
    parser = _parser()
    sentences = parser._split_sentences(
        "Солнце — это звезда, т.е. раскалённый газ. Она светит."
    )

    assert len(sentences) == 2, sentences


def test_reingest_does_not_duplicate_facts():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    parser = _parser()
    text = (
        "Солнце — это звезда. "
        "Солнце является центром Солнечной системы."
    )

    first = apply_parse(parser.parse_deep(text), graph)
    second = apply_parse(parser.parse_deep(text), graph)

    assert first.edge_count > 0
    assert second.edge_count == 0
    assert second.duplicate_edges > 0
    assert len(graph.edges) == len(storage.edges)


def test_deep_parse_makes_no_network_calls(monkeypatch):
    """Ingest не должен обращаться к внешним HTTP-сервисам."""

    def forbidden(*args, **kwargs):
        raise AssertionError("Deep Parser не должен делать сетевых запросов")

    monkeypatch.setattr(requests, "post", forbidden)
    monkeypatch.setattr(requests, "get", forbidden)

    result = _parser().parse_deep(
        "Солнце — это звезда. Солнце является центром Солнечной системы."
    )

    assert result.facts()


def test_cli_ingest_writes_shared_graph(tmp_path, capsys):
    path = tmp_path / "wiki_sun.txt"
    path.write_text(
        "Солнце — это звезда. Солнце является центром Солнечной системы.",
        encoding="utf-8",
    )
    storage = MemoryStorage()

    code = _run_ingest(Config(), str(path), storage=storage)

    assert code == 0
    output = capsys.readouterr().out
    assert "Прочитано 2 предложений" in output
    assert "Добавлено в граф" in output
    assert storage.nodes
    assert storage.edges
    # Ingest пишет в общий слой, а не в личный подграф пользователя.
    assert all(node.owner_id is None for node in storage.nodes.values())
    assert all(edge.owner_id is None for edge in storage.edges.values())


def test_cli_ingest_reports_missing_file(tmp_path, capsys):
    code = _run_ingest(Config(), str(tmp_path / "nope.txt"))

    assert code == 1
    assert "Файл не найден" in capsys.readouterr().out
