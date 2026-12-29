#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Карта LLM-следов репозитория Griga AGI по дереву коммита v0.10.1 (518569c).

Сканирует только дерево коммита (git ls-tree -r + git show), а не рабочую копию:
так в карту попадают все отслеживаемые файлы (включая dotfiles), удалённые в
рабочей копии файлы читаются из коммита, а untracked-файлы (в т.ч. .env и
личные документы) не сканируются.

Запуск:
  python map_llm_traces.py            # пересобрать CSV и MD
  python map_llm_traces.py --check    # проверить детерминированность и полноту
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

COMMIT = "518569c"
ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
OUT_CSV = HERE.parent / "12-llm-traces.csv"
OUT_MD = HERE.parent / "12-llm-traces.md"

# (label, regex) — регистронезависимые, латиница + кириллица (casefold).
PATTERNS = [
    ("ollama", re.compile(r"ollama", re.IGNORECASE)),
    ("saiga", re.compile(r"saiga", re.IGNORECASE)),
    ("qwen", re.compile(r"qwen", re.IGNORECASE)),
    ("llm", re.compile(r"llm", re.IGNORECASE)),
    ("stylist", re.compile(r"stylist", re.IGNORECASE)),
    ("model_router", re.compile(r"model_router", re.IGNORECASE)),
    ("сайга", re.compile(r"сайга", re.IGNORECASE)),
    ("ллм", re.compile(r"ллм", re.IGNORECASE)),
    ("стилист", re.compile(r"стилист", re.IGNORECASE)),
    ("модельный роутер", re.compile(r"модельн\w*\s+роутер", re.IGNORECASE)),
    ("языковая модель", re.compile(r"языков\w*\s+модел\w*", re.IGNORECASE)),
]

# Паттерны для имён файлов (латиница/ASCII-имена; кириллических имён в дереве нет).
FILENAME_PATTERNS = [
    ("ollama", re.compile(r"ollama", re.IGNORECASE)),
    ("saiga", re.compile(r"saiga", re.IGNORECASE)),
    ("qwen", re.compile(r"qwen", re.IGNORECASE)),
    ("llm", re.compile(r"llm", re.IGNORECASE)),
    ("stylist", re.compile(r"stylist", re.IGNORECASE)),
    ("model_router", re.compile(r"model[_-]?router", re.IGNORECASE)),
]

CODE_EXT = {".py", ".sql", ".js", ".html", ".css", ".ps1", ".cmd"}
CONFIG_EXT = {".ini", ".cfg", ".toml", ".yaml", ".yml", ".json"}

HISTORY_FILES = {"CHANGELOG.md", "docs/DEBT.md", "docs/ROADMAP.md"}
HISTORY_PREFIXES = ("docs/adr/", "bug-reports/")

# Контрольные файлы с ожидаемыми совпадениями (path -> ожидаемая категория).
CONTROL_FILES = {
    "griga/speech/stylist.py": "код",
    "tests/test_m30_llm_stylist.py": "код",
    "README.md": "документация",
    "docs/adr/0042-model-router.md": "история",
    "docs/DEBT.md": "история",
    "CHANGELOG.md": "история",
    "config.toml": "конфиг",
}
# Контрольные файлы, которые обязаны быть просканированы (могут не содержать
# LLM-паттернов): .env.example, pyproject.toml, requirements.txt.
CONTROL_SCANNED = [".env.example", "pyproject.toml", "requirements.txt"]

CSV_HEADER = ["file", "line", "match", "excerpt", "category", "subsystem", "binary"]


def git(*args: str) -> bytes:
    proc = subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            "git %s failed: %s" % (" ".join(args), proc.stderr.decode("utf-8", "replace"))
        )
    return proc.stdout


def list_files(commit: str) -> list[str]:
    raw = git("ls-tree", "-r", "-z", "--name-only", commit)
    return sorted(p for p in raw.decode("utf-8").split("\0") if p)


def read_blob(commit: str, path: str) -> bytes:
    return git("show", "%s:%s" % (commit, path))


def classify(path: str) -> tuple[str, str]:
    """Возвращает (category, subsystem)."""
    parts = path.split("/")
    subsystem = parts[0] if len(parts) > 1 else "root"
    name = parts[-1]
    ext = ("." + name.rsplit(".", 1)[1].lower()) if "." in name else ""

    if path in HISTORY_FILES or path.startswith(HISTORY_PREFIXES):
        return "история", subsystem
    if path == ".env.example" or name.startswith("requirements") and name.endswith(".txt"):
        return "конфиг", subsystem
    if ext in CONFIG_EXT:
        return "конфиг", subsystem
    if name in {".editorconfig", ".gitignore", ".gitattributes"}:
        return "конфиг", subsystem
    if ext in CODE_EXT:
        return "код", subsystem
    return "документация", subsystem


def decode_text(raw: bytes) -> tuple[str, bool]:
    """(text, binary). Бинарность — по b'\\x00' в первых 8 КБ."""
    binary = b"\x00" in raw[:8192]
    if binary:
        return raw.decode("latin-1", "replace"), True
    try:
        return raw.decode("utf-8"), False
    except UnicodeDecodeError:
        try:
            return raw.decode("cp1251"), False
        except UnicodeDecodeError:
            return raw.decode("utf-8", "replace"), False


def excerpt_of(line: str) -> str:
    text = " ".join(line.strip().split())
    if len(text) > 160:
        text = text[:157] + "..."
    return text


def scan(commit: str) -> dict:
    files = list_files(commit)
    rows = []
    binary_files = []
    read_errors = []
    category_files = defaultdict(set)
    for path in files:
        try:
            raw = read_blob(commit, path)
        except RuntimeError as exc:  # pragma: no cover - diagnostic path
            read_errors.append({"file": path, "error": str(exc)})
            continue
        text, binary = decode_text(raw)
        category, subsystem = classify(path)
        if binary:
            binary_files.append(path)
        # Имя файла: line=0, match=filename.
        file_has_pattern = False
        for label, rx in FILENAME_PATTERNS:
            if rx.search(path):
                file_has_pattern = True
                rows.append(
                    {
                        "file": path,
                        "line": 0,
                        "match": "filename",
                        "excerpt": excerpt_of(path),
                        "category": category,
                        "subsystem": subsystem,
                        "binary": "true" if binary else "false",
                    }
                )
                category_files[category].add(path)
                break
        del file_has_pattern

        patterns = PATTERNS if not binary else [
            (label, rx) for label, rx in PATTERNS if label.isascii()
        ]
        for lineno, line in enumerate(text.splitlines(), start=1):
            for label, rx in patterns:
                if rx.search(line):
                    rows.append(
                        {
                            "file": path,
                            "line": lineno,
                            "match": label,
                            "excerpt": excerpt_of(line),
                            "category": category,
                            "subsystem": subsystem,
                            "binary": "true" if binary else "false",
                        }
                    )
                    category_files[category].add(path)
    # Детерминированная сортировка: path, line, match.
    rows.sort(key=lambda r: (r["file"], int(r["line"]), r["match"]))
    return {
        "files": files,
        "rows": rows,
        "binary_files": sorted(binary_files),
        "read_errors": read_errors,
        "category_files": {k: len(v) for k, v in category_files.items()},
    }


def csv_bytes(rows: list[dict]) -> bytes:
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(
        buf, fieldnames=CSV_HEADER, delimiter=",", quotechar='"',
        quoting=csv.QUOTE_MINIMAL, lineterminator="\n",
    )
    writer.writeheader()
    for row in rows:
        writer.writerow({k: row[k] for k in CSV_HEADER})
    return buf.getvalue().encode("utf-8")


def md_bytes(result: dict, csv_sha: str, commit_full: str, commit_subject: str, commit_date: str) -> bytes:
    rows = result["rows"]
    categories = ["код", "конфиг", "документация", "история"]
    by_cat = defaultdict(list)
    cat_files = defaultdict(set)
    for r in rows:
        by_cat[r["category"]].append(r)
        cat_files[r["category"]].add(r["file"])

    def esc(s: str) -> str:
        return str(s).replace("|", "\\|").replace("\n", " ")

    out = []
    out.append("# Карта LLM-следов — Griga AGI v0.10.1 (блок Phase 0 — 0.1)")
    out.append("")
    out.append("- **Коммит:** `%s` (%s, %s)" % (commit_full, commit_subject, commit_date))
    out.append("- **Команда генерации:** `.venv\\Scripts\\python.exe bug-reports\\phase0-01\\tools\\map_llm_traces.py`")
    out.append("- **Проверка:** `.venv\\Scripts\\python.exe bug-reports\\phase0-01\\tools\\map_llm_traces.py --check`")
    out.append("- **sha256 CSV:** `%s`" % csv_sha)
    out.append("")
    out.append("## Методология")
    out.append("")
    out.append("1. **Источник истины — дерево коммита `%s`:** `git ls-tree -r -z --name-only %s` + чтение каждого файла через `git show %s:<path>`. Рабочая копия не используется; удалённые в рабочей копии файлы читаются из коммита; untracked-файлы не входят." % (COMMIT, COMMIT, COMMIT))
    out.append("2. **Dotfiles:** отслеживаемые dotfiles (.env.example, .gitignore, .gitattributes, .editorconfig) входят автоматически через `git ls-tree`. Папка `.github/` в дереве коммита отсутствует (CI нет, см. DEBT-110).")
    out.append("3. **Известное ограничение — `.env`:** локальный `.env` не сканировался по соображениям безопасности (файл содержит секреты, не отслеживается и указан в `.gitignore`); его содержимое не читалось и не цитировалось. Поэтому карта LLM-следов не гарантирует отсутствие LLM-переменных в локальном `.env`. **Перед блоком Phase 0 — 0.5 (LLM/стилист) требуется ручная проверка `.env` владельцем** на `OLLAMA_HOST`, `GRIGA_OLLAMA_*` и иные LLM-переменные — без вывода значений в артефакты. Шаблон `.env.example` просканирован полностью; LLM-паттернов в нём нет. Ограничение не блокирует 0.1/0.2.")
    out.append("4. **Untracked-файлы вне git** (в т.ч. личные документы) и сама папка `bug-reports/phase0-01/` в карту не входят: сканируется только дерево коммита v0.10.1.")
    out.append("5. **Бинарники:** файл считается бинарным при наличии `\\x00` в первых 8 КБ; он читается как latin1 и сканируется только ASCII-паттернами, колонка `binary=true`. Список бинарных файлов — ниже.")
    out.append("6. **Кириллица и регистр:** скан на Python (не PowerShell), UTF-8 с fallback cp1251; паттерны регистронезависимые: `ollama`, `saiga`, `qwen`, `llm`, `stylist`, `model_router`, `сайга`, `ллм`, `стилист`, `модельный роутер`, `языковая модель`; отдельно — совпадения в имени файла (`line=0`, `match=filename`).")
    out.append("7. **Категории:** `код` — .py/.sql/.js/.html/.css/.ps1/.cmd (griga, tests, scripts, interfaces и др.); `конфиг` — `.env.example`, `pyproject.toml`, `requirements*.txt`, `*.toml/ini/cfg/yaml/yml`, `*.json` (data/, eval/, griga/), dotfiles-конфиги; `документация` — README/прочие .md и .txt вне истории; `история` — `CHANGELOG.md`, `docs/DEBT.md`, `docs/ROADMAP.md`, `docs/adr/**`, `bug-reports/**`.")
    out.append("8. **Полнота:** просмотрено файлов: %d; бинарных: %d; ошибок чтения: %d; строк совпадений: %d; строк в md-таблице: %d." % (
        len(result["files"]), len(result["binary_files"]), len(result["read_errors"]), len(rows), len(rows)))
    out.append("")
    out.append("## Сводка по категориям")
    out.append("")
    out.append("| Категория | Строк-совпадений | Файлов |")
    out.append("|---|---:|---:|")
    for cat in categories:
        out.append("| %s | %d | %d |" % (cat, len(by_cat.get(cat, [])), len(cat_files.get(cat, set()))))
    total_files = len({r["file"] for r in rows})
    out.append("| **Итого** | **%d** | **%d** |" % (len(rows), total_files))
    out.append("")
    out.append("## Все совпадения")
    out.append("")
    out.append("| file | line | match | excerpt | category | subsystem | binary |")
    out.append("|---|---:|---|---|---|---|---|")
    for r in rows:
        out.append("| `%s` | %s | %s | %s | %s | %s | %s |" % (
            esc(r["file"]), esc(r["line"]), esc(r["match"]), esc(r["excerpt"]),
            esc(r["category"]), esc(r["subsystem"]), esc(r["binary"]),
        ))
    out.append("")
    out.append("## Бинарные файлы")
    out.append("")
    if result["binary_files"]:
        for p in result["binary_files"]:
            out.append("- `%s`" % p)
    else:
        out.append("- нет")
    out.append("")
    out.append("## Ошибки чтения")
    out.append("")
    if result["read_errors"]:
        for e in result["read_errors"]:
            out.append("- `%s`: %s" % (e["file"], e["error"]))
    else:
        out.append("- нет")
    out.append("")
    out.append("## Контроль детерминированности")
    out.append("")
    out.append("- sha256 CSV: `%s`" % csv_sha)
    out.append("- Повторный запуск с `--check` даёт тот же sha256; число строк CSV равно числу строк md-таблицы (%d)." % len(rows))
    out.append("")
    return "\n".join(out).encode("utf-8")


def summarize(result: dict) -> None:
    rows = result["rows"]
    counts = defaultdict(int)
    files = defaultdict(set)
    for r in rows:
        counts[r["category"]] += 1
        files[r["category"]].add(r["file"])
    print("commit=%s tracked_n=%d binary_n=%d read_errors_n=%d rows=%d" % (
        COMMIT, len(result["files"]), len(result["binary_files"]),
        len(result["read_errors"]), len(rows)))
    for cat in ("код", "конфиг", "документация", "история"):
        print("  %s: rows=%d files=%d" % (cat, counts.get(cat, 0), len(files.get(cat, set()))))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--commit", default=COMMIT)
    args = ap.parse_args(argv)

    commit_subject = git("log", "-1", "--format=%s", args.commit).decode("utf-8").strip()
    commit_date = git("log", "-1", "--format=%cI", args.commit).decode("utf-8").strip()
    commit_full = git("rev-parse", args.commit).decode("utf-8").strip()

    result = scan(args.commit)
    rows = result["rows"]
    raw_csv = csv_bytes(rows)
    csv_sha = hashlib.sha256(raw_csv).hexdigest()
    raw_md = md_bytes(result, csv_sha, commit_full, commit_subject, commit_date)

    summarize(result)
    print("csv_sha256=%s" % csv_sha)

    # Санити: .env не должен попасть в карту.
    if any(r["file"] == ".env" for r in rows):
        print("ERROR: .env попал в карту", file=sys.stderr)
        return 2

    # Контрольные файлы.
    found_files = {r["file"] for r in rows}
    missing_controls = []
    for path, expected_cat in CONTROL_FILES.items():
        if path not in found_files:
            missing_controls.append((path, "нет совпадений"))
            continue
        cats = {r["category"] for r in rows if r["file"] == path}
        if expected_cat not in cats:
            missing_controls.append((path, "категория %s, ожидалась %s" % (sorted(cats), expected_cat)))
    scanned = set(result["files"])
    for path in CONTROL_SCANNED:
        if path not in scanned:
            missing_controls.append((path, "не просканирован"))
    sample = sorted(found_files)[:5]
    print("control_files_ok=%d/%d" % (
        len(CONTROL_FILES) + len(CONTROL_SCANNED) - len(missing_controls),
        len(CONTROL_FILES) + len(CONTROL_SCANNED)))
    for path, why in missing_controls:
        print("  CONTROL MISMATCH: %s (%s)" % (path, why))
    print("sample_files=%s" % ", ".join(sample))

    # Отсутствие .github/ в дереве.
    has_github = any(p.startswith(".github/") for p in result["files"])
    print("has_github_dir=%s" % ("true" if has_github else "false"))

    if not args.check:
        OUT_CSV.write_bytes(raw_csv)
        OUT_MD.write_bytes(raw_md)
        print("written: %s" % OUT_CSV.relative_to(ROOT))
        print("written: %s" % OUT_MD.relative_to(ROOT))
        return 0 if not missing_controls else 1

    # --check: сравнить с существующими файлами.
    failures = []
    if not OUT_CSV.exists() or not OUT_MD.exists():
        print("FAIL: артефакты отсутствуют, сначала запустите без --check", file=sys.stderr)
        return 1
    existing_csv = OUT_CSV.read_bytes()
    existing_md = OUT_MD.read_bytes()
    existing_sha = hashlib.sha256(existing_csv).hexdigest()
    if existing_sha != csv_sha:
        failures.append("sha256 CSV не совпадает: файл=%s расчёт=%s" % (existing_sha, csv_sha))
    if existing_md != raw_md:
        failures.append("md не совпадает с пересчитанным")
    # Число строк md-таблицы == строкам CSV.
    csv_rows = list(csv.DictReader(io.StringIO(existing_csv.decode("utf-8"))))
    md_table_rows = 0
    in_table = False
    for line in existing_md.decode("utf-8").splitlines():
        if line.startswith("| file | line | match |"):
            in_table = True
            continue
        if in_table:
            if line.startswith("|---"):
                continue
            if line.startswith("|"):
                md_table_rows += 1
            else:
                in_table = False
    if md_table_rows != len(csv_rows):
        failures.append("строк md-таблицы %d != строк CSV %d" % (md_table_rows, len(csv_rows)))
    if not csv_rows:
        failures.append("CSV пуст")
    cats = {r["category"] for r in csv_rows}
    for needed in ("код", "конфиг", "документация", "история"):
        if needed not in cats:
            failures.append("категория %s пуста" % needed)
    if any(r["file"] == ".env" for r in csv_rows):
        failures.append("в CSV есть .env")
    for path, why in missing_controls:
        failures.append("контрольный файл %s: %s" % (path, why))
    if failures:
        for f in failures:
            print("CHECK FAIL: %s" % f)
        return 1
    print("CHECK OK: csv_rows=%d md_rows=%d sha256=%s" % (len(csv_rows), md_table_rows, existing_sha))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
