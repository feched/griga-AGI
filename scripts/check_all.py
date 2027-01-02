"""Единая команда проверок блока 0.9 (P8).

Запуск: python scripts/check_all.py [--no-db] [--json]
Критерий зелёного — сценарий: полный pytest, -m pg, pyflakes, регрессия 25
(baseline --check), migrate --check и неизменность baseline-файлов.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE_HASH = "09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f"
BASELINE_FILES = {
    "bug-reports/phase0-01/14-regression-baseline.json": "2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139",
    "bug-reports/phase0-01/14-regression-baseline.md": "AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9",
    "bug-reports/phase0-05/30-regression-realizer.json": "A7EFA7D6B4236C2EA80547223CF7A245FA73ED41F570F699A37B82C00F48E925",
}


def _run(cmd: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    # Надёжно UTC даже в не-UTC окружении и при переданном env.
    run_env["TZ"] = "UTC"
    return subprocess.run(
        cmd,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=run_env,
    )


def _tail(text: str, lines: int = 8) -> str:
    return "\n".join(text.strip().splitlines()[-lines:])


def _sha256(path: Path) -> str:
    # Хешируем канонические LF-байты: на Windows рабочие файлы могут иметь CRLF,
    # а в CI checkout — LF; SHA должен быть одинаковым на обеих платформах.
    data = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest().upper()


def run_checks(*, no_db: bool = False) -> tuple[bool, list[dict]]:
    results: list[dict] = []
    ok_all = True
    env = os.environ.copy()
    # Детерминированная дата для тестов на границе UTC/локальных суток.
    env["TZ"] = "UTC"
    if not env.get("GRIGA_DATABASE_URL") and env.get("GRIGA_TEST_DATABASE_URL"):
        env["GRIGA_DATABASE_URL"] = env["GRIGA_TEST_DATABASE_URL"]

    def record(name: str, ok: bool, detail: str, required: bool = True) -> None:
        nonlocal ok_all
        results.append(
            {"step": name, "ok": bool(ok), "required": required, "detail": detail}
        )
        if required and not ok:
            ok_all = False

    # 1. Полный pytest
    proc = _run([sys.executable, "-m", "pytest", "-q", "-o", "addopts="], env=env)
    output = (proc.stdout or "") + (proc.stderr or "")
    summary = output.strip().splitlines()[-1] if output.strip() else ""
    skipped = "skipped" in summary
    ok = proc.returncode == 0 and not ("failed" in summary or "error" in summary)
    if not no_db and skipped:
        ok = False
    record(
        "pytest",
        ok,
        _tail(output, 6)
        + ("" if no_db else "\n[pg] skip запрещён в полном режиме"),
    )

    # 2. [pg] (если не --no-db)
    if no_db:
        record(
            "pytest -m pg",
            True,
            "пропущено в --no-db: [pg] может быть skipped (не считается ошибкой только в этом режиме)",
            required=False,
        )
    else:
        proc_pg = _run(
            [sys.executable, "-m", "pytest", "-q", "-o", "addopts=", "-m", "pg"],
            env=env,
        )
        out_pg = (proc_pg.stdout or "") + (proc_pg.stderr or "")
        tail_pg = out_pg.strip().splitlines()[-1] if out_pg.strip() else ""
        ok_pg = (
            proc_pg.returncode == 0
            and "failed" not in tail_pg
            and "skipped" not in tail_pg
            and "error" not in tail_pg
        )
        record("pytest -m pg", ok_pg, _tail(out_pg, 6))

    # 3. pyflakes
    proc_pf = _run([sys.executable, "-m", "pyflakes", "griga", "scripts"])
    pf_out = (proc_pf.stdout or "") + (proc_pf.stderr or "")
    record(
        "pyflakes griga scripts",
        proc_pf.returncode == 0 and pf_out.strip() == "",
        pf_out.strip() or "0 предупреждений",
    )
    proc_pf_tests = _run([sys.executable, "-m", "pyflakes", "tests"])
    pf_tests_out = (proc_pf_tests.stdout or "") + (proc_pf_tests.stderr or "")
    record(
        "pyflakes tests (отчёт)",
        True,
        f"предупреждений: {len([line for line in pf_tests_out.splitlines() if line.strip()])}",
        required=False,
    )

    # 4. Регрессия 25 / baseline --check (нужна локальная папка bug-reports)
    baseline_script = (
        ROOT
        / "bug-reports"
        / "phase0-01"
        / "tools"
        / "capture_regression_baseline.py"
    )
    if not baseline_script.is_file():
        record(
            "regression baseline --check",
            True,
            "пропущено: локальная папка bug-reports отсутствует",
            required=False,
        )
    else:
        proc_base = _run([sys.executable, str(baseline_script), "--check"])
        base_out = (proc_base.stdout or "") + (proc_base.stderr or "")
        ok_base = (
            proc_base.returncode == 0
            and "CHECK OK" in base_out
            and "total=25 allowed=25 failed=0" in base_out
            and BASELINE_HASH in base_out
        )
        record("regression baseline --check", ok_base, _tail(base_out, 4))

    # 5. migrate --check (read-only)
    for script in ("scripts/migrate_0_2.py", "scripts/migrate_0_8.py"):
        if no_db and not (env.get("GRIGA_DATABASE_URL") or Path(ROOT / ".env").is_file()):
            record(f"{script} --check", True, "пропущено: БД недоступна (--no-db)", required=False)
            continue
        cmd = [sys.executable, script, "--check"]
        test_db = (
            env.get("GRIGA_TEST_DATABASE_URL")
            and env.get("GRIGA_DATABASE_URL") == env.get("GRIGA_TEST_DATABASE_URL")
        )
        if script.endswith("migrate_0_8.py") and test_db:
            # На чистой тестовой БД нет рабочих профилей (Даша 18/6) и
            # origin-ключей trust_sources; структурные инварианты проверяются.
            cmd.append("--allow-test-db")
        proc_m = _run(cmd, env=env)
        m_out = (proc_m.stdout or "") + (proc_m.stderr or "")
        record(
            f"{script} --check",
            proc_m.returncode == 0 and "CHECK OK" in m_out,
            _tail(m_out, 3),
        )

    # 6. SHA baseline-файлов
    for relative, expected in BASELINE_FILES.items():
        if not (ROOT / "bug-reports").is_dir():
            record(
                f"baseline sha {Path(relative).name}",
                True,
                "пропущено: локальная папка bug-reports отсутствует",
                required=False,
            )
            continue
        path = ROOT / relative
        actual = _sha256(path) if path.is_file() else "MISSING"
        record(
            f"baseline sha {Path(relative).name}",
            actual == expected,
            f"{actual} == {expected}",
        )

    # 7. Git-гигиена (предупреждение)
    proc_git = _run(["git", "status", "--porcelain"])
    record(
        "git status (информационно)",
        True,
        _tail(proc_git.stdout, 6) if proc_git.stdout.strip() else "clean",
        required=False,
    )
    return ok_all, results


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Единая команда проверок Griga (блок 0.9)")
    parser.add_argument(
        "--no-db",
        "--quick",
        dest="no_db",
        action="store_true",
        help="прогон без требования тестовой PostgreSQL ([pg] skip допустим и печатается)",
    )
    parser.add_argument("--json", action="store_true", help="вывод в JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    ok, results = run_checks(no_db=bool(args.no_db))
    if args.json:
        print(json.dumps({"ok": ok, "results": results}, ensure_ascii=False, indent=2))
    else:
        for item in results:
            mark = "OK" if item["ok"] else ("FAIL" if item["required"] else "INFO")
            print(f"[{mark}] {item['step']}: {item['detail']}")
        print("ИТОГ:", "OK" if ok else "FAIL")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        for item in results:
            if not item["required"] or item["ok"]:
                continue
            title = str(item["step"]).replace("%", "%25").replace("\n", " ")
            detail = (
                str(item["detail"])
                .replace("%", "%25")
                .replace("\r", "")
                .replace("\n", " | ")
            )
            print(f"::error title={title}::{detail}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
