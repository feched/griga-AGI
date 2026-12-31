"""BUG-014: `related_to` больше не catch-all для глагольно-предложных связей.

Типовые конструкции получают онтологический вид в ``metadata["kind"]`` и
``metadata["weak"] = False``; нераспознанные остаются ``RELATED_TO``, но
помечаются ``metadata["weak"] = True`` — по этому признаку BUG-012
исключает их из контекста ответа и из зародышей активации.

Перечисление ``RelationType`` не меняется: схема хранения и старые тесты
продолжают видеть ``RELATED_TO``.
"""

from pathlib import Path

import pytest

from griga.config import Config, PerceptionConfig
from griga.graph.relations import RelationType
from griga.perception import PerceptionParser
from griga.perception.deep_parser import DeepParser

PARSER_PATH = (
    Path(__file__).resolve().parent.parent
    / "griga"
    / "perception"
    / "parser.py"
)


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser(Config())


@pytest.fixture(scope="module")
def heuristic_parser():
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False))
    )


@pytest.fixture(scope="module")
def deep_parser():
    return DeepParser(Config())


def test_hodili_v_magazin_ontology_relation(parser):
    result = parser.parse("ходили в магазин")
    statement = result.find_statement(
        "пользователь", RelationType.RELATED_TO, "магазин"
    )

    assert statement is not None
    # Совместимость со схемой: тип остаётся RELATED_TO...
    assert statement.relation is RelationType.RELATED_TO
    # ...но это уже не catch-all: вид связи из онтологии и не weak.
    assert statement.label == "ходить_в"
    assert statement.metadata["kind"] == "ходить_в"
    assert statement.metadata["weak"] is False
    assert statement.is_weak is False


def test_priehal_v_pyatnicu_ontology_relation(parser):
    result = parser.parse("приехал в пятницу")
    statement = result.find_statement(
        "пользователь", RelationType.RELATED_TO, "пятница"
    )

    assert statement is not None
    assert statement.metadata["kind"] == "приехать_в"
    assert statement.metadata["weak"] is False
    assert statement.is_weak is False


def test_u_menya_est_kvartira_imeet(parser, deep_parser):
    result = parser.parse("у меня есть квартира")
    statement = result.find_statement(
        "квартира", RelationType.RELATED_TO, "пользователь"
    )

    assert statement is not None
    # Метка сохранена для M33/M45, вид онтологии — «иметь».
    assert statement.label == "есть_у"
    assert statement.metadata["kind"] == "иметь"
    assert statement.metadata["weak"] is False
    assert statement.is_weak is False

    deep_result = deep_parser.parse_deep("у меня есть квартира")
    deep_statement = deep_result.find_statement(
        "квартира", RelationType.RELATED_TO, "пользователь"
    )
    assert deep_statement is not None
    assert deep_statement.metadata["kind"] == "иметь"
    assert deep_statement.metadata["weak"] is False


def test_zhivu_rabotayu_lyublyu_ontology(parser):
    cases = [
        ("я живу в городе", "город", "жить_в"),
        ("я работаю в колледже", "колледж", "работать_в"),
        ("я люблю кофе", "кофе", "любить"),
    ]
    for text, obj, kind in cases:
        result = parser.parse(text)
        statement = result.find_statement(
            "пользователь", RelationType.RELATED_TO, obj
        )
        assert statement is not None, text
        assert statement.metadata["kind"] == kind, text
        assert statement.metadata["weak"] is False, text


def test_unknown_relation_is_weak_related_to(parser):
    result = parser.parse("я скучаю по дому")
    statement = result.find_statement(
        "пользователь", RelationType.RELATED_TO, "дом"
    )

    assert statement is not None
    assert statement.relation is RelationType.RELATED_TO
    assert statement.label == "скучать_по"
    assert statement.metadata["weak"] is True
    assert statement.is_weak is True
    # Онтологический вид не выдаётся за конкретную связь.
    assert statement.metadata["kind"] != statement.label


def test_heuristic_path_marks_known_and_weak(heuristic_parser):
    known = heuristic_parser.parse("я люблю кофе").find_statement(
        "пользователь", RelationType.RELATED_TO, "кофе"
    )
    assert known is not None
    assert known.metadata["kind"] == "любить"
    assert known.metadata["weak"] is False

    weak = heuristic_parser.parse("я скучаю по дому").find_statement(
        "пользователь", RelationType.RELATED_TO, "дом"
    )
    assert weak is not None
    assert weak.metadata["weak"] is True
    assert weak.is_weak is True


def test_parser_source_does_not_hardcode_topic_nouns():
    source = PARSER_PATH.read_text(encoding="utf-8").casefold()

    for forbidden in ("магазин", "пятниц", "улей", "квартир"):
        assert forbidden not in source, forbidden
