"""Блок 0.5 (P4): только русский MVP — банк, новые модули, relative_time."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from griga.session.relative_time import format_moment, resolve_relative
from griga.speech.constructions import DEFAULT_CONSTRUCTIONS_PATH, load_constructions
from griga.speech.language import SUPPORTED_LANGUAGES

ROOT = Path(__file__).resolve().parents[1]
_PLACEHOLDER_RE = re.compile(r"\{[A-Za-z_]+\}")
_LATIN_RE = re.compile(r"[A-Za-z]")
_CJK_RE = re.compile(r"[\u3000-\u9fff\uff00-\uffef]")
# Единственный исторический шаблон с латинской буквой X в тексте
# (вопросительная конструкция «что такое X?»), не является языковой веткой.
LATIN_TEMPLATE_EXCEPTIONS = {"clarify_definition_unclear"}


def test_constructions_json_templates_are_russian():
    raw = json.loads(
        DEFAULT_CONSTRUCTIONS_PATH.read_text(encoding="utf-8")
    )
    items = raw["constructions"] if isinstance(raw, dict) else raw
    assert len(items) == 175
    for item in items:
        template = item["template"]
        stripped = _PLACEHOLDER_RE.sub("", template)
        assert _CJK_RE.search(stripped) is None, item["id"]
        if item["id"] in LATIN_TEMPLATE_EXCEPTIONS:
            continue
        assert _LATIN_RE.search(stripped) is None, (item["id"], template)


def test_new_modules_have_no_en_zh_branches():
    for name in ("realizer.py", "construction_nodes.py"):
        source = (ROOT / "griga" / "speech" / name).read_text(
            encoding="utf-8"
        )
        assert not re.search(r"""["'](?:en|zh)["']""", source), name


def test_language_codes_preserved_for_session_contract():
    assert SUPPORTED_LANGUAGES == ("ru", "en", "zh")


def test_bank_loaded_constructions_are_russian():
    constructions = load_constructions()
    for construction in constructions:
        stripped = _PLACEHOLDER_RE.sub("", construction.template)
        if construction.id in LATIN_TEMPLATE_EXCEPTIONS:
            continue
        assert _LATIN_RE.search(stripped) is None, construction.id


def test_relative_time_is_russian_only():
    source = (
        ROOT / "griga" / "session" / "relative_time.py"
    ).read_text(encoding="utf-8")
    assert "_MONTHS_EN" not in source
    assert 'lang == "en"' not in source
    assert 'lang == "en"' not in source
    assert "January" not in source
    moment = datetime(2026, 12, 26, 21, 0, tzinfo=timezone.utc)
    now = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)
    assert format_moment(moment, now) == "26 декабря, суббота, 21:00"
    assert format_moment(moment, now, language="en") == (
        "26 декабря, суббота, 21:00"
    )
    assert resolve_relative("вчера", now).iso == "2026-12-26"
