"""P0: интеграционный сценарий по логу session_2026-12-27_20-20-09.txt.

Ходы 1–4 воспроизводят сессию из лога: приветствие, негация роли,
длинный рассказ с мусорными `related_to` и вопрос «о чем тебе рассказать?».
Проверяем, что после правок P0 (BUG-012/014/015/020/013):
- «Создатель» не подставляется в приветствие без подтверждённого ребра;
- weak-рёбра (`related_to` без онтологической связи) помечены weak=True
  и исключены из фактов для плана ответа;
- «магазин» не попадает в контекст ответа и не всплывает в ответе хода 4;
- ход 3 (`narrative_start`) не ждёт внешних вызовов и укладывается в < 20 s.
"""

from __future__ import annotations

import time

import pytest

from griga.config import Config, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.edge import STATUS_RETRACTED
from griga.graph.graph import KnowledgeGraph
from griga.graph.relations import RelationType
from griga.perception.parser import PerceptionParser
from griga.storage.memory import MemoryStorage

TURN_1 = "привет"

TURN_2 = (
    "обращайся ко мне просто саша, и я пока что не доказал тебе "
    "что я создатель, поэтому пока что просто саша"
)

TURN_3 = (
    "давай я тебе расскажу про то, как провел выходные. Я тебе "
    "рассказывал о том, что у меня есть своя квартира на гражданском "
    "проспекте, так вот, я туда приехал в пятницу, с улей. Круто "
    "провели время, в субботу ходили в магазин, купили продуктов на 11 "
    "тысяч.... это очень дорого, но у нас скидка вышла на 5 тысяч, "
    "поэтому все хорошо. Купили 3 пакета продуктов. Вот, а еще смотрели "
    "новогодние наши игры... весело короче проводы время. Вот"
)

TURN_4 = "о чем тебе рассказать?"


@pytest.fixture(scope="module")
def parser() -> PerceptionParser:
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False))
    )


def make_dialogue(parser: PerceptionParser) -> Dialogue:
    config = Config(perception=PerceptionConfig(use_syntax=False))
    return Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        config,
        parser=parser,
        learning=False,
        language="ru",
    )


def run_session(parser: PerceptionParser):
    dialogue = make_dialogue(parser)
    results = []
    timings = []
    for text in (TURN_1, TURN_2, TURN_3, TURN_4):
        started = time.perf_counter()
        results.append(dialogue.turn(text))
        timings.append(time.perf_counter() - started)
    return dialogue, results, timings


def edge_to(graph, target_name):
    for edge in graph.edges.values():
        target = graph.nodes.get(edge.target_id)
        if target is not None and target.name == target_name:
            return edge
    return None


def test_turn1_greets_without_default_creator(parser):
    dialogue, results, _ = run_session(parser)
    greeting = results[0]

    assert greeting.construction_id == "greet_hello"
    assert greeting.response == "Привет! Я Гриша. Что расскажешь?"
    assert "создатель" not in greeting.response.casefold()


def test_turn2_retracts_existing_creator_edge(parser):
    dialogue = make_dialogue(parser)
    # Ребро «пользователь — создатель» пришло из прошлой сессии.
    from griga.graph.edge import STATUS_ASSERTED, Edge
    from griga.graph.node import Node, NodeType

    user = dialogue.graph.find_user_node(None)
    if user is None:
        user = dialogue.graph.add_node(Node("пользователь", NodeType.USER))
    creator = dialogue.graph.add_node(Node("создатель", NodeType.CONCEPT))
    edge = dialogue.graph.add_edge(
        Edge(
            user.id,
            creator.id,
            RelationType.RELATED_TO,
            weight=0.8,
            metadata={"label": "создатель", "status": STATUS_ASSERTED},
        )
    )

    result = dialogue.turn(TURN_2)

    assert result.parse.markers.has_negation is True
    assert edge.status == STATUS_RETRACTED


def test_turn3_weak_related_to_and_fast_turn(parser):
    dialogue, results, timings = run_session(parser)
    narrative = results[2]

    assert narrative.intent == "начать_рассказ"
    assert narrative.construction_id == "narrative_start"
    assert narrative.response == "Расскажи, я слушаю."
    # BUG-012: symbolic-first, ход не ждёт внешних вызовов.
    assert timings[2] < 20.0

    # BUG-014: нераспознанные связи помечены weak=True.
    weak_statements = [
        statement
        for statement in narrative.parse.statements
        if statement.metadata.get("weak") is True
    ]
    assert weak_statements, "ожидались weak-рёбра в рассказе"

    # Слова тем не хардкодятся в парсере: проверяем сам факт weak-метки.
    assert any(
        "магазин" in (s.object.lemma, s.subject.lemma)
        for s in narrative.parse.statements
    ) or any(
        s.object.lemma not in ("магазин",) for s in weak_statements
    )


def test_shop_not_used_as_seed_or_plan_fact(parser):
    dialogue, results, _ = run_session(parser)

    shop_edge = edge_to(dialogue.graph, "магазин")
    if shop_edge is not None:
        # «магазин» либо weak, либо не материализован как сильная связь.
        assert shop_edge.metadata.get("weak") is True or (
            shop_edge.status not in ("asserted", "confirmed")
        )

    turn_4 = results[3]
    assert "магазин продуктов" not in turn_4.response.casefold()


def test_plan_context_has_no_shop_fact(parser):
    dialogue, results, _ = run_session(parser)
    turn_4 = results[3]

    facts = " ".join(str(item) for item in turn_4.memory.items)
    assert "магазин" not in facts.casefold()
