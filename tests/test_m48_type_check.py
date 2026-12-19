"""M48 P0.3/P1.1: type check для ``is_a`` и мусорные рёбра ``strange``."""

from __future__ import annotations

import pytest

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.edge import Edge, STATUS_STRANGE
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.storage.memory import MemoryStorage


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(Config())


def make_dialogue(parser, stylist=None) -> Dialogue:
    return Dialogue(
        KnowledgeGraph(MemoryStorage()),
        Config(memory=MemoryConfig(top_k=8)),
        parser=parser,
        learning=False,
        use_llm_stylist=stylist is not None,
        stylist=stylist,
    )


class RecordingStylist:
    """Запоминает факты, ушедшие в промпт, и не подменяет ответ."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        return None


def user_edge(dialogue: Dialogue, obj: str) -> Edge | None:
    user = dialogue.graph.find_user_node()
    target = dialogue.graph.find_node(obj)
    assert user is not None
    if target is None:
        return None
    return dialogue.graph.find_edge(user.id, target.id, RelationType.IS_A)


def test_human_is_action_is_marked_strange(parser):
    dialogue = make_dialogue(parser)

    dialogue.turn("человек — это действие")

    human = dialogue.graph.find_node("человек")
    action = dialogue.graph.find_node("действие")
    assert human is not None and action is not None
    edge = dialogue.graph.find_edge(human.id, action.id, RelationType.IS_A)
    assert edge is not None
    assert edge.status == STATUS_STRANGE
    assert edge.is_active is False
    assert edge.is_negated is True
    assert edge.is_retracted is False
    assert edge.weight == Edge.MIN_WEIGHT
    assert edge.metadata["strange_reason"] == "type_incompatibility"


@pytest.mark.parametrize("noun", ["улей", "ночь", "обзор"])
def test_user_nonsense_is_a_is_marked_strange(parser, noun):
    dialogue = make_dialogue(parser)

    dialogue.turn(f"я — {noun}")

    edge = user_edge(dialogue, noun)
    assert edge is not None
    assert edge.status == STATUS_STRANGE
    assert edge.is_active is False
    assert edge.metadata["strange_reason"] == "type_incompatibility"

    user = dialogue.graph.find_user_node()
    assert user is not None
    active = [
        edge
        for edge in dialogue.graph.get_out_edges(user.id)
        if edge.is_active
    ]
    assert all(
        dialogue.graph.nodes[edge.target_id].name != noun
        for edge in active
    )


def test_user_voobshche_to_obzor_is_strange_and_not_used(parser):
    dialogue = make_dialogue(parser)
    dialogue.turn("я саша")

    result = dialogue.turn("вообще-то я обзор")
    assert result.parse.error is None
    edge = user_edge(dialogue, "обзор")
    assert edge is not None
    assert edge.status == STATUS_STRANGE
    assert edge.is_active is False

    answer = dialogue.turn("кто я?")
    assert "саша" in answer.response.casefold()
    assert "обзор" not in answer.response.casefold()


def test_user_is_human_stays_active(parser):
    dialogue = make_dialogue(parser)

    dialogue.turn("я — человек")

    edge = user_edge(dialogue, "человек")
    assert edge is not None
    assert edge.is_active is True
    assert edge.status != STATUS_STRANGE


def test_type_check_does_not_touch_non_is_a_relations(parser):
    dialogue = make_dialogue(parser)

    dialogue.turn("я работаю врачом")

    user = dialogue.graph.find_user_node()
    doctor = dialogue.graph.find_node("врач")
    assert user is not None and doctor is not None
    edge = dialogue.graph.find_edge(
        user.id, doctor.id, RelationType.RELATED_TO
    )
    assert edge is not None
    assert edge.is_active is True
    assert edge.metadata.get("strange_reason") is None


def test_incompatible_user_edge_is_not_visible_as_active(parser):
    dialogue = make_dialogue(parser)
    dialogue.turn("я — улей")

    user = dialogue.graph.find_user_node()
    assert user is not None
    active = [
        edge
        for edge in dialogue.graph.get_out_edges(user.id)
        if edge.is_active
    ]
    assert all(
        dialogue.graph.nodes[edge.target_id].name != "улей"
        for edge in active
    )


def test_legacy_works_as_name_becomes_strange_in_dialogue(parser):
    graph = KnowledgeGraph(MemoryStorage())
    user = graph.add_node(Node("пользователь", NodeType.USER))
    sasha = graph.add_node(Node("саша", NodeType.CONCEPT))
    doctor = graph.add_node(Node("врач", NodeType.CONCEPT))
    old_name = graph.add_edge(
        Edge(
            user.id,
            sasha.id,
            RelationType.WORKS_AS,
            weight=0.7,
            metadata={
                "label": "работает",
                "status": "asserted",
                "asserted_by": "user",
            },
        )
    )
    real_role = graph.add_edge(
        Edge(
            user.id,
            doctor.id,
            RelationType.WORKS_AS,
            weight=0.7,
            metadata={
                "label": "работает",
                "status": "asserted",
                "asserted_by": "user",
            },
        )
    )

    Dialogue(
        graph,
        Config(memory=MemoryConfig(top_k=8)),
        parser=parser,
        learning=False,
        use_llm_stylist=False,
    )

    kept_name = graph.find_edge(user.id, sasha.id, RelationType.WORKS_AS)
    kept_role = graph.find_edge(user.id, doctor.id, RelationType.WORKS_AS)
    assert kept_name is not None and kept_role is not None
    assert kept_name.id == old_name.id
    assert kept_name.status == STATUS_STRANGE
    assert kept_name.is_active is False
    assert kept_name.metadata["strange_reason"] == "works_as_name"
    assert kept_role.id == real_role.id
    assert kept_role.is_active is True
    assert kept_role.status != STATUS_STRANGE


@pytest.mark.parametrize(
    ("text", "noun", "type_name"),
    [
        ("я обзор", "обзор", "действие"),
        ("я улей", "улей", "предмет"),
    ],
)
def test_strange_user_claim_not_in_facts_and_gets_type_clarification(
    parser, text, noun, type_name
):
    stylist = RecordingStylist()
    dialogue = make_dialogue(parser, stylist=stylist)

    turn = dialogue.turn(text)

    edge = user_edge(dialogue, noun)
    assert edge is not None
    assert edge.status == STATUS_STRANGE
    assert edge.is_active is False
    assert dialog_recent_facts(dialogue) == []

    assert stylist.calls
    facts = stylist.calls[-1]["facts"]
    assert not any(
        "пользователь" in fact or fact.startswith("я ")
        for fact in facts
    ), facts
    assert "запомнил" not in turn.response.casefold()
    assert "уля" not in turn.response.casefold()
    assert type_name in turn.response.casefold()
    assert "человек" in turn.response.casefold()
    assert "уточни" in turn.response.casefold()


def dialog_recent_facts(dialogue: Dialogue) -> list[str]:
    return [
        f"{item.subject.lemma} {item.relation.value} {item.object.lemma}"
        for item in dialogue.recent_facts
    ]


def test_ya_chelovek_is_a_not_works_as(parser):
    dialogue = make_dialogue(parser)

    dialogue.turn("я человек")

    edge = user_edge(dialogue, "человек")
    assert edge is not None
    assert edge.is_active is True
    assert edge.status != STATUS_STRANGE

    user = dialogue.graph.find_user_node()
    human = dialogue.graph.find_node("человек")
    assert user is not None and human is not None
    assert dialogue.graph.find_edge(
        user.id, human.id, RelationType.WORKS_AS
    ) is None


def test_parser_ya_chelovek_is_a(parser):
    result = parser.parse("я человек")
    facts = result.facts()
    assert len(facts) == 1
    assert facts[0].subject.lemma == "пользователь"
    assert facts[0].relation is RelationType.IS_A
    assert facts[0].object.lemma == "человек"


def test_ya_prepodavatel_stays_works_as(parser):
    dialogue = make_dialogue(parser)

    dialogue.turn("я преподаватель")

    user = dialogue.graph.find_user_node()
    teacher = dialogue.graph.find_node("преподаватель")
    assert user is not None and teacher is not None
    edge = dialogue.graph.find_edge(
        user.id, teacher.id, RelationType.WORKS_AS
    )
    assert edge is not None
    assert edge.is_active is True
    assert edge.status != STATUS_STRANGE


def test_fact_line_uses_polzovatel_not_ya_for_llm(parser):
    stylist = RecordingStylist()
    dialogue = make_dialogue(parser, stylist=stylist)
    dialogue.turn("я преподаватель")

    dialogue.turn("расскажи о себе")

    facts = stylist.calls[-1]["facts"]
    assert any(
        fact.startswith("пользователь")
        and "преподаватель" in fact
        for fact in facts
    ), facts
    assert not any(fact.startswith("я ") for fact in facts), facts
