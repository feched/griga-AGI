"""M33: правило владения в DeepParser.

Проверяем «У Марса есть спутники», «Марс имеет спутников» и имена-
приложения («Фобос и Деймос»). Разбор идёт через настоящий UDPipe,
как и остальные тесты DeepParser.
"""

import pytest

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser, apply_parse
from griga.perception.deep_parser import DeepParser


class MemoryStorage:
    """Мини-хранилище графа для тестов без PostgreSQL."""

    def __init__(self):
        self.nodes = {}
        self.edges = {}

    def load_all_nodes(self, owner_id=None, *, include_global=True):
        return list(self.nodes.values())

    def load_all_edges(self, owner_id=None, *, include_global=True):
        return list(self.edges.values())

    def save_node(self, node):
        self.nodes[node.id] = node
        return node.id

    def save_edge(self, edge):
        self.edges[edge.id] = edge
        return edge.id


@pytest.fixture(scope="module")
def parser():
    return DeepParser(Config())


def possession(parser, text):
    return [
        statement
        for statement in parser.parse_deep(text).statements
        if statement.metadata.get("rule") == "possession"
    ]


def test_u_marsa_est_sputniki(parser):
    facts = possession(parser, "У Марса есть спутники.")

    assert len(facts) == 1, facts
    fact = facts[0]
    assert fact.subject.lemma == "спутник"
    assert fact.object.lemma == "марс"
    assert fact.relation is RelationType.RELATED_TO
    assert fact.label == "есть_у"


def test_est_rabotaet_dlya_lyuboy_sushchnosti(parser):
    facts = possession(parser, "У кота есть хвост.")

    assert len(facts) == 1, facts
    assert facts[0].subject.lemma == "хвост"
    assert facts[0].object.lemma == "кот"


def test_imeet_daet_fakt_vladeniya(parser):
    facts = possession(
        parser,
        "Марс имеет два маленьких спутника, которые называются "
        "Фобос и Деймос.",
    )

    assert any(
        fact.subject.lemma == "спутник" and fact.object.lemma == "марс"
        for fact in facts
    ), facts


def test_imenovannye_sputniki_stanovyatsya_uzlami(parser):
    result = parser.parse_deep(
        "Марс имеет два маленьких спутника, которые называются "
        "Фобос и Деймос."
    )
    instances = {
        statement.subject.lemma
        for statement in result.statements
        if statement.metadata.get("rule") == "possession_instance"
        and statement.relation is RelationType.IS_A
        and statement.object.lemma == "спутник"
    }

    assert instances == {"фобос", "деймос"}, result.statements
    # Ошибочное обратное определение «спутник — это Фобос» не остаётся.
    assert not any(
        statement.relation is RelationType.IS_A
        and statement.subject.lemma == "спутник"
        and statement.object.lemma in {"фобос", "деймос"}
        for statement in result.statements
    )


def test_appozitsiya_fobos_i_deimos(parser):
    result = parser.parse_deep("У Марса есть спутники Фобос и Деймос.")

    assert {
        statement.subject.lemma
        for statement in result.statements
        if statement.metadata.get("rule") == "possession_instance"
    } == {"фобос", "деймос"}
    assert not any(
        mention.lemma in {"фобосой", "демос"} for mention in result.nodes
    )


def test_imeet_fobos_i_deimos_bez_lozhnogo_is_a(parser):
    facts = possession(parser, "Марс имеет Фобос и Деймос.")

    assert {(fact.subject.lemma, fact.object.lemma) for fact in facts} == {
        ("фобос", "марс"),
        ("деймос", "марс"),
    }
    assert not any(
        statement.relation is RelationType.IS_A
        and statement.subject.lemma == "деймос"
        and statement.object.lemma == "фобос"
        for statement in parser.parse_deep(
            "Марс имеет Фобос и Деймос."
        ).statements
    )


def test_possessivnoe_mestoimenie_beret_temu_predydushchego(parser):
    result = parser.parse_deep(
        "Марс — это планета. У него есть спутники Фобос и Деймос."
    )

    assert any(
        statement.subject.lemma == "спутник"
        and statement.object.lemma == "марс"
        and statement.metadata.get("rule") == "possession"
        for statement in result.statements
    ), result.statements


def test_vladenie_popadaet_v_obshchiy_graf(parser):
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)

    apply_parse(
        parser.parse_deep(
            "У Марса есть спутники Фобос и Деймос. "
            "Марс имеет атмосферу."
        ),
        graph,
    )

    mars = graph.find_node("марс")
    satellite = graph.find_node("спутник")
    phobos = graph.find_node("фобос")
    deimos = graph.find_node("деймос")

    assert mars is not None
    assert satellite is not None
    assert phobos is not None
    assert deimos is not None
    assert graph.find_edge(satellite.id, mars.id, RelationType.RELATED_TO)
    assert graph.find_edge(phobos.id, satellite.id, RelationType.IS_A)
    assert graph.find_edge(deimos.id, satellite.id, RelationType.IS_A)


def test_kakie_sputniki_otvechaet_imenami(parser):
    """Символьный ответ перечисляет имена, а не свойство «маленькие» (M33)."""
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    dialogue = Dialogue(
        graph,
        Config(),
        parser=PerceptionParser(Config()),
        deep_parser=parser,
        
    )
    dialogue.turn(
        "Марс имеет два маленьких спутника, которые называются "
        "Фобос и Деймос. У Марса есть атмосфера, но она очень разрежена."
    )

    turn = dialogue.turn("Какие спутники у Марса?")

    assert "Фобос" in turn.response, turn.response
    assert "Деймос" in turn.response, turn.response


def test_live_text_iz_chata_uhodit_v_ingest(parser):
    """Точный текст из M33: две фразы без вопроса — это материал (M33)."""
    text = (
        "Марс имеет два маленьких спутника, которые называются "
        "Фобос и Деймос. У Марса есть атмосфера, но она очень разрежена."
    )
    graph = KnowledgeGraph(MemoryStorage(), system_context=True)
    dialogue = Dialogue(
        graph,
        Config(),
        parser=PerceptionParser(Config()),
        deep_parser=parser,
        
    )

    turn = dialogue.turn(text)

    assert turn.mode == "ingest"
    assert "Главная тема: Марс" in turn.response
    assert graph.find_node("фобос") is not None
    assert graph.find_node("деймос") is not None
