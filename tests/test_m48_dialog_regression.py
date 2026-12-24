"""M48: регрессия диалога 2026-12-17, вера/самоощущение, длинные реплики."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from griga.config import Config, MemoryConfig, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.perception import apply_parse
from griga.speech.stylist import LLMStylist
from griga.storage.memory import MemoryStorage

ROOT = Path(__file__).resolve().parents[1]
LOG_1217 = ROOT / "logs" / "session_2026-12-17_15-07-50.txt"
MODEL = "H:/GRISHA/griga-v01/data/models/russian-syntagrus-ud-2.5-191206.udpipe"
_TRACE_RE = re.compile(r"--- \[([A-Z_]+)\] ---\n(.*?)\n-{29}", re.S)


class FakeStylist:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.last_model_name = "replay"

    def generate(self, **kwargs):
        if not self.outputs:
            return None
        return self.outputs.pop(0)


def load_turns(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8", errors="replace")
    turns: list[dict] = []
    current: dict = {}
    for name, body in _TRACE_RE.findall(text):
        body = body.strip()
        if name == "USER_INPUT":
            if current:
                turns.append(current)
            current = {"user": body}
        elif not current:
            continue
        elif name in {"LLM_RAW_OUTPUT", "SYMBOLIC_RESPONSE", "FINAL_RESPONSE"}:
            current[name] = body
    if current:
        turns.append(current)
    return turns


def config() -> Config:
    return Config(
        memory=MemoryConfig(top_k=8),
        perception=PerceptionConfig(udpipe_model=MODEL),
    )


def seed_persistent_history(graph: KnowledgeGraph) -> None:
    """Факты из прошлых сессий, которые видны в LLM_PROMPT лога 2026-12-17."""
    parser = Dialogue(graph, config(), learning=False).parser
    for text in (
        "я саша",
        "я пошел в военкомат",
        "я работаю в колледже",
        "я преподаватель в колледже",
    ):
        apply_parse(parser.parse(text), graph, turn_index=0)


@pytest.mark.skipif(
    not LOG_1217.exists(),
    reason="локальный лог session_2026-12-17_15-07-50.txt отсутствует",
)
def test_replay_2026_12_17_first_17_turns_zero_blocks():
    turns = load_turns(LOG_1217)[:17]
    assert len(turns) == 17
    outputs = [
        turn.get("LLM_RAW_OUTPUT")
        for turn in turns
        if turn.get("LLM_RAW_OUTPUT")
    ]
    graph = KnowledgeGraph(MemoryStorage())
    seed_persistent_history(graph)
    dialogue = Dialogue(
        graph,
        config(),
        learning=False,
        use_llm_stylist=True,
        stylist=FakeStylist(outputs),
    )

    last_choice: dict[str, str] = {}
    original_choose = dialogue._choose_response

    def choose(*args, **kwargs):
        chosen = original_choose(*args, **kwargs)
        last_choice.clear()
        last_choice["symbolic"] = args[0].strip()
        last_choice["llm"] = args[1].strip()
        last_choice["chosen"] = chosen.strip()
        return chosen

    dialogue._choose_response = choose

    blocked: list[tuple[int, str | None, tuple[str, ...]]] = []
    responses: list[str] = []
    choices: list[dict[str, str]] = []
    verifications: list[object] = []
    for index, turn in enumerate(turns, start=1):
        last_choice.clear()
        result = dialogue.turn(turn["user"])
        responses.append(result.response)
        choices.append(dict(last_choice))
        verification = dialogue.last_llm_verification
        verifications.append(verification)
        if verification is not None and not verification.allowed:
            blocked.append(
                (index, verification.reason, tuple(verification.violations))
            )

    assert blocked == []
    assert all(
        "по — выходной" not in response.casefold()
        for response in responses
    )
    assert not all(
        response.strip().casefold().startswith("привет")
        for response in responses
    )
    for index, turn in enumerate(turns, start=1):
        raw = (turn.get("LLM_RAW_OUTPUT") or "").strip()
        if not raw:
            continue
        choice = choices[index - 1]
        assert responses[index - 1].strip() == choice.get("chosen"), index
        verification = verifications[index - 1]
        if (
            choice.get("chosen") == choice.get("llm")
            and verification is not None
        ):
            expected = (
                verification.text.strip()
                if verification.partial
                else raw
            )
            assert responses[index - 1].strip() == expected, index


def test_replay_turn_11_does_not_say_po_is_day_off():
    graph = KnowledgeGraph(MemoryStorage())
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


def test_stylist_prompt_does_not_demand_greeting_every_answer():
    prompt = LLMStylist().build_rich_prompt(
        user_input="расскажи о себе",
        facts=["Гриша — это ии-собеседник"],
        unknown_words=[],
        intent_hint="ответить_о_себе",
    )

    assert "Если пользователь поздоровался, поздоровайся в ответ" not in prompt
    assert "Не начинай каждый ответ с приветствия" in prompt


def test_feeling_alive_question_is_not_belief_template():
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage()),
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
        KnowledgeGraph(MemoryStorage()),
        config(),
        learning=False,
    )

    turn = dialogue.turn("ты в это веришь?")

    assert turn.intent != "ответить_о_себе"
    assert turn.construction_id == "answer_belief"
    assert turn.parse.markers.belief


def test_long_user_turn_keeps_facts_in_graph():
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage()),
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


def test_meta_source_question_answer_is_allowed():
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage()),
        config(),
        learning=False,
        use_llm_stylist=True,
        stylist=FakeStylist(
            [
                "Понял, тебя зовут Саша.",
                "Мне известно, что ты саша потому, что ты сам это сказал.",
            ]
        ),
    )
    dialogue.turn("я саша")

    turn = dialogue.turn("откуда ты знаешь, что я саша?")
    verification = dialogue.last_llm_verification

    assert verification is not None
    assert verification.allowed, verification.violations
    # M47.5: answer_belief входит в SYMBOLIC_FIRST, но LLM-ответ
    # прошёл Верификатор (мета-источник не считается галлюцинацией).
    assert "известно" in (dialogue.last_llm_text or "").casefold()
    assert turn.response.strip()


def test_user_definition_wins_over_azbuka_background():
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage()),
        config(),
        learning=False,
    )
    dialogue.turn("Москва — это город")

    turn = dialogue.turn("Что такое Москва?")

    assert "город" in turn.response.casefold()
    assert "место" not in turn.response.casefold()
