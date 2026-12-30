"""Блок 0.3: тесты секции [sessions] и SessionConfig."""

from __future__ import annotations

from pathlib import Path

import pytest

from griga.config import Config, SessionConfig, load_config


def test_session_config_defaults():
    cfg = SessionConfig()
    assert cfg.idle_threshold_seconds == 1800.0
    assert cfg.idle_check_interval_seconds == 60.0
    assert cfg.default_slots_limit == 4
    assert cfg.default_disk_limit_mb == 512.0
    assert cfg.global_slots_limit == 16
    assert cfg.global_disk_limit_mb == 4096.0
    assert Config().sessions == cfg


def test_missing_sessions_section_keeps_defaults(tmp_path: Path):
    path = tmp_path / "config.toml"
    path.write_text("[activation]\ndecay = 0.9\n", encoding="utf-8")
    cfg = load_config(path)
    assert cfg.sessions == SessionConfig()


def test_working_config_toml_loads_sessions():
    cfg = load_config()
    assert cfg.sessions == SessionConfig()


def _write(tmp_path: Path, section: str) -> Path:
    path = tmp_path / "config.toml"
    path.write_text(section, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "values, message",
    [
        ("idle_threshold_seconds = 0.0", "idle_threshold_seconds"),
        ("idle_check_interval_seconds = -1.0", "idle_check_interval_seconds"),
        ("default_slots_limit = 0", "default_slots_limit"),
        ("default_disk_limit_mb = 0.0", "default_disk_limit_mb"),
        (
            "default_slots_limit = 8\nglobal_slots_limit = 4",
            "global_slots_limit",
        ),
        (
            "default_disk_limit_mb = 1024.0\nglobal_disk_limit_mb = 512.0",
            "global_disk_limit_mb",
        ),
    ],
)
def test_invalid_sessions_values_rejected(tmp_path: Path, values: str, message: str):
    path = _write(tmp_path, f"[sessions]\n{values}\n")
    with pytest.raises(ValueError, match=message):
        load_config(path)


def test_custom_sessions_values_parsed(tmp_path: Path):
    path = _write(
        tmp_path,
        "[sessions]\n"
        "idle_threshold_seconds = 60.0\n"
        "idle_check_interval_seconds = 5.0\n"
        "default_slots_limit = 2\n"
        "default_disk_limit_mb = 100.0\n"
        "global_slots_limit = 4\n"
        "global_disk_limit_mb = 200.0\n",
    )
    cfg = load_config(path)
    assert cfg.sessions == SessionConfig(
        idle_threshold_seconds=60.0,
        idle_check_interval_seconds=5.0,
        default_slots_limit=2,
        default_disk_limit_mb=100.0,
        global_slots_limit=4,
        global_disk_limit_mb=200.0,
    )
