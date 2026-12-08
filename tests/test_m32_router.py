"""M32: Meta-Router — чат сам отличает текст для обучения от разговора."""

import pytest

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.models import Markers, ParseResult, SpeechAct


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


class RecordingParser:
    """FastParser-заглушка: запоминает, какие реплики дошли до разговора."""

    def __init__(self):
        self.calls = []

    def parse(self, text):
        self.calls.append(text)
        return ParseResult(
            text=text,
            markers=Markers(speech_act=SpeechAct.STATEMENT),
        )


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser()


@pytest.fixture
def storage():
    return MemoryStorage()


@pytest.fixture
def graph(storage):
    return KnowledgeGraph(storage)


MARS_TEXT = (
    "Марс — это четвертая планета от Солнца. "
    "У него есть спутники Фобос и Деймос. "
    "Ученые исследуют Марс, потому что надеются найти жизнь. "
    "Марс называют красной планетой, а его поверхность покрыта пылью. "
    "Красный цвет ему придаёт оксид железа в грунте."
)


def test_long_text_goes_to_learning_mode(parser, graph, storage):
    assert len(MARS_TEXT) > 200
    dialogue = Dialogue(graph, Config(), parser=parser, use_llm_stylist=False)

    turn = dialogue.turn(MARS_TEXT)

    assert turn.mode == "ingest"
    assert turn.intent == "ingest"
    assert turn.response.startswith("Я прочитал этот текст")
    assert "Главная тема: Марс" in turn.response
    assert turn.applied.edge_count > 0

    mars = graph.find_node("марс", NodeType.CONCEPT)
    planet = graph.find_node("планета", NodeType.CONCEPT)
    assert mars is not None
    assert planet is not None
    assert graph.find_edge(mars.id, planet.id, RelationType.IS_A) is not None
    # Факты из чата пишутся в общий слой, как команда ingest.
    assert any(edge.owner_id is None for edge in storage.edges.values())


def test_three_sentence_paragraph_is_also_learning(parser, graph):
    text = (
        "Марс — это четвертая планета от Солнца. "
        "У него есть спутники Фобос и Деймос. "
        "Ученые исследуют Марс, потому что надеются найти жизнь."
    )
    assert len(text) < 200
    dialogue = Dialogue(graph, Config(), parser=parser, use_llm_stylist=False)

    turn = dialogue.turn(text)

    assert turn.mode == "ingest"
    assert "Марс" in turn.response


def test_short_question_uses_fast_parser(graph):
    recording = RecordingParser()
    dialogue = Dialogue(
        graph,
        Config(),
        parser=recording,
        use_llm_stylist=False,
    )

    turn = dialogue.turn("Что такое Марс?")

    assert recording.calls == ["Что такое Марс?"]
    assert turn.mode == "chat"
    assert turn.intent != "ingest"


def test_long_question_stays_in_chat_mode(graph):
    recording = RecordingParser()
    dialogue = Dialogue(
        graph,
        Config(),
        parser=recording,
        use_llm_stylist=False,
    )
    question = (
        "Расскажи подробно, почему Марс называют красной планетой, "
        "чем он отличается от Земли, что известно о его спутниках, "
        "атмосфере и климате, какие миссии туда отправляли и какие "
        "открытия сделали учёные за последние десятилетия?"
    )
    assert len(question) > 200

    turn = dialogue.turn(question)

    assert recording.calls == [question]
    assert turn.mode == "chat"
    assert turn.intent != "ingest"


def test_question_after_ingest_reads_new_facts(parser, graph):
    dialogue = Dialogue(graph, Config(), parser=parser, use_llm_stylist=False)
    dialogue.turn(MARS_TEXT)

    turn = dialogue.turn("Что такое Марс?")

    assert turn.mode == "chat"
    assert "планета" in turn.response.casefold()


def test_long_definition_keeps_only_head_noun(parser):
    result = parser.parse("Марс — это четвертая планета от Солнца.")

    statement = result.find_statement("марс", RelationType.IS_A, "планета")
    assert statement is not None
    assert not any(
        "солнца" in item.object.lemma.casefold()
        for item in result.statements
    )


def test_long_copula_definition_keeps_head_noun(parser):
    result = parser.parse(
        "Солнце является очень большим раскалённым газовым шаром."
    )

    assert result.find_statement("солнце", RelationType.IS_A, "шар")
