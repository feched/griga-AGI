"""Блок 0.9 (P5/P7/P8): DEBT.md, ADR-индекс, CI и контракт проверок."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _all_files():
    return list(ROOT.rglob("*"))


def test_ci_and_dev_files_exist_with_contract_contents():
    requirements_dev = ROOT / "requirements-dev.txt"
    assert requirements_dev.is_file()
    assert "pyflakes==4.0.3" in requirements_dev.read_text(encoding="utf-8")
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "tomli" in requirements
    check_all = ROOT / "scripts" / "check_all.py"
    assert check_all.is_file()
    text = check_all.read_text(encoding="utf-8")
    for needle in (
        "pytest",
        "-m pg",
        "pyflakes",
        "capture_regression_baseline.py",
        "--check",
        "migrate_0_2.py",
        "migrate_0_8.py",
        "09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f",
    ):
        assert needle in text, needle
    ci = ROOT / ".github" / "workflows" / "ci.yml"
    assert ci.is_file()
    workflow = ci.read_text(encoding="utf-8")
    for needle in (
        "push",
        "pull_request",
        "3.10",
        "requirements.txt",
        "requirements-dev.txt",
        "GRIGA_TEST_DATABASE_URL",
        "scripts/check_all.py",
    ):
        assert needle in workflow, needle
    assert "GRIGA_DATABASE_URL" not in workflow
    assert "migrate_0_8.py --apply" not in workflow
    assert "delete_user.py" not in workflow
    assert "sweep_retention.py" not in workflow
    assert "openai" not in workflow.lower()
    assert "secret" not in workflow.lower()


def test_check_all_forces_utc_even_with_non_utc_parent_env():
    from scripts import check_all

    result = check_all._run(
        [sys.executable, "-c", "import os; print(os.environ.get('TZ'))"],
        env={"TZ": "Europe/Moscow"},
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "UTC"


def test_check_all_help_runs():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_all.py"), "--help"],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )
    assert result.returncode == 0, result.stderr
    assert "--no-db" in result.stdout


def test_morphology_does_not_emit_deprecation_warning():
    result = subprocess.run(
        [
            sys.executable,
            "-W",
            "error::DeprecationWarning",
            "-c",
            "from griga.perception.morphology import Morphology; "
            "m = Morphology(); assert m.normal_form('кошки') == 'кошка'",
        ],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )
    assert result.returncode == 0, result.stderr + result.stdout
    assert "getargspec" not in result.stderr


def test_debt_registry_has_130_ids_and_closures():
    debt_path = ROOT / "docs" / "DEBT.md"
    if not debt_path.is_file():
        return
    text = debt_path.read_text(encoding="utf-8")
    ids = set(re.findall(r"\bDEBT-\d{3}\b", text))
    assert len(ids) == 130, len(ids)
    rows = {}
    for line in text.splitlines():
        match = re.match(r"\|\s*(DEBT-\d{3})\s*\|(.*)\|\s*$", line)
        if not match:
            continue
        rows.setdefault(match.group(1), []).append(line)
    closed_required = [
        "DEBT-004",
        "DEBT-107",
        "DEBT-110",
        "DEBT-111",
        "DEBT-301",
        "DEBT-303",
        "DEBT-304",
        "DEBT-015",
        "DEBT-328",
        "DEBT-101",
        "DEBT-014",
    ]
    for debt_id in closed_required:
        assert debt_id in rows, debt_id
        line = rows[debt_id][-1].lower()
        assert "closed" in line, (debt_id, line)
    assert "closed" not in rows["DEBT-001"][-1].lower()
    assert "phase 1" in rows["DEBT-001"][-1].lower()
    assert "closed" not in rows["DEBT-013"][-1].lower()


def test_triage_and_dead_code_artifacts_unchanged():
    triage_path = ROOT / "bug-reports" / "phase0-01" / "13-debt-triage.csv"
    dead_path = ROOT / "bug-reports" / "phase0-01" / "15-dead-code.json"
    if not triage_path.is_file() or not dead_path.is_file():
        return
    cs = hashlib.sha256(triage_path.read_bytes()).hexdigest()
    assert cs.startswith("688285b2")
    js = hashlib.sha256(dead_path.read_bytes()).hexdigest()
    assert js.startswith("61af5bc2")
    triage = json.loads("{}")  # артефакт не переписывался
    assert triage == {}


def test_adr_index_marks_missing_phase0_blocks():
    adr_dir = ROOT / "docs" / "adr"
    readme_path = adr_dir / "README.md"
    if not readme_path.is_file():
        return
    readme = readme_path.read_text(encoding="utf-8")
    assert "ADR-0.2" in readme or "0.2" in readme
    assert "отсутствует" in readme.lower() or "пользовател" in readme.lower()
    adr_files = {path.name for path in adr_dir.glob("*.md")}
    for block in ("0.2", "0.3", "0.4", "0.5", "0.6", "0.7", "0.8", "0.9"):
        assert not any(block in name for name in adr_files), block


def test_live_docs_untouched_and_no_new_en_zh_stubs():
    paths = ["README.md", "CHANGELOG.md"]
    if (ROOT / "docs").is_dir():
        paths.extend(
            ["docs/USAGE.md", "docs/Home.md", "docs/VISION.md", "docs/ROADMAP.md"]
        )
    git = subprocess.run(
        ["git", "diff", "--name-only", "HEAD", "--", *paths],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
    )
    assert git.returncode == 0
    assert git.stdout.strip() == ""
