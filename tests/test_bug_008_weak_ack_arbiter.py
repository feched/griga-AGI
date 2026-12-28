"""BUG-008: слабый property-ack на ничьей 0–0 уступает разрешённому LLM."""

from __future__ import annotations

from types import SimpleNamespace

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.models import Mention, Statement
from griga.speech.generator import GeneratedResponse
from griga.speech.intents import Intent
from griga.speech.verifier import VerificationResult
from griga.storage.memory import MemoryStorage

LLM_REPLY = "Окей, давай поговорим! Чем конкретно тебя интересует?"
WEAK_ACK = "Понял: ты — намеренный."
ALLOWED = VerificationResult(allowed=True)
BLOCKED = VerificationResult(
    allowed=False, reason="hallucination", message="Неразрешённый факт."
)
PARSED = SimpleNamespace()


class FakeStylist:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.last_model_name = "fake"

    def generate(self, **kwargs):
        if not self.outputs:
            return None
        return self.outputs.pop(0)


def make_dialogue(*, stylist=None) -> Dialogue:
    config = Config(memory=MemoryConfig(top_k=8))
    return Dialogue(
        KnowledgeGraph(MemoryStorage()),
        config,
        parser=PerceptionParser(config),
        learning=False,
        use_llm_stylist=stylist is not None,
        stylist=stylist,
        language="ru",
    )


def mention(lemma: str, node_type: NodeType = NodeType.CONCEPT) -> Mention:
    return Mention(lemma=lemma, form=lemma, pos="NOUN", node_type=node_type)


def fact(subject: str, relation: RelationType, obj: str) -> Statement:
    return Statement(
        subject=mention(subject),
        relation=relation,
        object=mention(obj),
        label="тест",
    )


def property_ack_response(dialogue: Dialogue) -> tuple[GeneratedResponse, object]:
    node = dialogue.graph.add_node(Node("намеренный", NodeType.PROPERTY))
    response = GeneratedResponse(
        text=WEAK_ACK,
        intent=Intent.ACKNOWLEDGE,
        construction_id="ack_property",
        used_node_ids=(node.id,),
    )
    return response, node


def concept_ack_response(dialogue: Dialogue) -> tuple[GeneratedResponse, object]:
    node = dialogue.graph.add_node(Node("саша", NodeType.CONCEPT))
    response = GeneratedResponse(
        text="Понял: тебя зовут Саша.",
        intent=Intent.ACKNOWLEDGE,
        construction_id="ack_name",
        used_node_ids=(node.id,),
    )
    return response, node


def capture_trace(dialogue: Dialogue) -> list[tuple[str, dict]]:
    trace: list[tuple[str, dict]] = []
    dialogue._trace = lambda step, payload: trace.append((step, payload))
    return trace


# --- BUG-008 -------------------------------------------------------------


def test_weak_property_ack_0_0_tie_picks_llm():
    dialogue = make_dialogue()
    trace = capture_trace(dialogue)
    generated, _ = property_ack_response(dialogue)

    chosen = dialogue._choose_response(
        WEAK_ACK,
        LLM_REPLY,
        ALLOWED,
        generated,
        PARSED,
        allowed=[],
    )

    assert chosen == LLM_REPLY
    assert trace == [
        (
            "ARBITER",
            {
                "winner": "llm",
                "coverage_symbolic": 0,
                "coverage_llm": 0,
                "reason": "weak_ack_property",
            },
        )
    ]


def test_concept_ack_0_0_tie_stays_symbolic():
    dialogue = make_dialogue()
    trace = capture_trace(dialogue)
    generated, _ = concept_ack_response(dialogue)
    concept_text = generated.text

    chosen = dialogue._choose_response(
        concept_text,
        LLM_REPLY,
        ALLOWED,
        generated,
        PARSED,
        allowed=[],
    )

    assert chosen == concept_text
    assert trace[-1][1]["winner"] == "symbolic"
    assert trace[-1][1]["reason"] == "tie"


def test_weak_property_ack_with_blocked_llm_stays_symbolic():
    dialogue = make_dialogue()
    trace = capture_trace(dialogue)
    generated, _ = property_ack_response(dialogue)

    chosen = dialogue._choose_response(
        WEAK_ACK,
        LLM_REPLY,
        BLOCKED,
        generated,
        PARSED,
        allowed=[],
    )

    assert chosen == WEAK_ACK
    assert trace[-1][1] == {
        "winner": "symbolic",
        "coverage_symbolic": 0,
        "coverage_llm": 0,
        "reason": "not_allowed",
    }


def test_ack_property_without_property_node_stays_symbolic():
    """Fail-closed: без property-узла правило не срабатывает."""
    dialogue = make_dialogue()
    concept = dialogue.graph.add_node(Node("намеренный", NodeType.CONCEPT))
    generated = GeneratedResponse(
        text=WEAK_ACK,
        intent=Intent.ACKNOWLEDGE,
        construction_id="ack_property",
        used_node_ids=(concept.id,),
    )

    chosen = dialogue._choose_response(
        WEAK_ACK, LLM_REPLY, ALLOWED, generated, PARSED, allowed=[]
    )

    assert chosen == WEAK_ACK


# --- регрессии -----------------------------------------------------------


def test_regression_bug_001_empathize_zero_coverage_social():
    dialogue = make_dialogue()
    trace = capture_trace(dialogue)
    symbolic = "Здорово! Рад за тебя."
    generated = GeneratedResponse(
        text=symbolic,
        intent=Intent.EMPATHIZE,
        construction_id="emotion_empathize",
    )

    chosen = dialogue._choose_response(
        symbolic, LLM_REPLY, ALLOWED, generated, PARSED, allowed=[]
    )

    assert chosen == LLM_REPLY
    assert trace[-1][1]["reason"] == "zero_coverage_social"


def test_regression_bug_004_answer_why_no_facts():
    dialogue = make_dialogue()
    trace = capture_trace(dialogue)
    generated, _ = property_ack_response(dialogue)
    generated = GeneratedResponse(
        text=WEAK_ACK,
        intent=Intent.ANSWER_WHY,
        construction_id="ack_property",
        used_node_ids=generated.used_node_ids,
    )
    # BUG-011 сузил guard BUG-004: нейтральный LLM-ответ без заявленной
    # причины/эмоции теперь побеждает, а выдуманная эмоция «рад» —
    # по-прежнему блокируется.
    invented_emotion = "Я рад, что могу помогать людям в общении!"

    chosen = dialogue._choose_response(
        WEAK_ACK, invented_emotion, ALLOWED, generated, PARSED, allowed=[]
    )

    assert chosen == WEAK_ACK
    assert trace[-1][1]["reason"] == "why_no_facts"


def test_regression_emotion_tiebreak_still_wins():
    dialogue = make_dialogue()
    trace = capture_trace(dialogue)
    generated, _ = property_ack_response(dialogue)
    llm = "Окей, давай поговорим! Ура!"

    chosen = dialogue._choose_response(
        WEAK_ACK, llm, ALLOWED, generated, PARSED, allowed=[]
    )

    assert chosen == llm
    assert trace[-1][1]["reason"] == "emotion_tiebreak"


def test_regression_one_one_coverage_tie_stays_symbolic():
    dialogue = make_dialogue()
    trace = capture_trace(dialogue)
    generated, _ = property_ack_response(dialogue)
    allowed = [fact("трава", RelationType.IS_A, "растение")]

    chosen = dialogue._choose_response(
        "Трава — это растение.",
        "Трава — это растение?",
        ALLOWED,
        generated,
        PARSED,
        allowed=allowed,
    )

    assert chosen == "Трава — это растение."
    assert trace[-1][1] == {
        "winner": "symbolic",
        "coverage_symbolic": 1,
        "coverage_llm": 1,
        "reason": "tie",
    }
