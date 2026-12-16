"""M47.7: `CAUSES` из «из-за того, что» (DEBT-315, ADR-047)."""

import pytest

from griga.config import Config
from griga.graph.relations import RelationType
from griga.perception.deep_parser import DeepParser


@pytest.fixture(scope="module")
def deep_parser():
    return DeepParser(Config())


def _causes(result):
    return [
        statement
        for statement in result.statements
        if statement.relation is RelationType.CAUSES
    ]


def test_causes_from_iz_za_togo_chto(deep_parser):
    """Причина — глагол в придаточном, а не служебное «то»."""
    result = deep_parser.parse_deep(
        "Я устал из-за того, что мало отдыхал.", source="user"
    )
    causes = _causes(result)

    assert causes, [s for s in result.statements]
    assert [
        (s.subject.lemma, s.object.lemma) for s in causes
    ] == [("отдыхать", "устать")]


def test_causes_from_iz_za_togo_chto_real_example(deep_parser):
    """Реальный пример из ADR-047: «Я устал из-за того, что плохо спал»."""
    result = deep_parser.parse_deep(
        "Я устал из-за того, что плохо спал.", source="user"
    )
    causes = _causes(result)

    assert causes, [s for s in result.statements]
    cause = causes[0]
    assert cause.relation is RelationType.CAUSES
    assert cause.subject.lemma != "то"
    assert cause.subject.features.get("action_form") == "спал"
    assert cause.object.lemma == "устать"


def test_iz_za_togo_chto_with_subject(deep_parser):
    result = deep_parser.parse_deep(
        "Из-за того, что пошёл дождь, мы остались дома.", source="user"
    )
    causes = _causes(result)

    assert causes
    assert all(c.subject.lemma != "то" for c in causes)
    assert any(c.object.lemma == "остаться" for c in causes)


def test_causes_from_potomu_chto_still_works(deep_parser):
    """Контроль: «потому что» не задет точечным фиксом."""
    result = deep_parser.parse_deep(
        "Я устал, потому что мало отдыхал.", source="user"
    )
    causes = _causes(result)

    assert [(s.subject.lemma, s.object.lemma) for s in causes] == [
        ("отдыхать", "устать")
    ]
