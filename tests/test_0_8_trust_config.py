"""Блок 0.8: конфиг [trust] (initial_*) и совместимость с 0.2."""

from __future__ import annotations

from pathlib import Path

import pytest

from griga.config import Config, PromotionConfig, TrustPolicy, load_config

ROOT = Path(__file__).resolve().parent.parent


def test_trust_policy_initial_defaults():
    policy = TrustPolicy()
    assert policy.trust_threshold == 0.7
    assert policy.min_distinct_owners == 2
    assert policy.distinct_owner_weight == 0.5
    assert policy.conflict_penalty == 0.5
    assert policy.initial_system == 1.0
    assert policy.initial_user == 0.5
    assert policy.initial_legacy == 0.5
    assert policy.initial_promoted == 0.8
    assert policy.initial_inferred == 0.5


def test_config_toml_reads_initial_values_and_promotion_unchanged():
    cfg = load_config()
    assert cfg.trust.initial_system == 1.0
    assert cfg.trust.initial_user == 0.5
    assert cfg.trust.initial_legacy == 0.5
    assert cfg.trust.initial_promoted == 0.8
    assert cfg.trust.initial_inferred == 0.5
    assert cfg.promotion.auto_promote is True
    assert cfg.promotion.require_manual_confirm is False
    assert cfg.promotion.system_sources == (
        "self_model",
        "azbuka",
        "synonyms",
        "seed",
    )


def test_old_config_without_initial_keys_uses_defaults(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(
        "[trust]\ntrust_threshold = 0.7\nmin_distinct_owners = 2\n",
        encoding="utf-8",
    )
    cfg = load_config(path)
    assert cfg.trust.initial_system == 1.0
    assert cfg.trust.initial_user == 0.5
    assert cfg.trust.initial_legacy == 0.5
    assert cfg.trust.initial_promoted == 0.8
    assert cfg.trust.initial_inferred == 0.5
    assert cfg.promotion.auto_promote is True


def test_config_reads_custom_initial_values(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(
        "[trust]\ninitial_user = 0.6\ninitial_inferred = 0.4\n"
        "[promotion]\nauto_promote = false\n",
        encoding="utf-8",
    )
    cfg = load_config(path)
    assert cfg.trust.initial_user == 0.6
    assert cfg.trust.initial_inferred == 0.4
    assert cfg.trust.initial_system == 1.0
    assert cfg.promotion.auto_promote is False


@pytest.mark.parametrize(
    "field",
    [
        "initial_system",
        "initial_user",
        "initial_legacy",
        "initial_promoted",
        "initial_inferred",
    ],
)
@pytest.mark.parametrize("value", [-0.01, 1.01, float("nan")])
def test_initial_values_validation(field, value):
    with pytest.raises(ValueError):
        TrustPolicy(**{field: value})


def test_existing_trust_validation_preserved():
    with pytest.raises(ValueError):
        TrustPolicy(min_distinct_owners=1)
    with pytest.raises(ValueError):
        TrustPolicy(trust_threshold=1.5)
    with pytest.raises(ValueError):
        TrustPolicy(distinct_owner_weight=0.0)
    with pytest.raises(ValueError):
        TrustPolicy(conflict_penalty=1.5)


def test_promotion_config_defaults_unchanged():
    promotion = PromotionConfig()
    assert promotion.auto_promote is True
    assert promotion.require_manual_confirm is False
    assert promotion.system_sources == (
        "self_model",
        "azbuka",
        "synonyms",
        "seed",
    )


def test_config_toml_has_initial_keys():
    raw = (ROOT / "config.toml").read_text(encoding="utf-8")
    for key in (
        "initial_system = 1.0",
        "initial_user = 0.5",
        "initial_legacy = 0.5",
        "initial_promoted = 0.8",
        "initial_inferred = 0.5",
    ):
        assert key in raw
