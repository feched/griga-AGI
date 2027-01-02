"""M47.2 / P0.3, P1.1: кореференция имени пользователя в Верификаторе."""

import pytest

from griga.config import Config, PerceptionConfig
from griga.graph.graph import KnowledgeGraph
from griga.perception import PerceptionParser, apply_parse
from griga.storage.memory import MemoryStorage
from griga.speech.verifier import (
    REASON_HALLUCINATION,
    Verifier,
)

from pathlib import Path

MODEL = str(
    Path(__file__).resolve().parents[1]
    / "data/models/russian-syntagrus-ud-2.5-191206.udpipe"
)
CONFIG = Config(perception=PerceptionConfig(udpipe_model=MODEL))


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(CONFIG)


def allowed_from(parser: PerceptionParser, *texts: str) -> list:
    return [
        fact
        for text in texts
        for fact in parser.parse(text).facts()
    ]


def seeded_graph(parser: PerceptionParser, *, name: bool = True) -> KnowledgeGraph:
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    texts = ["я пошёл в военкомат", "я преподаватель в колледже"]
    if name:
        texts.insert(0, "я саша")
    for text in texts:
        apply_parse(parser.parse(text), graph, turn_index=0)
    return graph


def test_verifier_resolves_sasha_as_user(parser):
    graph = seeded_graph(parser)
    verifier = Verifier(parser=parser, graph=graph, language="ru")
    allowed = allowed_from(
        parser,
        "я саша",
        "я пошёл в военкомат",
        "я преподаватель в колледже",
    )

    result = verifier.verify(
        "Привет! Ты - Саша, который пошёл в военкомат и работает "
        "в колледже. Как у тебя дела?",
        allowed_facts=allowed,
    )

    assert result.allowed is True, result.violations


def test_verifier_blocks_sasha_claims_without_alias(parser):
    graph = seeded_graph(parser, name=False)
    verifier = Verifier(parser=parser, graph=graph, language="ru")
    allowed = allowed_from(
        parser,
        "я пошёл в военкомат",
        "я преподаватель в колледже",
    )

    result = verifier.verify(
        "Ты - Саша, который пошёл в военкомат и работает в колледже.",
        allowed_facts=allowed,
    )

    assert result.allowed is False
    assert result.reason == REASON_HALLUCINATION
    assert all(
        violation.startswith(f"{REASON_HALLUCINATION}:саша")
        for violation in result.violations
    )


def test_verifier_maps_related_to_work_in_to_works_in(parser):
    graph = seeded_graph(parser)
    verifier = Verifier(parser=parser, graph=graph, language="ru")
    allowed = allowed_from(parser, "я преподаватель в колледже")

    result = verifier.verify(
        "Ты работаешь в колледже.", allowed_facts=allowed
    )

    assert result.allowed is True, result.violations


def test_verifier_maps_related_to_work_to_works_as(parser):
    graph = seeded_graph(parser)
    verifier = Verifier(parser=parser, graph=graph, language="ru")
    allowed = allowed_from(parser, "я преподаватель в колледже")

    result = verifier.verify(
        "Ты работаешь преподавателем.", allowed_facts=allowed
    )

    assert result.allowed is True, result.violations


def test_verifier_allowed_related_to_work_in_maps_to_works_in(parser):
    # «я работаю в колледже» парсер пишет как related_to/работать_в;
    # белый список должен канонизироваться так же, как ответ realizer'а.
    allowed = allowed_from(parser, "я работаю в колледже")
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    verifier = Verifier(parser=parser, graph=graph, language="ru")

    result = verifier.verify(
        "Ты работаешь в колледже.", allowed_facts=allowed
    )

    assert result.allowed is True, result.violations


def test_verifier_allowed_related_to_work_maps_to_works_as(parser):
    allowed = allowed_from(parser, "я работаю преподавателем")
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    verifier = Verifier(parser=parser, graph=graph, language="ru")

    result = verifier.verify(
        "Ты работаешь преподавателем.", allowed_facts=allowed
    )

    assert result.allowed is True, result.violations


def test_verifier_rejects_wrong_work_place(parser):
    graph = seeded_graph(parser)
    verifier = Verifier(parser=parser, graph=graph, language="ru")
    allowed = allowed_from(parser, "я преподаватель в колледже")

    result = verifier.verify(
        "Ты работаешь в университете.", allowed_facts=allowed
    )

    assert result.allowed is False
    assert result.reason == REASON_HALLUCINATION


def test_verifier_allows_service_question_and_help_phrase(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    verifier = Verifier(parser=parser, graph=graph, language="ru")

    result = verifier.verify(
        'Я понял, что ты сказал "не обзор". Если у тебя есть вопросы '
        "или нужна помощь с чем-то, просто скажи!",
        allowed_facts=[],
    )

    assert result.allowed is True, result.violations


def test_verifier_allows_soft_evaluative_has_property(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    verifier = Verifier(parser=parser, graph=graph, language="ru")

    assert verifier.verify(
        "Это очень нужный совет.", allowed_facts=[]
    ).allowed is True
    assert verifier.verify(
        "Тебе нужна помощь.", allowed_facts=[]
    ).allowed is True


def test_verifier_still_blocks_plain_property(parser):
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    verifier = Verifier(parser=parser, graph=graph, language="ru")

    result = verifier.verify("Трава красная.", allowed_facts=[])

    assert result.allowed is False
    assert result.reason == REASON_HALLUCINATION


def test_verifier_aliases_ignore_retracted_name_edge(parser):
    graph = seeded_graph(parser)
    name_edge = None
    for edge in graph.edges.values():
        if edge.metadata.get("label") == "имя":
            name_edge = edge
            break
    assert name_edge is not None
    graph.retract_edge(name_edge, source="я не саша", turn=1)
    verifier = Verifier(parser=parser, graph=graph, language="ru")

    assert verifier._user_name_aliases() == set()
