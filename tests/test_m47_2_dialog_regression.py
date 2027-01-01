"""M47.2: регрессия отмены/уточнения фактов в плане ответа realizer'а."""

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.storage.memory import MemoryStorage


def make_dialogue() -> Dialogue:
    return Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        Config(memory=MemoryConfig(top_k=8)),
        learning=False,
    )


def test_identity_name_and_retraction_in_plan():
    dialogue = make_dialogue()
    dialogue.turn("я саша")
    asked = dialogue.turn("кто я?")
    assert asked.response == "Ты — Саша."
    assert asked.plan is not None
    assert any(claim.object == "саша" for claim in asked.plan.claims)

    dialogue.turn("я не саша")
    again = dialogue.turn("кто я?")
    assert "саша" not in again.response.casefold()
    assert again.plan is not None


def test_dialogue_does_not_repeat_answer_and_has_plan():
    dialogue = make_dialogue()
    dialogue.turn("трава — это растение")
    first = dialogue.turn("что такое трава?")
    second = dialogue.turn("что такое трава?")

    assert first.plan is not None
    assert second.plan is not None
    assert second.response != first.response
