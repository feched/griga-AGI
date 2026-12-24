import pytest

from griga.perception.parser import PerceptionParser


@pytest.fixture(scope="module")
def parser():
    return PerceptionParser()


def test_super_before_adverb_is_not_emotion(parser):
    result = parser.parse("супер подробно")

    assert result.markers.emotion is None


def test_super_before_adjective_is_not_emotion(parser):
    result = parser.parse("супер быстрый")

    assert result.markers.emotion is None


def test_bug_phrase_full_narrative(parser):
    result = parser.parse(
        "давай я расскажу тебе как прошел мой день. супер подробно"
    )

    assert result.markers.emotion is None
    assert result.markers.narrative_start is True


def test_standalone_super_keeps_joy(parser):
    result = parser.parse("Супер!")

    assert result.markers.emotion == "радость"


def test_other_emotions_unaffected(parser):
    assert parser.parse("Отлично!").markers.emotion == "радость"
    assert parser.parse("Мне грустно.").markers.emotion == "грусть"
    assert parser.parse("Я устал.").markers.emotion == "усталость"
