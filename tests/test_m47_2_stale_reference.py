"""M47.2 / P0.5: stale_reference, один retry и fallback «больше не считаю»."""

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.edge import (
    STATUS_ASSERTED,
    STATUS_NEGATED,
    STATUS_RETRACTED,
    Edge,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.storage.memory import MemoryStorage
from griga.speech.verifier import (
    REASON_HALLUCINATION,
    REASON_STALE_REFERENCE,
    Verifier,
)

MODEL = "H:/GRISHA/griga-v01/data/models/russian-syntagrus-ud-2.5-191206.udpipe"
CONFIG = Config(perception=PerceptionConfig(udpipe_model=MODEL))


class FakeStylist:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.last_model_name = "fake"
        self.calls: list[dict] = []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        if not self.outputs:
            return None
        return self.outputs.pop(0)


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(CONFIG)


def retracted_teacher_fact(parser):
    fact = list(parser.parse("я преподаватель").facts())[0]
    fact.metadata["status"] = STATUS_RETRACTED
    return fact


def make_dialogue(outputs=()):
    graph = KnowledgeGraph(MemoryStorage())
    stylist = FakeStylist(outputs)
    dialogue = Dialogue(
        graph,
        CONFIG,
        learning=False,
        use_llm_stylist=True,
        stylist=stylist,
    )
    return dialogue, stylist


# --- 1. stale_facts и Верификатор ---------------------------------------


def test_stale_facts_contains_only_retracted_edges(dialogue_unused=None):
    dialogue = Dialogue(KnowledgeGraph(MemoryStorage()), CONFIG, learning=False)
    graph = dialogue.graph
    user = graph.add_node(Node("пользователь", NodeType.USER))
    active = graph.add_node(Node("саша", NodeType.CONCEPT))
    retracted = graph.add_node(Node("преподаватель", NodeType.CONCEPT))
    negated = graph.add_node(Node("врач", NodeType.CONCEPT))
    graph.add_edge(
        Edge(
            user.id, active.id, RelationType.RELATED_TO, weight=1.0,
            metadata={"label": "имя", "status": STATUS_ASSERTED},
        )
    )
    graph.add_edge(
        Edge(
            user.id, retracted.id, RelationType.WORKS_AS, weight=0.05,
            metadata={
                "label": "работает",
                "status": STATUS_RETRACTED,
                "retracted_by": "я не преподаватель",
                "retracted_turn": 2,
            },
        )
    )
    graph.add_edge(
        Edge(
            user.id, negated.id, RelationType.WORKS_AS, weight=0.05,
            metadata={"label": "работает", "status": STATUS_NEGATED},
        )
    )

    stale = dialogue._stale_facts()

    assert len(stale) == 1
    assert stale[0].object.lemma == "преподаватель"
    assert stale[0].relation is RelationType.WORKS_AS
    assert stale[0].metadata["status"] == STATUS_RETRACTED


def test_verifier_marks_retracted_mention_as_stale_reference(parser):
    graph = KnowledgeGraph(MemoryStorage())
    verifier = Verifier(parser=parser, graph=graph, language="ru")
    stale = [retracted_teacher_fact(parser)]

    for text in (
        "Ты преподаватель.",
        "Ты всё ещё преподаватель.",
        "Ты работаешь преподавателем.",
    ):
        result = verifier.verify(
            text, allowed_facts=[], stale_facts=stale
        )
        assert result.allowed is False
        assert result.reason == REASON_STALE_REFERENCE, text
        assert result.violations == (
            "stale_reference:пользователь works_as преподаватель",
        )


def test_verifier_stale_does_not_apply_to_unrelated_fact(parser):
    graph = KnowledgeGraph(MemoryStorage())
    verifier = Verifier(parser=parser, graph=graph, language="ru")
    stale = [retracted_teacher_fact(parser)]

    result = verifier.verify(
        "Трава красная.", allowed_facts=[], stale_facts=stale
    )

    assert result.allowed is False
    assert result.reason == REASON_HALLUCINATION


# --- 2. retry и fallback ------------------------------------------------


def test_dialogue_retries_once_then_stale_fallback(parser):
    dialogue, stylist = make_dialogue(
        [
            "Ты работаешь преподавателем.",
            "Ты всё ещё работаешь преподавателем.",
        ]
    )
    dialogue.use_llm_stylist = False
    dialogue.turn("я преподаватель")
    dialogue.turn("я не преподаватель")
    dialogue.use_llm_stylist = True

    turn = dialogue.turn("кто я?")

    assert len(stylist.calls) == 2
    retry_note = stylist.calls[1].get("retry_note")
    assert retry_note is not None
    assert "отменил" in retry_note
    assert turn.response == (
        "Я больше не считаю, что ты преподаватель."
    )
    verification = dialogue.last_llm_verification
    assert verification is not None
    assert verification.reason == REASON_STALE_REFERENCE


def test_dialogue_stale_retry_can_succeed(parser):
    dialogue, stylist = make_dialogue(
        ["Ты работаешь преподавателем.", "Не знаю, спасибо за вопрос."]
    )
    dialogue.use_llm_stylist = False
    dialogue.turn("я преподаватель")
    dialogue.turn("я не преподаватель")
    dialogue.use_llm_stylist = True

    turn = dialogue.turn("кто я?")

    assert len(stylist.calls) == 2
    assert turn.response == "Не знаю, спасибо за вопрос."
    assert dialogue.last_llm_verification.allowed is True


def test_dialogue_stale_fallback_when_retry_empty(parser):
    dialogue, stylist = make_dialogue(["Ты работаешь преподавателем."])
    dialogue.use_llm_stylist = False
    dialogue.turn("я преподаватель")
    dialogue.turn("я не преподаватель")
    dialogue.use_llm_stylist = True

    turn = dialogue.turn("кто я?")

    assert len(stylist.calls) == 2
    assert turn.response == (
        "Я больше не считаю, что ты преподаватель."
    )


def test_dialogue_stale_fallback_for_obzor_uses_lemma(parser):
    graph = KnowledgeGraph(MemoryStorage())
    user = graph.add_node(Node("пользователь", NodeType.USER))
    obj = graph.add_node(Node("обзор", NodeType.CONCEPT))
    graph.add_edge(
        Edge(
            user.id, obj.id, RelationType.IS_A, weight=1.0,
            metadata={"label": "это", "status": STATUS_ASSERTED},
        )
    )
    stylist = FakeStylist(["Ты обзор.", "Ты всё ещё обзор."])
    dialogue = Dialogue(
        graph, CONFIG, learning=False, use_llm_stylist=True, stylist=stylist
    )
    dialogue.use_llm_stylist = False
    dialogue.turn("я не обзор")
    dialogue.use_llm_stylist = True

    turn = dialogue.turn("кто я?")

    assert len(stylist.calls) == 2
    assert turn.response == "Я больше не считаю, что ты обзор."


def test_dialogue_hallucination_does_not_retry():
    dialogue, stylist = make_dialogue(
        ["Трава красная.", "Не важно."]
    )

    turn = dialogue.turn("какая трава?")

    assert len(stylist.calls) == 1
    assert dialogue.last_llm_verification.reason == REASON_HALLUCINATION
    assert turn.response != "Трава красная."
