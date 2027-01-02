"""M47.2 (ADR-047 §3): отменённые факты не возвращаются в ответ/план."""

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.storage.memory import MemoryStorage
from griga.speech.verifier import Verifier


def test_retracted_edge_excluded_from_realizer_claims():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    user = graph.add_node(Node("пользователь", NodeType.USER))
    obzor = graph.add_node(Node("обзор", NodeType.CONCEPT))
    edge = graph.add_edge(
        Edge(
            user.id,
            obzor.id,
            RelationType.RELATED_TO,
            weight=0.8,
            metadata={"label": "имя", "status": "retracted"},
        )
    )
    dialogue = Dialogue(
        graph, Config(memory=MemoryConfig(top_k=8)), learning=False
    )
    parse = dialogue.parser.parse("кто я?")
    memory = dialogue.spreader.activate([user], top_k=8)
    claims = dialogue.realizer.build_claims(parse, memory, "", intent=None)
    assert not any(claim.object == "обзор" for claim in claims)
    assert edge.is_retracted


def test_dialogue_after_retraction_does_not_repeat_old_fact():
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        Config(memory=MemoryConfig(top_k=8)),
        learning=False,
    )
    dialogue.turn("я саша")
    dialogue.turn("я не саша")
    turn = dialogue.turn("кто я?")
    assert "саша" not in turn.response.casefold()
    assert turn.plan is not None


def test_verifier_accepts_stale_facts_argument():
    verifier = Verifier()
    result = verifier.verify(
        "Трава — это растение.",
        [],
        stale_facts=[],
    )
    assert result.allowed is False
    assert result.reason == "hallucination"
