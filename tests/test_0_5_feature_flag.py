"""Блок 0.5 (P4): [generator] backend = realizer — единственный допустимый."""

from __future__ import annotations

import inspect

import pytest

from griga.config import Config, GeneratorConfig, load_config
from griga.dialogue import Dialogue, TurnResult
from griga.graph.graph import KnowledgeGraph
from griga.interfaces import agent as agent_cli
from griga.interfaces import cli as cli_module
from griga.speech.plan import ResponsePlan
from griga.storage.memory import MemoryStorage

_OLD_BACKEND = "l" + "lm"


def _dialogue(config=None, **kwargs) -> Dialogue:
    cfg = config or Config()
    return Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True),
        cfg,
        learning=False,
        **kwargs,
    )


def test_default_config_backend_is_realizer():
    default = load_config()
    assert default.generator.backend == "realizer"
    assert Config().generator.backend == "realizer"


def test_generator_config_validation_and_old_config(tmp_path):
    old = tmp_path / "old.toml"
    old.write_text("[generation]\nmax_attempts = 3\n", encoding="utf-8")
    assert load_config(old).generator.backend == "realizer"

    realizer = tmp_path / "realizer.toml"
    realizer.write_text(
        '[generator]\nbackend = " Realizer "\n', encoding="utf-8"
    )
    assert load_config(realizer).generator.backend == "realizer"

    bad = tmp_path / "bad.toml"
    bad.write_text('[generator]\nbackend = "unknown"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="realizer"):
        load_config(bad)

    old_backend = tmp_path / "old_backend.toml"
    old_backend.write_text(
        f'[generator]\nbackend = "{_OLD_BACKEND}"\n', encoding="utf-8"
    )
    with pytest.raises(ValueError, match="realizer"):
        load_config(old_backend)

    old_section = tmp_path / "old_section.toml"
    old_section.write_text(
        f"[{_OLD_BACKEND}]\nvalue = 1\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="unknown section"):
        load_config(old_section)

    with pytest.raises(ValueError):
        Dialogue(
            KnowledgeGraph(MemoryStorage(), system_context=True),
            Config(),
            learning=False,
            generator_backend="unknown",
        )
    with pytest.raises(ValueError):
        Dialogue(
            KnowledgeGraph(MemoryStorage(), system_context=True),
            Config(),
            learning=False,
            generator_backend=_OLD_BACKEND,
        )


def test_dialogue_has_no_removed_attributes_and_builds_plan():
    dialogue = _dialogue()
    assert dialogue.realizer is not None
    assert dialogue.verifier is not None
    assert dialogue.generator_backend == "realizer"
    assert not hasattr(dialogue, "sty" + "list")
    assert not hasattr(
        dialogue, "use_" + _OLD_BACKEND + "_sty" + "list"
    )
    assert not hasattr(dialogue, "last_" + _OLD_BACKEND + "_text")
    assert not hasattr(dialogue, "last_" + _OLD_BACKEND + "_verification")
    turn = dialogue.turn("привет")
    assert isinstance(turn.plan, ResponsePlan)
    assert turn.plan.backend == "realizer"
    assert turn.plan.text == turn.response


def test_dialogue_turn_signature_unchanged():
    signature = inspect.signature(Dialogue.turn)
    params = list(signature.parameters.values())
    assert [item.name for item in params] == ["self", "text"]
    assert all(
        item.kind
        in {
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            inspect.Parameter.KEYWORD_ONLY,
        }
        for item in params
    )
    assert len(params) == 2
    assert params[1].annotation in {"str", str}


def test_turn_result_fields_and_plan_default():
    fields = set(TurnResult.__dataclass_fields__)
    assert {
        "user_text",
        "response",
        "parse",
        "applied",
        "memory",
        "intent",
        "construction_id",
        "attempts",
        "learned",
        "forgotten",
        "anomalies",
        "stats",
        "mode",
        "reflection",
        "plan",
    }.issubset(fields)
    assert TurnResult.__dataclass_fields__["plan"].default is None


def test_legacy_dialogue_without_session_meta_and_ingest_plan_none():
    legacy = _dialogue()
    assert legacy.session_meta is not None
    turn = legacy.turn("привет")
    assert turn.plan is not None
    assert turn.plan.backend == "realizer"

    long_text = "Марс — это планета. " * 20
    ingest_turn = legacy.turn(long_text)
    assert ingest_turn.mode == "ingest"
    assert ingest_turn.plan is None
    assert legacy.session_history[-1].plan is None

    retry = legacy.turn("привет")
    if retry.mode == "chat":
        assert retry.plan is not None
        assert legacy.session_history[-1].plan == retry.plan


def test_cli_and_agent_do_not_accept_removed_flags():
    old_flag = "--" + _OLD_BACKEND + "-sty" + "list"
    cli_parser = cli_module.build_parser()
    assert not hasattr(cli_parser.parse_args(["chat"]), "generator")
    with pytest.raises(SystemExit):
        cli_parser.parse_args([old_flag, "chat"])
    with pytest.raises(SystemExit):
        cli_parser.parse_args(["--generator", "realizer", "chat"])

    agent_parser = agent_cli.build_parser()
    args = agent_parser.parse_args([])
    assert not hasattr(args, "generator")
    with pytest.raises(SystemExit):
        agent_parser.parse_args([old_flag])
    with pytest.raises(SystemExit):
        agent_parser.parse_args(["--generator", "realizer"])
