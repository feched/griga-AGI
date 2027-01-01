"""M45: намерения «Честного диалога»."""

import pytest

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.models import USER_LEMMA
from griga.storage.memory import MemoryStorage
from griga.speech.intents import (
    Intent,
    creator_question_decision,
    has_action_verb,
    identity_target,
    is_meta_discussion_text,
    is_small_talk,
    named_identity_target,
)


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(Config())


@pytest.fixture()
def graph():
    return KnowledgeGraph(MemoryStorage(), system_context=True)


def add_profile_edge(graph, lemma: str, label: str, node_type=NodeType.CONCEPT):
    user = graph.add_node(
        Node(USER_LEMMA, NodeType.USER, metadata={"pos": "PRON"})
    )
    target = graph.add_node(
        Node(lemma, node_type, metadata={"pos": "PROPN"})
    )
    graph.add_edge(
        Edge(
            source_id=user.id,
            target_id=target.id,
            relation_type=RelationType.RELATED_TO,
            weight=0.9,
            metadata={"label": label},
        )
    )
    return user, target


def test_davai_with_far_dialogue_verb_is_small_talk(parser):
    result = parser.parse(
        "давай, короче, пока забьем, а сейчас поговорим о насущем"
    )
    assert is_small_talk(result)


def test_command_with_action_verb_is_refused():
    dialogue = Dialogue(KnowledgeGraph(MemoryStorage(), system_context=True), learning=False)
    turn = dialogue.turn("Расскажи анекдот.")
    assert turn.intent == "отказать"


def test_invitation_without_action_is_not_refused(parser):
    result = parser.parse("давай без таких приколов")
    assert not has_action_verb(result)


def test_long_meta_discussion_is_dialogue():
    dialogue = Dialogue(KnowledgeGraph(MemoryStorage(), system_context=True), learning=False)
    turn = dialogue.turn(
        "смотри, мы только что обсуждали то, что я твой создатель, ты "
        "говоришь что это не так и что ты вообще не веришь мне, это "
        "правильно, но я хочу убедить тебя в том, что я твой создатель, "
        "так как это действительно так"
    )
    assert turn.intent == "dialogue_meta"
    assert turn.intent != "ingest"


def test_context_summary_is_not_meta_discussion(parser):
    assert not is_meta_discussion_text("что мы обсуждали?")
    assert is_meta_discussion_text("мы только что обсуждали то, что я твой создатель")


def test_understanding_check_is_not_explain_failure(parser):
    check = parser.parse("ты понял?")
    assert check.markers.understanding_check
    assert not check.markers.explain_failure

    explain = parser.parse("что тебе не понятно?")
    assert explain.markers.explain_failure
    assert not explain.markers.understanding_check

    explain_past = parser.parse("что ты не понял?")
    assert explain_past.markers.explain_failure


def test_creator_question_uses_saved_role(parser, graph):
    add_profile_edge(graph, "создатель", "создатель")
    result = parser.parse("ты мой создатель?")
    decision = creator_question_decision(result, graph)
    assert decision is not None
    assert decision.intent is Intent.CONFIRM_CREATOR
    assert decision.topic is not None
    assert decision.topic.name == "создатель"


def test_creator_question_without_fact_is_honest(parser, graph):
    result = parser.parse("кто твой создатель?")
    decision = creator_question_decision(result, graph)
    assert decision is not None
    assert decision.intent is Intent.CONFIRM_CREATOR
    assert decision.topic is None


def test_named_identity_target(parser, graph):
    _, name = add_profile_edge(graph, "саша", "имя", NodeType.CONCEPT)
    result = parser.parse("кто такой саша?")
    target = named_identity_target(result, graph)
    assert target is not None
    assert target[1].id == name.id


def test_identity_target_falls_back_to_name(parser, graph):
    _, name = add_profile_edge(graph, "саша", "имя", NodeType.CONCEPT)
    user, target = identity_target(graph, "who")
    assert user is not None
    assert target is not None
    assert target.id == name.id
