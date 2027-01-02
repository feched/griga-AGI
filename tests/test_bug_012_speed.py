"""BUG-012 (P4): скорость хода и narrative_start без внешних вызовов.

После P4 backend только realizer: длинный рассказ не уходит в сеть,
«начать_рассказ» отвечает коротким шаблоном, план ответа пишется в лог.
"""

from __future__ import annotations

import pytest

from griga.config import Config, MemoryConfig, PerceptionConfig, load_config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.perception import PerceptionParser
from griga.speech.intents import Intent
from griga.storage.memory import MemoryStorage

PHRASE = "давай я расскажу тебе как прошел мой день. супер подробно"
ALLOWED_RESPONSES = {"Расскажи, я слушаю.", "Давай, расскажи подробнее."}


@pytest.fixture(scope="module")
def parser() -> PerceptionParser:
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False))
    )


def make_dialogue(*, parser=None) -> Dialogue:
    config = Config(memory=MemoryConfig(top_k=20))
    return Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        config,
        parser=parser or PerceptionParser(config),
        learning=False,
        language="ru",
    )


def test_default_backend_is_realizer_only():
    cfg = load_config()
    assert cfg.generator.backend == "realizer"
    assert Config().generator.backend == "realizer"


def test_old_config_section_is_rejected(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("[legacy_backend]\nvalue = 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown section"):
        load_config(path)


def test_narrative_start_does_not_call_network(parser):  # noqa: D401
    dialogue = make_dialogue(parser=parser)
    trace: list[tuple[str, dict]] = []
    dialogue._trace = lambda step, payload: trace.append((step, payload))

    turn = dialogue.turn(PHRASE)

    assert turn.intent == Intent.NARRATIVE_START.value
    assert turn.response in ALLOWED_RESPONSES
    assert turn.response == "Расскажи, я слушаю."
    assert turn.plan is not None
    assert turn.plan.backend == "realizer"
    steps = [step for step, _ in trace]
    assert "RESPONSE_PLAN" in steps
    assert "FINAL_RESPONSE" in steps
    assert "VERIFIER_RESULT" in steps
