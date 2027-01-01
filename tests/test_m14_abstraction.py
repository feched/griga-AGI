"""M14: гибкость к абстрактным словам и один узел «пользователь».

Проверяются структурные правила, а не списки фраз:

- наречие перед приветствием не мешает поздороваться;
- «X это Y» для наречий/прилагательных — синоним, а не is_a;
- объяснение слова получает честную границу, а не «Не понял»;
- первый человек пишется в единственный USER-узел, старый концепт-
  дубль сливается при чистке.

Тесты используют ``use_syntax=False`` и in-memory хранилище, поэтому
не зависят от UDPipe и PostgreSQL.
"""

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.memory.users import UserDirectory
from griga.perception import PerceptionParser, apply_parse
from griga.storage.memory import MemoryStorage


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False))
    )


@pytest.fixture()
def graph():
    return KnowledgeGraph(MemoryStorage(), system_context=True)


# --- 1. наречие не ломает приветствие ---------------------------------


def test_greeting_survives_leading_adverb(parser, graph):
    result = parser.parse("снова привет")

    assert result.markers.greeting == "привет"
    assert result.error is None

    turn = Dialogue(graph, learning=False, parser=parser).turn(
        "снова привет"
    )
    assert turn.intent == "поздороваться"


# --- 2. связка наречий/прилагательных = синоним -----------------------


def test_adverb_copula_is_synonym(parser):
    result = parser.parse("снова это заново")

    statement = result.find_statement(
        "снова", RelationType.SYNONYM, "заново"
    )
    assert statement is not None
    assert statement.is_fact
    assert (
        result.find_statement("снова", RelationType.IS_A, "заново")
        is None
    )


def test_dash_adverb_copula_is_synonym(parser):
    result = parser.parse("Снова - это заново")

    statement = result.find_statement(
        "снова", RelationType.SYNONYM, "заново"
    )
    assert statement is not None
    assert statement.is_fact


def test_adjective_copula_is_synonym(parser):
    result = parser.parse("быстрый это скорый")

    statement = result.find_statement(
        "быстрый", RelationType.SYNONYM, "скорый"
    )
    assert statement is not None


def test_synonym_is_stored_and_used_for_definition(parser, graph):
    dialogue = Dialogue(graph, learning=False, parser=parser)

    ack = dialogue.turn("снова это заново")
    assert ack.construction_id in {"ack_synonym", "ack_synonym_alt"}

    answer = dialogue.turn("что такое снова?")
    assert answer.intent == "ответить_прямо"
    assert "заново" in answer.response.casefold()


# --- 3. честная граница для объяснения слова --------------------------


def test_word_definition_gets_honest_boundary(parser, graph):
    turn = Dialogue(graph, learning=False, parser=parser).turn(
        "снова это типа еще раз"
    )

    assert turn.intent == "уточнить"
    assert turn.construction_id == "clarify_word_definition"
    assert "слово" in turn.response.casefold()
    assert "факты о мире" in turn.response.casefold()


def test_word_definition_example_does_not_create_event(parser):
    result = parser.parse(
        "снова это наречение которое имеет значение повторяться, "
        "например, я снова съел яблоко."
    )

    assert result.events == ()
    assert (
        result.find_statement(
            "пользователь", RelationType.RELATED_TO, "яблоко"
        )
        is None
    )


def test_unknown_definition_names_the_word(parser, graph):
    turn = Dialogue(graph, learning=False, parser=parser).turn(
        "что такое наречие?"
    )

    # M16: «наречие» — грамматический термин, и Гриша честно говорит,
    # что не разбирается в грамматике.
    assert turn.intent == "linguistic_limit"
    assert "грамматик" in turn.response.casefold()


def test_embedded_definition_request_is_not_a_command(parser, graph):
    """«Давай разберём, что такое X» — просьба объяснить, а не действие."""
    dialogue = Dialogue(graph, learning=False, parser=parser)

    turn = dialogue.turn("давай с тобой разберем что такое снова")

    assert turn.intent != "отказать"
    assert turn.intent == "признать_незнание"
    assert "снова" in turn.response.casefold()


def test_embedded_definition_request_uses_known_synonym(parser, graph):
    dialogue = Dialogue(graph, learning=False, parser=parser)
    dialogue.turn("снова это заново")

    turn = dialogue.turn("давай разберём, что такое снова")

    assert turn.intent == "ответить_прямо"
    assert "заново" in turn.response.casefold()


# --- 4. один узел «пользователь» --------------------------------------


def test_first_person_uses_canonical_user_node(parser):
    storage = MemoryStorage()
    directory = UserDirectory(storage)
    user = directory.ensure("пользователь")
    graph = KnowledgeGraph(storage, owner_id=user.id)

    apply_parse(
        parser.parse("Я люблю кофе."), graph, owner_id=user.id
    )

    users = [
        node
        for node in graph.iter_nodes()
        if node.node_type is NodeType.USER
    ]
    assert len(users) == 1

    clones = [
        node
        for node in graph.iter_nodes()
        if node.node_type is NodeType.CONCEPT
        and node.name.casefold() == "пользователь"
    ]
    assert clones == []

    coffee = graph.find_visible_node("кофе")
    assert coffee is not None
    assert (
        graph.find_edge(users[0].id, coffee.id, RelationType.RELATED_TO)
        is not None
    )


def test_cleanup_merges_concept_clone_into_user():
    storage = MemoryStorage()
    directory = UserDirectory(storage)
    user = directory.ensure("пользователь")

    canonical = next(
        node
        for node in storage.load_all_nodes(user.id, include_global=False)
        if node.node_type is NodeType.USER
    )
    clone = Node(
        "пользователь",
        NodeType.CONCEPT,
        owner_id=user.id,
        metadata={"pos": "PRON", "form": "я"},
    )
    storage.save_node(clone)
    coffee = Node("кофе", NodeType.CONCEPT, owner_id=user.id)
    storage.save_node(coffee)
    storage.save_edge(
        Edge(
            source_id=clone.id,
            target_id=coffee.id,
            relation_type=RelationType.RELATED_TO,
            owner_id=user.id,
            metadata={"label": "любить"},
        )
    )

    removed = directory.cleanup_user_nodes(user)

    assert removed == 1
    nodes = storage.load_all_nodes(user.id, include_global=False)
    assert not any(
        node.node_type is NodeType.CONCEPT
        and node.name.casefold() == "пользователь"
        for node in nodes
    )
    assert any(
        edge.source_id == canonical.id
        and edge.target_id == coffee.id
        and edge.relation_type is RelationType.RELATED_TO
        for edge in storage.load_all_edges(
            user.id, include_global=False
        )
    )
    assert directory.cleanup_user_nodes(user) == 0
