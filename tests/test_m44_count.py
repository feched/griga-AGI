"""M44: число из «около восьми часов» и честный Fallback «сколько»."""

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.perception import PerceptionParser
from griga.perception.deep_parser import DeepParser
from griga.storage.memory import MemoryStorage


def test_deep_parser_keeps_approximate_hours():
    result = DeepParser(Config()).parse_deep(
        "Я сплю около восьми часов."
    )

    hours = [
        statement
        for statement in result.statements
        if statement.object.lemma == "час"
    ]

    assert hours, result.statements
    assert hours[0].metadata.get("count") == "8"


def test_count_found_from_ingested_hours():
    config = Config(memory=MemoryConfig(top_k=8))
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage()),
        config,
        parser=PerceptionParser(config),
        learning=True,
        use_llm_stylist=False,
        language="ru",
    )
    dialogue.turn(
        "Сон — это физиологическое состояние. Сон длится около восьми "
        "часов. Мелатонин — это гормон, который регулирует сон. "
        "Яркий свет мешает засыпанию. Кофеин мешает сну. "
        "Нарколепсия — это болезнь сна."
    )

    turn = dialogue.turn("Сколько часов?")

    assert turn.intent == "answer_count"
    assert "восьм" in turn.response.casefold() or "8" in turn.response


def test_count_fallback_uses_current_reply_node():
    config = Config(memory=MemoryConfig(top_k=8))
    graph = KnowledgeGraph(MemoryStorage())
    dialogue = Dialogue(
        graph,
        config,
        parser=PerceptionParser(config),
        learning=True,
        use_llm_stylist=False,
        language="ru",
    )
    dialogue.turn("У вулкана есть кратер.")

    turn = dialogue.turn("Сколько кратеров у Луны?")

    assert turn.construction_id != "answer_count_unknown"
    assert "вулкан" not in turn.response.casefold()
