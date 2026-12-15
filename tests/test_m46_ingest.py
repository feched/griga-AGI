"""M46.2: ingest первого лица не создаёт фактов о пользователе."""

import pytest

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.relations import RelationType
from griga.perception.deep_parser import DeepParser
from griga.storage.memory import MemoryStorage

FRIENDSHIP = (
    "Дружба - это личные, устойчивые отношения между людьми, которые "
    "основаны на взаимной привязанности, доверии, духовной близости, "
    "общности интересов, понимании и поддержке."
)
FIRST_PERSON = (
    "Я бы сказала так: это не просто приятное общение или совместное "
    "времяпрепровождение, а связь, где есть взаимное доверие."
)


@pytest.fixture(scope="module")
def deep_parser():
    return DeepParser(Config())


def triples(result):
    return {
        (statement.subject.lemma, statement.relation, statement.object.lemma)
        for statement in result.statements
    }


def test_ingest_first_person_no_statement(deep_parser):
    """«Я бы сказала так…» — автор текста, а не пользователь и не Гриша."""
    result = deep_parser.parse_deep(FIRST_PERSON, source="ingest")
    assert not any(
        statement.subject.lemma == "пользователь"
        for statement in result.statements
    )
    assert not any(
        statement.subject.lemma == "гриша"
        for statement in result.statements
    )


def test_ingest_keeps_third_person_facts(deep_parser):
    """Ingest — факты о мире: is_a и свойства остаются."""
    result = deep_parser.parse_deep(FRIENDSHIP, source="ingest")
    assert ("дружба", RelationType.IS_A, "отношение") in triples(result)


def test_ingest_keeps_third_person_statements(deep_parser):
    """Третье лицо в ingest не режется: фильтр только по первому лицу."""
    result = deep_parser.parse_deep(
        "Человек прочитал книгу вчера.", source="ingest"
    )
    assert any(
        statement.subject.lemma == "человек"
        for statement in result.statements
    )


def test_ingest_drops_implicit_user_from_participle(deep_parser):
    """P1.2: «связанный с кем-то дружбой» — не факт о пользователе."""
    # Фрагмент инжеста хода 7 (logs/session_2026-12-14_19-55-41.txt:800).
    text = "друг это Человек, связанный с кем-то дружбой."
    user = deep_parser.parse_deep(text)
    ingest = deep_parser.parse_deep(text, source="ingest")
    assert any(
        statement.subject.lemma == "пользователь"
        for statement in user.statements
    )
    assert not any(
        statement.subject.lemma == "пользователь"
        for statement in ingest.statements
    )


def test_ingest_prepositional_case_is_not_property(deep_parser):
    """«забота о другом человеке» не даёт `человек has_property другой`."""
    text = (
        "Дружить - значит выстраивать с кем-то особые, глубокие отношения. "
        "Я бы сказала так: это не просто приятное общение или совместное "
        "времяпрепровождение, а связь, где есть взаимное доверие, уважение "
        "и искренняя забота о другом человеке."
    )
    result = deep_parser.parse_deep(text, source="ingest")
    assert not any(
        statement.relation is RelationType.HAS_PROPERTY
        and statement.subject.lemma == "человек"
        for statement in result.statements
    )


def test_user_source_keeps_first_person(deep_parser):
    """Дефолт source="user" не меняется: «я» — пользователь."""
    result = deep_parser.parse_deep(FIRST_PERSON)
    assert any(
        statement.subject.lemma == "пользователь"
        for statement in result.statements
    )


def test_chat_ingest_does_not_write_user_fiction():
    """Путь чата передаёт source="ingest" в DeepParser."""
    graph = KnowledgeGraph(MemoryStorage())
    dialogue = Dialogue(
        graph,
        Config(memory=MemoryConfig(top_k=8)),
        learning=False,
        use_llm_stylist=False,
    )
    turn = dialogue.turn(FIRST_PERSON + " " + FRIENDSHIP)
    assert turn.intent == "ingest"
    names = {node_id: node.name for node_id, node in graph.nodes.items()}
    edges = {
        (names.get(edge.source_id), names.get(edge.target_id))
        for edge in graph.edges.values()
    }
    assert ("пользователь", "общение") not in edges
    assert ("пользователь", "времяпрепровождение") not in edges
