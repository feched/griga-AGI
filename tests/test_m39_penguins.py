"""M39: пингвины и Солнце — падежи, tell_story и Верификатор."""

import pytest

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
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


def add_fact(graph, subject, relation, obj, label):
    source = graph.add_node(Node(subject))
    target = graph.add_node(Node(obj))
    graph.add_edge(
        Edge(
            source_id=source.id,
            target_id=target.id,
            relation_type=relation,
            weight=0.8,
            metadata={"label": label},
        )
    )


@pytest.fixture()
def graph():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    add_fact(graph, "пингвин", RelationType.IS_A, "птица", "это")
    add_fact(
        graph, "пингвин", RelationType.RELATED_TO, "рыба", "питаться"
    )
    add_fact(
        graph, "пингвин", RelationType.RELATED_TO, "кальмар", "питаться"
    )
    add_fact(
        graph, "пингвин", RelationType.RELATED_TO, "вид", "являться"
    )
    add_fact(graph, "солнце", RelationType.IS_A, "звезда", "это")
    add_fact(
        graph, "солнце", RelationType.RELATED_TO, "свет", "давать"
    )
    return graph


@pytest.fixture()
def dialogue(graph):
    return Dialogue(
        graph,
        Config(memory=MemoryConfig(top_k=5)),
        parser=PerceptionParser(Config(memory=MemoryConfig(top_k=5))),
        learning=False,
    )


def test_verifier_blocks_chinese_text():
    result = Verifier().verify("Пингвины主要以鱼类和乌贼为食。", [])

    assert result.allowed is False
    assert result.reason == "language"


def test_fallback_declines_fish_instrumental(dialogue):
    turn = dialogue.turn("Пингвин питается рыбу?")

    assert turn.intent != "отказать"
    assert "рыбой" in turn.response
    assert "рыбу" not in turn.response


def test_tell_about_sun_is_not_a_refusal(dialogue):
    turn = dialogue.turn(
        "Расскажи мне что-нибудь интересное про Солнце"
    )

    assert turn.intent == "tell_story"
    assert "не выполняю действия" not in turn.response
    assert "Солнце" in turn.response or "солнце" in turn.response


def test_tell_about_self_still_self_presentation(dialogue):
    turn = dialogue.turn("Расскажи о себе")

    assert turn.intent == "tell_about_self"


def mention(name: str, node_type: NodeType = NodeType.CONCEPT) -> Mention:
    return Mention(lemma=name, form=name, pos="NOUN", node_type=node_type)


def fact(
    subject: str,
    relation: RelationType,
    obj: str,
    object_type: NodeType = NodeType.CONCEPT,
) -> Statement:
    return Statement(
        subject=mention(subject),
        relation=relation,
        object=mention(obj, object_type),
        label="тест",
    )


@pytest.fixture()
def penguin_facts():
    return [
        fact("пингвин", RelationType.IS_A, "птица"),
        fact("пингвин", RelationType.RELATED_TO, "вид"),
        fact("пингвин", RelationType.RELATED_TO, "рыба"),
    ]


@pytest.mark.parametrize(
    "text",
    [
        "Пингвины — это виды птиц.",
        "У пингвинов чёрно-белое оперение.",
        "Пингвины обитают в Южном полушарии.",
        "Пингвин — чёрно-белый.",
    ],
)
def test_unsupported_description_is_hallucination(penguin_facts, text):
    result = Verifier().verify_facts(text, penguin_facts)

    assert result.allowed is False
    assert result.reason == "hallucination"


def test_real_substitution_is_still_blocked(penguin_facts):
    result = Verifier().verify_facts("Пингвин — это рыба.", penguin_facts)

    assert result.allowed is False
    assert result.reason == "hallucination"
