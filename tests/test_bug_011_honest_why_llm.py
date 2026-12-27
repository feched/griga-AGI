"""BUG-011: честный ответ LLM на «почему/за что» без фактов не должен
подменяться шаблоном «Я не знаю, почему это произошло.».

Ход 2 лога logs/session_2026-12-25_00-10-38.txt:
    пользователь: «почему ты снова отключил ллм?»
    INTENT = answer_why, allowed = []
    LLM: «Извините, но у меня нет информации о том, что я отключал
          что-либо. Может быть, вы хотели спросить про что-то другое?»
    ARBITER: symbolic / why_no_facts
    FINAL: «Я не знаю, почему это произошло.»

Guard BUG-004 должен блокировать только выдуманную причину или эмоцию,
а не честное отрицание/незнание.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from griga.config import Config, MemoryConfig, PerceptionConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.models import Mention, Statement
from griga.speech.generator import GeneratedResponse
from griga.speech.intents import Intent
from griga.speech.verifier import VerificationResult
from griga.storage.memory import MemoryStorage

LOG_LLM_HONEST = (
    "Извините, но у меня нет информации о том, что я отключал что-либо. "
    "Может быть, вы хотели спросить про что-то другое?"
)
SYMBOLIC_WHY = "Я не знаю, почему это произошло."
ALLOWED = VerificationResult(allowed=True)
PARSED = SimpleNamespace()


class FakeStylist:
    """LLM-заглушка: отдаёт заранее заданные ответы по очереди."""

    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.last_model_name = "fake"

    def generate(self, **kwargs):
        if not self.outputs:
            return None
        return self.outputs.pop(0)


@pytest.fixture(scope="module")
def parser() -> PerceptionParser:
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False))
    )


def make_dialogue(*, stylist=None, parser=None) -> Dialogue:
    config = Config(memory=MemoryConfig(top_k=8))
    return Dialogue(
        KnowledgeGraph(MemoryStorage()),
        config,
        parser=parser or PerceptionParser(config),
        learning=False,
        use_llm_stylist=stylist is not None,
        stylist=stylist,
        language="ru",
    )


def mention(lemma: str) -> Mention:
    return Mention(
        lemma=lemma, form=lemma, pos="NOUN", node_type=NodeType.CONCEPT
    )


def fact(subject: str, relation: RelationType, obj: str) -> Statement:
    return Statement(
        subject=mention(subject),
        relation=relation,
        object=mention(obj),
        label="тест",
    )


def generated(intent: Intent = Intent.ANSWER_WHY, text=SYMBOLIC_WHY):
    return GeneratedResponse(text=text, intent=intent, construction_id="test")


def arbiter_trace(dialogue: Dialogue) -> list[tuple[str, dict]]:
    trace: list[tuple[str, dict]] = []
    dialogue._trace = lambda step, payload: trace.append((step, payload))
    return trace


def arbiter_payload(trace: list[tuple[str, dict]]) -> dict:
    for step, payload in trace:
        if step == "ARBITER":
            return payload
    raise AssertionError(f"ARBITER не найден в трассе: {trace!r}")


def choose(
    symbolic: str,
    llm: str,
    *,
    intent: Intent = Intent.ANSWER_WHY,
    allowed: list[Statement] | None = None,
) -> tuple[str, dict]:
    dialogue = make_dialogue()
    trace = arbiter_trace(dialogue)
    chosen = dialogue._choose_response(
        symbolic,
        llm,
        ALLOWED,
        generated(intent, text=symbolic),
        PARSED,
        allowed=list(allowed or ()),
    )
    return chosen, arbiter_payload(trace)


def assert_llm_not_blocked(chosen: str, payload: dict, llm: str) -> None:
    assert payload["winner"] == "llm", payload
    assert payload["reason"] != "why_no_facts", payload
    assert payload["reason"] != "tie", payload
    assert payload["reason"], payload
    assert chosen == llm


# --- прямой тест _choose_response: сценарий лога -------------------------


def test_honest_llm_from_log_wins_answer_why_zero_coverage():
    """Честный LLM из лога не подменяется symbolic-шаблоном."""
    chosen, payload = choose(SYMBOLIC_WHY, LOG_LLM_HONEST, allowed=[])

    assert payload["winner"] == "llm", payload
    assert payload["coverage_symbolic"] == 0, payload
    assert payload["coverage_llm"] == 0, payload
    assert payload["reason"] != "why_no_facts", payload
    assert payload["reason"] != "tie", payload
    assert chosen == LOG_LLM_HONEST


# --- честные фразы LLM ---------------------------------------------------


@pytest.mark.parametrize(
    "llm",
    [
        "Я не знаю, почему это произошло.",
        "Я не отключал ЛЛМ.",
        "У меня нет информации о том, что я отключал что-либо.",
        "Я не помню, чтобы отключал ЛЛМ.",
        "Без понятия, почему так вышло.",
        "Не могу сказать, почему это произошло.",
        "Я не говорил, что отключал ЛЛМ.",
        "Я не заявлял об этом.",
    ],
)
def test_honest_negation_or_ignorance_skips_symbolic(llm):
    chosen, payload = choose(SYMBOLIC_WHY, llm, allowed=[])

    assert_llm_not_blocked(chosen, payload, llm)


# --- выдуманная причина/эмоция -------------------------------------------


@pytest.mark.parametrize(
    "llm",
    [
        "Я рад, что могу помогать людям в общении!",
        "Потому что я устал.",
        "Из-за тебя это и случилось.",
        "Так как было нужно.",
        "Оттого, что так вышло.",
        "Поэтому я это сделал.",
        "Я счастлив, что могу помогать.",
        "Мне огорчён, но я это сделал.",
        "Я доволен результатом.",
        "Я расстроена, что так вышло.",
    ],
)
def test_invented_reason_or_emotion_is_blocked(llm):
    chosen, payload = choose(SYMBOLIC_WHY, llm, allowed=[])

    assert payload["winner"] == "symbolic", payload
    assert payload["reason"] == "why_no_facts", payload
    assert chosen == SYMBOLIC_WHY


def test_bug_004_invention_still_blocked():
    """BUG-004: «Я рад, что могу помогать людям в общении!» блокируется."""
    chosen, payload = choose(
        SYMBOLIC_WHY,
        "Я рад, что могу помогать людям в общении!",
        allowed=[],
    )

    assert chosen == SYMBOLIC_WHY
    assert payload["winner"] == "symbolic"
    assert payload["reason"] == "why_no_facts"


def test_negated_emotion_is_not_a_claimed_emotion():
    """«не рад» — не заявленная эмоция, честный ответ не блокируется."""
    llm = "Я не рад, что это произошло."

    chosen, payload = choose(SYMBOLIC_WHY, llm, allowed=[])

    assert_llm_not_blocked(chosen, payload, llm)


def test_neutral_answer_without_cause_is_not_blocked():
    llm = "Может быть, вы хотели спросить про что-то другое?"

    chosen, payload = choose(SYMBOLIC_WHY, llm, allowed=[])

    assert_llm_not_blocked(chosen, payload, llm)


# --- интеграция с Dialogue / FakeStylist --------------------------------


def test_integration_honest_llm_answer_why_wins(parser):
    """Сценарий хода 2 лога: FINAL == честный ответ LLM."""
    stylist = FakeStylist([LOG_LLM_HONEST])
    dialogue = make_dialogue(stylist=stylist, parser=parser)

    turn = dialogue.turn("почему ты снова отключил ллм?")

    assert turn.intent == Intent.ANSWER_WHY.value
    assert turn.response == LOG_LLM_HONEST


def test_integration_invented_emotion_still_symbolic(parser):
    """Интеграция BUG-004 не сломана: выдуманная радость не финальна."""
    stylist = FakeStylist(["Я рад, что могу помогать людям в общении!"])
    dialogue = make_dialogue(stylist=stylist, parser=parser)

    turn = dialogue.turn("за что ты рад?")

    assert "я рад" not in turn.response.casefold()
    assert turn.response != "Я рад, что могу помогать людям в общении!"


# --- регрессии -----------------------------------------------------------


def test_guard_only_applies_at_zero_coverage(parser):
    """При coverage > 0 guard why_no_facts не вмешивается."""
    allowed = [fact("трава", RelationType.IS_A, "растение")]
    llm = "Трава — это растение, потому что так устроено."

    chosen, payload = choose(
        "Трава — это растение.", llm, allowed=allowed
    )

    assert payload["reason"] != "why_no_facts", payload
    assert payload["coverage_symbolic"] == 1
    assert payload["coverage_llm"] == 1
    assert chosen == "Трава — это растение."


def test_higher_llm_coverage_still_wins_for_answer_why():
    allowed = [
        fact("трава", RelationType.IS_A, "растение"),
        fact("растение", RelationType.IS_A, "живое существо"),
    ]

    chosen, payload = choose(
        "Трава — это растение.",
        "Трава — это растение, а растение — живое существо.",
        allowed=allowed,
    )

    assert payload["winner"] == "llm", payload
    assert payload["reason"] == "higher_coverage", payload
    assert chosen == "Трава — это растение, а растение — живое существо."


def test_higher_symbolic_coverage_still_wins_for_answer_why():
    allowed = [
        fact("трава", RelationType.IS_A, "растение"),
        fact("растение", RelationType.IS_A, "живое существо"),
    ]

    chosen, payload = choose(
        "Трава — это растение, а растение — живое существо.",
        "Трава — это растение.",
        allowed=allowed,
    )

    assert payload["winner"] == "symbolic", payload
    assert payload["reason"] == "lower_coverage", payload
    assert chosen == "Трава — это растение, а растение — живое существо."


def test_ordinary_emotion_tiebreak_unchanged():
    dialogue = make_dialogue()
    allowed = [fact("трава", RelationType.IS_A, "растение")]
    trace = arbiter_trace(dialogue)

    chosen = dialogue._choose_response(
        "Трава — это растение.",
        "Трава — это растение, ура!",
        ALLOWED,
        generated(Intent.ANSWER_DIRECTLY, text="Трава — это растение."),
        PARSED,
        allowed=allowed,
    )
    payload = arbiter_payload(trace)

    assert chosen == "Трава — это растение, ура!"
    assert payload["winner"] == "llm"
    assert payload["reason"] == "emotion_tiebreak"


def test_bug_001_social_zero_coverage_still_picks_llm():
    llm = "О, это здорово! Продолжай, я слушаю."
    for intent in (
        Intent.EMPATHIZE,
        Intent.SMALL_TALK,
        Intent.DIALOGUE_META,
    ):
        dialogue = make_dialogue()
        trace = arbiter_trace(dialogue)

        chosen = dialogue._choose_response(
            "Здорово! Рад за тебя.",
            llm,
            ALLOWED,
            generated(intent, text="Здорово! Рад за тебя."),
            PARSED,
            allowed=[],
        )
        payload = arbiter_payload(trace)

        assert chosen == llm, intent
        assert payload["winner"] == "llm", (intent, payload)
        assert payload["reason"] == "zero_coverage_social", (intent, payload)


def test_bug_001_unknown_intent_zero_coverage_keeps_symbolic():
    symbolic = "Я не знаю, что такое квантовая хромодинамика."
    for intent in (Intent.CLARIFY, Intent.ADMIT_IGNORANCE):
        chosen, payload = choose(
            symbolic,
            "Квантовая хромодинамика — раздел физики.",
            intent=intent,
            allowed=[],
        )

        assert chosen == symbolic, intent
        assert payload["winner"] == "symbolic", (intent, payload)
