#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Регрессия 25 реплик M45 с generator backends = "realizer" (блок 0.5, P3).

Не перезаписывает baseline 0.1 (``bug-reports/phase0-01/14-regression-baseline.*``)
и пишет отдельный артефакт ``bug-reports/phase0-05/30-regression-realizer.json``.
Запуск из корня репозитория:
    .venv\\Scripts\\python.exe bug-reports\\phase0-05\\tools\\capture_regression_realizer.py
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
BASELINE_JSON = ROOT / "bug-reports" / "phase0-01" / "14-regression-baseline.json"
BASELINE_MD = ROOT / "bug-reports" / "phase0-01" / "14-regression-baseline.md"
OUT_JSON = HERE.parent / "30-regression-realizer.json"
BASELINE_TOOLS = ROOT / "bug-reports" / "phase0-01" / "tools"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(BASELINE_TOOLS) not in sys.path:
    sys.path.insert(0, str(BASELINE_TOOLS))

from capture_regression_baseline import (  # noqa: E402
    check_assertions,
    normalised_json_sha256,
    sha256_text,
)


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_artifact() -> dict:
    from griga.config import Config, GeneratorConfig, MemoryConfig
    from griga.dialogue import Dialogue
    from griga.graph.graph import KnowledgeGraph
    from griga.storage.memory import MemoryStorage
    from griga.speech.verifier import Verifier
    from tests.test_m45_dialog_regression import TEXTS

    if len(TEXTS) != 25:
        raise RuntimeError(f"ожидалось 25 реплик, получено {len(TEXTS)}")

    baseline_doc = json.loads(BASELINE_JSON.read_text(encoding="utf-8"))
    baseline_turns = {
        item["index"]: item for item in baseline_doc.get("turns", [])
    }
    baseline_norm_sha = normalised_json_sha256(baseline_doc)
    baseline_json_sha = file_sha256(BASELINE_JSON)
    baseline_md_sha = file_sha256(BASELINE_MD)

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
    turns: list[dict] = []
    failed_count = 0
    allowed_count = 0
    sha_match = 0
    fallback_count = 0
    for index, text in enumerate(TEXTS, start=1):
        turn = dialogue.turn(text)
        verification = verifier.verify(
            turn.response, turn.parse.facts(), intent=turn.intent
        )
        allowed = bool(verification.allowed)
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
            index, str(turn.intent), str(turn.response), allowed, facts, unknown
        )
        response_sha = sha256_text(turn.response)
        expected_sha = baseline_turns[index]["response_sha256"]
        if response_sha == expected_sha:
            sha_match += 1
        if allowed:
            allowed_count += 1
        if failed:
            failed_count += 1
        if turn.construction_id == "fallback":
            fallback_count += 1
        plan = turn.plan
        turns.append(
            {
                "index": index,
                "text": text,
                "intent": str(turn.intent),
                "response": str(turn.response),
                "response_sha256": response_sha,
                "baseline_response_sha256": expected_sha,
                "sha_match": response_sha == expected_sha,
                "allowed": allowed,
                "status": "FAIL" if failed else "PASS",
                "reason": "; ".join(failed) if failed else None,
                "construction_id": str(turn.construction_id),
                "plan": {
                    "schema": plan.schema if plan is not None else None,
                    "intent": plan.intent if plan is not None else None,
                    "construction_id": (
                        plan.construction_id if plan is not None else None
                    ),
                    "backend": plan.backend if plan is not None else None,
                    "fallback": plan.fallback if plan is not None else None,
                    "epistemic_counts": (
                        plan.epistemic_counts if plan is not None else None
                    ),
                    "claims_count": (
                        len(plan.claims) if plan is not None else None
                    ),
                    "in_text_count": (
                        plan.in_text_count if plan is not None else None
                    ),
                    "dropped_count": (
                        plan.dropped_count if plan is not None else None
                    ),
                },
            }
        )

    try:
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            check=True,
        ).stdout.decode("utf-8").strip()
    except Exception:  # pragma: no cover
        head = ""
    return {
        "schema": "regression_realizer_v0.5",
        "name": "regression_realizer_0.5",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "branch": "foundation",
        "head": head,
        "baseline": {
            "json_path": "bug-reports/phase0-01/14-regression-baseline.json",
            "md_path": "bug-reports/phase0-01/14-regression-baseline.md",
            "json_sha256_normalized": baseline_norm_sha,
            "json_file_sha256": baseline_json_sha,
            "md_file_sha256": baseline_md_sha,
            "rewritten": False,
        },
        "config": {
            "memory.top_k": 8,
            "generator.backend": "realizer",
            "learning": False,
            "storage": "MemoryStorage",
        },
        "totals": {
            "turns": len(turns),
            "allowed": allowed_count,
            "failed": failed_count,
            "sha_match": sha_match,
            "fallback_count": fallback_count,
        },
        "turns": turns,
    }


def main() -> int:
    # Baseline не должен меняться при прогоне.
    before_json = file_sha256(BASELINE_JSON)
    before_md = file_sha256(BASELINE_MD)
    artifact = build_artifact()
    after_json = file_sha256(BASELINE_JSON)
    after_md = file_sha256(BASELINE_MD)
    if (before_json, before_md) != (after_json, after_md):
        print("ERROR: baseline 0.1 был изменён во время прогона")
        return 1
    OUT_JSON.write_text(
        json.dumps(artifact, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    totals = artifact["totals"]
    print(
        "written: %s (allowed=%d/%d, failed=%d, sha_match=%d, fallback=%d)"
        % (
            OUT_JSON,
            totals["allowed"],
            totals["turns"],
            totals["failed"],
            totals["sha_match"],
            totals["fallback_count"],
        )
    )
    print("baseline_json_sha256=%s" % artifact["baseline"]["json_file_sha256"])
    print(
        "baseline_json_sha256_normalized=%s"
        % artifact["baseline"]["json_sha256_normalized"]
    )
    print("baseline_md_sha256=%s" % artifact["baseline"]["md_file_sha256"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
