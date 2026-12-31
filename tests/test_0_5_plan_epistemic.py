"""Блок 0.5 (P1–P2): план ответа и epistemic status."""

from __future__ import annotations

import uuid
from dataclasses import FrozenInstanceError

import pytest

from griga.config import EpistemicConfig, load_config
from griga.graph.relations import RelationType
from griga.speech.plan import (
    PLAN_SCHEMA,
    EpistemicStatus,
    PlanClaim,
    ResponsePlan,
)
from griga.speech.realizer import epistemic_for


def _cfg(know=0.7, suppose=0.3):
    return EpistemicConfig(know_threshold=know, suppose_threshold=suppose)


def test_plan_schema_and_epistemic_values():
    assert PLAN_SCHEMA == "griga.response_plan.v1"
    assert [item.value for item in EpistemicStatus] == [
        "know",
        "suppose",
        "unknown",
    ]


def test_plan_claim_to_statement():
    claim = PlanClaim(
        subject="трава",
        relation="is_a",
        object="растение",
        label="это",
        epistemic=EpistemicStatus.KNOW,
        status="asserted",
        confidence=0.8,
    )
    statement = claim.to_statement()
    assert statement.subject.lemma == "трава"
    assert statement.relation is RelationType.IS_A
    assert statement.object.lemma == "растение"
    assert statement.label == "это"
    assert statement.metadata["status"] == "asserted"
    assert len(claim.to_dict()["source_node_ids"]) == 0


def test_allowed_statements_excludes_unknown_relation_and_dropped():
    edge_id = uuid.uuid4()
    know = PlanClaim(
        subject="трава",
        relation="is_a",
        object="растение",
        epistemic=EpistemicStatus.KNOW,
        status="asserted",
        source_edge_id=edge_id,
    )
    suppose = PlanClaim(
        subject="трава",
        relation="has_property",
        object="зеленый",
        epistemic=EpistemicStatus.SUPPOSE,
        status="asserted",
    )
    unknown = PlanClaim(
        subject="луна",
        relation="is_a",
        object="сыр",
        epistemic=EpistemicStatus.UNKNOWN,
        status="asserted",
    )
    dash = PlanClaim(
        subject="bioshock",
        relation="—",
        object="",
        label="незнание",
        epistemic=EpistemicStatus.KNOW,
    )
    dropped = PlanClaim(
        subject="вода",
        relation="is_a",
        object="мокрое",
        epistemic=EpistemicStatus.KNOW,
        status="asserted",
        dropped_by_verifier=True,
    )
    plan = ResponsePlan(claims=(know, suppose, unknown, dash, dropped))
    allowed = plan.allowed_statements()
    assert {item.object.lemma for item in allowed} == {"растение", "зеленый"}
    assert plan.epistemic_counts == {
        "know": 3,
        "suppose": 1,
        "unknown": 1,
    }
    assert plan.in_text_count == 5
    assert plan.dropped_count == 1
    assert plan.with_text("x").text == "x"
    assert plan.with_claims([know]).claims == (know,)


def test_plan_is_frozen():
    plan = ResponsePlan(text="x")
    with pytest.raises(FrozenInstanceError):
        plan.text = "y"  # type: ignore[misc]
    claim = PlanClaim(subject="a", relation="—", object="")
    with pytest.raises(FrozenInstanceError):
        claim.subject = "b"  # type: ignore[misc]


def test_plan_to_log_payload_privacy():
    claim = PlanClaim(
        subject="секретноеимя",
        relation="is_a",
        object="секретныйобъект",
        epistemic=EpistemicStatus.KNOW,
        status="asserted",
    )
    plan = ResponsePlan(
        intent="ответить_прямо",
        construction_id="answer_is_a",
        text="Секретноеимя — это секретныйобъект.",
        claims=(claim,),
        tone="радость",
        effort=2,
    )
    payload = plan.to_log_payload(include_text=False)
    assert payload["schema"] == PLAN_SCHEMA
    assert payload["claims_count"] == 1
    assert payload["epistemic_counts"] == {"know": 1, "suppose": 0, "unknown": 0}
    assert "text" not in payload
    assert "claims" not in payload
    serialized = str(payload)
    assert "секретноеимя" not in serialized
    assert "секретныйобъект" not in serialized
    full = plan.to_log_payload(include_text=True)
    assert full["text"] == plan.text
    assert full["claims"][0]["subject"] == "секретноеимя"
    assert full["claims"][0]["epistemic"] == "know"


@pytest.mark.parametrize(
    "kwargs, expected",
    [
        (
            dict(status="confirmed", origin="user", confidence=0.5, source=None),
            EpistemicStatus.KNOW,
        ),
        (
            dict(status="confirmed", origin="user", confidence=0.1, source=None),
            EpistemicStatus.UNKNOWN,
        ),
        (
            dict(status="asserted", origin="system", confidence=0.5, source=None),
            EpistemicStatus.KNOW,
        ),
        (
            dict(status="asserted", origin="promoted", confidence=0.5, source=None),
            EpistemicStatus.KNOW,
        ),
        (
            dict(status="asserted", origin="user", confidence=0.8, source=None),
            EpistemicStatus.KNOW,
        ),
        (
            dict(status="asserted", origin="user", confidence=0.5, source=None),
            EpistemicStatus.SUPPOSE,
        ),
        (
            dict(status="asserted", origin="user", confidence=0.2, source=None),
            EpistemicStatus.UNKNOWN,
        ),
        (
            dict(status="asserted", origin="inferred", confidence=0.9, source=None),
            EpistemicStatus.SUPPOSE,
        ),
        (
            dict(
                status="asserted",
                origin="user",
                confidence=0.9,
                source="l" + "lm",
            ),
            EpistemicStatus.SUPPOSE,
        ),
    ],
)
def test_epistemic_rule_table(kwargs, expected):
    assert epistemic_for(cfg=_cfg(), **kwargs) is expected


def test_epistemic_without_edge_is_unknown():
    assert (
        epistemic_for(
            status="asserted",
            origin="user",
            confidence=0.9,
            source=None,
            cfg=_cfg(),
            has_edge=False,
        )
        is EpistemicStatus.UNKNOWN
    )


def test_epistemic_thresholds_change_result():
    assert (
        epistemic_for(
            status="asserted",
            origin="user",
            confidence=0.8,
            source=None,
            cfg=_cfg(know=0.7, suppose=0.3),
        )
        is EpistemicStatus.KNOW
    )
    assert (
        epistemic_for(
            status="asserted",
            origin="user",
            confidence=0.8,
            source=None,
            cfg=_cfg(know=0.9, suppose=0.4),
        )
        is EpistemicStatus.SUPPOSE
    )
    assert (
        epistemic_for(
            status="asserted",
            origin="user",
            confidence=0.35,
            source=None,
            cfg=_cfg(know=0.9, suppose=0.4),
        )
        is EpistemicStatus.UNKNOWN
    )


def test_epistemic_config_defaults_and_validation(tmp_path):
    default_cfg = load_config()
    assert default_cfg.epistemic.know_threshold == 0.7
    assert default_cfg.epistemic.suppose_threshold == 0.3

    old = tmp_path / "old.toml"
    old.write_text("[generation]\nmax_attempts = 3\n", encoding="utf-8")
    loaded = load_config(old)
    assert loaded.epistemic == EpistemicConfig(0.7, 0.3)

    bad = tmp_path / "bad.toml"
    bad.write_text(
        "[epistemic]\nknow_threshold = 0.2\nsuppose_threshold = 0.8\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_config(bad)

    bad_range = tmp_path / "bad_range.toml"
    bad_range.write_text(
        "[epistemic]\nknow_threshold = 1.5\nsuppose_threshold = 0.2\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_config(bad_range)

    custom = tmp_path / "custom.toml"
    custom.write_text(
        "[epistemic]\nknow_threshold = 0.9\nsuppose_threshold = 0.4\n",
        encoding="utf-8",
    )
    loaded_custom = load_config(custom)
    assert loaded_custom.epistemic.know_threshold == 0.9
    assert loaded_custom.epistemic.suppose_threshold == 0.4
