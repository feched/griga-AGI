"""M46.3: retrieval — определения (`is_a`) для активных узлов."""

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
        KnowledgeGraph(MemoryStorage()),
        config,
        learning=False,
        use_llm_stylist=False,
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
    return dialogue._llm_context(parse, memory)


def triples(statements):
    return {
        (statement.subject.lemma, statement.relation, statement.object.lemma)
        for statement in statements
    }


def test_is_a_added_when_object_is_not_active():
    """«друг — это человек» нужен, даже если «человек» не попал в top-K."""
    dialogue = make_dialogue(top_k=5)
    friend, _ = add_is_a(dialogue, "друг", "человек")

    statements, facts = context(dialogue, "друг", [friend], top_k=1)

    assert ("друг", RelationType.IS_A, "человек") in triples(statements)
    assert "друг — это человек" in facts


def test_negated_is_a_is_not_added():
    """Опровергнутое определение не возвращается в промпт."""
    dialogue = make_dialogue()
    friend, _ = add_is_a(dialogue, "друг", "человек", negated=True)

    statements, facts = context(dialogue, "друг", [friend], top_k=1)

    assert ("друг", RelationType.IS_A, "человек") not in triples(statements)
    assert "друг — это человек" not in facts


def test_is_a_is_not_duplicated_when_both_ends_active():
    """Ребро между активными узлами добавляется один раз."""
    dialogue = make_dialogue()
    friend, human = add_is_a(dialogue, "друг", "человек")

    statements, facts = context(
        dialogue, "друг", [friend, human], top_k=2
    )

    assert facts.count("друг — это человек") == 1
    assert sum(
        1
        for statement in statements
        if statement.relation is RelationType.IS_A
        and statement.subject.lemma == "друг"
    ) == 1


def test_is_a_does_not_displace_active_edges():
    """Добавление is_a не вытесняет другие факты контекста."""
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

    _, facts = context(
        dialogue, "забота", [care, trust, friend], top_k=3
    )

    assert "забота — доверие" in facts
    assert "друг — это человек" in facts
