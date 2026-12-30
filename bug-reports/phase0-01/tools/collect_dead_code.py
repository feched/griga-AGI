#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Инвентаризация мёртвого кода Griga AGI (коммит v0.10.1 / 518569c), без удаления.

Агрегирует сырые прогоны tools/raw/: vulture.txt, pyflakes.txt,
dynamic_grep.txt, coverage.txt; для каждого кандидата проверяет статические
ссылки по дереву коммита (git grep -n -w) и динамические (скан динамики),
учитывает AST-контекст (enum-члены, callback-и фреймворка, атрибуты).
Пишет 15-dead-code.json и 15-dead-code.md.

Запуск:
  python collect_dead_code.py            # пересобрать артефакты
  python collect_dead_code.py --check    # проверить инварианты
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

COMMIT = "518569c"
ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
OUT_JSON = HERE.parent / "15-dead-code.json"
OUT_MD = HERE.parent / "15-dead-code.md"

DYNAMIC_PATTERNS = ["__import__", "importlib", "getattr", "globals", "eval",
                    "exec", "runpy", "pkgutil", "import_module"]
FRAMEWORK_CALLBACKS = {"do_GET", "do_POST", "do_PUT", "do_DELETE", "log_message"}

# Явные вердикты архитектора (pre0.2/10-stepa-decisions.md §5, §7, 29.12.2026).
# Ключ: (file, line, symbol) -> (status, причина/обоснование).
# Нужны там, где методика static_refs/vulture даёт ложное исключение из-за
# упоминаний в docs/vendor/продолжениях импорта или где требуется протокольный вердикт.
OVERRIDES = {
    ("griga/speech/generator.py", 38, "GraphPattern"): (
        "candidate",
        "оверрайд: неиспользуемый импорт именно в generator.py; static_refs=1 — продолжение многострочного импорта в том же файле (ложное исключение), удалить импорт в 0.9",
    ),
    ("griga/graph/azbuka.py", 395, "azbuka_case_sensitive_words"): (
        "candidate",
        "оверрайд: static_refs=1 — только упоминание в docs/adr/0048-azbuka.md (docs ≠ код), вызовов в коде/тестах нет; решить в 0.9",
    ),
    ("griga/graph/graph.py", 86, "for_owner"): (
        "candidate",
        "оверрайд: static_refs=1 — только docs/ARCHITECTURE.md (docs ≠ код), вызовов в коде/тестах нет; проверить/удалить в 0.9",
    ),
    ("griga/graph/graph.py", 317, "neighbors"): (
        "candidate",
        "оверрайд: static_refs=1 — совпадение в vendor d3.min.js (vendor ≠ код), вызовов нет; кандидат в мёртвый код",
    ),
    ("griga/config.py", 58, "working_ttl_turns"): (
        "needs_manual",
        "оверрайд: настройка не используется (нет чтений поля в коде/тестах); проверить в 0.9 — подключить к WorkingMemory TTL или удалить поле и ключ",
    ),
    ("griga/perception/syntax.py", 33, "xpos"): (
        "needs_manual",
        "оверрайд: поле-данные UDPipe (только присваивание xpos=fields[4]); решить в 0.9, оставлять ли как часть публичной структуры токена",
    ),
    ("griga/storage/postgres.py", 276, "tb"): (
        "excluded_dynamic",
        "не мёртвый: параметр протокола `__exit__`, требуется сигнатурой менеджера контекста",
    ),
    ("griga/visualization/server.py", 274, "format"): (
        "excluded_dynamic",
        "не мёртвый: параметр callback фреймворка `log_message`",
    ),
    ("griga/graph/node.py", 17, "CONSTRUCTION"): (
        "excluded_dynamic",
        "не мёртвый: член публичного `NodeType(str, Enum)`, зарезервирован под будущие конструкции (решение архитектора 29.12.2026)",
    ),
    ("griga/storage/postgres.py", 276, "exc_type"): (
        "excluded_dynamic",
        "не мёртвый: параметр протокола `__exit__(self, exc_type, exc, tb)` менеджера контекста, требуется сигнатурой `with` (решение архитектора 29.12.2026)",
    ),
    ("griga/visualization/server.py", 258, "daemon_threads"): (
        "excluded_dynamic",
        "не мёртвый: атрибут класса `ThreadingHTTPServer`, читается `socketserver`/`http.server` (решение архитектора 29.12.2026)",
    ),
    ("griga/visualization/server.py", 259, "allow_reuse_address"): (
        "excluded_dynamic",
        "не мёртвый: атрибут класса `HTTPServer`, читается стандартной библиотекой при bind (решение архитектора 29.12.2026)",
    ),
    ("griga/visualization/server.py", 274, "log_message"): (
        "excluded_dynamic",
        "не мёртвый: переопределение callback `BaseHTTPRequestHandler.log_message`, вызывается фреймворком (решение архитектора 29.12.2026)",
    ),
    ("griga/visualization/server.py", 280, "do_GET"): (
        "excluded_dynamic",
        "не мёртвый: callback `BaseHTTPRequestHandler.handle_one_request`, вызывается фреймворком (решение архитектора 29.12.2026)",
    ),
    ("griga/visualization/server.py", 332, "do_POST"): (
        "excluded_dynamic",
        "не мёртвый: callback `BaseHTTPRequestHandler.handle_one_request`, вызывается фреймворком (решение архитектора 29.12.2026)",
    ),
}

VULTURE_RE = re.compile(
    r"^(?P<file>[^:]+):(?P<line>\d+): unused (?P<what>\w+) '(?P<sym>[^']+)' "
    r"\((?P<conf>\d+)% confidence, (?P<size>\d+) lines?\)\s*$"
)
PYFLAKES_IMPORT_RE = re.compile(
    r"^(?P<file>[^:]+):(?P<line>\d+):(?P<col>\d+): '(?P<sym>[^']+)' imported but unused\s*$"
)
PYFLAKES_UNDEF_RE = re.compile(
    r"^(?P<file>[^:]+):(?P<line>\d+):(?P<col>\d+): undefined name '(?P<sym>[^']+)'\s*$"
)
COV_ROW_RE = re.compile(
    r"^(?P<name>\S+)\s+(?P<stmts>\d+)\s+(?P<miss>\d+)\s+(?P<branch>\d+)\s+"
    r"(?P<brpart>\d+)\s+(?P<cover>\d+)%"
)  # строка может быть перенесена из-за колонки Missing (-m), поэтому без $


def git(*args: str) -> str:
    proc = subprocess.run(
        ["git", "-c", "core.quotepath=false", *args], cwd=str(ROOT),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), proc.stderr.decode("utf-8", "replace")))
    return proc.stdout.decode("utf-8", "replace")


def norm(path: str) -> str:
    return path.replace("\\", "/")


def read_text(path: Path) -> str:
    # utf-8-sig: PowerShell Out-File -Encoding utf8 в PS 5.1 пишет BOM.
    return path.read_text(encoding="utf-8-sig", errors="replace")


def load_coverage() -> dict[str, dict]:
    result = {}
    if not (RAW / "coverage.txt").exists():
        return result
    for line in read_text(RAW / "coverage.txt").splitlines():
        m = COV_ROW_RE.match(line.strip())
        if not m:
            continue
        result[norm(m.group("name"))] = {
            "stmts": int(m.group("stmts")),
            "miss": int(m.group("miss")),
            "branch": int(m.group("branch")),
            "brpart": int(m.group("brpart")),
            "cover": int(m.group("cover")),
        }
    return result


def load_dynamic_lines() -> list[str]:
    if not (RAW / "dynamic_grep.txt").exists():
        return []
    lines = []
    for line in read_text(RAW / "dynamic_grep.txt").splitlines():
        if line.startswith(COMMIT + ":"):
            line = line[len(COMMIT) + 1:]
        if line.strip():
            lines.append(line)
    return lines


def ast_context(path: str) -> dict:
    """Карта (line, name) -> контекст из AST коммита."""
    try:
        src = git("show", "%s:%s" % (COMMIT, path))
    except RuntimeError:
        return {}
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return {}
    ctx: dict[tuple[int, str], dict] = {}

    def add(node, name, kind, parent, in_enum, framework_cb):
        ctx.setdefault((node.lineno, name), {
            "kind": kind, "parent": parent, "in_enum": in_enum,
            "framework_cb": framework_cb,
        })

    def is_enum_class(node: ast.ClassDef) -> bool:
        for b in node.bases:
            t = b.id if isinstance(b, ast.Name) else (b.attr if isinstance(b, ast.Attribute) else "")
            if "Enum" in t:
                return True
        return False

    def is_handler_class(node: ast.ClassDef) -> bool:
        for b in node.bases:
            t = b.id if isinstance(b, ast.Name) else (b.attr if isinstance(b, ast.Attribute) else "")
            if "Handler" in t or "Server" in t or "HTTP" in t:
                return True
        return False

    def walk(body, parent, in_enum, in_handler):
        for node in body:
            if isinstance(node, ast.ClassDef):
                add(node, node.name, "class", parent, False, False)
                walk(node.body, "class", is_enum_class(node), is_handler_class(node))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                kind = "method" if parent == "class" else "function"
                cb = parent == "class" and in_handler and node.name in FRAMEWORK_CALLBACKS
                add(node, node.name, kind, parent, False, cb)
                walk(node.body, "function", in_enum, in_handler)
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        add(node, t.id, "assignment", parent, in_enum, False)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                add(node, node.target.id, "assignment", parent, in_enum, False)
            elif isinstance(node, ast.ImportFrom):
                for a in node.names:
                    add(node, a.asname or a.name.split(".")[0], "import", parent, False, False)
            elif isinstance(node, ast.Import):
                for a in node.names:
                    add(node, a.asname or a.name.split(".")[0], "import", parent, False, False)
            else:
                for child in ast.iter_child_nodes(node):
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        walk([child], parent, in_enum, in_handler)

    walk(tree.body, "module", False, False)
    return ctx


def static_refs_for(symbol: str, file: str, line: int, scope_file_only: bool = False) -> tuple[int, list[str]]:
    args = ["grep", "-n", "-w", symbol, COMMIT]
    if scope_file_only:
        args += ["--", file]
    try:
        out = git(*args)
    except RuntimeError:
        out = ""
    defline = "%s:%s:%d:" % (COMMIT, file, int(line))
    refs = []
    for row in out.splitlines():
        if scope_file_only:
            # формат: <commit>:<файл>:<строка>:...
            if row.startswith(defline):
                continue
            refs.append(row)
        else:
            if row.startswith(defline):
                continue
            refs.append(row)
    return len(refs), refs[:5]


def dynamic_hits_for(symbol: str, dyn_lines: list[str]) -> list[str]:
    rx = re.compile(r"\b%s\b" % re.escape(symbol))
    hits = []
    for line in dyn_lines:
        if rx.search(line):
            hits.append(line[:200])
    return hits


def build_items() -> tuple[list[dict], list[dict], list[str]]:
    cov = load_coverage()
    dyn_lines = load_dynamic_lines()
    vulture_rows = []
    pyflakes_undef = []
    if not (RAW / "vulture.txt").exists() or not (RAW / "pyflakes.txt").exists():
        raise RuntimeError("нет сырых прогонов в %s" % RAW)
    for line in read_text(RAW / "vulture.txt").splitlines():
        m = VULTURE_RE.match(line.strip())
        if m:
            vulture_rows.append(m.groupdict())
    pyflakes_imports = []
    for line in read_text(RAW / "pyflakes.txt").splitlines():
        m = PYFLAKES_IMPORT_RE.match(line.strip())
        if m:
            pyflakes_imports.append(m.groupdict())
            continue
        m2 = PYFLAKES_UNDEF_RE.match(line.strip())
        if m2:
            pyflakes_undef.append(m2.groupdict())

    ast_cache: dict[str, dict] = {}
    items = []

    def add_item(entry):
        items.append(entry)

    for v in vulture_rows:
        file = norm(v["file"])
        line_no = int(v["line"])
        sym = v["sym"]
        what = v["what"]
        conf = int(v["conf"])
        if file not in ast_cache:
            ast_cache[file] = ast_context(file)
        info = ast_cache[file].get((line_no, sym), {})
        in_enum = bool(info.get("in_enum"))
        framework_cb = bool(info.get("framework_cb"))
        parent = info.get("parent")
        ast_kind = info.get("kind")

        if what in ("function", "method", "property"):
            kind = "method" if what in ("method", "property") or ast_kind == "method" else "function"
            category = "function"
        elif what == "class":
            kind, category = "class", "class"
        elif what == "import":
            kind, category = "import", "import"
        elif what == "attribute":
            kind, category = "constant", "constant"
        else:  # variable
            kind, category = "constant", "constant"

        co = cov.get(file, {})
        coverage_percent = co.get("cover") if co else None
        static_refs, refs_sample = static_refs_for(sym, file, line_no)
        dyn_hits = dynamic_hits_for(sym, dyn_lines)

        status = "candidate"
        note = ""
        evidence = []
        if static_refs > 0:
            status = "excluded_dynamic"
            note = "не мёртвый: есть статические ссылки (%d)" % static_refs
            evidence.append("static_refs=%d: %s" % (static_refs, "; ".join(refs_sample[:2])))
        elif dyn_hits:
            status = "excluded_dynamic"
            note = "не мёртвый: есть динамическая ссылка/совпадение в скане динамики"
            evidence.append("dynamic: %s" % dyn_hits[0])
        elif framework_cb:
            status = "needs_manual"
            note = "callback фреймворка (BaseHTTPRequestHandler) — вызывается не из кода проекта"
        elif in_enum:
            status = "needs_manual"
            note = "член перечисления (Enum) — возможный публичный API"
        elif what == "attribute":
            status = "needs_manual"
            note = "атрибут экземпляра — возможен доступ через getattr/отладку"
        elif ast_kind == "assignment" and parent == "function":
            status = "needs_manual"
            note = "локальная переменная — проверить вручную (возможен побочный эффект)"
        elif ast_kind == "assignment" and parent == "class":
            status = "needs_manual"
            note = "атрибут/поле класса — возможен протокол/десериализация"
        elif ast_kind is None:
            status = "needs_manual"
            note = "контекст AST не определён (например, имя в except ... as) — проверить вручную"

        override = OVERRIDES.get((file, line_no, sym))
        if override is not None:
            status, note = override

        evidence.insert(0, "vulture.txt: %s:%d unused %s '%s' (%d%%)" % (file, line_no, what, sym, conf))
        if coverage_percent is not None:
            evidence.append("coverage.txt: %s %d%%" % (file, coverage_percent))
            if status == "candidate" and coverage_percent and coverage_percent > 0:
                # Файл исполнялся, но символ не исполнялся отдельно — оставляем кандидатом,
                # помечая, что покрытие файла не является доказательством мёртвости символа.
                evidence.append("покрытие файла %d%% — не символ" % coverage_percent)
        if note:
            evidence.append(note)
        add_item({
            "symbol": sym,
            "kind": kind,
            "file": file,
            "line": line_no,
            "category": category,
            "status": status,
            "proof": {
                "static_refs": static_refs,
                "static_check_command": 'git grep -n -w "%s" %s' % (sym, COMMIT),
                "dynamic_patterns_checked": DYNAMIC_PATTERNS,
                "dynamic_hits": dyn_hits[:3],
                "vulture_confidence": conf,
                "coverage_percent": coverage_percent,
            },
            "evidence": "; ".join(evidence),
        })

    for p in pyflakes_imports:
        file = norm(p["file"])
        line_no = int(p["line"])
        sym = p["sym"].rsplit(".", 1)[-1]
        static_refs, refs_sample = static_refs_for(sym, file, line_no, scope_file_only=True)
        dyn_hits = dynamic_hits_for(sym, dyn_lines)
        co = cov.get(file, {})
        coverage_percent = co.get("cover") if co else None
        if static_refs > 0:
            status = "excluded_dynamic"
            note = "имя используется в том же файле (%d)" % static_refs
        elif dyn_hits:
            status = "excluded_dynamic"
            note = "совпадение в скане динамики"
        else:
            status = "candidate"
            note = "неиспользуемый импорт (pyflakes); локальных использований нет"
        override = OVERRIDES.get((file, line_no, sym))
        if override is not None:
            status, note = override
        evidence = "pyflakes.txt: %s:%d unused import '%s'; %s" % (file, line_no, p["sym"], note)
        if refs_sample:
            evidence += "; refs: " + "; ".join(refs_sample[:2])
        add_item({
            "symbol": sym,
            "kind": "import",
            "file": file,
            "line": line_no,
            "category": "import",
            "status": status,
            "proof": {
                "static_refs": static_refs,
                "static_check_command": 'git grep -n -w "%s" %s -- %s' % (sym, COMMIT, file),
                "dynamic_patterns_checked": DYNAMIC_PATTERNS,
                "dynamic_hits": dyn_hits[:3],
                "vulture_confidence": None,
                "coverage_percent": coverage_percent,
            },
            "evidence": evidence,
        })

    items.sort(key=lambda x: (x["file"], x["line"], x["symbol"], x["category"]))
    return items, pyflakes_undef, sorted(cov.keys())


def tool_versions() -> dict:
    def ver(pkg: str) -> str:
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "show", pkg], cwd=str(ROOT),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
        )
        out = proc.stdout.decode("utf-8", "replace")
        m = re.search(r"^Version:\s*(.+)$", out, re.M)
        return m.group(1).strip() if m else "не установлен"
    return {
        "vulture": ver("vulture"),
        "pyflakes": ver("pyflakes"),
        "coverage": ver("coverage"),
        "python": sys.version.split()[0],
    }


def build_doc(items: list[dict], pyflakes_undef: list[dict]) -> dict:
    summary = {
        "candidates": sum(1 for i in items if i["status"] == "candidate"),
        "excluded_dynamic": sum(1 for i in items if i["status"] == "excluded_dynamic"),
        "needs_manual": sum(1 for i in items if i["status"] == "needs_manual"),
    }
    return {
        "schema": "dead_code_inventory_v1",
        "commit": COMMIT,
        "tools": tool_versions(),
        "summary": summary,
        "raw_artifacts": [
            "tools/raw/vulture.txt",
            "tools/raw/pyflakes.txt",
            "tools/raw/dynamic_grep.txt",
            "tools/raw/coverage.txt",
        ],
        "extra_notes": {
            "coverage_run_log": "tools/raw/coverage_run.txt",
            "coverage_command": ".venv\\Scripts\\python.exe -m coverage run --branch -m pytest -q",
            "pyflakes_undefined_names": [
                {"file": norm(u["file"]), "line": int(u["line"]), "symbol": u["sym"],
                 "note": "не мёртвый код: потенциально неопределённое имя (баг), в 0.1 не чинится"}
                for u in pyflakes_undef
            ],
            "removal": "ничего не удалялось; удаление — блок Phase 0 — 0.9",
        },
        "items": items,
    }


def md_bytes(doc: dict) -> bytes:
    items = doc["items"]
    summary = doc["summary"]
    tools = doc["tools"]
    cands = [i for i in items if i["status"] == "candidate"]
    excl = [i for i in items if i["status"] == "excluded_dynamic"]
    manual = [i for i in items if i["status"] == "needs_manual"]

    def esc(s) -> str:
        return str(s).replace("|", "\\|").replace("\n", " ")

    def proof_str(i) -> str:
        p = i["proof"]
        return "static_refs=%d, dynamic_hits=%d, vulture=%s, coverage=%s" % (
            p["static_refs"], len(p["dynamic_hits"]),
            "—" if p["vulture_confidence"] is None else "%d%%" % p["vulture_confidence"],
            "—" if p["coverage_percent"] is None else "%d%%" % p["coverage_percent"],
        )

    out = []
    out.append("# Инвентаризация мёртвого кода — Griga AGI v0.10.1 (блок Phase 0 — 0.1)")
    out.append("")
    out.append("- **Коммит:** `%s` (v0.10.1); анализ по дереву коммита (`git grep ... %s`, `git show`), не по рабочей копии." % (doc["commit"], doc["commit"]))
    out.append("- **Команда:** `.venv\\Scripts\\python.exe bug-reports\\phase0-01\\tools\\collect_dead_code.py`; проверка: `--check`")
    out.append("- **Версии инструментов:** vulture %s, pyflakes %s, coverage %s, Python %s" % (
        tools["vulture"], tools["pyflakes"], tools["coverage"], tools["python"]))
    out.append("- **Вердикт по удалению:** ничего не удалялось; удаление — строго блок Phase 0 — 0.9.")
    out.append("")
    out.append("## Методология")
    out.append("")
    out.append("1. **Статика:** `python -m vulture griga --min-confidence 60 --sort-by-size` → `tools/raw/vulture.txt`; `python -m pyflakes griga scripts tests` → `tools/raw/pyflakes.txt` (неиспользуемые импорты; прочие находки pyflakes — в примечании ниже).")
    out.append("2. **Динамика:** `git grep -n -E \"__import__|importlib|getattr|setattr|globals\\(|eval\\(|exec\\(|runpy|pkgutil|import_module\" %s -- \"*.py\"` → `tools/raw/dynamic_grep.txt`. Проверяемые паттерны: %s." % (doc["commit"], ", ".join("`%s`" % p for p in DYNAMIC_PATTERNS)))
    out.append("3. **Покрытие (вспомогательно):** `python -m coverage run --branch -m pytest -q` (полный прогон, exit 0) → `tools/raw/coverage_run.txt`; `python -m coverage report -m` → `tools/raw/coverage.txt`. Покрытие в отчёте — процент по файлу, а не по символу; в приговор не входит.")
    out.append("4. **Доказательство по кандидату:** `static_refs=0` (число совпадений `git grep -n -w \"<symbol>\" %s` в дереве коммита за вычетом строки определения), `dynamic_hits=[]` (символ не встречается в строках скана динамики), плюс AST-контекст (enum-члены, callback-и HTTP-обработчика, атрибуты и локальные переменные не считаются автоматическими кандидатами)." % doc["commit"])
    out.append("   - **Границы поиска для импортов (`kind=import`):** для них `static_refs=0` означает «0 ссылок в области файла» — поиск идёт командой `git grep -n -w \"<symbol>\" %s -- <file>`. Глобально то же имя может встречаться в других файлах как класс или импорт (пример: `Edge` в `griga/learning/forgetting.py:14`). Для не-import кандидатов поиск идёт по всему дереву коммита." % doc["commit"])
    out.append("5. **Правила статусов:** `candidate` — мёртвый кандидат (статических и динамических ссылок нет); `excluded_dynamic` — «не мёртвый» (есть статические или динамические ссылки); `needs_manual` — требует ручной проверки (framework-callback, Enum, атрибут/поле класса, локальная переменная).")
    out.append("6. **Ограничения:** vulture/pyflakes/coverage установлены в локальное `.venv` (не в `requirements.txt`); полный `/` выбора покрытия не используется как приговор; модули, подключаемые только по имени файла/CLI, могут не учитываться статикой — помечено `needs_manual`.")
    out.append("7. **`static_refs`:** считается по всему дереву; упоминания в `docs/`, `CHANGELOG.md`, vendor JS и продолжения многострочных импортов не доказывают использование — при 0.9 пересчитать ссылки по `griga/`, `scripts/`, `tests/`. Вердикты архитектора по спорным записям (29.12.2026, `pre0.2/10-stepa-decisions.md` §5/§7) применены явными `OVERRIDES` в генераторе.")
    out.append("")
    out.append("## Сводка")
    out.append("")
    out.append("| Показатель | Значение |")
    out.append("|---|---:|")
    out.append("| Всего записей | %d |" % len(items))
    out.append("| `candidate` (кандидаты в мёртвый код) | %d |" % summary["candidates"])
    out.append("| `excluded_dynamic` (не мёртвый: есть ссылки) | %d |" % summary["excluded_dynamic"])
    out.append("| `needs_manual` (требует ручной проверки) | %d |" % summary["needs_manual"])
    out.append("")
    out.append("## Кандидаты в мёртвый код (`status=candidate`)")
    out.append("")
    out.append("| символ | файл:строка | вид | доказательство (static_refs=0, dynamic=0, vulture, coverage) | вывод |")
    out.append("|---|---|---|---|---|")
    for i in cands:
        out.append("| `%s` | `%s:%d` | %s | %s | кандидат; удалять в 0.9 после ручного ревью |" % (
            esc(i["symbol"]), esc(i["file"]), i["line"], esc(i["kind"]), proof_str(i)))
    out.append("")
    out.append("## Исключено динамикой / не мёртвый (`status=excluded_dynamic`)")
    out.append("")
    out.append("| символ | файл:строка | вид | доказательство | причина |")
    out.append("|---|---|---|---|---|")
    for i in excl:
        out.append("| `%s` | `%s:%d` | %s | %s | %s |" % (
            esc(i["symbol"]), esc(i["file"]), i["line"], esc(i["kind"]), proof_str(i),
            esc(i["evidence"].split("; ")[-1])))
    out.append("")
    out.append("## Требует ручной проверки (`status=needs_manual`)")
    out.append("")
    out.append("| символ | файл:строка | вид | доказательство | причина |")
    out.append("|---|---|---|---|---|")
    for i in manual:
        out.append("| `%s` | `%s:%d` | %s | %s | %s |" % (
            esc(i["symbol"]), esc(i["file"]), i["line"], esc(i["kind"]), proof_str(i),
            esc(i["evidence"].split("; ")[-1])))
    out.append("")
    undef = doc["extra_notes"]["pyflakes_undefined_names"]
    out.append("## Прочие находки pyflakes (не мёртвый код, в 0.1 не чинятся)")
    out.append("")
    if undef:
        for u in undef:
            out.append("- `%s:%d` — `undefined name '%s'` (потенциальный баг, зафиксирован без исправления)." % (
                u["file"], u["line"], u["symbol"]))
    else:
        out.append("- нет")
    out.append("")
    out.append("## Сырые артефакты")
    out.append("")
    for p in doc["raw_artifacts"]:
        out.append("- `%s`" % p)
    out.append("- `tools/raw/coverage_run.txt` (лог запуска coverage)")
    out.append("")
    out.append("## Границы")
    out.append("")
    out.append("**Ничего не удалялось; удаление — блок 0.9.** Файлы `griga/`, `tests/`, `scripts/` в 0.1 не изменялись.")
    out.append("")
    return "\n".join(out).encode("utf-8")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)

    items, pyflakes_undef, cov_files = build_items()
    doc = build_doc(items, pyflakes_undef)
    raw_json = (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    raw_md = md_bytes(doc)

    print("items=%d candidates=%d excluded_dynamic=%d needs_manual=%d cov_files=%d" % (
        len(items), doc["summary"]["candidates"], doc["summary"]["excluded_dynamic"],
        doc["summary"]["needs_manual"], len(cov_files)))
    print("cov_files_missing_from_report=%s" % [
        p for p in sorted({i["file"] for i in items}) if p not in cov_files][:5])
    print("json_sha256=%s" % hashlib.sha256(raw_json).hexdigest())

    errors = []
    valid_status = {"candidate", "excluded_dynamic", "needs_manual"}
    for i in items:
        if i["status"] not in valid_status:
            errors.append("%s:%d недопустимый status" % (i["file"], i["line"]))
        p = i["proof"]
        if i["status"] == "candidate":
            key = (i["file"], i["line"], i["symbol"])
            override_candidate = key in OVERRIDES and OVERRIDES[key][0] == "candidate"
            if p["static_refs"] != 0 and not override_candidate:
                errors.append("%s: candidate со static_refs=%d" % (i["symbol"], p["static_refs"]))
            if p["dynamic_hits"]:
                errors.append("%s: candidate с dynamic_hits" % i["symbol"])
            if p["dynamic_patterns_checked"] != DYNAMIC_PATTERNS:
                errors.append("%s: неполный dynamic_patterns_checked" % i["symbol"])
        if not i.get("evidence"):
            errors.append("%s:%d пустой evidence" % (i["file"], i["line"]))
    for e in errors:
        print("VALIDATION ERROR: %s" % e)

    if not args.check:
        OUT_JSON.write_bytes(raw_json)
        OUT_MD.write_bytes(raw_md)
        print("written: %s" % OUT_JSON.relative_to(ROOT))
        print("written: %s" % OUT_MD.relative_to(ROOT))
        return 1 if errors else 0

    failures = list(errors)
    for name in ("vulture.txt", "pyflakes.txt", "dynamic_grep.txt", "coverage.txt"):
        p = RAW / name
        if not p.exists() or p.stat().st_size == 0:
            failures.append("raw-файл отсутствует или пуст: %s" % p)
    if not OUT_JSON.exists() or not OUT_MD.exists():
        failures.append("артефакты отсутствуют, сначала запустите без --check")
    else:
        stored_raw = OUT_JSON.read_bytes()
        if hashlib.sha256(stored_raw).hexdigest() != hashlib.sha256(raw_json).hexdigest():
            failures.append("sha256 JSON не совпадает с пересчитанным")
        if OUT_MD.read_bytes() != raw_md:
            failures.append("md не совпадает с пересчитанным")
    if failures:
        for f in failures:
            print("CHECK FAIL: %s" % f)
        return 1
    print("CHECK OK: items=%d candidates=%d json_sha256=%s" % (
        len(items), doc["summary"]["candidates"], hashlib.sha256(raw_json).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
