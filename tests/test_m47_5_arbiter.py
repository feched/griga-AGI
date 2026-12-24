"""M47.5 (ADR-047 §7): арбитр symbolic vs LLM и fact_coverage."""

from __future__ import annotations

from types import SimpleNamespace

from griga.config import Config, MemoryConfig
from griga.dialogue import (
    SYMBOLIC_FIRST,
    Dialogue,
    _emotion_markers,
    fact_coverage,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.models import Mention, Statement
from griga.speech.generator import GeneratedResponse
from griga.speech.intents import Intent
from griga.speech.verifier import VerificationResult, Verifier
from griga.storage.memory import MemoryStorage


class FakeStylist:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.last_model_name = "fake"

    def generate(self, **kwargs):
        if not self.outputs:
            return None
        return self.outputs.pop(0)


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


def make_dialogue(*, stylist=None, parser=None, language="ru"):
    config = Config(memory=MemoryConfig(top_k=8))
    return Dialogue(
        KnowledgeGraph(MemoryStorage()),
        config,
        parser=parser or PerceptionParser(config),
        learning=False,
        use_llm_stylist=stylist is not None,
        stylist=stylist,
        language=language,
    )


def generated(intent: Intent = Intent.ANSWER_DIRECTLY, text="Шаблон."):
    return GeneratedResponse(
        text=text, intent=intent, construction_id="test"
    )


ALLOWED = VerificationResult(allowed=True)
BLOCKED = VerificationResult(
    allowed=False, reason="hallucination", message="Неразрешённый факт."
)
PARSED = SimpleNamespace()


# --- fact_coverage -------------------------------------------------------


def test_fact_coverage_counts_distinct_allowed_triples():
    facts = [
        fact("трава", RelationType.IS_A, "растение"),
        fact("трава", RelationType.IS_A, "растение"),
        fact("растение", RelationType.IS_A, "живое существо"),
    ]

    assert fact_coverage("Трава — это растение.", facts) == 1
    assert (
        fact_coverage(
            "Трава — это растение, а растение — живое существо.",
            facts,
        )
        == 2
    )
    assert fact_coverage("Сегодня хорошая погода.", facts) == 0
    assert fact_coverage("", facts) == 0


def test_fact_coverage_requires_both_lemmas_and_uses_lemmas():
    facts = [fact("трава", RelationType.IS_A, "растение")]

    assert fact_coverage("Трава — это растение.", facts) == 1
    assert fact_coverage("Траву считают растением.", facts) == 1
    assert fact_coverage("Трава зелёная.", facts) == 0
    assert fact_coverage("Растение высокое.", facts) == 0


# --- жёсткие случаи арбитра ---------------------------------------------


def test_arbiter_blocked_always_picks_symbolic():
    dialogue = make_dialogue()
    allowed = [fact("трава", RelationType.IS_A, "растение")]

    chosen = dialogue._choose_response(
        "Трава — это растение.",
        "Трава — это растение. Ура!",
        BLOCKED,
        generated(),
        PARSED,
        allowed=allowed,
    )

    assert chosen == "Трава — это растение."


def test_arbiter_empty_llm_picks_symbolic():
    dialogue = make_dialogue()
    allowed = [fact("трава", RelationType.IS_A, "растение")]

    assert (
        dialogue._choose_response(
            "Трава — это растение.",
            "   ",
            ALLOWED,
            generated(),
            PARSED,
            allowed=allowed,
        )
        == "Трава — это растение."
    )


def test_arbiter_symbolic_first_intents_always_pick_symbolic():
    dialogue = make_dialogue()
    allowed = [fact("трава", RelationType.IS_A, "растение")]

    for intent_value in SYMBOLIC_FIRST:
        chosen = dialogue._choose_response(
            "Короткий точный ответ.",
            "Трава — это растение, ура!",
            ALLOWED,
            generated(SimpleNamespace(value=intent_value)),
            PARSED,
            allowed=allowed,
        )
        assert chosen == "Короткий точный ответ.", intent_value


def test_arbiter_partial_with_lower_llm_coverage_picks_symbolic():
    dialogue = make_dialogue()
    allowed = [fact("трава", RelationType.IS_A, "растение")]
    partial = VerificationResult(
        allowed=True,
        reason="partial_drop",
        partial=True,
        text="Ура!",
        dropped_sentences=("Трава — это камень.",),
    )

    chosen = dialogue._choose_response(
        "Трава — это растение.",
        "Ура!",
        partial,
        generated(),
        PARSED,
        allowed=allowed,
    )

    assert chosen == "Трава — это растение."


# --- покрытие и tie-break ----------------------------------------------


def test_arbiter_higher_llm_coverage_wins():
    dialogue = make_dialogue()
    allowed = [
        fact("трава", RelationType.IS_A, "растение"),
        fact("растение", RelationType.IS_A, "живое существо"),
    ]

    chosen = dialogue._choose_response(
        "Трава — это растение.",
        "Трава — это растение, а растение — живое существо.",
        ALLOWED,
        generated(),
        PARSED,
        allowed=allowed,
    )

    assert chosen == "Трава — это растение, а растение — живое существо."


def test_arbiter_higher_symbolic_coverage_wins_even_with_emotion():
    dialogue = make_dialogue()
    allowed = [
        fact("трава", RelationType.IS_A, "растение"),
        fact("растение", RelationType.IS_A, "живое существо"),
    ]

    chosen = dialogue._choose_response(
        "Трава — это растение, а растение — живое существо.",
        "Трава — это растение, ура!",
        ALLOWED,
        generated(),
        PARSED,
        allowed=allowed,
    )

    assert chosen == "Трава — это растение, а растение — живое существо."


def test_arbiter_tie_without_new_emotion_picks_symbolic():
    dialogue = make_dialogue()
    allowed = [fact("трава", RelationType.IS_A, "растение")]

    chosen = dialogue._choose_response(
        "Трава — это растение.",
        "Трава — это растение?",
        ALLOWED,
        generated(),
        PARSED,
        allowed=allowed,
    )

    assert chosen == "Трава — это растение."


def test_arbiter_tie_new_emotion_marker_picks_llm():
    dialogue = make_dialogue()
    allowed = [fact("трава", RelationType.IS_A, "растение")]

    chosen = dialogue._choose_response(
        "Трава — это растение.",
        "Трава — это растение, ура!",
        ALLOWED,
        generated(),
        PARSED,
        allowed=allowed,
    )

    assert chosen == "Трава — это растение, ура!"


def test_arbiter_tie_same_emotion_marker_picks_symbolic():
    dialogue = make_dialogue()
    allowed = [fact("трава", RelationType.IS_A, "растение")]

    chosen = dialogue._choose_response(
        "Трава — это растение, ура!",
        "Трава — это растение, супер!",
        ALLOWED,
        generated(),
        PARSED,
        allowed=allowed,
    )

    assert chosen == "Трава — это растение, ура!"


# --- BUG-001: ничья 0–0 в интенте без фактов -----------------------------


def test_arbiter_zero_coverage_tie_empathize_picks_llm():
    dialogue = make_dialogue()
    trace: list[tuple[str, dict]] = []
    dialogue._trace = lambda step, payload: trace.append((step, payload))
    llm = (
        "О, это здорово! Я с нетерпением жду твоего рассказа о том, "
        "как прошёл твой день. Пожалуйста, продолжай!"
    )

    chosen = dialogue._choose_response(
        "Здорово! Рад за тебя.",
        llm,
        ALLOWED,
        generated(Intent.EMPATHIZE, text="Здорово! Рад за тебя."),
        PARSED,
        allowed=[],
    )

    assert chosen == llm
    assert trace == [
        (
            "ARBITER",
            {
                "winner": "llm",
                "coverage_symbolic": 0,
                "coverage_llm": 0,
                "reason": "zero_coverage_social",
            },
        )
    ]


def test_arbiter_zero_coverage_tie_picks_llm_for_social_intents():
    llm = "О, это здорово! Продолжай, я слушаю."
    for intent in (Intent.EMPATHIZE, Intent.SMALL_TALK, Intent.DIALOGUE_META):
        dialogue = make_dialogue()
        chosen = dialogue._choose_response(
            "Здорово! Рад за тебя.",
            llm,
            ALLOWED,
            generated(intent, text="Здорово! Рад за тебя."),
            PARSED,
            allowed=[],
        )
        assert chosen == llm, intent


def test_arbiter_zero_coverage_tie_keeps_symbolic_for_unknown_intents():
    symbolic = "Я не знаю, что такое квантовая хромодинамика."
    for intent in (Intent.CLARIFY, Intent.ADMIT_IGNORANCE):
        dialogue = make_dialogue()
        chosen = dialogue._choose_response(
            symbolic,
            "Квантовая хромодинамика — раздел физики.",
            ALLOWED,
            generated(intent, text=symbolic),
            PARSED,
            allowed=[],
        )
        assert chosen == symbolic, intent


def test_arbiter_zero_coverage_partial_keeps_symbolic():
    dialogue = make_dialogue()
    partial = VerificationResult(
        allowed=True,
        reason="partial_drop",
        partial=True,
        text="О, это здорово!",
        dropped_sentences=("Трава — это камень.",),
    )

    chosen = dialogue._choose_response(
        "Здорово! Рад за тебя.",
        "О, это здорово!",
        partial,
        generated(Intent.EMPATHIZE, text="Здорово! Рад за тебя."),
        PARSED,
        allowed=[],
    )

    assert chosen == "Здорово! Рад за тебя."


def test_arbiter_empathize_one_fact_tie_still_picks_symbolic():
    dialogue = make_dialogue()
    allowed = [fact("трава", RelationType.IS_A, "растение")]

    chosen = dialogue._choose_response(
        "Трава — это растение.",
        "Трава — это растение?",
        ALLOWED,
        generated(Intent.EMPATHIZE, text="Трава — это растение."),
        PARSED,
        allowed=allowed,
    )

    assert chosen == "Трава — это растение."


def test_emotion_markers_use_parser_lexicon():
    assert "радость" in _emotion_markers("Ура, отлично!")
    assert "благодарность" in _emotion_markers("Спасибо тебе")
    assert _emotion_markers("Трава — это растение.") == set()


def test_arbiter_logs_only_via_trace():
    dialogue = make_dialogue()
    allowed = [fact("трава", RelationType.IS_A, "растение")]
    records: list[tuple[str, dict]] = []
    dialogue._trace = lambda step, payload: records.append((step, payload))

    chosen = dialogue._choose_response(
        "Трава — это растение.",
        "Трава — это растение, ура!",
        ALLOWED,
        generated(),
        PARSED,
        allowed=allowed,
    )

    assert chosen == "Трава — это растение, ура!"
    assert len(records) == 1
    step, payload = records[0]
    assert step == "ARBITER"
    assert payload == {
        "winner": "llm",
        "coverage_symbolic": 1,
        "coverage_llm": 1,
        "reason": "emotion_tiebreak",
    }


def test_choose_response_can_use_allowed_facts_without_keyword():
    dialogue = make_dialogue()
    allowed = [fact("трава", RelationType.IS_A, "растение")]
    dialogue._arbiter_allowed_facts = allowed

    chosen = dialogue._choose_response(
        "Трава — это растение.",
        "Трава — это растение, ура!",
        ALLOWED,
        generated(),
        PARSED,
    )

    assert chosen == "Трава — это растение, ура!"


# --- интеграция с Dialogue._stylize ------------------------------------


def test_stylize_shows_verification_text_on_partial_and_traces_drop():
    parser = PerceptionParser(Config(memory=MemoryConfig(top_k=8)))
    dialogue = make_dialogue(
        stylist=FakeStylist(["Трава — это растение. Трава — это камень."]),
        parser=parser,
    )
    allowed = [fact("трава", RelationType.IS_A, "растение")]
    dialogue._llm_context = lambda parse, memory: (allowed, ["трава — растение"])
    dialogue._soft_mode = lambda generated, parse: None
    trace_records: list[tuple[str, dict]] = []
    dialogue._trace = lambda step, payload: trace_records.append(
        (step, payload)
    )
    parse = parser.parse("Что такое трава?")
    response = dialogue._stylize(
        generated(text="Шаблон."), parse, None, "Что такое трава?"
    )

    verification = dialogue.last_llm_verification
    assert verification is not None
    assert verification.allowed is True
    assert verification.partial is True
    assert verification.text == "Трава — это растение."
    assert verification.dropped_sentences == ("Трава — это камень.",)
    assert [item.verdict for item in verification.claims] == [
        "supported",
        "unsupported",
    ]
    assert response.text == "Трава — это растение."

    steps = [step for step, _ in trace_records]
    assert "VERIFIER_DROP" in steps
    assert "ARBITER" in steps
    drop_payload = dict(trace_records)["VERIFIER_DROP"]
    assert drop_payload["dropped_sentences"] == ["Трава — это камень."]
    assert "claims" in drop_payload
    arbiter_payload = dict(trace_records)["ARBITER"]
    assert set(arbiter_payload) == {
        "winner",
        "coverage_symbolic",
        "coverage_llm",
        "reason",
    }
