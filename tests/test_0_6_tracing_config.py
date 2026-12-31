"""Блок 0.6 (P1): конфиг [tracing] и TracingConfig."""

from __future__ import annotations

import pytest

from griga.config import (
    Config,
    TracingConfig,
    _KNOWN_SECTIONS,
    load_config,
)


def test_defaults_and_known_section():
    assert Config().tracing == TracingConfig(
        enabled=True, max_trace_claims=8, retention_days=7
    )
    assert "tracing" in _KNOWN_SECTIONS
    loaded = load_config()
    assert loaded.tracing == TracingConfig(
        enabled=True, max_trace_claims=8, retention_days=7
    )


def test_config_toml_has_tracing_section_with_comments():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    raw = (root / "config.toml").read_text(encoding="utf-8")
    assert "[tracing]" in raw
    assert "enabled = true" in raw
    assert "max_trace_claims = 8" in raw
    assert "retention_days = 7" in raw
    assert "# Блок 0.6" in raw


def test_custom_tracing_section(tmp_path):
    path = tmp_path / "custom.toml"
    path.write_text(
        "[tracing]\n"
        "enabled = false\n"
        "max_trace_claims = 2\n"
        "retention_days = 3\n",
        encoding="utf-8",
    )
    cfg = load_config(path)
    assert cfg.tracing.enabled is False
    assert cfg.tracing.max_trace_claims == 2
    assert cfg.tracing.retention_days == 3


def test_old_config_without_tracing_gets_defaults(tmp_path):
    path = tmp_path / "old.toml"
    path.write_text("[generation]\nmax_attempts = 3\n", encoding="utf-8")
    cfg = load_config(path)
    assert cfg.tracing == TracingConfig(
        enabled=True, max_trace_claims=8, retention_days=7
    )


@pytest.mark.parametrize(
    "body, match",
    [
        ("[tracing]\nmax_trace_claims = -1\n", "max_trace_claims"),
        ("[tracing]\nretention_days = 0\n", "retention_days"),
        ("[tracing]\nmax_trace_claims = true\n", "integer"),
        ("[tracing]\nretention_days = false\n", "integer"),
        ("[tracing]\nenabled = \"false\"\n", "boolean"),
    ],
)
def test_invalid_tracing_values_raise(tmp_path, body, match):
    path = tmp_path / "bad.toml"
    path.write_text(body, encoding="utf-8")
    with pytest.raises(ValueError, match=match):
        load_config(path)


def test_tracing_config_is_frozen():
    from dataclasses import FrozenInstanceError

    cfg = TracingConfig()
    with pytest.raises(FrozenInstanceError):
        cfg.max_trace_claims = 1  # type: ignore[misc]
