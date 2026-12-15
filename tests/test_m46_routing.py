"""M46.2: вопрос важнее эмоции в выборе интента."""

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.storage.memory import MemoryStorage

SOCIAL_QUESTION = (
    "супер, теперь когда ты знаешь что такое дружба и кто такие друзья, "
    "ты можешь меня назвать другом?"
)


def make_dialogue(*, with_friendship: bool = False) -> Dialogue:
    config = Config(memory=MemoryConfig(top_k=8))
    graph = KnowledgeGraph(MemoryStorage())
    if with_friendship:
        friend = graph.add_node(Node("дружба"))
        relation = graph.add_node(Node("отношение"))
        graph.add_edge(
            Edge(
                source_id=friend.id,
                target_id=relation.id,
                relation_type=RelationType.IS_A,
                weight=0.9,
            )
        )
    return Dialogue(
        graph,
        config,
        parser=PerceptionParser(config),
        learning=False,
        use_llm_stylist=False,
        language="ru",
    )


def test_question_beats_emotion():
    """«Супер, ты можешь назвать меня другом?» — вопрос, не эмпатия."""
    turn = make_dialogue(with_friendship=True).turn(SOCIAL_QUESTION)
    assert turn.intent != "выразить_эмпатию"
    assert turn.intent == "confirm_relation"
    assert "друг" in turn.response


def test_relation_question_with_possessive():
    """«назвать меня своим другом» — та же просьба о роли."""
    turn = make_dialogue().turn("Ты можешь назвать меня своим другом?")
    assert turn.intent == "confirm_relation"
    assert "друг" in turn.response


def test_definition_question_is_not_relation():
    """«Что такое друг?» остаётся вопросом об определении."""
    assert make_dialogue().turn("Что такое друг?").intent != "confirm_relation"


def test_question_without_graph_is_not_empathy():
    """Даже без факта в графе вопрос не превращается в эмпатию."""
    turn = make_dialogue().turn(SOCIAL_QUESTION)
    assert turn.intent != "выразить_эмпатию"


def test_emotion_without_question_stays_empathy():
    """Эмоция без вопроса по-прежнему эмпатия."""
    assert make_dialogue().turn("Мне очень грустно.").intent == "выразить_эмпатию"


def test_emotion_with_fact_is_not_empathy():
    """M45 не сломан: эмоция + факт — не только эмпатия."""
    assert (
        make_dialogue().turn("Вот, супер, я твой создатель").intent
        != "выразить_эмпатию"
    )
