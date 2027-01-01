# Бриф разработчику — Антон. Блок 0.8 «Доверие (минимум)»

**Роль:** Антон, разработчик Griga AGI. Рабочая папка `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `146a859` = `origin/foundation` (0.7 закоммичен/запушен); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.

**Вход:** `bug-reports/phase0-08/00-source-plan-0.8.md`, `01-brief-stepa.md`, `10-stepa-plan.md` (21 ответ, P1–P6, DoD), `11-0-8-contract.md` (канонический контракт), `12-adr-input.md`, `13-dasha-requirements.md`; артефакты 0.1–0.7; код на HEAD `146a859`.

## Задача — реализовать 0.8 (P1–P6) по плану/контракту и написать тесты/отчёт

Ключевое из решений Стёпы:
- **trust:** `edges.metadata["trust"]` (JSONB, без новой колонки) + новая аддитивная таблица `trust_sources` (`origin:<origin>`/`user:<uuid>`), **не в USER-узле**; зеркала — проекция канона; `Edge.weight` не трогать.
- **Начальные значения:** `system=1.0`, `user=0.5`, `legacy=0.5`, `promoted=0.8`, **`inferred=0.5`** в `[trust]` (`initial_*`); новый пользователь — `0.5` (стартовый дефолт, живёт и меняется); инициализация при создании ребра + миграция существующих.
- **`TrustManager`:** новый `griga/graph/trust.py`, живёт в `EdgeService`; формулы: `base = min(1.0, distinct_owner_weight * distinct_owners)`; конфликт — умножение на `conflict_penalty=0.5` идемпотентно на активный конфликт; повышение — только новый валидный `owner_id` (не сессии/повторы/зеркала); `min_distinct_owners=2` жёсткий минимум; `trust ≠ weight`.
- **Отчётчики:** `Reflection` M51 (`conflict_triple`) и `materialize` (validator/negate/retract) только сообщают через `report_conflict`; `conflict_slot` trust не штрафует; `Verifier` read-only; `answer_trace` на trust не влияет.
- **Промоушен:** `trust >= trust_threshold (0.7)` + `min_distinct_owners` + нет конфликта/ретракции + согласие (`consent` tri-state; отсутствие + утверждения ≥2 владельцев — совместимость 0.2); `auto_promote`/`require_manual_confirm`/`system_sources` без новых ключей; системные вне промоушена; ручной `promote`/`unpromote` 0.2 сохранён; promoted trust `0.8`, unpromote `0.5`; аудит `graph_events action="trust_change"`.
- **Миграция:** `scripts/migrate_0_8.py` (`--backup` → `--dry-run` → `--apply` → `--check`) + ленивый fallback чтения; меняет только `edges.metadata.trust` и `trust_sources`, без `graph_events`; **не трогать pre-existing сессию `d9bc30c6…`**; Даша 18/6, «пользователь» 203/258 с оговоркой; эталон 200/258 — по отдельной команде.
- **Три именованных теста дополнений DoD:** (1) недоверенный источник (`trust < min_trust`/один `owner_id`/конфликт) не попадает в general, остаётся в quarantine; (2) доверенный (`trust >= min_trust` + `min_distinct_owners ≥ 2` + нет конфликта + согласие) → `global`, `origin="promoted"`, trust 0.8; (3) новый пользователь получает `user=0.5` — стартовый дефолт, не «особый» trust; полноценно «Гриша сам выставляет» — Phase 2; не путать со «скептичностью по умолчанию» (Phase 2). Ручной promote/unpromote — CLI 0.2, админки/ролей нет.

Тесты: `tests/test_0_8_*.py` по контракту (TrustManager/формулы/живое изменение/trust≠weight; промоушен и 3 именованных теста; миграция/начальные значения; отчётчики Reflection/materialize; 0.2/0.7 не сломаны; `[pg]` где применимо). Отчёт: `bug-reports/phase0-08/20-anton-report.md`.

## Проверки (фактический вывод в отчёт)
- `pytest -q -o addopts=` → 0 failed; базово 1407 passed / 0 skipped + новые (фактические числа).
- Регрессия 25 (`test_m45_dialog_regression.py` 9 + `test_0_5_realizer_regression.py` 3) → `12 passed`, `allowed=25`, `failed=0`; `capture_regression_baseline.py --check` → CHECK OK (`09b0c2a9…`), baseline не перезаписывать.
- `[pg]` 7 passed/skip; pyflakes 4 известных; `migrate_0_2.py --check` OK; `migrate_0_8.py --check` OK; все `--check` 0.1 OK; `test_0_3_no_direct`; grep LLM 0.5; 0.2/0.7 целевые тесты зелёные.
- SQL: Даша 18/6; «пользователь» 203/258 (pre-existing `d9bc30c6…`, 3 answer_trace, 1 quarantine, 10 events, sessions_total=1, quota=1, pool 1/16 — не трогать); три профиля; NULL 0/0; temp_users=0; новые `trust_sources`/trust-поля согласованы с миграцией; после `--apply` проверить БД, бэкап вне репо/в temp; не удалять данные пользователя.
- git: main/тег/17 удалённых/личный txt/`.env` не тронуты; коммитов/пуша нет.

ОГРАНИЧЕНИЯ: не коммитить/не пушить; не делать Phase 2/0.9/LLM/en/zh; не трогать weight/ACL/карантин 0.2; не перезаписывать артефакты Стёпы `00/01/10/11/12/13`; писать код/тесты/конфиг/скрипт миграции и `20-anton-report.md`; при противоречии — зафиксировать в отчёте и предложить решение по контракту.

Верни кратко: что сделано P1–P6, фактические числа pytest/регрессии/pg/миграции/SQL, новые/изменённые файлы, отклонения/открытые вопросы, статус отчёта.