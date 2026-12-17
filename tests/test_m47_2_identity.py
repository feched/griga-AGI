"""M47.2 / P0.4, P1.2, P1.3: личность и профессия в symbolic-ответах."""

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
from griga.perception import PerceptionParser, apply_parse
from griga.perception.models import Mention, Statement
from griga.storage.memory import MemoryStorage
from griga.speech import intents
from griga.speech.generator import Generator
from griga.speech.verifier import Verifier

MODEL = "H:/GRISHA/griga-v01/data/models/russian-syntagrus-ud-2.5-191206.udpipe"
CONFIG = Config(perception=PerceptionConfig(udpipe_model=MODEL))


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(CONFIG)


def make_graph() -> tuple[KnowledgeGraph, Node, Node]:
    graph = KnowledgeGraph(MemoryStorage())
    user = graph.add_node(Node("пользователь", NodeType.USER))
    return graph, user, None


def add_target(
    graph: KnowledgeGraph,
    user: Node,
    name: str,
    relation: RelationType,
    *,
    label: str,
    status: str = STATUS_ASSERTED,
    weight: float = 1.0,
) -> Edge:
    node = graph.add_node(Node(name, NodeType.CONCEPT))
    return graph.add_edge(
        Edge(
            user.id,
            node.id,
            relation,
            weight=weight,
            metadata={"label": label, "status": status},
        )
    )


class FakeStylist:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.last_model_name = "fake"

    def generate(self, **kwargs):
        if not self.outputs:
            return None
        return self.outputs.pop(0)


def active_graph_facts(graph: KnowledgeGraph) -> list[Statement]:
    facts: list[Statement] = []
    for edge in graph.edges.values():
        if not edge.is_active:
            continue
        source = graph.nodes[edge.source_id]
        target = graph.nodes[edge.target_id]
        facts.append(
            Statement(
                subject=Mention(
                    source.name,
                    source.name,
                    "NOUN",
                    source.node_type,
                ),
                relation=edge.relation_type,
                object=Mention(
                    target.name,
                    target.name,
                    "NOUN",
                    target.node_type,
                ),
                label=str(
                    edge.metadata.get("label")
                    or edge.relation_type.label_ru
                ),
                metadata=dict(edge.metadata),
            )
        )
    return facts


@pytest.fixture()
def dialogue():
    return Dialogue(
        KnowledgeGraph(MemoryStorage()),
        Config(perception=PerceptionConfig(udpipe_model=MODEL)),
        learning=False,
    )


# --- 1. парсер имён (P1.2) ----------------------------------------------


def test_name_is_related_to_name_in_both_parser_paths():
    for use_syntax in (False, True):
        parser = PerceptionParser(
            Config(
                perception=PerceptionConfig(
                    use_syntax=use_syntax, udpipe_model=MODEL
                )
            )
        )
        result = parser.parse("я саша")
        assert [
            (s.relation, s.object.lemma, s.label) for s in result.statements
        ] == [(RelationType.RELATED_TO, "саша", "имя")], use_syntax


def test_profession_still_writes_works_as_and_works_in():
    for use_syntax in (False, True):
        parser = PerceptionParser(
            Config(
                perception=PerceptionConfig(
                    use_syntax=use_syntax, udpipe_model=MODEL
                )
            )
        )
        result = parser.parse("я преподаватель в колледже")
        relations = [s.relation for s in result.statements]
        assert RelationType.WORKS_AS in relations, use_syntax
        assert RelationType.WORKS_IN in relations, use_syntax
        assert all(
            s.relation is not RelationType.RELATED_TO
            for s in result.statements
        ), use_syntax


# --- 2. identity_target / occupation_target -----------------------------


def test_identity_who_prefers_name_over_profession():
    graph, user, _ = make_graph()
    add_target(graph, user, "саша", RelationType.RELATED_TO, label="имя")
    add_target(
        graph, user, "преподаватель", RelationType.WORKS_AS, label="работает"
    )

    _, target = intents.identity_target(graph, "who")

    assert target is not None and target.name == "саша"


def test_identity_who_without_name_still_uses_type():
    graph, user, _ = make_graph()
    add_target(
        graph, user, "человек", RelationType.IS_A, label="это"
    )

    _, target = intents.identity_target(graph, "who")

    assert target is not None and target.name == "человек"


def test_identity_work_ignores_works_in():
    graph, user, _ = make_graph()
    add_target(
        graph, user, "колледж", RelationType.WORKS_IN, label="работает_в"
    )

    _, target = intents.identity_target(graph, "work")

    assert target is None


def test_identity_work_uses_related_to_work_label():
    graph, user, _ = make_graph()
    add_target(
        graph, user, "преподаватель", RelationType.RELATED_TO, label="работать"
    )

    _, target = intents.identity_target(graph, "work")

    assert target is not None and target.name == "преподаватель"


def test_identity_ignores_retracted_and_negated_work_edges():
    graph, user, _ = make_graph()
    add_target(
        graph,
        user,
        "преподаватель",
        RelationType.WORKS_AS,
        label="работает",
        status=STATUS_RETRACTED,
    )
    add_target(
        graph,
        user,
        "врач",
        RelationType.WORKS_AS,
        label="работает",
        status=STATUS_NEGATED,
    )

    _, target = intents.identity_target(graph, "work")
    assert target is None

    _, who_target = intents.identity_target(graph, "who")
    assert who_target is None


def test_occupation_target_reads_related_to_work_in():
    graph, user, _ = make_graph()
    add_target(graph, user, "колледж", RelationType.RELATED_TO, label="работать_в")

    _, target = intents.occupation_target(graph, None)

    assert target is not None and target.name == "колледж"


def test_occupation_target_ignores_retracted_place():
    graph, user, _ = make_graph()
    add_target(
        graph,
        user,
        "колледж",
        RelationType.RELATED_TO,
        label="работать_в",
        status=STATUS_RETRACTED,
    )

    _, target = intents.occupation_target(graph, None)

    assert target is None


# --- 3. символические ответы --------------------------------------------


def test_dialogue_who_answers_name_not_retracted_profession(dialogue):
    dialogue.turn("я саша")
    dialogue.turn("я преподаватель в колледже")
    dialogue.turn("я не преподаватель")

    turn = dialogue.turn("кто я?")

    assert turn.intent == "answer_identity"
    assert turn.response == "Ты — Саша."
    assert "преподаватель" not in turn.response.lower()


def test_dialogue_who_never_derives_profession_from_works_in(dialogue):
    graph = dialogue.graph
    user = graph.add_node(Node("пользователь", NodeType.USER))
    add_target(
        graph, user, "колледж", RelationType.WORKS_IN, label="работает_в"
    )

    turn = dialogue.turn("кто я?")

    assert "преподаватель" not in turn.response.lower()
    assert "Ты — преподаватель" not in turn.response


def test_dialogue_work_question_after_retraction_not_profession(dialogue):
    dialogue.turn("я преподаватель в колледже")
    dialogue.turn("я не преподаватель")

    turn = dialogue.turn("кем я работаю?")

    assert "преподаватель" not in turn.response.lower()
    assert turn.response != "Ты — преподаватель."


def test_dialogue_name_identity_after_unrelated_work_in_fact(dialogue):
    dialogue.turn("я саша")
    dialogue.turn("я работаю в колледже")

    turn = dialogue.turn("кто я?")

    assert turn.intent == "answer_identity"
    assert turn.response == "Ты — Саша."


def test_symbolic_fallback_who_does_not_invent_profession_from_works_in():
    graph = KnowledgeGraph(MemoryStorage())
    stylist = FakeStylist(["Ты работаешь преподавателем."])
    dialogue = Dialogue(
        graph,
        CONFIG,
        learning=False,
        use_llm_stylist=True,
        stylist=stylist,
    )
    dialogue.use_llm_stylist = False
    dialogue.turn("я работаю в колледже")
    dialogue.use_llm_stylist = True

    turn = dialogue.turn("кто я?")

    verification = dialogue.last_llm_verification
    assert verification is not None and verification.allowed is False
    assert "преподаватель" not in turn.response.lower()
    sanity = Verifier(
        parser=dialogue.parser, graph=graph, language="ru"
    ).verify(
        turn.response,
        allowed_facts=active_graph_facts(graph),
        intent=turn.intent,
    )
    assert sanity.allowed, sanity.violations


def test_symbolic_fallback_occupation_passes_verifier_sanity():
    graph = KnowledgeGraph(MemoryStorage())
    stylist = FakeStylist(["Ты работаешь в Москве."])
    dialogue = Dialogue(
        graph,
        CONFIG,
        learning=False,
        use_llm_stylist=True,
        stylist=stylist,
    )
    dialogue.use_llm_stylist = False
    dialogue.turn("я работаю в колледже")
    dialogue.use_llm_stylist = True

    turn = dialogue.turn("где я работаю?")

    verification = dialogue.last_llm_verification
    assert verification is not None and verification.allowed is False
    assert "колледж" in turn.response.lower()
    assert "москв" not in turn.response.lower()
    sanity = Verifier(
        parser=dialogue.parser, graph=graph, language="ru"
    ).verify(
        turn.response,
        allowed_facts=active_graph_facts(graph),
        intent=turn.intent,
    )
    assert sanity.allowed, sanity.violations


def test_generator_identity_never_uses_inactive_edges():
    graph, user, _ = make_graph()
    add_target(
        graph,
        user,
        "преподаватель",
        RelationType.WORKS_AS,
        label="работает",
        status=STATUS_RETRACTED,
    )
    generator = Generator(
        graph,
        Config(perception=PerceptionConfig(udpipe_model=MODEL)),
    )
    parser = PerceptionParser(CONFIG)
    parse = parser.parse("кем я работаю?")
    dialogue = Dialogue(
        graph,
        Config(perception=PerceptionConfig(udpipe_model=MODEL)),
        learning=False,
    )
    memory = dialogue.spreader.activate(
        dialogue._seed_nodes(parse), top_k=5
    )

    generated = generator.generate(parse, memory)

    assert "преподаватель" not in generated.text.lower()
