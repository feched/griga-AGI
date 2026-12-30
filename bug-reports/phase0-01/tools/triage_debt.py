#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Триаж docs/DEBT.md (дерево коммита v0.10.1 / 518569c).

Читает docs/DEBT.md из коммита (не из рабочей копии), извлекает все ID DEBT-*,
проставляет решение по правилам §1-В6 плана Стёпы и пишет
13-debt-triage.csv + 13-debt-triage.md. Сам docs/DEBT.md не изменяется.

Запуск:
  python triage_debt.py            # пересобрать CSV и MD
  python triage_debt.py --check    # проверить инварианты и совпадение с CSV
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import re
import subprocess
import sys
from collections import OrderedDict, defaultdict
from pathlib import Path

COMMIT = "518569c"
ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
OUT_CSV = HERE.parent / "13-debt-triage.csv"
OUT_MD = HERE.parent / "13-debt-triage.md"

CSV_HEADER = ["id", "section", "summary", "status_before", "priority",
              "decision", "phase", "rationale", "evidence"]

# Решения по правилам §1-В6 для open/partial пунктов.
# id -> (decision, phase, rationale, evidence)
DECISIONS = {
    # --- A. Архитектурные решения (ADR) ---
    "DEBT-001": ("Phase 1", "1",
                 "Выбор лицензии — продуктово-юридическое решение вне объёма Phase 0; нужен до публичного релиза (Phase 1).",
                 "docs/adr/README.md; ADR-011"),
    "DEBT-002": ("выкинуть", "—",
                 "Концептуальный вопрос мультиагентности вне Phase 0: текущий однопользовательский агент ролей не требует, при необходимости заводится заново.",
                 "ADR-012; docs/GLOSSARY.md"),
    "DEBT-003": ("Phase 1", "1",
                 "Заземление причинности, циклы и необходимо/предшествует — развитие семантики графа после Phase 0 (Phase 1).",
                 "ADR-013; docs/ARCHITECTURE.md §2.5, §7"),
    "DEBT-004": ("Phase 0.9", "0.9",
                 "Уборка документации: решить судьбу пропуска ADR-007 (оставить или перенумеровать) при чистке реестра ADR в 0.9.",
                 "docs/adr/README.md"),
    "DEBT-005": ("Phase 1", "1",
                 "Калибровка порога реификации N=3 и лимита 100 узлов/такт — на реальной статистике после стабилизации фундамента (Phase 1).",
                 "ADR-001"),
    "DEBT-006": ("Phase 1", "1",
                 "Канонизация синонимов и порог близости векторов — развитие семантики/эмбеддингов после Phase 0 (Phase 1).",
                 "ADR-001, ADR-002; data/synonyms.json"),
    "DEBT-007": ("Phase 1", "1",
                 "Точные критерии это/часть/свойство требуют размеченного корпуса — семантика парсера вне Phase 0 (Phase 1).",
                 "ADR-002; griga/perception/parser.py"),
    "DEBT-009": ("Phase 1", "1",
                 "Связь конструкций с намерениями в графе (used_for) — развитие модели графа после Phase 0 (Phase 1).",
                 "ADR-004, ADR-009"),
    "DEBT-011": ("Phase 1", "1",
                 "Критерий «навык готов» для eval-гейта — процессно-продуктовое решение вне Phase 0 (Phase 1).",
                 "ADR-008; scripts/run_eval.py"),
    "DEBT-012": ("Phase 0.8", "0.8",
                 "N/M аудита, red-team и калибровка порогов аномалий — контур trust/safety, блок 0.8.",
                 "ADR-010; griga/shell/"),
    "DEBT-013": ("Phase 0.8", "0.8",
                 "Механика approval-gate (кто и как подтверждает) — контур trust/safety, блок 0.8.",
                 "ADR-010; griga/shell/actions.py"),
    "DEBT-014": ("Phase 0.4", "0.4",
                 "Критерий перехода рабочая → долговечная память — модель данных/хранения, блок 0.4.",
                 "ADR-005; docs/ARCHITECTURE.md §8"),
    "DEBT-015": ("Phase 0.4", "0.4",
                 "TTL/удаление личных данных, экспорт и «право на забвение» — безопасность и жизненный цикл данных, блок 0.4.",
                 "ADR-014; griga/memory/users.py"),
    "DEBT-016": ("Phase 0.4", "0.4",
                 "Шифрование личных подграфов и секретов — безопасность данных, блок 0.4.",
                 "ADR-014"),
    "DEBT-017": ("выкинуть", "—",
                 "Идентификация пользователей Telegram/VK — внешние каналы, продуктовый скоуп вне Phase 0; заводится вместе с интерфейсами.",
                 "ADR-014; ADR-015"),
    "DEBT-018": ("выкинуть", "—",
                 "Продуктовая модель «способностей» вне Phase 0; текущих CAN/CANNOT достаточно для фундамента.",
                 "ADR-006; docs/ARCHITECTURE.md §4.9"),
    # --- B. Инженерные долги ---
    "DEBT-101": ("Phase 0.3", "0.3",
                 "Атомарность записи графа и audit-события (autocommit=True) — Postgres/транзакции, блок 0.3.",
                 "griga/storage/postgres.py"),
    "DEBT-102": ("Phase 0.3", "0.3",
                 "Снапшоты и rollback поверх graph_events — Postgres/версионирование, блок 0.3.",
                 "docs/ARCHITECTURE.md §5.3; griga/storage/schema.sql"),
    "DEBT-103": ("Phase 0.3", "0.3",
                 "Версионирование схемы и миграции — Postgres, блок 0.3.",
                 "griga/storage/schema.sql"),
    "DEBT-104": ("Phase 0.3", "0.3",
                 "Пагинация/стриминг графа вместо загрузки целиком в память — хранилище/Postgres, блок 0.3.",
                 "griga/graph/graph.py"),
    "DEBT-105": ("Phase 0.3", "0.3",
                 "Блокировки и координация конкурентного доступа — Postgres/хранение, блок 0.3.",
                 "griga/storage/postgres.py"),
    "DEBT-106": ("Phase 1", "1",
                 "Качество парсера, поставка UDPipe-модели и полноценная анафора — развитие восприятия после Phase 0 (Phase 1).",
                 "griga/perception/deep_parser.py; config.toml"),
    "DEBT-107": ("Phase 0.9", "0.9",
                 "Метрики и структурные логи (latency, размер волны, ошибки) — инженерная инфраструктура, закрепляем в чистке блока 0.9.",
                 "griga/logger.py"),
    "DEBT-108": ("выкинуть", "—",
                 "Доработка read-only визуализатора (фильтры, стриминг) — продуктовый интерфейс вне Phase 0, не удаление кода.",
                 "griga/visualization/server.py"),
    "DEBT-109": ("Phase 0.3", "0.3",
                 "Прогон eval на PostgreSQL и регрессионный гейт к хранилищу — часть работ с Postgres, блок 0.3.",
                 "scripts/run_eval.py; griga/evaluation/runner.py"),
    "DEBT-110": ("Phase 0.9", "0.9",
                 "Нет CI/линтера/type-check — инфраструктурный долг; ставим гейт вместе с чисткой мёртвого кода в 0.9.",
                 "pyproject.toml; .github/ отсутствует"),
    "DEBT-111": ("Phase 0.9", "0.9",
                 "Предупреждение pymorphy2 и tomli на Python 3.10 — мелкая чистка зависимостей, блок 0.9.",
                 "requirements.txt"),
    "DEBT-112": ("Phase 0.4", "0.4",
                 ".env с паролем и отсутствие secrets management — безопасность данных, блок 0.4.",
                 ".env.example; .gitignore"),
    "DEBT-113": ("Phase 1", "1",
                 "Полная модель времени событий (длительность, интервалы, повторные события) — развитие материализации после Phase 0 (Phase 1).",
                 "griga/perception/parser.py; griga/perception/materialize.py"),
    "DEBT-228": ("Phase 1", "1",
                 "Отдельный лексикон определений/толкований для метаязыковых объяснений — развитие восприятия после Phase 0 (Phase 1).",
                 "griga/perception/parser.py; griga/graph/relations.py"),
    "DEBT-229": ("выкинуть", "—",
                 "P3: разговорные маркеры «типа/как бы/в смысле» — краевой случай; текущая честная граница приемлема, в план Phase 0/1 не входит.",
                 "griga/perception/parser.py"),
    "DEBT-326": ("Phase 0.5", "0.5",
                 "Гранулярность Верификатора (уровень предложения, вырезание claim'ов) определяет пропуск LLM-ответов — блок LLM/Верификатор/арбитр 0.5.",
                 "griga/speech/verifier.py; ADR-047 §6"),
    "DEBT-327": ("Phase 0.5", "0.5",
                 "fact_coverage и tie-break арбитра symbolic vs LLM — блок LLM/арбитр 0.5.",
                 "griga/dialogue.py; ADR-047 §7"),
    "DEBT-329": ("Phase 0.5", "0.5",
                 "Политика claim'ов unsupported в SOFT_MODES (остаются в ответе) — блок LLM/Верификатор 0.5.",
                 "griga/speech/verifier.py; ADR-047 §6"),
    "DEBT-331": ("Phase 0.4", "0.4",
                 "Логика общего доступа scope=shared (кто публикует, как читает, видимость) — модель доступа к данным, блок 0.4.",
                 "griga/graph/edge.py; griga/thinking/spreader.py; ADR-050"),
    # --- C. Продукт и скоуп ---
    "DEBT-201": ("выкинуть", "—",
                 "«Рассказ о дне» — продуктовая функция вне Phase 0.",
                 "ADR-015 §6"),
    "DEBT-203": ("выкинуть", "—",
                 "100 задач × 5 доменов и red-team 30 задач — продуктовый бенчмарк вне Phase 0.",
                 "docs/VISION.md §7"),
    "DEBT-204": ("выкинуть", "—",
                 "Интерфейсы Telegram/VK/Discord/web — внешние каналы, продуктовый скоуп после Phase 0.",
                 "ADR-015"),
    "DEBT-205": ("выкинуть", "—",
                 "Остаток по тексту DEBT-205 совпадает с DEBT-328 (русские UDPipe/шаблоны); поглощено DEBT-328.",
                 "docs/DEBT.md; ADR-041"),
    "DEBT-328": ("Phase 1", "1",
                 "Локализация символического генератора/конструкций/азбуки — развитие мультиязычности после Phase 0 (Phase 1).",
                 "griga/speech/generator.py; griga/perception/"),
    "DEBT-330": ("выкинуть", "—",
                 "Частный артефакт одной replay-проверки 2026-12-19 вне Phase 0; для приёмки 0.1 не используется.",
                 "replay-проверка 2026-12-19; docs/DEBT.md"),
    "DEBT-206": ("выкинуть", "—",
                 "Синтез/распознавание речи и видео — продуктовая возможность вне Phase 0.",
                 "ADR-002"),
    # --- C3. Дыры M20 (причинность) ---
    "DEBT-253": ("выкинуть", "—",
                 "P3: несколько причин в одном предложении — узкий случай; текущего извлечения достаточно, не в план Phase 1.",
                 "griga/perception/parser.py"),
    "DEBT-254": ("выкинуть", "—",
                 "Часть DEBT-003 (указано в DEBT.md); объединено с DEBT-003.",
                 "griga/thinking; ADR-013"),
    "DEBT-255": ("выкинуть", "—",
                 "P3: полный набор фактов причины для отрицаний/третьего лица; metadata.phrase приемлемо, не в план Phase 1.",
                 "griga/perception/materialize.py"),
    "DEBT-256": ("выкинуть", "—",
                 "P3: эвристический краевой случай «Почему?» о негативном событии; syntax-режим работает, не в план Phase 1.",
                 "griga/speech/intents.py"),
    # --- C4. Дыры M21 (самосознание и рефлексия) ---
    "DEBT-257": ("Phase 0.2", "0.2",
                 "Изоляция self-model по owner_id в мультипользовательском режиме — проектируется в блоке self/ACL/trust 0.2 (см. 16-self-model-note.md).",
                 "griga/dialogue.py; griga/graph/graph.py; 16-self-model-note.md"),
    "DEBT-258": ("выкинуть", "—",
                 "Ветвление причин и сильнейшая связь — часть причинного вывода; объединено с DEBT-003.",
                 "griga/speech/intents.py"),
    "DEBT-259": ("Phase 0.2", "0.2",
                 "Полный список умений (все CAN/CANNOT и группировка) относится к self-model — блок 0.2 (см. 16-self-model-note.md).",
                 "griga/speech/generator.py; 16-self-model-note.md"),
    "DEBT-260": ("Phase 0.2", "0.2",
                 "Баланс событий и фактов в рефлексии, сохранение тона — self-model, блок 0.2 (см. 16-self-model-note.md).",
                 "griga/speech/generator.py; griga/dialogue.py; 16-self-model-note.md"),
    # --- C5. Дыры M22 (ФИО, дискурс, кореференция) ---
    "DEBT-272": ("выкинуть", "—",
                 "Дубль/часть DEBT-106 (кореференция «это» и анафора); поглощено DEBT-106.",
                 "griga/dialogue.py; griga/perception/"),
    "DEBT-273": ("выкинуть", "—",
                 "P3: редкие имена вне словаря pymorphy2 — низкая ценность, не в план Phase 1.",
                 "griga/perception/morphology.py"),
    # --- C6. Дыры M45 ---
    "DEBT-311": ("выкинуть", "—",
                 "P3: «Ты понял?» по всей истории — узкий нюанс; текущее поведение приемлемо, не в план Phase 1.",
                 "griga/dialogue.py; griga/speech/generator.py"),
    "DEBT-312": ("выкинуть", "—",
                 "P3: оценочные прилагательные и эллипсис — краевой случай парсера; не в план Phase 1.",
                 "griga/perception/parser.py"),
    # --- D. Документация ---
    "DEBT-301": ("Phase 0.9", "0.9",
                 "ARCHITECTURE §10 «Открытые вопросы» устарел — чистка/синхронизация документации в 0.9.",
                 "docs/ARCHITECTURE.md"),
    "DEBT-302": ("выкинуть", "—",
                 "REQUIREMENTS/RISKS/RESEARCH не ведутся; достаточно ADR/ARCHITECTURE/DEBT, ссылки в VISION поправить при уборке 0.9.",
                 "docs/VISION.md; docs/"),
    "DEBT-303": ("Phase 0.9", "0.9",
                 "Полная схема метаданных узлов/рёбер — документирование в рамках чистки документации 0.9.",
                 "docs/ARCHITECTURE.md §2.4"),
    "DEBT-304": ("Phase 0.9", "0.9",
                 "Синхронизация статусов ADR между docs/README.md, ARCHITECTURE.md и adr/README.md — уборка документации 0.9.",
                 "docs/README.md; docs/adr/README.md"),
}


def git_show_debt(commit: str) -> str:
    proc = subprocess.run(
        ["git", "-c", "core.quotepath=false", "show", "%s:docs/DEBT.md" % commit],
        cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.decode("utf-8", "replace"))
    return proc.stdout.decode("utf-8")


def section_code(heading: str) -> str:
    h = heading.strip().lstrip("#").strip()
    if h.startswith("Закрытые долги"):
        return "Закрытые долги"
    m = re.match(r"^([A-Z]\d?)\.", h)
    if m:
        return m.group(1)
    return h


def clean(text: str) -> str:
    t = " ".join(text.replace("`", "").split())
    return t


def short_summary(text: str, limit: int = 120) -> str:
    t = " ".join(text.split())
    if len(t) > limit:
        t = t[: limit - 1].rstrip() + "…"
    return t


def parse_debt(md: str) -> tuple[OrderedDict, list[dict]]:
    """Возвращает (unique_items, duplicate_rows)."""
    items = OrderedDict()
    duplicates = []
    section = ""
    for line in md.splitlines():
        if line.startswith("#"):
            section = section_code(line)
            continue
        if not re.match(r"^\|\s*DEBT-\d+", line.strip()):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        debt_id = cells[0]
        if section == "Закрытые долги" or len(cells) < 5:
            # Таблица «ID | Что сделано | Где»
            row = {
                "id": debt_id, "section": section,
                "question": cells[1] if len(cells) > 1 else "",
                "where": cells[2] if len(cells) > 2 else "",
                "priority": "—", "status": "closed",
            }
        else:
            row = {
                "id": debt_id, "section": section,
                "question": cells[1], "where": cells[2],
                "priority": cells[3], "status": cells[4],
            }
        if debt_id in items:
            duplicates.append(row)
            continue
        items[debt_id] = row
    return items, duplicates


def build_rows(items: OrderedDict) -> list[dict]:
    rows = []
    for debt_id, it in items.items():
        status = it["status"]
        if status == "closed":
            decision, phase = "выкинуть", "—"
            rationale = "закрыто ранее (status closed в docs/DEBT.md): не переоткрывается и не входит в план Phase 0/1."
            evidence = clean(it["where"]) or "—"
        else:
            dec = DECISIONS.get(debt_id)
            if dec is None:
                # Правило-фолбэк §1-В6: ничего не оставляем «висеть».
                raise RuntimeError("нет решения для %s (%s)" % (debt_id, status))
            decision, phase, rationale, evidence = dec
        rows.append({
            "id": debt_id,
            "section": it["section"],
            "summary": short_summary(clean(it["question"])),
            "status_before": status,
            "priority": it["priority"],
            "decision": decision,
            "phase": phase,
            "rationale": rationale,
            "evidence": evidence,
        })
    return rows


def csv_bytes(rows: list[dict]) -> bytes:
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=CSV_HEADER, delimiter=",", quotechar='"',
                       quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: r[k] for k in CSV_HEADER})
    return buf.getvalue().encode("utf-8")


def stats(rows: list[dict]) -> dict:
    by_decision = defaultdict(int)
    by_phase = defaultdict(int)
    by_status = defaultdict(int)
    for r in rows:
        by_decision[r["decision"]] += 1
        by_phase[r["phase"]] += 1
        by_status[r["status_before"]] += 1
    return {"by_decision": dict(by_decision), "by_phase": dict(by_phase),
            "by_status": dict(by_status)}


def md_bytes(rows: list[dict], duplicates: list[dict], csv_sha: str, total_debt_rows: int) -> bytes:
    st = stats(rows)
    def esc(s: str) -> str:
        return str(s).replace("|", "\\|").replace("\n", " ")

    out = []
    out.append("# Триаж `docs/DEBT.md` — Phase 0 / 0.1")
    out.append("")
    out.append("- **Коммит:** `518569c` (v0.10.1), файл `docs/DEBT.md` читается через `git show`, рабочая копия и сам `docs/DEBT.md` не изменяются.")
    out.append("- **Команда:** `.venv\\Scripts\\python.exe bug-reports\\phase0-01\\tools\\triage_debt.py`")
    out.append("- **Проверка:** `.venv\\Scripts\\python.exe bug-reports\\phase0-01\\tools\\triage_debt.py --check`")
    out.append("- **sha256 CSV:** `%s`" % csv_sha)
    out.append("")
    out.append("## Методология")
    out.append("")
    out.append("1. Таблицы `docs/DEBT.md` разбираются скриптом из коммита `518569c`: разделы `A`, `B`, `C`, `C2`–`C8`, `D`, `Закрытые долги`.")
    out.append("2. Строк с ID в исходном файле: %d; уникальных ID: %d; дублей (закрытые пункты повторяются в разделе «Закрытые долги»): %d — в CSV каждая уникальная запись ровно один раз (берётся первое вхождение)." % (total_debt_rows, len(rows), len(duplicates)))
    out.append("3. Решения — по правилам §1-В6 плана Стёпы: LLM/стилист/промпты/роутер/Верификатор/арбитр → `Phase 0.5`; Postgres/транзакции/миграции/безопасность данных → `Phase 0.3`/`0.4`; ACL/self/trust → `Phase 0.2`/`0.8`; мёртвый код, чистка, устаревшие документы → `Phase 0.9`; продуктовые/семантические вопросы вне Phase 0 → `Phase 1` (с конкретной фазой) или `выкинуть` с обоснованием.")
    out.append("4. `выкинуть` — закрытые ранее (status `closed`) и решённые не делать; `архив` не используется.")
    out.append("5. Порядок строк — как в `docs/DEBT.md`; кодировка UTF-8 без BOM; CSV RFC 4180.")
    out.append("")
    out.append("## Сводка")
    out.append("")
    out.append("| Показатель | Значение |")
    out.append("|---|---:|")
    out.append("| Всего уникальных пунктов | %d |" % len(rows))
    for k in sorted(st["by_decision"]):
        out.append("| Решение `%s` | %d |" % (k, st["by_decision"][k]))
    out.append("| Доля `выкинуть` | %.1f%% |" % (100.0 * st["by_decision"].get("выкинуть", 0) / max(len(rows), 1)))
    closed = sum(1 for r in rows if r["decision"] == "выкинуть" and r["status_before"] == "closed")
    open_partial = sum(1 for r in rows if r["decision"] == "выкинуть" and r["status_before"] in ("open", "partial"))
    out.append("| — из них закрыто ранее (closed) | %d |" % closed)
    out.append("| — из них не делаем/объединено (open/partial) | %d |" % open_partial)
    out.append("")
    out.append("### По фазам")
    out.append("")
    out.append("| phase | Пунктов |")
    out.append("|---|---:|")
    for k in sorted(st["by_phase"]):
        out.append("| %s | %d |" % (k, st["by_phase"][k]))
    out.append("")
    out.append("### По исходному статусу")
    out.append("")
    out.append("| status_before | Пунктов |")
    out.append("|---|---:|")
    for k in sorted(st["by_status"]):
        out.append("| %s | %d |" % (k, st["by_status"][k]))
    out.append("")
    out.append("## Пункты, требующие решения архитектора")
    out.append("")
    out.append("Нет: все %d пунктов имеют финальное решение (`needs_architect` и «висит» в финале отсутствуют)." % len(rows))
    out.append("")
    out.append("## Полная таблица")
    out.append("")
    out.append("| id | section | summary | status_before | priority | decision | phase | rationale | evidence |")
    out.append("|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        out.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            esc(r["id"]), esc(r["section"]), esc(r["summary"]), esc(r["status_before"]),
            esc(r["priority"]), esc(r["decision"]), esc(r["phase"]),
            esc(r["rationale"]), esc(r["evidence"]),
        ))
    out.append("")
    out.append("## Дубли в исходном `docs/DEBT.md`")
    out.append("")
    if duplicates:
        out.append("Закрытые пункты, продублированные в разделе «Закрытые долги» (в CSV не дублируются, статус `closed` → `выкинуть`): %s." % ", ".join(d["id"] for d in duplicates))
    else:
        out.append("Нет.")
    out.append("")
    return "\n".join(out).encode("utf-8")


def validate(rows: list[dict], items: OrderedDict) -> list[str]:
    errors = []
    if len(rows) != len(items):
        errors.append("число строк %d != числу уникальных ID %d" % (len(rows), len(items)))
    ids = [r["id"] for r in rows]
    if len(set(ids)) != len(ids):
        errors.append("повторяющиеся ID в CSV")
    if set(ids) != set(items.keys()):
        errors.append("множество ID не совпадает с DEBT.md")
    allowed_decisions = {"Phase 0.2", "Phase 0.3", "Phase 0.4", "Phase 0.5",
                         "Phase 0.6", "Phase 0.7", "Phase 0.8", "Phase 0.9", "Phase 1", "выкинуть"}
    for r in rows:
        if not r["decision"] or not r["rationale"] or not r["evidence"]:
            errors.append("%s: пустое decision/rationale/evidence" % r["id"])
        if r["decision"] == "архив":
            errors.append("%s: decision=архив упразднён; используйте выкинуть" % r["id"])
        if r["decision"] not in allowed_decisions and not re.match(r"^Phase \d+(\.\d+)?$", r["decision"]):
            errors.append("%s: недопустимое decision=%s" % (r["id"], r["decision"]))
        if "needs_architect" in r["decision"] or "needs_architect" in r["rationale"]:
            errors.append("%s: needs_architect в финале" % r["id"])
        if r["decision"].startswith("Phase"):
            if not r["phase"] or r["phase"] == "—":
                errors.append("%s: не заполнена phase" % r["id"])
            else:
                expected = r["decision"].split(" ", 1)[1]
                if r["phase"] != expected:
                    errors.append("%s: phase=%s не соответствует decision=%s" % (r["id"], r["phase"], r["decision"]))
        else:
            if r["phase"] != "—":
                errors.append("%s: phase должен быть — при decision=%s" % (r["id"], r["decision"]))
        if "позже" in r["rationale"].lower() and r["phase"] == "—":
            errors.append("%s: «позже» без фазы" % r["id"])
        if r["status_before"] == "closed" and r["decision"] != "выкинуть":
            errors.append("%s: closed должен быть выкинуть" % r["id"])
        if r["status_before"] != "closed" and r["decision"] == "выкинуть" and r["status_before"] not in ("open", "partial"):
            errors.append("%s: выкинуть допустим только для closed/open/partial" % r["id"])
        src = items[r["id"]]
        if r["status_before"] != src["status"] or r["priority"] != src["priority"]:
            errors.append("%s: status/priority не совпадает с DEBT.md" % r["id"])
        if len(r["summary"]) > 121:
            errors.append("%s: summary длиннее 120" % r["id"])
    return errors


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--commit", default=COMMIT)
    args = ap.parse_args(argv)

    md_src = git_show_debt(args.commit)
    items, duplicates = parse_debt(md_src)
    total_rows = sum(1 for ln in md_src.splitlines() if re.match(r"^\|\s*DEBT-\d+", ln.strip()))
    rows = build_rows(items)
    raw_csv = csv_bytes(rows)
    csv_sha = hashlib.sha256(raw_csv).hexdigest()
    raw_md = md_bytes(rows, duplicates, csv_sha, total_rows)

    errors = validate(rows, items)
    st = stats(rows)
    print("unique_ids=%d total_debt_rows=%d duplicates=%d" % (len(rows), total_rows, len(duplicates)))
    print("by_decision=%s" % st["by_decision"])
    print("by_phase=%s" % st["by_phase"])
    print("by_status=%s" % st["by_status"])
    print("выкинуть_share=%.1f%%" % (100.0 * st["by_decision"].get("выкинуть", 0) / max(len(rows), 1)))
    print("csv_sha256=%s" % csv_sha)
    for e in errors:
        print("VALIDATION ERROR: %s" % e)

    if not args.check:
        OUT_CSV.write_bytes(raw_csv)
        OUT_MD.write_bytes(raw_md)
        print("written: %s" % OUT_CSV.relative_to(ROOT))
        print("written: %s" % OUT_MD.relative_to(ROOT))
        return 1 if errors else 0

    failures = list(errors)
    if not OUT_CSV.exists() or not OUT_MD.exists():
        failures.append("артефакты отсутствуют, сначала запустите без --check")
    else:
        existing = OUT_CSV.read_bytes()
        if hashlib.sha256(existing).hexdigest() != csv_sha:
            failures.append("sha256 CSV не совпадает с расчётом")
        if OUT_MD.read_bytes() != raw_md:
            failures.append("md не совпадает с пересчитанным")
        csv_rows = list(csv.DictReader(io.StringIO(existing.decode("utf-8"))))
        if len(csv_rows) != len(items):
            failures.append("строк CSV %d != уникальных ID %d" % (len(csv_rows), len(items)))
        # Выборочная сверка 5 строк с DEBT.md.
        for sample_id in ("DEBT-001", "DEBT-101", "DEBT-257", "DEBT-301", "DEBT-311"):
            rec = next((r for r in csv_rows if r["id"] == sample_id), None)
            if rec is None:
                failures.append("нет строки %s" % sample_id)
                continue
            src = items[sample_id]
            if rec["status_before"] != src["status"] or rec["priority"] != src["priority"]:
                failures.append("%s: несовпадение status/priority с DEBT.md" % sample_id)
    if failures:
        for f in failures:
            print("CHECK FAIL: %s" % f)
        return 1
    print("CHECK OK: rows=%d sha256=%s" % (len(rows), csv_sha))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
