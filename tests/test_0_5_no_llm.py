"""Блок 0.5 (P4): grep-критерий удаления внешних генеративных backend-ов."""

from __future__ import annotations

import importlib
import re
from pathlib import Path

import pytest

from griga.config import Config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.speech.construction_nodes import CONSTRUCTION_METADATA_KEYS
from griga.storage.memory import MemoryStorage

ROOT = Path(__file__).resolve().parents[1]
_TARGETS = (
    "griga",
    "scripts",
    "interfaces",
    "tests",
    "config.toml",
    "requirements.txt",
    "pyproject.toml",
)
# Токены собираются из частей, чтобы сам тест не попадал под свой скан.
_GEN = "l" + "lm"
_TOKENS = (
    _GEN,
    "sty" + "list",
    "olla" + "ma",
    "sai" + "ga",
    "qw" + "en",
    "model_" + "router",
    "сай" + "га",
    "лл" + "м",
    "сти" + "лист",
    "модельный " + "роутер",
    "языковая " + "модель",
)
_PATTERN = re.compile(
    "|".join(re.escape(token) for token in _TOKENS), re.IGNORECASE
)
_SKIP_DIRS = {"__pycache__", ".pytest_cache", "logs"}
_ALLOWED_FILES = {
    Path("griga/perception/parser.py"),
    Path("griga/speech/verifier.py"),
    Path("tests/test_0_5_generated_source.py"),
}
_MAX_WHITELIST_LINES = 6


def _iter_files() -> list[Path]:
    files: list[Path] = []
    for target in _TARGETS:
        path = ROOT / target
        if path.is_file():
            files.append(path)
            continue
        if not path.exists():
            continue
        for item in sorted(path.rglob("*")):
            if not item.is_file():
                continue
            if any(part in _SKIP_DIRS for part in item.parts):
                continue
            if item.suffix not in {".py", ".toml", ".txt", ".ps1", ".md"}:
                if item.name != "config.toml":
                    continue
            files.append(item)
    return files


def _is_whitelisted(relative: Path, line: str) -> bool:
    if relative not in _ALLOWED_FILES:
        return False
    stripped = line.strip()
    if relative == Path("griga/perception/parser.py"):
        return stripped == f'if source == "{_GEN}":'
    if relative == Path("griga/speech/verifier.py"):
        return f'self.parser.parse(text, source="{_GEN}")' in stripped
    if relative == Path("tests/test_0_5_generated_source.py"):
        return f'parser.parse(text, source="{_GEN}")' in stripped
    return False


def test_grep_criterion_zero_matches_outside_whitelist():
    matches: list[tuple[str, int, str]] = []
    whitelisted = 0
    for path in _iter_files():
        relative = path.relative_to(ROOT)
        try:
            raw = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raw = path.read_text(encoding="utf-8", errors="replace")
        for number, line in enumerate(raw.splitlines(), start=1):
            if not _PATTERN.search(line):
                continue
            if _is_whitelisted(relative, line):
                whitelisted += 1
                continue
            matches.append((str(relative).replace("\\", "/"), number, line.strip()))
    assert matches == [], matches
    assert whitelisted <= _MAX_WHITELIST_LINES


def test_removed_module_is_not_importable():
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("griga.speech." + "sty" + "list")


def test_no_http_client_dependency_and_clean_requirements():
    for path in (ROOT / "griga").rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        assert "import " + "reque" + "sts" not in source
        assert "from " + "reque" + "sts" not in source
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    lowered = requirements.lower()
    assert ("reque" + "sts") not in lowered
    assert ("olla" + "ma") not in lowered


def test_config_has_only_realizer_backend_section():
    raw = (ROOT / "config.toml").read_text(encoding="utf-8")
    assert "[generator]" in raw
    assert 'backend = "realizer"' in raw
    assert ("[" + _GEN + "]") not in raw
    cfg = Config()
    assert cfg.generator.backend == "realizer"


def test_dialogue_has_no_removed_fields_and_works_without_network():
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True), Config(), learning=False
    )
    for name in (
        "sty" + "list",
        "use_" + _GEN + "_sty" + "list",
        "last_" + _GEN + "_text",
        "last_" + _GEN + "_verification",
    ):
        assert not hasattr(dialogue, name)
    turn = dialogue.turn("трава — это растение")
    assert turn.plan is not None
    assert turn.plan.backend == "realizer"
    assert set(turn.plan.epistemic_counts) == {"know", "suppose", "unknown"}


def test_bank_meta_still_uses_realizer_pipeline():
    source = (ROOT / "griga" / "speech" / "realizer.py").read_text(
        encoding="utf-8"
    ).lower()
    for token in (
        "sty" + "list",
        "olla" + "ma",
        "sai" + "ga",
        "qw" + "en",
        "reque" + "sts",
    ):
        assert token not in source
    assert CONSTRUCTION_METADATA_KEYS
