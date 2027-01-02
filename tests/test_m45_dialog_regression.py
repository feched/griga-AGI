"""M45: регрессия по живому логу session_2026-12-13_20-16-37.

Все 25 реплик должны проходить Верификатор. Отдельно проверяем
ключевые обещания «Честного диалога»: не блокировать то, что сказал
пользователь, не писать речевые акты в граф и честно говорить о
неразобранных словах.
"""

import pytest

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.storage.memory import MemoryStorage
from griga.speech.verifier import Verifier


TEXTS = [
    "привет",
    "нормально, сегодня проснулся в 14, позавтрокали с улей, посмотрели "
    "стаса ай как просто за завтраком. Смотрели новый обзор на nothing "
    "phone 4a. Он ему не понравился. А вообще мы всю ночь смотрели the "
    "game awords 26, и мне показалось что он на много круче чем в 25 "
    "году. Новый bioshock, the witcher 4 и даже новая часть it take too. "
    "Нам очень понравилось. Грустно только что mewgenics ничего не выиграл",
    "а тебе точно все понятно из этого сообщения?",
    "то есть ты знаешь что такое bioshock?",
    "ну вот смотри, ты не знаешь что такое биошок, но при этом говоришь "
    "мне что все понятно, обманывать не хорошо",
    "а чего это ты на вы перешел? ты давай без таких приколов",
    "давай, короче, пока забьем, я тебя научу играть в биошок сильно "
    "потом, а сейчас поговорим о насущем",
    "смотри гриш, ты же знаешь кто я?",
    "я не обзор.....",
    "я саша",
    "вот, супер, я твой создатель",
    "то есть ты просто взял и поверил тому что я твой создатель?",
    "а чего это ты не венришь в это?",
    "как мне доказать то, что я твой создатель?",
    "Создатель, это человек, который что то создает, в данном случае тебя",
    "то есть у тебя есть создатель, и это я",
    "что конкретно тебе не понятно?",
    "смотри, мы только что обсуждали то, что я твой создатель, ты "
    "говоришь что это не так и что ты вообще не веришь мне, это "
    "правильно, но я хочу убедить тебя в том, что я твой создатель, так "
    "как это действительно так",
    "так вот, что мне нужно сделать чтобы ты мне поверил?",
    "я честен, я твой создатель",
    "Гриш, ты веришь в то, что я твой создатель?",
    "сделаем иначе, кто твой создатель?",
    "кто такой саша?",
    "чего то ты совсем не следишь за контекстом",
    "пожалуйста, смотри",
]


@pytest.fixture(scope="module")
def turns():
    config = Config(memory=MemoryConfig(top_k=8))
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True), config, learning=False
    )
    verifier = Verifier(
        parser=dialogue.parser, graph=dialogue.graph, language="ru"
    )
    results = []
    for text in TEXTS:
        turn = dialogue.turn(text)
        verification = verifier.verify(
            turn.response,
            turn.parse.facts(),
            intent=turn.intent,
        )
        results.append((turn, verification))
    return results


def test_every_reply_is_allowed(turns):
    blocked = [
        (index, turn.user_text, turn.response, verification.message)
        for index, (turn, verification) in enumerate(turns, start=1)
        if not verification.allowed
    ]
    assert blocked == []


def test_invitation_to_talk_is_small_talk(turns):
    turn = turns[6][0]
    assert turn.intent == "small_talk"
    assert "поговорим" in turn.response.lower()


def test_name_is_remembered_and_used(turns):
    name_facts = [
        statement
        for statement in turns[9][0].parse.facts()
        if statement.label == "имя"
    ]
    assert name_facts
    assert name_facts[0].object.lemma == "саша"
    assert turns[22][0].intent == "answer_identity"
    assert turns[22][0].response == "Ты — Саша."


def test_creator_claim_is_fact_not_empathy(turns):
    turn = turns[10][0]
    assert turn.intent == "запомнить_факт"
    assert any(
        statement.label == "создатель"
        for statement in turn.parse.facts()
    )
    # Дальше пользователь спрашивает о своей же роли — Гриша честно
    # подтверждает, что это уже говорилось.
    for index in (11, 20, 21):
        reply = turns[index][0]
        assert reply.intent == "confirm_creator"
        assert "создатель" in reply.response.lower()
        assert "говорил" in reply.response.lower() or "сказал" in (
            reply.response.lower()
        )


def test_bioshock_is_not_lemmatized_into_biotok(turns):
    for index in (3, 4, 16):
        response = turns[index][0].response.lower()
        assert "биоток" not in response


def test_unknown_ingest_produces_honest_understanding(turns):
    turn = turns[2][0]
    assert turn.intent == "check_understanding"
    assert "всё понятно" not in turn.response.lower()
    assert "не всё" in turn.response.lower() or "не разобрал" in (
        turn.response.lower()
    )
    # «Что конкретно тебе не понятно?» тоже не должен врать.
    explain = turns[16][0]
    assert explain.intent == "объяснить_непонимание"
    assert "всё понятно" not in explain.response.lower()
    assert "биошок" in explain.response.lower()


def test_definition_with_comma_is_is_a(turns):
    turn = turns[14][0]
    facts = [
        statement
        for statement in turn.parse.facts()
        if statement.relation.value == "is_a"
    ]
    assert facts
    assert (facts[0].subject.lemma, facts[0].object.lemma) == (
        "создатель",
        "человек",
    )
    assert "случай" not in turn.response.lower()


def test_possession_identity_is_acknowledged(turns):
    turn = turns[15][0]
    assert "создатель" in turn.response.lower()
    assert "гриш" in turn.response.lower()


def test_meta_talk_stays_dialogue(turns):
    assert turns[5][0].intent == "dialogue_meta"
    assert turns[23][0].intent == "dialogue_meta"
    assert turns[17][0].intent == "dialogue_meta"
