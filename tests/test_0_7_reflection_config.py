"""Блок 0.7 (P1): конфиг [reflection] и ReflectionConfig."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from griga.config import (
    Config,
    ReflectionConfig,
    SessionConfig,
    TracingConfig,
    _KNOWN_SECTIONS,
    load_config,
)

ROOT = Path(__file__).resolve().parents[1]

DEFAULTS = ReflectionConfig(
    enabled=True,
    max_open_gestalts=200,
    itch_tension_weight=1.0,
    itch_occurrence_weight=0.5,
    itch_age_weight=0.1,
    itch_age_cap_hours=168.0,
    priority_threshold=1.0,
    dream_enabled=True,
    dream_min_open_gestalts=1,
    dream_supported_boost=1.05,
    dream_contradiction_penalty=0.95,
    dream_min_supported_mentions=2,
    dream_max_ops=50,
    background_enabled=True,
    background_min_itch=1.0,
    general_enabled=True,
)


def test_defaults_and_known_section():
    assert Config().reflection == DEFAULTS
    assert "reflection" in _KNOWN_SECTIONS
    assert load_config().reflection == DEFAULTS


def test_config_toml_has_reflection_section_and_keeps_old_sections():
    raw = (ROOT / "config.toml").read_text(encoding="utf-8")
    assert "[reflection]" in raw
    assert "# Блок 0.7" in raw
    assert "enabled = true" in raw
    assert "max_open_gestalts = 200" in raw
    assert "priority_threshold = 1.0" in raw
    loaded = load_config()
    assert loaded.tracing == TracingConfig(
        enabled=True, max_trace_claims=8, retention_days=7
    )
    assert loaded.sessions == SessionConfig(
        idle_threshold_seconds=1800.0,
        idle_check_interval_seconds=60.0,
        default_slots_limit=4,
        default_disk_limit_mb=512.0,
        global_slots_limit=16,
        global_disk_limit_mb=4096.0,
    )
    assert loaded.reflection == DEFAULTS


def test_custom_reflection_section(tmp_path):
    path = tmp_path / "custom.toml"
    path.write_text(
        "[reflection]\n"
        "enabled = false\n"
        "max_open_gestalts = 7\n"
        "itch_tension_weight = 2.0\n"
        "itch_occurrence_weight = 0.25\n"
        "itch_age_weight = 0.05\n"
        "itch_age_cap_hours = 24.0\n"
        "priority_threshold = 3.5\n"
        "dream_enabled = false\n"
        "dream_min_open_gestalts = 2\n"
        "dream_supported_boost = 1.2\n"
        "dream_contradiction_penalty = 0.8\n"
        "dream_min_supported_mentions = 3\n"
        "dream_max_ops = 10\n"
        "background_enabled = false\n"
        "background_min_itch = 2.0\n"
        "general_enabled = false\n",
        encoding="utf-8",
    )
    cfg = load_config(path)
    assert cfg.reflection == ReflectionConfig(
        enabled=False,
        max_open_gestalts=7,
        itch_tension_weight=2.0,
        itch_occurrence_weight=0.25,
        itch_age_weight=0.05,
        itch_age_cap_hours=24.0,
        priority_threshold=3.5,
        dream_enabled=False,
        dream_min_open_gestalts=2,
        dream_supported_boost=1.2,
        dream_contradiction_penalty=0.8,
        dream_min_supported_mentions=3,
        dream_max_ops=10,
        background_enabled=False,
        background_min_itch=2.0,
        general_enabled=False,
    )


def test_old_config_without_reflection_gets_defaults(tmp_path):
    path = tmp_path / "old.toml"
    path.write_text(
        "[generation]\nmax_attempts = 3\n"
        "[tracing]\nretention_days = 7\n",
        encoding="utf-8",
    )
    cfg = load_config(path)
    assert cfg.reflection == DEFAULTS
    assert cfg.tracing == TracingConfig(
        enabled=True, max_trace_claims=8, retention_days=7
    )


@pytest.mark.parametrize(
    "body, match",
    [
        ("[reflection]\nmax_open_gestalts = 0\n", "max_open_gestalts"),
        ("[reflection]\npriority_threshold = -1\n", "priority_threshold"),
        ("[reflection]\ndream_supported_boost = 0\n", "dream_supported_boost"),
        (
            "[reflection]\ndream_contradiction_penalty = 0\n",
            "dream_contradiction_penalty",
        ),
        (
            "[reflection]\ndream_contradiction_penalty = 1.1\n",
            "dream_contradiction_penalty",
        ),
        ("[reflection]\nitch_tension_weight = -0.1\n", "itch_tension_weight"),
        ("[reflection]\nitch_age_cap_hours = -1\n", "itch_age_cap_hours"),
        ("[reflection]\ndream_min_open_gestalts = 0\n", "dream_min_open_gestalts"),
        (
            "[reflection]\ndream_min_supported_mentions = 0\n",
            "dream_min_supported_mentions",
        ),
        ("[reflection]\ndream_max_ops = 0\n", "dream_max_ops"),
        ("[reflection]\nbackground_min_itch = -1\n", "background_min_itch"),
        ("[reflection]\nmax_open_gestalts = true\n", "integer"),
        ("[reflection]\ndream_max_ops = false\n", "integer"),
        ("[reflection]\nenabled = \"false\"\n", "boolean"),
        ("[reflection]\ndream_enabled = \"true\"\n", "boolean"),
        ("[reflection]\nbackground_enabled = 1\n", "boolean"),
        ("[reflection]\ngeneral_enabled = 0\n", "boolean"),
        ("[reflection]\npriority_threshold = \"1.0\"\n", "number"),
    ],
)
def test_invalid_reflection_values_raise(tmp_path, body, match):
    path = tmp_path / "bad.toml"
    path.write_text(body, encoding="utf-8")
    with pytest.raises(ValueError, match=match):
        load_config(path)


def test_reflection_config_is_frozen():
    cfg = ReflectionConfig()
    with pytest.raises(FrozenInstanceError):
        cfg.max_open_gestalts = 1  # type: ignore[misc]
