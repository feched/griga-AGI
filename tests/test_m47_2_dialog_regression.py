"""M47.2: регрессия логов 2026-12-16 (2 хода) и 2026-12-14 (14 ходов)."""

import json
import re
from pathlib import Path

import pytest

from griga.config import Config, MemoryConfig, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.perception import apply_parse
from griga.storage.memory import MemoryStorage

LOG_1216 = (
    Path(__file__).resolve().parents[1]
    / "logs"
    / "session_2026-12-16_21-08-32.txt"
)
LOG_1214 = (
    Path(__file__).resolve().parents[1]
    / "logs"
    / "session_2026-12-14_19-55-41.txt"
)
MODEL = "H:/GRISHA/griga-v01/data/models/russian-syntagrus-ud-2.5-191206.udpipe"
_MISSING_LOG_1216 = pytest.mark.skipif(
    not LOG_1216.exists(),
    reason="локальный лог session_2026-12-16_21-08-32.txt отсутствует",
)
_MISSING_LOG_1214 = pytest.mark.skipif(
    not LOG_1214.exists(),
    reason="локальный лог session_2026-12-14_19-55-41.txt отсутствует",
)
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
        elif name in {"VERIFIER_RESULT"}:
            try:
                current[name] = json.loads(body)
            except json.JSONDecodeError:
                pass
        elif name in {
            "LLM_RAW_OUTPUT",
            "SYMBOLIC_RESPONSE",
            "FINAL_RESPONSE",
        }:
            current[name] = body
    if current:
        turns.append(current)
    return turns


def config(top_k: int = 8) -> Config:
    return Config(
        memory=MemoryConfig(top_k=top_k),
        perception=PerceptionConfig(udpipe_model=MODEL),
    )


def seed_persistent_history(graph: KnowledgeGraph) -> None:
    """Факты прошлых сессий из LLM_PROMPT лога 2026-12-16."""
    parser = Dialogue(graph, config(), learning=False).parser
    for text in (
        "я саша",
        "я пошёл в военкомат",
        "я преподаватель в колледже",
    ):
        apply_parse(parser.parse(text), graph, turn_index=0)


@_MISSING_LOG_1216
def test_replay_2026_12_16_with_persisted_facts_has_zero_blocks():
    turns = load_turns(LOG_1216)
    assert len(turns) == 2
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

    blocked: list[tuple[int, str | None]] = []
    responses: list[str] = []
    for index, turn in enumerate(turns, start=1):
        result = dialogue.turn(turn["user"])
        responses.append(result.response)
        verification = dialogue.last_llm_verification
        if verification is not None and not verification.allowed:
            blocked.append((index, verification.reason))

    assert blocked == []
    # M47.5 (ADR-047 §7): answer_identity в SYMBOLIC_FIRST — symbolic точнее.
    assert responses[1] == "Ты — Саша."
    assert "преподаватель" not in responses[1].lower()


def test_symbolic_identity_2026_12_16_is_name_not_professor():
    graph = KnowledgeGraph(MemoryStorage())
    seed_persistent_history(graph)
    dialogue = Dialogue(graph, config(), learning=False)

    dialogue.turn("я не обзор")
    turn = dialogue.turn("кто я ?")

    assert turn.intent == "answer_identity"
    assert turn.response == "Ты — Саша."
    assert "преподаватель" not in turn.response.lower()


@_MISSING_LOG_1216
def test_fresh_replay_2026_12_16_never_says_professor():
    turns = load_turns(LOG_1216)
    outputs = [
        turn.get("LLM_RAW_OUTPUT")
        for turn in turns
        if turn.get("LLM_RAW_OUTPUT")
    ]
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage()),
        config(),
        learning=False,
        use_llm_stylist=True,
        stylist=FakeStylist(outputs),
    )

    dialogue.turn(turns[0]["user"])
    turn = dialogue.turn(turns[1]["user"])

    assert "преподаватель" not in turn.response.lower()
    assert turn.response != "Ты — преподаватель."


@_MISSING_LOG_1214
def test_replay_2026_12_14_14_turns_zero_blocks_and_raw_kept():
    turns = load_turns(LOG_1214)
    assert len(turns) == 14
    outputs = [
        turn.get("LLM_RAW_OUTPUT")
        for turn in turns
        if turn.get("LLM_RAW_OUTPUT")
    ]
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage()),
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

    blocked: list[tuple[int, str | None]] = []
    for index, turn in enumerate(turns, start=1):
        last_choice.clear()
        result = dialogue.turn(turn["user"])
        verification = dialogue.last_llm_verification
        if verification is None:
            continue
        if not verification.allowed:
            blocked.append((index, verification.reason))
            continue
        raw = (turn.get("LLM_RAW_OUTPUT") or "").strip()
        if raw:
            assert result.response.strip() == last_choice.get("chosen"), index
            if last_choice.get("chosen") == last_choice.get("llm"):
                expected = (
                    verification.text.strip() if verification.partial else raw
                )
                assert result.response.strip() == expected, index

    assert blocked == []
