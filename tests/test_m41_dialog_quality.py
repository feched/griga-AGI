"""M41: честный диалог без костылей.

Проверяем мета-роутер, отрицания, Fallback по текущей реплике, шаблоны
«Сколько X у Y?», причины из «поэтому» и препроцессор просьб уточнить.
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
from griga.speech.preprocessor import strip_fillers
from griga.speech.verifier import Verifier


class MemoryStorage:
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


def mention(lemma, node_type=NodeType.CONCEPT):
    return Mention(lemma=lemma, form=lemma, pos="NOUN", node_type=node_type)


def fact(subject, relation, obj, metadata=None):
    return Statement(
        subject=mention(subject),
        relation=relation,
        object=mention(obj),
        label="тест",
        metadata=metadata or {},
    )


def make_dialogue(graph=None, learning=False):
    config = Config(memory=MemoryConfig(top_k=5))
    graph = graph or KnowledgeGraph(MemoryStorage(), system_context=True)
    return Dialogue(
        graph,
        config,
        parser=PerceptionParser(config),
        learning=learning,
        
    )


# --- 1. мета-роутер -----------------------------------------------------


def test_request_after_emotion_is_not_ingest():
    dialogue = make_dialogue(learning=True)

    turn = dialogue.turn(
        "Я сегодня устал, у меня был тяжелый день. "
        "Расскажи что-нибудь интересное про вулканы, чтобы отвлечься."
    )

    assert turn.mode == "chat"
    assert turn.intent != "ingest"


def test_long_request_still_stays_in_chat():
    dialogue = make_dialogue(learning=True)
    text = (
        "Я устал. "
        + "Это очень длинное описание дня, в котором много подробностей. " * 6
        + "Расскажи про вулканы."
    )
    assert len(text) > 200

    turn = dialogue.turn(text)

    assert turn.mode == "chat"
    assert turn.intent != "ingest"


# --- 2. отрицания -------------------------------------------------------


def test_negated_unknown_fact_is_not_hallucination():
    result = Verifier().verify_facts("Вулкан — не животное.", [])

    assert result.allowed is True, result.message


def test_negated_known_fact_is_blocked():
    allowed = [fact("осьминог", RelationType.IS_A, "животное")]

    result = Verifier().verify_facts("Осьминог — не животное.", allowed)

    assert result.allowed is False
    assert result.reason == "negation"


# --- 3. Fallback по текущей реплике ------------------------------------


def test_fallback_uses_current_reply_not_memory():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    graph.add_node(Node("вулкан"))
    graph.add_node(Node("колледж"))
    dialogue = make_dialogue(graph)

    turn = dialogue.turn("то есть без вулкана?")

    assert turn.intent == "признать_незнание"
    assert "вулкан" in turn.response.casefold()
    assert "колледж" not in turn.response.casefold()


def test_fallback_does_not_deny_known_topic():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    graph.add_node(Node("осьминог"))
    dialogue = make_dialogue(graph)

    turn = dialogue.turn("Осьминог — это рыба?")

    assert turn.construction_id == "unknown_yesno"
    assert "не знаю, что такое" not in turn.response.casefold()


# --- 4. «Сколько X у Y?» ------------------------------------------------


def _count_graph(
    count: str | None,
    *,
    quote: bool = False,
    source_without_count: bool = False,
):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    volcano = graph.add_node(Node("вулкан"))
    crater = graph.add_node(Node("кратер"))
    metadata = {"label": "есть_у"}
    if count is not None:
        metadata["count"] = count
        if quote:
            metadata["source"] = f"У вулкана {count} кратера."
    if source_without_count:
        metadata["source"] = "У вулкана есть кратер."
    graph.add_edge(
        Edge(
            source_id=crater.id,
            target_id=volcano.id,
            relation_type=RelationType.RELATED_TO,
            weight=1.0,
            metadata=metadata,
        )
    )
    return graph


def test_count_unknown_is_honest():
    dialogue = make_dialogue(_count_graph(None))

    turn = dialogue.turn("Сколько кратеров у вулкана?")

    assert turn.construction_id == "answer_count_unknown"
    assert "кратер" in turn.response.casefold()
    assert "кратер ест" not in turn.response.casefold()


def test_count_unknown_ignores_source_without_number():
    dialogue = make_dialogue(
        _count_graph(None, source_without_count=True)
    )

    turn = dialogue.turn("Сколько кратеров у вулкана?")

    assert turn.construction_id == "answer_count_unknown"
    assert "не знаю сколько" in turn.response.casefold()


def test_count_known_uses_number():
    dialogue = make_dialogue(_count_graph("3"))

    turn = dialogue.turn("Сколько кратеров у вулкана?")

    assert turn.construction_id == "answer_count_known"
    assert "3" in turn.response
    assert "кратер" in turn.response.casefold()


def test_count_known_prefers_source_quote():
    dialogue = make_dialogue(_count_graph("3", quote=True))

    turn = dialogue.turn("Сколько кратеров у вулкана?")

    assert turn.construction_id == "answer_count_quote"
    assert turn.response == "У вулкана 3 кратера."


# --- 5. причины из «поэтому» -------------------------------------------


def test_deep_parser_builds_causes_from_poyetomu():
    result = DeepParser(Config()).parse_deep(
        "Магма поднимается из глубины Земли, поэтому происходит извержение."
    )

    causes = [
        statement
        for statement in result.statements
        if statement.relation is RelationType.CAUSES
    ]
    assert causes, [statement for statement in result.statements]
    cause = causes[0]
    assert cause.subject.lemma == "магма"
    assert cause.object.lemma == "извержение"
    assert cause.metadata["cause_phrase"] == "Магма поднимается из глубины Земли"


# --- 6. препроцессор просьб уточнить -----------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Вулкан — это гора. Объясни подробнее.", "Вулкан — это гора."),
        ("Уточни, вулкан — это гора.", "вулкан — это гора."),
        (
            "Вулкан — это гора, что ты имеешь в виду?",
            "Вулкан — это гора",
        ),
        (
            "Пожалуйста, объясни, вулкан — это гора.",
            "вулкан — это гора.",
        ),
    ],
)
def test_strip_clarification_requests(text, expected):
    assert strip_fillers(text) == expected


def test_strip_standalone_clarification_becomes_empty():
    assert strip_fillers("Объясни подробнее.") == ""
