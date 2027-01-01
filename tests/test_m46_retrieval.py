"""M46.3: retrieval — определения (`is_a`) для активных узлов (realizer claims)."""

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node
from griga.graph.relations import RelationType
from griga.storage.memory import MemoryStorage


def make_dialogue(top_k: int = 8) -> Dialogue:
    config = Config(memory=MemoryConfig(top_k=top_k))
    return Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        config,
        learning=False,
    )


def add_is_a(dialogue: Dialogue, subject: str, obj: str, *, negated=False):
    source = dialogue.graph.add_node(Node(subject))
    target = dialogue.graph.add_node(Node(obj))
    edge = Edge(
        source_id=source.id,
        target_id=target.id,
        relation_type=RelationType.IS_A,
        weight=0.9,
    )
    edge = dialogue.graph.add_edge(edge)
    if negated:
        edge.metadata["status"] = "negated"
    return source, target


def context(dialogue: Dialogue, text: str, active: list[Node], top_k: int):
    parse = dialogue.parser.parse(text)
    memory = dialogue.spreader.activate(active, top_k=top_k)
    return dialogue.realizer.build_claims(parse, memory, "", intent=None)


def triples(claims):
    return {
        (claim.subject, RelationType(claim.relation), claim.object)
        for claim in claims
        if claim.relation != "—"
    }


def test_is_a_added_when_object_is_not_active():
    dialogue = make_dialogue(top_k=5)
    friend, _ = add_is_a(dialogue, "друг", "человек")

    claims = context(dialogue, "друг", [friend], top_k=1)

    assert ("друг", RelationType.IS_A, "человек") in triples(claims)


def test_negated_is_a_is_not_added():
    dialogue = make_dialogue()
    friend, _ = add_is_a(dialogue, "друг", "человек", negated=True)

    claims = context(dialogue, "друг", [friend], top_k=1)

    assert ("друг", RelationType.IS_A, "человек") not in triples(claims)


def test_is_a_is_not_duplicated_when_both_ends_active():
    dialogue = make_dialogue()
    friend, human = add_is_a(dialogue, "друг", "человек")

    claims = context(dialogue, "друг", [friend, human], top_k=2)

    assert sum(
        1
        for claim in claims
        if claim.relation == RelationType.IS_A.value
        and claim.subject == "друг"
    ) == 1


def test_is_a_does_not_displace_active_edges():
    dialogue = make_dialogue()
    care = dialogue.graph.add_node(Node("забота"))
    trust = dialogue.graph.add_node(Node("доверие"))
    dialogue.graph.add_edge(
        Edge(
            source_id=care.id,
            target_id=trust.id,
            relation_type=RelationType.RELATED_TO,
            weight=0.8,
        )
    )
    friend, _ = add_is_a(dialogue, "друг", "человек")

    claims = context(
        dialogue, "забота", [care, trust, friend], top_k=3
    )

    result = triples(claims)
    assert ("забота", RelationType.RELATED_TO, "доверие") in result
    assert ("друг", RelationType.IS_A, "человек") in result
