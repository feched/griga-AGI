"""Блок 0.5 (P3): регрессия 25 реплик с backend="realizer" против baseline 0.1."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from griga.config import Config, GeneratorConfig, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.speech.verifier import Verifier
from griga.storage.memory import MemoryStorage

ROOT = Path(__file__).resolve().parents[1]
BASELINE_JSON = ROOT / "bug-reports" / "phase0-01" / "14-regression-baseline.json"
BASELINE_MD = ROOT / "bug-reports" / "phase0-01" / "14-regression-baseline.md"
ARTIFACT = ROOT / "bug-reports" / "phase0-05" / "30-regression-realizer.json"
TOOLS = ROOT / "bug-reports" / "phase0-01" / "tools"
BASELINE_TOOL = TOOLS / "capture_regression_baseline.py"
LOCAL_REPORTS = (
    BASELINE_JSON.is_file()
    and BASELINE_MD.is_file()
    and ARTIFACT.is_file()
    and BASELINE_TOOL.is_file()
)
if BASELINE_TOOL.is_file():
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    from capture_regression_baseline import (  # noqa: E402
        check_assertions,
        normalised_json_sha256,
        sha256_text,
    )
else:
    def check_assertions(*args, **kwargs):
        raise AssertionError("локальная папка bug-reports отсутствует")

    def normalised_json_sha256(_doc):
        raise AssertionError("локальная папка bug-reports отсутствует")

    def sha256_text(_text):
        raise AssertionError("локальная папка bug-reports отсутствует")


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_realizer_regression():
    from tests.test_m45_dialog_regression import TEXTS

    baseline = json.loads(BASELINE_JSON.read_text(encoding="utf-8"))
    baseline_turns = {item["index"]: item for item in baseline["turns"]}
    config = Config(
        memory=MemoryConfig(top_k=8),
        generator=GeneratorConfig(backend="realizer"),
    )
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True), config, learning=False
    )
    verifier = Verifier(
        parser=dialogue.parser, graph=dialogue.graph, language="ru"
    )
    results = []
    for index, text in enumerate(TEXTS, start=1):
        turn = dialogue.turn(text)
        verification = verifier.verify(
            turn.response, turn.parse.facts(), intent=turn.intent
        )
        facts = []
        for statement in turn.parse.facts():
            status = getattr(statement, "status", None)
            if status is None:
                polarity = getattr(statement, "polarity", None)
                status = (
                    getattr(polarity, "value", polarity)
                    if polarity is not None
                    else ""
                )
            facts.append(
                {
                    "subject": statement.subject.lemma,
                    "relation": statement.relation.value,
                    "object": statement.object.lemma,
                    "label": getattr(statement, "label", "") or "",
                    "status": str(status),
                }
            )
        unknown = list(getattr(dialogue, "last_unknown_words", ()) or ())
        failed = check_assertions(
            index,
            str(turn.intent),
            str(turn.response),
            bool(verification.allowed),
            facts,
            unknown,
        )
        results.append(
            {
                "index": index,
                "turn": turn,
                "verification": verification,
                "failed": failed,
                "expected_sha": baseline_turns[index]["response_sha256"],
                "response_sha256": sha256_text(str(turn.response)),
            }
        )
    return baseline, results


def test_baseline_01_intact_and_not_rewritten_by_realizer():
    if not LOCAL_REPORTS:
        return
    baseline_before_json = _file_sha256(BASELINE_JSON)
    baseline_before_md = _file_sha256(BASELINE_MD)
    baseline, _ = _run_realizer_regression()
    assert _file_sha256(BASELINE_JSON) == baseline_before_json
    assert _file_sha256(BASELINE_MD) == baseline_before_md
    assert baseline["totals"]["turns"] == 25
    assert baseline["totals"]["allowed"] == 25
    assert normalised_json_sha256(baseline) == (
        "09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f"
    )


def test_realizer_regression_25_allowed_failed_zero_sha_match():
    if not LOCAL_REPORTS:
        return
    _, results = _run_realizer_regression()
    assert len(results) == 25
    allowed = sum(1 for item in results if item["verification"].allowed)
    failed = sum(1 for item in results if item["failed"])
    sha_match = sum(
        1 for item in results if item["response_sha256"] == item["expected_sha"]
    )
    assert allowed == 25
    assert failed == 0
    assert sha_match == 25
    for item in results:
        turn = item["turn"]
        assert turn.construction_id != "fallback"
        assert turn.plan is not None
        assert turn.plan.backend == "realizer"
        assert turn.plan.schema == "griga.response_plan.v1"
        assert turn.plan.fallback is None
        assert turn.plan.text == turn.response
        assert set(turn.plan.epistemic_counts) == {
            "know",
            "suppose",
            "unknown",
        }
        assert item["failed"] == []


def test_regression_realizer_artifact_matches_baseline():
    if not LOCAL_REPORTS:
        return
    assert ARTIFACT.exists()
    artifact = json.loads(ARTIFACT.read_text(encoding="utf-8"))
    assert artifact["totals"]["turns"] == 25
    assert artifact["totals"]["allowed"] == 25
    assert artifact["totals"]["failed"] == 0
    assert artifact["totals"]["sha_match"] == 25
    assert artifact["totals"]["fallback_count"] == 0
    assert artifact["baseline"]["rewritten"] is False
    assert artifact["baseline"]["json_sha256_normalized"] == (
        "09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f"
    )
    assert artifact["baseline"]["json_file_sha256"] == _file_sha256(
        BASELINE_JSON
    )
    assert artifact["baseline"]["md_file_sha256"] == _file_sha256(BASELINE_MD)
    for turn in artifact["turns"]:
        assert turn["allowed"] is True
        assert turn["sha_match"] is True
        assert turn["status"] == "PASS"
        assert turn["plan"]["backend"] == "realizer"
        assert turn["plan"]["schema"] == "griga.response_plan.v1"
        assert turn["plan"]["fallback"] is None
        assert turn["plan"]["construction_id"] != "fallback"
