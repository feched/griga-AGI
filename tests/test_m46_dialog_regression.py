"""M46.2: регрессия фактов/плана ответа realizer'а."""

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node
from griga.storage.memory import MemoryStorage


def make_dialogue() -> Dialogue:
    return Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        Config(memory=MemoryConfig(top_k=8)),
        learning=False,
    )


def test_dialogue_returns_plan_and_keeps_relation_answer():
    dialogue = make_dialogue()
    dialogue.turn("друг — это человек")

    turn = dialogue.turn("кто такой друг?")

    assert "человек" in turn.response.casefold()
    assert turn.plan is not None
    assert turn.plan.backend == "realizer"
    assert turn.plan.text == turn.response
    claim = next(
        (
            item
            for item in turn.plan.claims
            if item.subject == "друг"
            and item.relation == "is_a"
            and item.object == "человек"
        ),
        None,
    )
    assert claim is not None
    assert claim.source_edge_id is not None


def test_weak_and_retracted_facts_are_not_in_plan_claims():
    dialogue = make_dialogue()
    graph = dialogue.graph
    topic = graph.add_node(Node("тема"))
    target = graph.add_node(Node("цель"))
    retracted = graph.add_node(Node("старое"))
    from griga.graph.edge import Edge
    from griga.graph.relations import RelationType

    graph.add_edge(
        Edge(
            topic.id,
            target.id,
            RelationType.RELATED_TO,
            weight=0.7,
            metadata={"weak": True},
        )
    )
    graph.add_edge(
        Edge(
            topic.id,
            retracted.id,
            RelationType.RELATED_TO,
            weight=0.7,
            metadata={"status": "retracted"},
        )
    )
    parse = dialogue.parser.parse("тема")
    memory = dialogue.spreader.activate([topic], top_k=8)
    claims = dialogue.realizer.build_claims(parse, memory, "", intent=None)

    assert not any(claim.object == "цель" for claim in claims)
    assert not any(claim.object == "старое" for claim in claims)
