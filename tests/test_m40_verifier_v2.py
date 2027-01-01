"""M40: строгий Верификатор и честный Fallback.

Проверяем:

- числа и подмена субъекта блокируются, а не «прощаются»;
- синонимы берутся из графа (рёбра ``synonym_of``), а не из кода;
- Fallback различает «знаю, что это, но не знаю связи» и «не знаю, что это»;
- DeepParser извлекает CAUSES из «помогает» и «если … то …»;
- «зачем», «сколько» и «что будет, если» отвечаются по графу.
"""

import pytest

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.deep_parser import DeepParser
from griga.perception.models import Mention, Statement
from griga.speech.verifier import Verifier


class MemoryStorage:
    """Хранилище-заглушка: диалогу не нужен PostgreSQL."""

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


def mention(lemma: str, node_type: NodeType = NodeType.CONCEPT) -> Mention:
    return Mention(lemma=lemma, form=lemma, pos="NOUN", node_type=node_type)


def fact(
    subject: str,
    relation: RelationType,
    obj: str,
    *,
    object_type: NodeType = NodeType.CONCEPT,
    metadata: dict | None = None,
) -> Statement:
    return Statement(
        subject=mention(subject),
        relation=relation,
        object=mention(obj, object_type),
        label="тест",
        metadata=metadata or {},
    )


# --- 1. числа -----------------------------------------------------------


def test_correct_number_passes():
    allowed = [
        fact(
            "сердце",
            RelationType.RELATED_TO,
            "осьминог",
            metadata={"count": "3"},
        )
    ]

    result = Verifier().verify_facts("У осьминога три сердца.", allowed)

    assert result.allowed is True, result.message


def test_number_substitution_is_blocked():
    allowed = [
        fact(
            "сердце",
            RelationType.RELATED_TO,
            "осьминог",
            metadata={"count": "3"},
        )
    ]

    result = Verifier().verify_facts("У осьминога четыре сердца.", allowed)

    assert result.allowed is False
    assert result.reason == "hallucination"


# --- 2. подмена субъекта ------------------------------------------------


def test_subject_substitution_is_blocked():
    allowed = [
        fact(
            "кровь",
            RelationType.HAS_PROPERTY,
            "голубой",
            object_type=NodeType.PROPERTY,
        )
    ]

    result = Verifier().verify_facts("Щупальца голубые.", allowed)

    assert result.allowed is False
    assert result.reason == "hallucination"


# --- 3. синонимы из графа ----------------------------------------------


def _graph_with_synonym() -> KnowledgeGraph:
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    dog = graph.add_node(Node("собака"))
    hound = graph.add_node(Node("пёс"))
    animal = graph.add_node(Node("животное"))
    graph.add_edge(
        Edge(
            source_id=dog.id,
            target_id=animal.id,
            relation_type=RelationType.IS_A,
            weight=1.0,
        )
    )
    for left, right in ((dog, hound), (hound, dog)):
        graph.add_edge(
            Edge(
                source_id=left.id,
                target_id=right.id,
                relation_type=RelationType.SYNONYM,
                weight=1.0,
            )
        )
    return graph


def test_synonym_from_graph_is_allowed():
    graph = _graph_with_synonym()
    allowed = [fact("собака", RelationType.IS_A, "животное")]

    result = Verifier(graph=graph).verify_facts(
        "Пёс — это животное.", allowed
    )

    assert result.allowed is True, result.message


def test_synonym_without_edge_is_blocked():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    graph.add_node(Node("собака"))
    graph.add_node(Node("животное"))
    allowed = [fact("собака", RelationType.IS_A, "животное")]

    result = Verifier(graph=graph).verify_facts(
        "Пёс — это животное.", allowed
    )

    assert result.allowed is False
    assert result.reason == "hallucination"


# --- 4. честный Fallback -------------------------------------------------


@pytest.fixture()
def octopus_graph() -> KnowledgeGraph:
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    graph.add_node(Node("осьминог"))
    return graph


@pytest.fixture()
def octopus_dialogue(octopus_graph) -> Dialogue:
    config = Config(memory=MemoryConfig(top_k=5))
    return Dialogue(
        octopus_graph,
        config,
        parser=PerceptionParser(config),
        learning=False,
        
    )


def test_known_topic_without_link_is_honest(octopus_dialogue):
    turn = octopus_dialogue.turn("Осьминог — это рыба?")

    assert turn.construction_id == "unknown_yesno"
    assert "осьминог" in turn.response.casefold()
    assert "не знаю, что такое" not in turn.response.casefold()


def test_unknown_topic_names_the_word(octopus_dialogue):
    turn = octopus_dialogue.turn("Что такое квазар?")

    assert turn.construction_id == "unknown_topic"
    assert "квазар" in turn.response.casefold()


# --- 5. CAUSES из «помогает» и «если … то …» ----------------------------


def test_help_builds_causes_edge():
    result = DeepParser(Config()).parse_deep(
        "Осьминог меняет цвет. Это помогает ему прятаться от хищников."
    )

    assert any(
        statement.subject.lemma == "менять_цвет"
        and statement.relation is RelationType.CAUSES
        and statement.object.lemma == "прятаться"
        for statement in result.statements
    ), [statement for statement in result.statements]


def test_conditional_builds_causes_edge():
    result = DeepParser(Config()).parse_deep(
        "Если осьминог теряет щупальце, оно отрастает."
    )

    assert any(
        statement.subject.lemma == "терять_щупальце"
        and statement.relation is RelationType.CAUSES
        and statement.object.lemma == "отрастать"
        for statement in result.statements
    ), [statement for statement in result.statements]


# --- 6. ответы по графу --------------------------------------------------


@pytest.fixture()
def octopus_paragraph() -> str:
    return (
        "Осьминог — это животное. У осьминога три сердца. "
        "Кровь осьминога голубая. Осьминог меняет цвет. "
        "Это помогает ему прятаться от хищников. "
        "Если осьминог теряет щупальце, оно отрастает. "
        "Осьминог решает головоломки. Осьминог умный. "
        "Солнце — это звезда."
    )


@pytest.fixture()
def learned_dialogue(octopus_paragraph) -> Dialogue:
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    config = Config(memory=MemoryConfig(top_k=6))
    dialogue = Dialogue(
        graph,
        config,
        parser=PerceptionParser(config),
        learning=True,
        
    )
    dialogue.turn(octopus_paragraph)
    return dialogue


def test_how_many_answers_from_graph(learned_dialogue):
    turn = learned_dialogue.turn("Сколько сердец у осьминога?")

    assert turn.intent == "answer_count"
    assert "три" in turn.response.casefold()


def test_why_answers_purpose(learned_dialogue):
    turn = learned_dialogue.turn("Зачем меняют цвет?")

    assert turn.intent == "answer_why"
    assert "прятаться" in turn.response.casefold()


def test_what_happens_if_answers_consequence(learned_dialogue):
    turn = learned_dialogue.turn(
        "Что будет, если потеряет щупальце?"
    )

    assert turn.intent == "answer_consequence"
    assert "отрастает" in turn.response.casefold()
