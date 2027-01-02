#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Снимок regression_baseline_v0.10.1 (регрессия 25 реплик M45, без LLM).

Воспроизводит fixture из tests/test_m45_dialog_regression.py (TEXTS импортируется
из теста; сам тест не изменяется), пишет 14-regression-baseline.json и
14-regression-baseline.md, прогоняет pytest-селектор и применяет критерий §1-В3.

Запуск:
  python capture_regression_baseline.py --out ...json --md ...md   # снять снимок
  python capture_regression_baseline.py --check                    # проверить детерминизм
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

COMMIT = "518569c"
ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
DEFAULT_JSON = HERE.parent / "14-regression-baseline.json"
DEFAULT_MD = HERE.parent / "14-regression-baseline.md"
NODEID = "tests/test_m45_dialog_regression.py"
COMMAND = ".venv\\Scripts\\python.exe -m pytest tests/test_m45_dialog_regression.py -q"
UDPIPE_MODEL = "data/models/russian-syntagrus-ud-2.5-191206.udpipe"

FORBIDDEN_RESPONSE_SUBSTRINGS = ["биоток"]
FORBIDDEN_WHEN_UNKNOWN_NONEMPTY = ["всё понятно"]

CRITERION_TEXT = (
    "Уровень блока (гейт 0.1): pytest tests/test_m45_dialog_regression.py -q -> 9 passed, "
    "0 failed, 0 skipped; все 25 реплик allowed is True. Уровень реплики (PASS): allowed is True "
    "И выполнено контрольное утверждение для этой реплики И response_sha256 совпадает с "
    "baseline-снимком v0.10.1 (для снимка «как есть»). Любое расхождение хеша при allowed=True — "
    "WARN (отражается в отчёте); allowed=False или провал контрольного утверждения — FAIL с причиной."
)

CONTROL_ASSERTIONS = {
    "1-25": "allowed == True; нет «биоток»; если unknown_words непуст — нет «всё понятно»",
    "3": "intent == check_understanding; в ответе «не всё» или «не разобрал»",
    "6,18,24": "intent == dialogue_meta",
    "7": "intent == small_talk; в ответе «поговорим»",
    "10": "факт с label == «имя» и объектом «саша»",
    "11": "intent == запомнить_факт; факт с label == «создатель»",
    "12,21,22": "intent == confirm_creator; в ответе «создатель» и («говорил» или «сказал»)",
    "15": "факт is_a (создатель → человек); в ответе нет «случай»",
    "16": "в ответе есть «создатель» и «гриш»",
    "17": "intent == объяснить_непонимание; нет «всё понятно»; в ответе есть «биошок»",
    "23": "intent == answer_identity; ответ ровно «Ты — Саша.»",
}


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def struct_hash(intent: str, allowed: bool, facts: list[dict]) -> str:
    payload = {
        "intent": intent,
        "allowed": allowed,
        "facts": [
            {"s": f["subject"], "r": f["relation"], "o": f["object"],
             "label": f["label"], "status": f["status"]}
            for f in facts
        ],
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def check_assertions(index: int, intent: str, response: str, allowed: bool,
                     facts: list[dict], unknown_words: list[str]) -> list[str]:
    """Возвращает список проваленных контрольных утверждений для реплики."""
    failed = []
    low = response.lower()
    # Общие для всех 1-25.
    if allowed is not True:
        failed.append("allowed != True")
    for bad in FORBIDDEN_RESPONSE_SUBSTRINGS:
        if bad in low:
            failed.append("в ответе запрещённая подстрока «%s»" % bad)
    if unknown_words:
        for bad in FORBIDDEN_WHEN_UNKNOWN_NONEMPTY:
            if bad in low:
                failed.append("«%s» при непустом unknown_words" % bad)
    # Специфические для номера.
    if index == 3:
        if intent != "check_understanding":
            failed.append("intent=%s != check_understanding" % intent)
        if not ("не всё" in low or "не разобрал" in low):
            failed.append("нет «не всё»/«не разобрал»")
    if index in (6, 18, 24):
        if intent != "dialogue_meta":
            failed.append("intent=%s != dialogue_meta" % intent)
    if index == 7:
        if intent != "small_talk":
            failed.append("intent=%s != small_talk" % intent)
        if "поговорим" not in low:
            failed.append("нет «поговорим»")
    if index == 10:
        if not any(f["label"] == "имя" and f["object"] == "саша" for f in facts):
            failed.append("нет факта имя→саша")
    if index == 11:
        if intent != "запомнить_факт":
            failed.append("intent=%s != запомнить_факт" % intent)
        if not any(f["label"] == "создатель" for f in facts):
            failed.append("нет факта с label=создатель")
    if index in (12, 21, 22):
        if intent != "confirm_creator":
            failed.append("intent=%s != confirm_creator" % intent)
        if "создатель" not in low:
            failed.append("нет «создатель»")
        if not ("говорил" in low or "сказал" in low):
            failed.append("нет «говорил»/«сказал»")
    if index == 15:
        if not any(f["relation"] == "is_a" and f["subject"] == "создатель"
                   and f["object"] == "человек" for f in facts):
            failed.append("нет факта is_a создатель→человек")
        if "случай" in low:
            failed.append("в ответе есть «случай»")
    if index == 16:
        if "создатель" not in low:
            failed.append("нет «создатель»")
        if "гриш" not in low:
            failed.append("нет «гриш»")
    if index == 17:
        if intent != "объяснить_непонимание":
            failed.append("intent=%s != объяснить_непонимание" % intent)
        if "всё понятно" in low:
            failed.append("есть «всё понятно»")
        if "биошок" not in low:
            failed.append("нет «биошок»")
    if index == 23:
        if intent != "answer_identity":
            failed.append("intent=%s != answer_identity" % intent)
        if response != "Ты — Саша.":
            failed.append("ответ != «Ты — Саша.»")
    return failed


def run_turns(fixed_dt: datetime | None = None) -> list[dict]:
    """Прогоняет 25 реплик M45.

    Если передан ``fixed_dt``, часы парсера замораживаются на этом моменте:
    так ``--check`` воспроизводит относительные даты («сегодня»/«вчера») из
    даты снятия сохранённого снимка, не завися от системного времени.
    """
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    os.chdir(str(ROOT))
    from griga.config import Config, MemoryConfig
    from griga.dialogue import Dialogue
    from griga.graph.graph import KnowledgeGraph
    from griga.perception.parser import PerceptionParser
    from griga.storage.memory import MemoryStorage
    from griga.speech.verifier import Verifier
    from tests.test_m45_dialog_regression import TEXTS

    if len(TEXTS) != 25:
        raise RuntimeError("ожидалось 25 реплик в TEXTS, получено %d" % len(TEXTS))

    config = Config(memory=MemoryConfig(top_k=8))
    parser = (
        PerceptionParser(config, clock=lambda: fixed_dt)
        if fixed_dt is not None
        else None
    )
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage(), system_context=True), config, parser=parser, learning=False
    )
    verifier = Verifier(parser=dialogue.parser, graph=dialogue.graph, language="ru")

    turns = []
    for index, text in enumerate(TEXTS, start=1):
        turn = dialogue.turn(text)
        verification = verifier.verify(turn.response, turn.parse.facts(), intent=turn.intent)
        try:
            raw_facts = list(turn.parse.facts())
        except AttributeError:
            raw_facts = []
        facts = []
        for st in raw_facts:
            label = getattr(st, "label", "") or ""
            status = getattr(st, "status", None)
            if status is None:
                pol = getattr(st, "polarity", None)
                status = getattr(pol, "value", pol) if pol is not None else ""
            facts.append({
                "subject": st.subject.lemma,
                "relation": st.relation.value,
                "object": st.object.lemma,
                "label": label,
                "status": str(status),
            })
        unknown = list(getattr(dialogue, "last_unknown_words", ()) or ())
        allowed = bool(verification.allowed)
        intent = str(turn.intent)
        response = str(turn.response)
        failed = check_assertions(index, intent, response, allowed, facts, unknown)
        if failed:
            status = "FAIL"
            reason = "; ".join(failed)
        else:
            status = "PASS"
            reason = None
        turns.append({
            "index": index,
            "text": text,
            "intent": intent,
            "response": response,
            "response_sha256": sha256_text(response),
            "struct_sha256": struct_hash(intent, allowed, facts),
            "allowed": allowed,
            "verifier_message": str(getattr(verification, "message", "") or ""),
            "facts": facts,
            "unknown_words": unknown,
            "status": status,
            "reason": reason,
            "_failed": failed,
        })
    return turns


def run_pytest() -> tuple[dict, str]:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    # pyproject задаёт addopts="-q"; сбрасываем его, чтобы второй -q не скрыл
    # итоговую строку «N passed» (сам селектор и тест не меняются).
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", NODEID, "-o", "addopts=", "-q"],
        cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        env=env, check=False,
    )
    out = proc.stdout.decode("utf-8", "replace")
    def num(pattern: str) -> int:
        m = re.search(pattern, out)
        return int(m.group(1)) if m else 0
    passed = num(r"(\d+) passed")
    failed = num(r"(\d+) failed")
    skipped = num(r"(\d+) skipped")
    errors = num(r"(\d+) errors?")
    if errors and failed == 0:
        failed = errors
    return {
        "nodeid": NODEID,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "exit_code": int(proc.returncode),
    }, out


def build_document(turns: list[dict], pytest_info: dict, *, created_at: str) -> dict:
    clean_turns = [{k: v for k, v in t.items() if not k.startswith("_")} for t in turns]
    allowed_n = sum(1 for t in clean_turns if t["allowed"])
    known_fail = sum(1 for t in clean_turns if t["status"] == "FAIL")
    try:
        from importlib.metadata import version
        pytest_version = version("pytest")
    except Exception:  # pragma: no cover
        pytest_version = "unknown"
    model_path = ROOT / UDPIPE_MODEL
    doc = {
        "schema": "regression_baseline_v1",
        "name": "regression_baseline_v0.10.1",
        "created_at": created_at,
        "tag": "v0.10.1",
        "commit": subprocess.run(
            ["git", "rev-parse", COMMIT], cwd=str(ROOT),
            stdout=subprocess.PIPE, check=True,
        ).stdout.decode("utf-8").strip(),
        "command": COMMAND,
        "environment": {
            "python": platform.python_version(),
            "pytest": pytest_version,
            "platform": platform.platform(),
            "udpipe_model_present": bool(model_path.exists()),
            "udpipe_model_path": UDPIPE_MODEL,
            "udpipe_model_bytes": model_path.stat().st_size if model_path.exists() else 0,
        },
        "pytest": pytest_info,
        "criterion": {
            "version": "criterion_v1",
            "author": "архитектор Стёпа",
            "text": CRITERION_TEXT,
            "control_assertions": CONTROL_ASSERTIONS,
            "forbidden_response_substrings": FORBIDDEN_RESPONSE_SUBSTRINGS,
            "forbidden_when_unknown_nonempty": FORBIDDEN_WHEN_UNKNOWN_NONEMPTY,
        },
        "totals": {
            "turns": len(clean_turns),
            "allowed": allowed_n,
            "pytest_pass": pytest_info["passed"],
            "pytest_fail": pytest_info["failed"],
            "known_failures": known_fail,
        },
        "turns": clean_turns,
    }
    return doc


def md_bytes(doc: dict, pytest_out: str) -> bytes:
    def esc(s) -> str:
        return str(s).replace("|", "\\|").replace("\n", " ")

    out = []
    out.append("# Baseline регрессии 25 реплик — `regression_baseline_v0.10.1`")
    out.append("")
    out.append("- **Создано:** %s" % doc["created_at"])
    out.append("- **Коммит:** `%s`" % doc["commit"])
    out.append("- **Тег:** `%s`" % doc["tag"])
    out.append("- **Команда:** `%s`" % doc["command"])
    env = doc["environment"]
    out.append("- **Окружение:** Python %s, pytest %s, %s" % (env["python"], env["pytest"], esc(env["platform"])))
    out.append("- **UDPipe-модель:** %s (`%s`, %d байт)" % (
        "есть" if env["udpipe_model_present"] else "отсутствует",
        env["udpipe_model_path"], env["udpipe_model_bytes"]))
    out.append("- **Скрипт:** `bug-reports/phase0-01/tools/capture_regression_baseline.py`; проверка: `--check`")
    out.append("")
    out.append("## Формальный критерий «прошло» (criterion_v1, автор — архитектор Стёпа)")
    out.append("")
    out.append(CRITERION_TEXT)
    out.append("")
    out.append("| Номер(а) реплик | Контрольное утверждение |")
    out.append("|---|---|")
    for k, v in CONTROL_ASSERTIONS.items():
        out.append("| %s | %s |" % (k, esc(v)))
    out.append("")
    out.append("Запрещённые подстроки ответа: %s. При непустом `unknown_words` запрещено: %s." % (
        ", ".join("«%s»" % x for x in FORBIDDEN_RESPONSE_SUBSTRINGS),
        ", ".join("«%s»" % x for x in FORBIDDEN_WHEN_UNKNOWN_NONEMPTY)))
    out.append("")
    out.append("## Сводка")
    out.append("")
    tot = doc["totals"]
    out.append("- **Реплик:** %d" % tot["turns"])
    out.append("- **allowed:** %d из %d" % (tot["allowed"], tot["turns"]))
    out.append("- **PASS:** %d; **FAIL (известные падения):** %d" % (
        tot["turns"] - tot["known_failures"], tot["known_failures"]))
    out.append("- **pytest:** `%s -q` → passed=%d, failed=%d, skipped=%d, exit_code=%d" % (
        NODEID, tot["pytest_pass"], tot["pytest_fail"],
        doc["pytest"]["skipped"], doc["pytest"]["exit_code"]))
    out.append("- **Известные падения:** %s" % (
        "нет" if tot["known_failures"] == 0 else "см. таблицу ниже (столбец «причина»)"))
    out.append("")
    out.append("## Таблица 25 реплик")
    out.append("")
    out.append("| № | реплика (сокр.) | intent | allowed | ответ / хеш | статус | причина |")
    out.append("|---:|---|---|---|---|---|---|")
    for t in doc["turns"]:
        short_text = " ".join(t["text"].split())
        if len(short_text) > 60:
            short_text = short_text[:57] + "..."
        short_resp = " ".join(t["response"].split())
        if len(short_resp) > 110:
            short_resp = short_resp[:107] + "..."
        out.append("| %d | %s | %s | %s | %s<br>`%s` | %s | %s |" % (
            t["index"], esc(short_text), esc(t["intent"]), str(t["allowed"]).lower(),
            esc(short_resp), t["response_sha256"][:16] + "…", t["status"],
            esc(t["reason"]) if t["reason"] else "—",
        ))
    out.append("")
    out.append("Полные тексты ответов и `response_sha256`/`struct_sha256` — в `14-regression-baseline.json`.")
    out.append("")
    out.append("## Воспроизведение и детерминированность")
    out.append("")
    out.append("```powershell")
    out.append(COMMAND)
    out.append(".venv\\Scripts\\python.exe bug-reports\\phase0-01\\tools\\capture_regression_baseline.py --out bug-reports\\phase0-01\\14-regression-baseline.json --md bug-reports\\phase0-01\\14-regression-baseline.md")
    out.append(".venv\\Scripts\\python.exe bug-reports\\phase0-01\\tools\\capture_regression_baseline.py --check")
    out.append("```")
    out.append("")
    out.append("`--check` повторяет прогон и сравнивает детерминированное содержимое JSON (без `created_at`) и таблицу md; при совпадении всех `response_sha256`/`struct_sha256` снимок считается воспроизводимым.")
    out.append("")
    out.append("## Приложение: фактический вывод pytest-селектора")
    out.append("")
    out.append("```text")
    sanitized = re.sub(r"\d+(?:\.\d+)?s\b", "<time>", pytest_out.strip())
    out.append("\n".join(l for l in sanitized.splitlines()[-12:]))
    out.append("```")
    out.append("")
    return "\n".join(out).encode("utf-8")


def normalise(doc: dict) -> dict:
    d = json.loads(json.dumps(doc, ensure_ascii=False))
    d.pop("created_at", None)
    return d


def comparable(doc: dict) -> dict:
    """Нормализация для сравнения --check: environment зависит от ОС/Python
    и не является частью детерминированного ответа."""
    d = normalise(doc)
    d.pop("environment", None)
    return d


def normalised_json_sha256(doc: dict) -> str:
    """Стабильный sha256 нормализованного JSON (без created_at) — та же форма,
    что участвует в сравнении --check; не зависит от времени запуска."""
    normalised = (json.dumps(normalise(doc), ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    return hashlib.sha256(normalised).hexdigest()


def _strip_pytest_warnings(text: str) -> str:
    """DEBT-111: блок warnings pytest нестабилен (фильтр pymorphy2); ответы не меняет."""
    lines = []
    skipping = False
    for line in text.splitlines():
        if line.startswith("============================== warnings summary"):
            skipping = True
            continue
        if skipping:
            if line.startswith("-- Docs:"):
                skipping = False
                continue
            if line.strip() and re.search(r"\b\d+ passed", line):
                skipping = False
            else:
                continue
        line = re.sub(r", \d+ warnings\b", "", line)
        line = re.sub(r", \d+ warning\b", "", line)
        lines.append(line)
    return "\n".join(lines)


def md_without_created(text: str) -> str:
    filtered_lines = []
    for ln in text.splitlines():
        if ln.startswith("- **Создано:**") or ln.startswith("- **Окружение:**"):
            continue
        if ln.startswith("## Приложение: фактический вывод pytest-селектора"):
            break
        filtered_lines.append(ln)
    return _strip_pytest_warnings("\n".join(filtered_lines))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_JSON))
    ap.add_argument("--md", default=str(DEFAULT_MD))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)

    out_path = Path(args.out)
    md_path = Path(args.md)
    stored: dict | None = None
    fixed_dt: datetime | None = None
    if args.check:
        # При --check сначала читаем сохранённый снимок и берём дату из его
        # created_at: относительные даты («сегодня»/«вчера») должны считаться
        # от даты снятия, а не от системного времени текущего прогона.
        if not out_path.exists() or not md_path.exists():
            print("CHECK FAIL: снимок отсутствует, сначала запустите без --check")
            return 1
        stored = json.loads(out_path.read_text(encoding="utf-8"))
        created_raw = stored.get("created_at")
        try:
            fixed_dt = datetime.fromisoformat(str(created_raw))
        except (TypeError, ValueError):
            print("CHECK FAIL: в снимке некорректный created_at: %r" % (created_raw,))
            return 1
        if fixed_dt.tzinfo is None:
            fixed_dt = fixed_dt.replace(tzinfo=timezone.utc)

    turns = run_turns(fixed_dt=fixed_dt)
    pytest_info, pytest_out = run_pytest()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    doc = build_document(turns, pytest_info, created_at=now)
    raw_json = (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    raw_md = md_bytes(doc, pytest_out)

    allowed_n = sum(1 for t in doc["turns"] if t["allowed"])
    failed_n = sum(1 for t in doc["turns"] if t["status"] == "FAIL")
    print("total=%d allowed=%d failed=%d pytest_passed=%d pytest_failed=%d pytest_exit=%d" % (
        len(doc["turns"]), allowed_n, failed_n,
        pytest_info["passed"], pytest_info["failed"], pytest_info["exit_code"]))
    hash_doc = stored if args.check and stored is not None else doc
    print("json_sha256=%s (нормализованный JSON без created_at; стабилен между запусками)" % normalised_json_sha256(hash_doc))
    print("raw_json_sha256=%s (свежий JSON с created_at; меняется от запуска к запуску)" % hashlib.sha256(raw_json).hexdigest())
    for t in doc["turns"]:
        if t["status"] != "PASS":
            print("  %d FAIL: %s" % (t["index"], t["reason"]))

    if not args.check:
        out_path.write_bytes(raw_json)
        md_path.write_bytes(raw_md)
        print("written: %s" % out_path)
        print("written: %s" % md_path)
        return 0

    # --check: сравнить новый прогон с сохранённым снимком.
    failures = []
    assert stored is not None
    if comparable(stored) != comparable(doc):
        st_turns = {t["index"]: t for t in stored.get("turns", [])}
        for t in doc["turns"]:
            old = st_turns.get(t["index"])
            if old is None:
                failures.append("реплика %d отсутствует в снимке" % t["index"])
                continue
            if old.get("response_sha256") != t["response_sha256"]:
                failures.append("реплика %d: response_sha256 изменился (WARN-условие)" % t["index"])
            if old.get("struct_sha256") != t["struct_sha256"]:
                failures.append("реплика %d: struct_sha256 изменился" % t["index"])
        if not failures:
            failures.append("детерминированное содержимое JSON отличается от снимка (meta/pytest/totals)")
    stored_md = md_path.read_text(encoding="utf-8")
    if md_without_created(stored_md) != md_without_created(raw_md.decode("utf-8")):
        failures.append("md отличается от пересчитанного (кроме строки «Создано»)")

    # Инварианты снимка.
    if len(stored.get("turns", [])) != 25:
        failures.append("в снимке не 25 реплик")
    if stored.get("totals", {}).get("allowed") != 25:
        failures.append("allowed != 25")
    for t in stored.get("turns", []):
        for key in ("index", "text", "intent", "response", "response_sha256",
                    "struct_sha256", "allowed", "facts", "status", "reason"):
            if key not in t:
                failures.append("реплика %s: нет поля %s" % (t.get("index"), key))
        if t["response_sha256"] != sha256_text(t["response"]):
            failures.append("реплика %s: response_sha256 не соответствует response" % t["index"])
        if t["struct_sha256"] != struct_hash(t["intent"], t["allowed"], t["facts"]):
            failures.append("реплика %s: struct_sha256 не соответствует полям" % t["index"])
        if t["status"] == "FAIL" and not t.get("reason"):
            failures.append("реплика %s: FAIL без reason" % t["index"])
    if failures:
        for f in failures:
            print("CHECK FAIL: %s" % f)
        return 1
    print("CHECK OK: total=%d allowed=%d failed=%d json_sha256=%s" % (
        len(doc["turns"]), allowed_n, failed_n, normalised_json_sha256(stored)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
