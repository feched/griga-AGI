"""M48: регрессия диалога, вера/самоощущение, длинные реплики."""

from __future__ import annotations

from griga.config import Config, MemoryConfig, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.perception import apply_parse
from griga.storage.memory import MemoryStorage

from pathlib import Path

MODEL = str(
    Path(__file__).resolve().parents[1]
    / "data/models/russian-syntagrus-ud-2.5-191206.udpipe"
)


def config() -> Config:
    return Config(
        memory=MemoryConfig(top_k=8),
        perception=PerceptionConfig(udpipe_model=MODEL),
    )


def seed_persistent_history(graph: KnowledgeGraph) -> None:
    """Факты из прошлых сессий."""
    parser = Dialogue(graph, config(), learning=False).parser
    for text in (
        "я саша",
        "я пошел в военкомат",
        "я работаю в колледже",
        "я преподаватель в колледже",
    ):
        apply_parse(parser.parse(text), graph, turn_index=0)


def test_replay_turn_11_does_not_say_po_is_day_off():
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    seed_persistent_history(graph)
    dialogue = Dialogue(graph, config(), learning=False)
    turn = dialogue.turn(
        "сегодня у меня выходной, сижу дома и делаю программу "
        "по распсианию, это будет ПО для автоматизации"
    )

    assert "по — выходной" not in turn.response.casefold()
    assert not any(
        statement.subject.lemma == "по" and statement.is_fact
        for statement in turn.parse.statements
    )


def test_feeling_alive_question_is_not_belief_template():
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        config(),
        learning=False,
    )

    turn = dialogue.turn("ты чувствуешь себя живым?")

    assert turn.intent != "answer_belief"
    assert turn.construction_id != "answer_belief"
    assert "верой" not in turn.response.casefold()
    assert not turn.parse.markers.belief


def test_belief_question_still_answers_as_belief():
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        config(),
        learning=False,
    )

    turn = dialogue.turn("ты в это веришь?")

    assert turn.intent != "ответить_о_себе"
    assert turn.construction_id == "answer_belief"
    assert turn.parse.markers.belief


def test_long_user_turn_keeps_facts_in_graph():
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        config(),
        learning=False,
    )

    turn = dialogue.turn(
        "блин, я не программист, просто фиксил баги в файлах, "
        "но на это ушёл весь вечер, и устал как собака"
    )

    assert "фиксил" in turn.parse.unknown_words
    user = dialogue.graph.find_user_node()
    assert user is not None
    active = [
        edge
        for edge in dialogue.graph.get_out_edges(user.id)
        if edge.is_active
    ]
    targets = {dialogue.graph.nodes[edge.target_id].name for edge in active}
    assert "баги" in targets
    assert any(name.startswith("ушёл") for name in targets)
    assert any(name.startswith("устал") for name in targets)


def test_user_definition_wins_over_azbuka_background():
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        config(),
        learning=False,
    )
    dialogue.turn("Москва — это город")

    turn = dialogue.turn("Что такое Москва?")

    assert "город" in turn.response.casefold()
    assert "место" not in turn.response.casefold()
