"""BUG-012: P0 — скорость хода на длинном рассказе.

1. В промпт LLM и белый список Верификатора попадает не больше 8 фактов;
   weak- и отменённые (retracted) факты исключаются всегда.
2. Таймаут LLM снижен с 60 с до 20 с.
3. Для symbolic-first интента «начать_рассказ» LLM не вызывается вовсе.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from griga.config import Config, LLMConfig, MemoryConfig, PerceptionConfig, load_config
from griga.dialogue import (
    SYMBOLIC_FIRST,
    Dialogue,
    _LLM_CONTEXT_MAX_FACTS,
)
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.models import Mention, Statement
from griga.speech.intents import Intent
from griga.storage.memory import MemoryStorage

PHRASE = "давай я расскажу тебе как прошел мой день. супер подробно"
ALLOWED_RESPONSES = {"Расскажи, я слушаю.", "Давай, расскажи подробнее."}


class FakeStylist:
    def __init__(self, outputs=()):
        self.outputs = list(outputs)
        self.calls = []
        self.last_model_name = "fake"

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        if not self.outputs:
            return None
        return self.outputs.pop(0)


@pytest.fixture(scope="module")
def parser() -> PerceptionParser:
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False))
    )


def make_dialogue(*, parser=None, stylist=None) -> Dialogue:
    config = Config(memory=MemoryConfig(top_k=20))
    return Dialogue(
        KnowledgeGraph(MemoryStorage()),
        config,
        parser=parser or PerceptionParser(config),
        learning=False,
        use_llm_stylist=stylist is not None,
        stylist=stylist,
        language="ru",
    )


def mention(lemma: str, node_type: NodeType = NodeType.CONCEPT) -> Mention:
    return Mention(lemma=lemma, form=lemma, pos="NOUN", node_type=node_type)


def make_statement(
    subject: str,
    relation: RelationType,
    obj: str,
    *,
    metadata: dict | None = None,
) -> Statement:
    return Statement(
        subject=mention(subject),
        relation=relation,
        object=mention(obj),
        label="тест",
        metadata=dict(metadata or {}),
    )


def triples(statements):
    return {
        (
            statement.subject.lemma,
            statement.relation,
            statement.object.lemma,
        )
        for statement in statements
    }


# --- 1. Лимит фактов и фильтр weak/retracted -----------------------------


def test_llm_context_limit_is_eight_facts_and_prioritizes_definitions():
    dialogue = make_dialogue()
    graph = dialogue.graph

    center = graph.add_node(Node("тема"))
    nodes = [center]
    for index in range(12):
        leaf = graph.add_node(Node(f"лист{index}"))
        nodes.append(leaf)
        graph.add_edge(
            Edge(
                source_id=center.id,
                target_id=leaf.id,
                relation_type=RelationType.RELATED_TO,
                weight=0.7,
            )
        )

    friend = graph.add_node(Node("друг"))
    human = graph.add_node(Node("человек"))
    graph.add_edge(
        Edge(
            source_id=friend.id,
            target_id=human.id,
            relation_type=RelationType.IS_A,
            weight=0.9,
        )
    )

    important = graph.add_node(Node("важное"))
    graph.add_edge(
        Edge(
            source_id=center.id,
            target_id=important.id,
            relation_type=RelationType.RELATED_TO,
            weight=0.8,
            metadata={"status": "confirmed"},
        )
    )
    nodes.extend([friend, human, important])

    memory = dialogue.spreader.activate(nodes, top_k=20)
    parse = SimpleNamespace(statements=())

    statements, facts = dialogue._llm_context(parse, memory)

    assert _LLM_CONTEXT_MAX_FACTS == 8
    assert len(statements) <= 8
    assert len(facts) <= 8
    assert ("друг", RelationType.IS_A, "человек") in triples(statements)
    assert ("тема", RelationType.RELATED_TO, "важное") in triples(statements)
    assert "друг — это человек" in facts


def test_llm_context_excludes_weak_and_retracted_statements():
    dialogue = make_dialogue()
    parse = SimpleNamespace(statements=())

    weak_statement = make_statement(
        "слабый",
        RelationType.RELATED_TO,
        "мусор",
        metadata={"weak": True},
    )
    retracted_statement = make_statement(
        "старый",
        RelationType.RELATED_TO,
        "факт",
        metadata={"status": "retracted"},
    )
    normal_statement = make_statement(
        "трава", RelationType.IS_A, "растение"
    )
    dialogue.recent_facts = [
        weak_statement,
        retracted_statement,
        normal_statement,
    ]

    memory = dialogue.spreader.activate([], top_k=20)
    statements, facts = dialogue._llm_context(parse, memory)

    result_triples = triples(statements)
    assert ("слабый", RelationType.RELATED_TO, "мусор") not in result_triples
    assert ("старый", RelationType.RELATED_TO, "факт") not in result_triples
    assert ("трава", RelationType.IS_A, "растение") in result_triples
    assert not any("мусор" in line or "старый" in line for line in facts)


def test_llm_context_excludes_weak_and_retracted_edges():
    dialogue = make_dialogue()
    graph = dialogue.graph

    source = graph.add_node(Node("центр"))
    weak_target = graph.add_node(Node("слабое"))
    retracted_target = graph.add_node(Node("отменённое"))
    strong_target = graph.add_node(Node("сильное"))

    graph.add_edge(
        Edge(
            source_id=source.id,
            target_id=weak_target.id,
            relation_type=RelationType.RELATED_TO,
            weight=0.9,
            metadata={"weak": True},
        )
    )
    graph.add_edge(
        Edge(
            source_id=source.id,
            target_id=retracted_target.id,
            relation_type=RelationType.RELATED_TO,
            weight=0.9,
            metadata={"status": "retracted"},
        )
    )
    graph.add_edge(
        Edge(
            source_id=source.id,
            target_id=strong_target.id,
            relation_type=RelationType.RELATED_TO,
            weight=0.9,
        )
    )

    memory = dialogue.spreader.activate(
        [source, weak_target, retracted_target, strong_target], top_k=20
    )
    statements, facts = dialogue._llm_context(
        SimpleNamespace(statements=()), memory
    )

    result_triples = triples(statements)
    assert ("центр", RelationType.RELATED_TO, "слабое") not in result_triples
    assert (
        "центр",
        RelationType.RELATED_TO,
        "отменённое",
    ) not in result_triples
    assert ("центр", RelationType.RELATED_TO, "сильное") in result_triples
    assert "центр — сильное" in facts


def test_llm_context_empty_graph_caps_memory_fallback():
    dialogue = make_dialogue()
    nodes = [dialogue.graph.add_node(Node(f"узел{index}")) for index in range(12)]
    memory = dialogue.spreader.activate(nodes, top_k=20)

    statements, facts = dialogue._llm_context(
        SimpleNamespace(statements=()), memory
    )

    assert statements == []
    assert len(facts) <= _LLM_CONTEXT_MAX_FACTS


# --- 2. Таймаут LLM -------------------------------------------------------


def test_timeout_is_reduced_to_twenty_seconds():
    cfg = load_config()

    assert 0.0 < cfg.llm.timeout <= 20.0
    assert cfg.llm.timeout == 20.0
    assert LLMConfig().timeout == 20.0


def test_timeout_validation_rejects_non_positive(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("[llm]\ntimeout = 0\n", encoding="utf-8")

    with pytest.raises(ValueError, match="timeout"):
        load_config(path)


# --- 3. narrative_start не вызывает LLM ----------------------------------


def test_narrative_start_is_symbolic_first():
    assert Intent.NARRATIVE_START.value in SYMBOLIC_FIRST


def test_narrative_start_does_not_call_llm(parser):
    stylist = FakeStylist(["лишний ответ LLM"])
    dialogue = make_dialogue(parser=parser, stylist=stylist)
    trace: list[tuple[str, dict]] = []
    dialogue._trace = lambda step, payload: trace.append((step, payload))

    turn = dialogue.turn(PHRASE)

    assert turn.intent == Intent.NARRATIVE_START.value
    assert turn.response in ALLOWED_RESPONSES
    assert turn.response == "Расскажи, я слушаю."
    assert stylist.calls == []
    steps = [step for step, _ in trace]
    assert "LLM_PROMPT" not in steps
    assert "LLM_RAW_OUTPUT" not in steps
    assert "LLM_MODEL" not in steps
    assert "FINAL_RESPONSE" in steps
    assert dialogue.last_llm_text is None
