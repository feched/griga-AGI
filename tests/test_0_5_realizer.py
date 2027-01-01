"""Блок 0.5 (P1–P2): Realizer v0 — план ответа, слоты, fallback."""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from griga.config import Config, GeneratorConfig, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import apply_parse
from griga.perception.models import Mention, ParseResult
from griga.perception.parser import PerceptionParser
from griga.speech.constructions import load_constructions
from griga.speech.generator import GeneratedResponse, Generator, SlotValue
from griga.speech.intents import Intent
from griga.speech.plan import EpistemicStatus
from griga.speech.realizer import Realizer
from griga.storage.memory import MemoryStorage
from griga.thinking.spreader import ActivatedNode, Spreader, WorkingMemory


def _config() -> Config:
    return Config(
        memory=MemoryConfig(top_k=8),
        generator=GeneratorConfig(backend="realizer"),
    )


def _dialogue(trace_logger=None) -> Dialogue:
    return Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        _config(),
        learning=False,
        trace_logger=trace_logger,
    )


def _memory(*nodes: Node) -> WorkingMemory:
    return WorkingMemory(
        items=tuple(ActivatedNode(node, 1.0) for node in nodes),
        threshold=0.1,
        top_k=8,
    )


def _graph_with_fact():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    grass = graph.add_node(
        Node("трава", NodeType.CONCEPT, scope="user", origin="user")
    )
    plant = graph.add_node(
        Node("растение", NodeType.CONCEPT, scope="user", origin="user")
    )
    edge = graph.add_edge(
        Edge(
            grass.id,
            plant.id,
            RelationType.IS_A,
            weight=0.8,
            scope="user",
            origin="user",
            metadata={"status": "asserted"},
        )
    )
    return graph, grass, plant, edge


def _fallback_generated(topic: Node | None = None) -> GeneratedResponse:
    return GeneratedResponse(
        text="Я запутался, давай переформулируем.",
        intent=Intent.ADMIT_IGNORANCE,
        construction_id="fallback",
        attempts=2,
        used_node_ids=(topic.id,) if topic is not None else (),
        topic_node_id=topic.id if topic is not None else None,
    )


def test_realizer_plan_fields_are_consistent():
    texts = [
        "привет",
        "трава — это растение",
        "что такое трава?",
        "кто твой создатель?",
    ]
    dialogue = _dialogue()
    for text in texts:
        turn = dialogue.turn(text)
        plan = turn.plan
        assert plan is not None
        assert plan.schema == "griga.response_plan.v1"
        assert plan.backend == "realizer"
        assert plan.text == turn.response
        assert plan.intent == turn.intent
        assert plan.construction_id == turn.construction_id
        assert plan.fallback is None
        assert plan.effort >= 1
        assert set(plan.epistemic_counts) == {"know", "suppose", "unknown"}
    assert dialogue.session_history[-1].plan is not None


def test_realizer_claims_are_graph_backed():
    dialogue = _dialogue()
    dialogue.turn("трава — это растение")
    turn = dialogue.turn("что такое трава?")
    plan = turn.plan
    assert plan is not None
    assert "трава" in turn.response.lower()
    assert "растение" in turn.response.lower()
    claim = next(
        (
            item
            for item in plan.claims
            if item.subject == "трава"
            and item.relation == "is_a"
            and item.object == "растение"
        ),
        None,
    )
    assert claim is not None
    assert claim.source_edge_id is not None
    assert claim.source_edge_id in dialogue.graph.edges
    assert set(claim.source_node_ids).issubset(dialogue.graph.nodes)
    assert claim.epistemic in {
        EpistemicStatus.KNOW,
        EpistemicStatus.SUPPOSE,
        EpistemicStatus.UNKNOWN,
    }
    assert claim.in_text is True
    assert claim.dropped_by_verifier is False


def test_realizer_unparsed_reply_returns_plan():
    dialogue = _dialogue()
    turn = dialogue.turn("абракадабра?")
    assert turn.plan is not None
    assert turn.plan.text == turn.response
    assert turn.plan.backend == "realizer"


def test_fallback_node_template_forward():
    graph, grass, plant, edge = _graph_with_fact()
    cfg = _config()
    realizer = Realizer(graph, cfg)
    parse = ParseResult(
        text="трава",
        nodes=(
            Mention(
                lemma="трава",
                form="трава",
                pos="NOUN",
                node_type=NodeType.CONCEPT,
            ),
        ),
    )
    plan = realizer.fallback(
        parse,
        _memory(grass),
        _fallback_generated(grass),
        topic_node_id=grass.id,
    )
    assert plan.fallback == "node_template"
    assert plan.construction_id == "answer_is_a"
    assert plan.text == "Трава — это растение."
    assert len(plan.claims) == 1
    claim = plan.claims[0]
    assert claim.epistemic is EpistemicStatus.KNOW
    assert claim.source_edge_id == edge.id
    assert claim.in_text is True


def test_fallback_node_template_reverse():
    graph, grass, plant, _ = _graph_with_fact()
    realizer = Realizer(graph, _config())
    parse = ParseResult(
        text="растение",
        nodes=(
            Mention(
                lemma="растение",
                form="растение",
                pos="NOUN",
                node_type=NodeType.CONCEPT,
            ),
        ),
    )
    plan = realizer.fallback(
        parse,
        _memory(plant),
        _fallback_generated(plant),
        topic_node_id=plant.id,
    )
    assert plan.fallback == "node_template"
    assert plan.construction_id == "answer_is_a_reverse"
    assert "растение" in plan.text.lower()
    assert "трава" in plan.text.lower()


def test_fallback_unknown_topic_and_generic():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    unknown = graph.add_node(
        Node("bioshock", NodeType.CONCEPT, scope="user", origin="user")
    )
    realizer = Realizer(graph, _config())
    parse = ParseResult(
        text="bioshock",
        nodes=(
            Mention(
                lemma="bioshock",
                form="bioshock",
                pos="NOUN",
                node_type=NodeType.CONCEPT,
            ),
        ),
    )
    plan = realizer.fallback(
        parse,
        _memory(unknown),
        _fallback_generated(unknown),
        topic_node_id=unknown.id,
    )
    assert plan.fallback == "unknown"
    assert plan.construction_id == "unknown_topic"
    assert plan.text == "Я пока не знаю, что такое bioshock. Расскажешь?"
    assert len(plan.claims) == 1
    claim = plan.claims[0]
    assert claim.epistemic is EpistemicStatus.UNKNOWN
    assert claim.relation == "—"
    assert claim.label == "незнание"

    generic = realizer.fallback(
        ParseResult(text=""),
        WorkingMemory(items=(), threshold=0.1, top_k=5),
        _fallback_generated(None),
    )
    assert generic.fallback == "unknown"
    assert generic.construction_id == "unknown_generic"
    assert generic.text == (
        "Я пока не понял, о чём ты. Расскажешь подробнее?"
    )
    assert generic.claims[0].epistemic is EpistemicStatus.UNKNOWN


def test_fallback_filters_weak_retracted_and_self_edges():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    topic = graph.add_node(
        Node("луна", NodeType.CONCEPT, scope="user", origin="user")
    )
    cheese = graph.add_node(
        Node("сыр", NodeType.CONCEPT, scope="user", origin="user")
    )
    graph.add_edge(
        Edge(
            topic.id,
            cheese.id,
            RelationType.IS_A,
            weight=0.8,
            scope="user",
            origin="user",
            metadata={"status": "asserted", "weak": True},
        )
    )
    graph.add_edge(
        Edge(
            topic.id,
            cheese.id,
            RelationType.HAS_PROPERTY,
            weight=0.8,
            scope="user",
            origin="user",
            metadata={"status": "retracted"},
        )
    )
    realizer = Realizer(graph, _config())
    parse = ParseResult(
        text="луна",
        nodes=(
            Mention(
                lemma="луна",
                form="луна",
                pos="NOUN",
                node_type=NodeType.CONCEPT,
            ),
        ),
    )
    plan = realizer.fallback(
        parse,
        _memory(topic),
        _fallback_generated(topic),
        topic_node_id=topic.id,
    )
    assert plan.fallback == "unknown"


def test_fallback_prefers_non_azbuka_edge():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    topic = graph.add_node(
        Node("трава", NodeType.CONCEPT, scope="user", origin="user")
    )
    plant = graph.add_node(
        Node("растение", NodeType.CONCEPT, scope="user", origin="user")
    )
    category = graph.add_node(
        Node("категория", NodeType.CONCEPT, scope="global", origin="system")
    )
    graph.add_edge(
        Edge(
            topic.id,
            category.id,
            RelationType.IS_A,
            weight=0.9,
            scope="global",
            origin="system",
            metadata={"status": "asserted", "source": "azbuka"},
        )
    )
    graph.add_edge(
        Edge(
            topic.id,
            plant.id,
            RelationType.IS_A,
            weight=0.55,
            scope="user",
            origin="user",
            metadata={"status": "asserted"},
        )
    )
    realizer = Realizer(graph, _config())
    parse = ParseResult(
        text="трава",
        nodes=(
            Mention(
                lemma="трава",
                form="трава",
                pos="NOUN",
                node_type=NodeType.CONCEPT,
            ),
        ),
    )
    plan = realizer.fallback(
        parse,
        _memory(topic),
        _fallback_generated(topic),
        topic_node_id=topic.id,
    )
    assert plan.fallback == "node_template"
    assert "растение" in plan.text.lower()
    assert "категория" not in plan.text.lower()


def test_empty_bank_raises_value_error():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    with pytest.raises(ValueError):
        Realizer(graph, _config(), constructions=())


def test_realizer_source_has_no_template_strings():
    source = Path(inspect.getsourcefile(Realizer)).read_text(
        encoding="utf-8"
    )
    lowered = source.lower()
    assert "я запутался" not in lowered
    for construction in load_constructions():
        assert construction.template not in source


def test_generator_render_slots_and_topic_node_id():
    construction = next(
        item for item in load_constructions() if item.id == "answer_is_a"
    )
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    generator = Generator(graph, _config())
    text = generator.render_slots(
        construction,
        {
            "X": SlotValue(lemma="трава", text="трава"),
            "Y": SlotValue(lemma="растение", text="растение"),
        },
    )
    assert text == "Трава — это растение."

    cfg = _config()
    parser = PerceptionParser(cfg)
    fact_parse = parser.parse("трава — это растение")
    apply_parse(fact_parse, graph, owner_id=None, turn_index=0)
    query = parser.parse("что такое трава?")
    spreader = Spreader(graph, cfg)
    node = graph.find_visible_node("трава", NodeType.CONCEPT)
    assert node is not None
    activation = spreader.step(
        [node],
        prior_state={},
        turn_index=1,
        user_id=None,
        session_id=None,
    )
    memory = spreader.working_memory(activation, top_k=8)
    generated = Generator(graph, cfg).generate(query, memory)
    assert generated.topic_node_id == node.id
