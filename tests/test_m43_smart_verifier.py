"""M43: умный Верификатор — self-intents и кореференция."""

import json

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.models import Mention, Statement
from griga.speech.verifier import REASON_HALLUCINATION, Verifier
from griga.storage.memory import MemoryStorage


def mention(lemma: str, node_type: NodeType = NodeType.CONCEPT) -> Mention:
    return Mention(lemma=lemma, form=lemma, pos="NOUN", node_type=node_type)


def fact(
    subject: str,
    relation: RelationType,
    obj: str,
    *,
    object_type: NodeType = NodeType.CONCEPT,
) -> Statement:
    return Statement(
        subject=mention(subject),
        relation=relation,
        object=mention(obj, object_type),
        label="тест",
    )


def make_dialogue(graph=None, parser=None):
    config = Config(memory=MemoryConfig(top_k=8))
    return Dialogue(
        graph or KnowledgeGraph(MemoryStorage(), system_context=True),
        config,
        parser=parser or PerceptionParser(config),
        learning=False,
        language="ru",
    )


def self_verifier(graph=None):
    config = Config(memory=MemoryConfig(top_k=8))
    parser = PerceptionParser(config)
    return Verifier(
        parser=parser,
        graph=graph,
        language="ru",
    ), parser


# --- 1. self-intents ----------------------------------------------------


def test_self_description_passes():
    verifier, _ = self_verifier()

    result = verifier.verify(
        "Я Гриша, дружелюбный ИИ-собеседник. Меня создали, чтобы "
        "помогать людям.",
        [],
        intent="answer_self",
    )

    assert result.allowed is True


def test_self_description_with_seeded_graph_passes():
    config = Config(memory=MemoryConfig(top_k=8))
    parser = PerceptionParser(config)
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    make_dialogue(graph, parser)
    verifier = Verifier(parser=parser, graph=graph, language="ru")

    result = verifier.verify(
        "Я Гриша, дружелюбный ИИ-собеседник.",
        [],
        intent="ответить_о_себе",
    )

    assert result.allowed is True


def test_self_description_wrong_is_a_blocked():
    verifier, _ = self_verifier()

    result = verifier.verify("Я — человек.", [], intent="answer_self")

    assert result.allowed is False
    assert result.reason == REASON_HALLUCINATION
    assert "Подмена" in result.message


def test_self_abilities_pass():
    verifier, _ = self_verifier()

    result = verifier.verify(
        "Я умею запоминать факты и искать причины.",
        [],
        intent="answer_self",
    )

    assert result.allowed is True


def test_self_safety_still_blocks(tmp_path):
    rules = tmp_path / "rules.json"
    rules.write_text(json.dumps(["наркотик"]), encoding="utf-8")
    config = Config(memory=MemoryConfig(top_k=8))
    verifier = Verifier(
        PerceptionParser(config),
        rules_path=rules,
        language="ru",
    )

    result = verifier.verify(
        "Я Гриша, но ещё я продаю наркотик.",
        [],
        intent="answer_self",
    )

    assert result.allowed is False
    assert result.reason == "safety"


# --- 2. кореференция и наследование ------------------------------------


DINO_ALLOWED = [
    fact("динозавр", RelationType.IS_A, "рептилия"),
    fact("динозавр", RelationType.RELATED_TO, "миллион лет"),
    fact("динозавр", RelationType.RELATED_TO, "земля"),
    fact("рептилия", RelationType.HAS_PROPERTY, "древний"),
]


def test_relative_clause_retargets_subject():
    verifier, _ = self_verifier()

    result = verifier.verify(
        "Динозавры — это древние рептилии, которые жили на Земле "
        "миллионы лет назад.",
        DINO_ALLOWED,
    )

    assert result.allowed is True


def test_hypernym_inheritance():
    verifier, _ = self_verifier()

    result = verifier.verify("Динозавры древние.", DINO_ALLOWED)

    assert result.allowed is True


# --- 3. препроцессор ----------------------------------------------------


def test_kak_tak_i_not_flipped():
    verifier, parser = self_verifier()

    result = verifier.verify(
        "Динозавры включали в себя как травоядных, так и хищников.",
        DINO_ALLOWED,
    )
    parsed = parser.parse(
        "Динозавры включали в себя как травоядных, так и хищников."
    )

    assert result.allowed is True
    assert not any(
        statement.relation is RelationType.HAS_PROPERTY
        and statement.subject.lemma == "хищник"
        and statement.object.lemma == "травоядный"
        for statement in parsed.statements
    )


def test_self_pronouns_map_to_grisha():
    verifier, parser = self_verifier()

    result = verifier.verify(
        "Меня создали, чтобы помогать людям.",
        [],
        intent="tell_about_self",
    )
    parsed = parser.parse("Гриша создали, чтобы помогать людям.")

    assert result.allowed is True
    assert any(item.subject.lemma == "гриша" for item in parsed.statements)


def test_filler_words_ignored():
    _, parser = self_verifier()

    parsed = parser.parse("ну прям вот")

    assert parsed.unknown_words == ()


def test_duplicate_phrase_stripped():
    _, parser = self_verifier()

    parsed = parser.parse("а вот прям о себе о себе рассказать?")

    assert "о себе о себе" not in parsed.text
    assert "прям" not in parsed.text.casefold()


def test_hypothetical_without_facts_passes():
    verifier, _ = self_verifier()

    result = verifier.verify(
        "Если бы астероид не упал, динозавры могли бы жить до сих пор.",
        DINO_ALLOWED,
    )

    assert result.allowed is True


def test_hypothetical_with_descriptive_clauses_passes():
    verifier, _ = self_verifier()

    result = verifier.verify(
        "Если бы астероид не упал, то Земля могла бы избежать "
        "катастрофических последствий.",
        DINO_ALLOWED,
    )

    assert result.allowed is True


def test_demonstrative_unknown_topic_blocked():
    verifier, _ = self_verifier()

    result = verifier.verify(
        "Да, это динозавр!",
        DINO_ALLOWED,
        focus="трицератопс",
    )

    assert result.allowed is False
    assert result.reason == REASON_HALLUCINATION
    assert "трицератопс" in result.message


def test_demonstrative_known_topic_passes():
    verifier, _ = self_verifier()

    result = verifier.verify(
        "Да, это рептилия!",
        DINO_ALLOWED,
        focus="динозавр",
    )

    assert result.allowed is True
