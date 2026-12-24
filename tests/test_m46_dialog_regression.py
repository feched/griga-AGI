"""M46.2: регрессия живого лога 2026-12-14 (14 ходов).

Ответы LLM не генерируются заново: тест подставляет записанные
``LLM_RAW_OUTPUT`` в том же порядке, как это делал replay при разборе
четырёх экспериментов.
"""

import json
import re
from pathlib import Path

import pytest

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.relations import RelationType
from griga.storage.memory import MemoryStorage

LOG = (
    Path(__file__).resolve().parents[1]
    / "logs"
    / "session_2026-12-14_19-55-41.txt"
)
# Локальные логи не входят в git; без них replay-тест пропускается.
pytestmark = pytest.mark.skipif(
    not LOG.exists(),
    reason="локальный лог session_2026-12-14_19-55-41.txt отсутствует",
)
_TRACE_RE = re.compile(r"--- \[([A-Z_]+)\] ---\n(.*?)\n-{29}", re.S)


class FakeStylist:
    """Отдаёт записанные ответы Saiga в том же порядке."""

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
        elif name == "VERIFIER_RESULT":
            try:
                current[name] = json.loads(body)
            except json.JSONDecodeError:
                pass
        elif name in {"LLM_RAW_OUTPUT", "SYMBOLIC_RESPONSE"}:
            current[name] = body
    if current:
        turns.append(current)
    return turns


def test_log_has_no_blocked_turns_and_keeps_llm_text():
    turns = load_turns(LOG)
    assert len(turns) == 14

    outputs = [turn.get("LLM_RAW_OUTPUT") for turn in turns if turn.get("LLM_RAW_OUTPUT")]
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage()),
        Config(memory=MemoryConfig(top_k=8)),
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
            assert result.response.strip() == last_choice.get("chosen"), (
                f"ход {index}: ответ не совпадает с выбором арбитра"
            )
            if last_choice.get("chosen") == last_choice.get("llm"):
                expected = (
                    verification.text.strip() if verification.partial else raw
                )
                assert result.response.strip() == expected, (
                    f"ход {index}: ответ обрезан"
                )
        if index == 9:
            # «Можешь назвать меня другом?» — согласие на роль, не эмпатия.
            assert result.intent == "confirm_relation"

    assert blocked == []


def test_turn9_context_contains_definitions():
    """P1.1: ход 9 видит `друг is_a человек` и `дружба is_a отношение`."""
    turns = load_turns(LOG)
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage()),
        Config(memory=MemoryConfig(top_k=5)),
        learning=False,
        use_llm_stylist=False,
    )
    for turn in turns[:8]:
        dialogue.turn(turn["user"])

    parse = dialogue.parser.parse(turns[8]["user"])
    memory = dialogue.spreader.activate(
        dialogue._seed_nodes(parse), top_k=5
    )
    statements, facts = dialogue._llm_context(parse, memory)
    triples = {
        (statement.subject.lemma, statement.relation, statement.object.lemma)
        for statement in statements
    }

    assert ("друг", RelationType.IS_A, "человек") in triples
    assert ("дружба", RelationType.IS_A, "отношение") in triples
    assert "друг — это человек" in facts
    assert "дружба — это отношение" in facts
