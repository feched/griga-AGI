"""M21: самосознание, транзитивные причины и рефлексия о беседе.

Тесты используют эвристический разбор (``use_syntax=False``) и
in-memory хранилище; часы парсера подменены фиксированной датой.
"""

from datetime import datetime

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.models import SELF_LEMMA
from griga.storage.memory import MemoryStorage


NOW = datetime(2026, 12, 3, 12, 0)
SEED = "self_model"


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False)),
        clock=lambda: NOW,
    )


@pytest.fixture()
def graph():
    return KnowledgeGraph(MemoryStorage(), system_context=True)


def make_dialogue(graph, parser):
    return Dialogue(graph, learning=False, parser=parser)


def seed_edges(graph):
    return [
        edge
        for edge in graph.edges.values()
        if edge.metadata.get("seed") == SEED
    ]


def out_relations(graph, node):
    return {
        (
            edge.relation_type,
            graph.nodes[edge.target_id].name.casefold(),
        )
        for edge in graph.get_out_edges(node.id)
    }


def add_event(graph, name, action, phrase):
    return graph.add_node(
        Node(
            name,
            NodeType.EVENT,
            metadata={
                "action": action,
                "phrase": phrase,
                "date": NOW.date().isoformat(),
            },
        )
    )


def add_cause(graph, cause, effect):
    graph.add_edge(
        Edge(
            cause.id,
            effect.id,
            RelationType.CAUSES,
            weight=1.0,
            metadata={"label": RelationType.CAUSES.label_ru},
        )
    )


# --- 1. онтология Self-Model ------------------------------------------


def test_relation_types_can_and_cannot_exist():
    assert RelationType.CAN.value == "can"
    assert RelationType.CAN.label_ru == "умеет"
    assert RelationType.CANNOT.value == "cannot"
    assert RelationType.CANNOT.label_ru == "не_умеет"


def test_dialogue_seeds_self_model(graph, parser):
    make_dialogue(graph, parser)

    self_node = graph.find_node(SELF_LEMMA, NodeType.SELF)
    assert self_node is not None
    assert self_node.name == "Гриша"
    assert out_relations(graph, self_node) == {
        (RelationType.IS_A, "сущность"),
        (RelationType.IS_A, "ии-собеседник"),
        (RelationType.HAS_PROPERTY, "разговорчивый"),
        (RelationType.HAS_PROPERTY, "дружелюбный"),
        (RelationType.HAS_PROPERTY, "русскоязычный"),
        (RelationType.CAN, "запоминать факты"),
        (RelationType.CAN, "отвечать по графу"),
        (RelationType.CAN, "искать причины"),
        (RelationType.CANNOT, "писать код"),
        (RelationType.CANNOT, "ходить"),
    }
    assert len(seed_edges(graph)) == 10


def test_self_model_seed_is_idempotent(graph, parser):
    make_dialogue(graph, parser)
    make_dialogue(graph, parser)

    self_nodes = [
        node
        for node in graph.nodes.values()
        if node.node_type is NodeType.SELF
    ]
    assert len(self_nodes) == 1
    assert len(seed_edges(graph)) == 10


# --- 2. вопросы о возможностях ----------------------------------------


def test_what_can_you_do(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Что ты умеешь?")

    assert turn.intent == "answer_abilities"
    assert turn.construction_id == "answer_abilities"
    # DEBT-259 (блок 0.2): перечисляются все CAN, а не только первый.
    assert (
        turn.response
        == "Я Гриша. Я умею запоминать факты, отвечать по графу, "
        "искать причины."
    )


def test_what_can_you_do_variant(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Что ты можешь?")

    assert turn.intent == "answer_abilities"
    assert (
        turn.response
        == "Я Гриша. Я умею запоминать факты, отвечать по графу, "
        "искать причины."
    )


def test_what_cannot_you_do(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Что ты не умеешь?")

    assert turn.intent == "answer_abilities"
    assert turn.construction_id == "answer_abilities_cannot"
    assert (
        turn.response
        == "Я пока не умею писать код, ходить, я ведь модель мира."
    )


def test_who_are_you_uses_both_can_and_cannot(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Кто ты?")

    assert turn.intent == "answer_abilities"
    assert turn.construction_id == "answer_abilities_about"
    assert "Я Гриша" in turn.response
    assert "запоминать факты" in turn.response
    assert "писать код" in turn.response


# --- 3. транзитивные причины ------------------------------------------


def test_why_chain_two_steps(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn(
        "я опоздал, потому что автобус застрял в пробке"
    )
    dialogue.turn(
        "автобус застрял в пробке, потому что была авария"
    )

    turn = dialogue.turn("Почему я опоздал?")

    assert turn.intent == "answer_why"
    assert turn.construction_id == "answer_why_chain"
    assert turn.response == (
        "Потому что была авария, из-за этого автобус застрял "
        "в пробке, а затем опоздал."
    )


def test_why_chain_three_steps(graph, parser):
    dialogue = make_dialogue(graph, parser)
    cold = add_event(graph, "холод", "похолодать", "стало холодно")
    rain = add_event(graph, "дождь", "идти", "шел дождь")
    wet = add_event(graph, "мокро", "стать", "трава стала мокрой")
    slip = add_event(graph, "скользко", "скользить", "скользко")
    add_cause(graph, cold, rain)
    add_cause(graph, rain, wet)
    add_cause(graph, wet, slip)

    turn = dialogue.turn("Почему трава скользила?")

    assert turn.intent == "answer_why"
    assert turn.construction_id == "answer_why_chain_deep"
    assert turn.response == (
        "Потому что стало холодно, из-за этого шел дождь, "
        "а затем трава стала мокрой, и поэтому скользко."
    )


def test_why_direct_cause_is_not_stretched_into_chain(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn(
        "я пошел в военкомат, потому что мне нужна справка"
    )

    turn = dialogue.turn("Почему я пошел в военкомат?")

    assert turn.construction_id == "answer_why_cause"
    assert turn.response == "Потому что тебе нужна справка."


# --- 4. рефлексия о диалоге -------------------------------------------


def test_reflection_finds_frequent_topic(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я пошел в военкомат")
    dialogue.turn("я пришел в военкомат")
    dialogue.turn("я поел суп")

    turn = dialogue.turn("Что ты думаешь о нашем разговоре?")

    assert turn.intent == "reflect_on_dialogue"
    assert turn.construction_id == "reflect_topic"
    assert turn.response == (
        "Мне кажется, мы много говорили про военкомат. "
        "Это была интересная беседа."
    )


def test_reflection_single_topic(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я поел суп")

    turn = dialogue.turn("Что ты думаешь о нашем разговоре?")

    assert turn.intent == "reflect_on_dialogue"
    assert turn.construction_id == "reflect_single"
    assert turn.response == "Мне запомнилась тема «суп»."


def test_reflection_on_empty_dialogue(graph, parser):
    dialogue = make_dialogue(graph, parser)

    turn = dialogue.turn("Что ты думаешь о нашем разговоре?")

    assert turn.intent == "reflect_on_dialogue"
    assert turn.construction_id == "reflect_empty"
    assert turn.response == (
        "Пока мне нечего сказать о нашей беседе. "
        "Давай поговорим ещё."
    )


def test_reflection_variant_how_was_the_conversation(graph, parser):
    dialogue = make_dialogue(graph, parser)
    dialogue.turn("я поел суп")

    turn = dialogue.turn("Как тебе беседа?")

    assert turn.intent == "reflect_on_dialogue"
    assert "суп" in turn.response
