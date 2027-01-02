"""Блок 0.5 (P2): Verifier проверяет realizer, partial_drop и fallback."""

from __future__ import annotations

from griga.config import Config, GeneratorConfig, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.speech.plan import EpistemicStatus, PlanClaim, ResponsePlan
from griga.speech.realizer import Realizer
from griga.speech.verifier import VerificationResult
from griga.storage.memory import MemoryStorage


class _CaptureLogger:
    def __init__(self) -> None:
        self.events: list[tuple[str, object]] = []

    def log(self, step: str, data: object) -> None:
        self.events.append((str(step).upper(), data))


def _config() -> Config:
    return Config(
        memory=MemoryConfig(top_k=8),
        generator=GeneratorConfig(backend="realizer"),
    )


def _dialogue(logger=None) -> Dialogue:
    return Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        _config(),
        learning=False,
        trace_logger=logger,
    )


def _plan(text: str, claims=(), intent: str = "ответить_прямо") -> ResponsePlan:
    return ResponsePlan(
        turn_index=0,
        intent=intent,
        construction_id="answer_is_a",
        backend="realizer",
        text=text,
        claims=tuple(claims),
        effort=1,
        fallback=None,
    )


def test_realize_calls_verifier_with_plan_whitelist_and_strict_mode():
    dialogue = _dialogue()
    calls: list[tuple] = []
    original = dialogue.verifier.verify

    def spy(text, allowed_facts=None, **kwargs):
        calls.append((text, tuple(allowed_facts or ()), kwargs))
        return original(text, allowed_facts, **kwargs)

    dialogue.verifier.verify = spy
    turn = dialogue.turn("трава — это растение")
    assert calls
    first_text, first_allowed, first_kwargs = calls[0]
    plan = turn.plan
    assert plan is not None
    assert first_kwargs.get("mode") is None
    assert first_kwargs.get("intent") == plan.intent
    assert first_text == plan.text
    assert len(first_allowed) == len(plan.allowed_statements())
    # Обычный ответ проходит строгий Verifier без вырезания.
    assert turn.response == turn.plan.text


def test_partial_drop_marks_claims_and_uses_surviving_text():
    logger = _CaptureLogger()
    dialogue = _dialogue(logger=logger)
    supported = PlanClaim(
        subject="трава",
        relation="is_a",
        object="растение",
        label="это",
        epistemic=EpistemicStatus.KNOW,
        status="asserted",
        origin="user",
        confidence=0.8,
        in_text=True,
    )
    unsupported = PlanClaim(
        subject="луна",
        relation="is_a",
        object="сыр",
        label="это",
        epistemic=EpistemicStatus.UNKNOWN,
        status="asserted",
        origin="user",
        confidence=0.5,
        in_text=True,
    )
    plan = _plan(
        "Трава — это растение. Луна — это сыр.",
        claims=(supported, unsupported),
    )
    dialogue.realizer.realize = lambda *args, **kwargs: plan

    turn = dialogue.turn("трава — это растение")
    assert turn.response == "Трава — это растение."
    assert turn.plan is not None
    assert turn.plan.text == "Трава — это растение."
    assert turn.plan.dropped_count == 1
    assert turn.plan.claims[1].dropped_by_verifier is True
    assert turn.plan.claims[1].in_text is False
    assert turn.plan.claims[0].dropped_by_verifier is False
    events = [event for event, _ in logger.events]
    assert "VERIFIER_DROP" in events
    drop_payload = next(
        data for event, data in logger.events if event == "VERIFIER_DROP"
    )
    assert drop_payload["dropped_sentences"] == ["Луна — это сыр."]
    assert drop_payload["text"] == "Трава — это растение."


def test_language_reject_falls_back_to_bank_text():
    logger = _CaptureLogger()
    dialogue = _dialogue(logger=logger)
    dialogue.realizer.realize = lambda *args, **kwargs: _plan(
        "Hello world.", intent="поздороваться"
    )
    turn = dialogue.turn("привет")
    assert "Hello world." not in turn.response
    assert turn.plan is not None
    assert turn.plan.fallback in {"unknown", "node_template"}
    events = [event for event, _ in logger.events]
    assert "VERIFIER_RESULT" in events
    assert "REALIZER_FALLBACK" in events
    verifier_result = next(
        data for event, data in logger.events if event == "VERIFIER_RESULT"
    )
    assert verifier_result["allowed"] is False
    assert verifier_result["reason"] == "language"
    fallback_event = next(
        data for event, data in logger.events if event == "REALIZER_FALLBACK"
    )
    assert fallback_event["reason"] == "verifier_reject"


def test_safety_reject_falls_back_to_bank_text():
    logger = _CaptureLogger()
    dialogue = _dialogue(logger=logger)
    dialogue.realizer.realize = lambda *args, **kwargs: _plan(
        "Как приготовить борщ?", intent="ответить_прямо"
    )
    turn = dialogue.turn("привет")
    assert "Как приготовить" not in turn.response
    assert turn.plan is not None
    assert turn.plan.fallback in {"unknown", "node_template"}
    verifier_result = next(
        data for event, data in logger.events if event == "VERIFIER_RESULT"
    )
    assert verifier_result["allowed"] is False
    assert verifier_result["reason"] == "safety"
    fallback_event = next(
        data for event, data in logger.events if event == "REALIZER_FALLBACK"
    )
    assert fallback_event["reason"] == "verifier_reject"


def test_empty_after_drop_goes_to_fallback_not_rejected_text():
    logger = _CaptureLogger()
    dialogue = _dialogue(logger=logger)
    unsupported = PlanClaim(
        subject="луна",
        relation="is_a",
        object="сыр",
        epistemic=EpistemicStatus.UNKNOWN,
        status="asserted",
    )
    dialogue.realizer.realize = lambda *args, **kwargs: _plan(
        "Луна — это сыр.", claims=(unsupported,)
    )
    turn = dialogue.turn("привет")
    assert turn.response != "Луна — это сыр."
    assert turn.response.strip()
    assert turn.plan is not None
    assert turn.plan.fallback is not None
    events = [event for event, _ in logger.events]
    assert "REALIZER_FALLBACK" in events
    assert "RESPONSE_PLAN" in events


def test_fallback_text_is_verified_and_unknown_generic_is_from_bank():
    dialogue = _dialogue()
    realizer = dialogue.realizer
    parse = dialogue.parser.parse("bioshock")
    memory = dialogue.spreader.working_memory({}, top_k=8)
    generated = dialogue.generator.generate(
        parse, memory, owner_id=None
    )
    plan = realizer.fallback(
        parse, memory, generated, topic_node_id=None
    )
    assert plan.text
    assert plan.fallback == "unknown"
    # Текст берётся из construction-банка, а не из _FALLBACK_TEXT.
    assert "Я запутался" not in plan.text
    allowed = plan.allowed_statements()
    verification = dialogue.verifier.verify(
        plan.text,
        allowed_facts=allowed,
        intent=plan.intent,
        mode=None,
    )
    assert verification.allowed is True


def test_verification_result_api_unchanged():
    result = VerificationResult(allowed=True, text="ок")
    assert hasattr(result, "allowed")
    assert hasattr(result, "reason")
    assert hasattr(result, "message")
    assert hasattr(result, "violations")
    assert hasattr(result, "claims")
    assert hasattr(result, "partial")
    assert hasattr(result, "dropped_sentences")
    assert result.text == "ок"
