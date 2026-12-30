# Итоговый отчёт: Phase 0 — блок 0.3 «Контракт метаданных сессии»

**Дата:** 30.12.2026 · **Репозиторий:** `H:\GRISHA\griga-v01` · **Ветка:** `foundation`
**HEAD:** `01a419e` (`feat(0.3): session metadata contract, TimeProvider, SessionRegistry and ResourceManager`); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
**Статус:** **0.3 ПРИНЯТ** повторной приёмкой Даши (`24-dasha-recheck-report.md`): ТС-01…ТС-09 — PASS, ТС-10 — PASS после фиксов Д-1 и Д-2. Коммит `feat(0.3)` и пуш `foundation` выполнены.

## 1. Что реализовано

- `griga/session/`: `models.py` (`Channel(StrEnum)`: cli/agent/api/telegram/test; неизвестный → `ValueError`; `SessionBudget` с вычисляемыми `slots_free`/`disk_free_mb`; `SessionMeta` с вычисляемым `is_idle`, методами `is_idle_at`, `with_budget`, `with_timestamp`, `touched`, `legacy`), `time_provider.py` (`TimeProvider`, `SystemTimeProvider`, `FakeTimeProvider`), `registry.py` (`SessionRegistry`: write-through кэш, перезапуск), `resources.py` (`ResourceManager`, `QuotaExceededError`, персональная квота → глобальный пул, компенсация), `__init__.py`.
- `griga/config.py`, `config.toml` — `SessionConfig`, секция `[sessions]` (`idle_threshold_seconds`, `idle_check_interval_seconds`, дефолтные и глобальные лимиты).
- `griga/storage/schema.sql` — DDL `sessions`, `user_quotas`, `resource_pool`; `grifa/storage/postgres.py`, `memory.py` — storage-примитивы сессий и квот, атомарный `UPDATE … WHERE used + cost <= limit … RETURNING`, `release` с `GREATEST(0, …)`.
- `griga/dialogue.py` — `session_meta`/`registry`, `touch` в начале и конце `turn`, закрытие сессии, проверка расхождения `session_id`/`owner_id`, легаси-мета при `None`; прокидывание в `graph.py`, `spreader.py`, `perception/*`, `learning/episode.py`; `cli.py` — `Channel.CLI`, `agent.py` — `Channel.AGENT`.
- Прямые чтения времени в `parser.py`, `timeutil.py`, `episode.py` переведены на `SystemTimeProvider`; `tests/test_0_3_no_direct.py` — статический сканер + runtime-mock `os.statvfs`/`shutil.disk_usage`/`time.time` с allowlist.
- Тесты 0.3: `tests/test_0_3_session_meta.py`, `_time_provider.py`, `_config.py`, `_session_registry.py`, `_resource_manager.py`, `_integration.py`, `_no_direct.py` — 58 новых тестов; `pyproject.toml` — маркер `pg`.
- Фикс детерминированности baseline: `bug-reports/phase0-01/tools/capture_regression_baseline.py` при `--check` замораживает часы на дате `created_at` сохранённого снимка (baseline не перезаписывается).

## 2. Приёмка и фиксы

- `21-dasha-scenarios.md` — формальные сценарии ТС-01…ТС-10; `22-dasha-report.md` — первичная приёмка: ТС-01…ТС-09 PASS, ТС-10 FAIL по двум расхождениям.
- **Д-1** (`capture_regression_baseline.py --check`): причина — относительные даты в фактах реплик 2 и 18 зависели от даты прогона (снимок 29.12.2026); исправлено фиксацией часов на дате снимка при `--check`. Baseline `.json`/`.md` не изменены. `CHECK OK`, exit 0, `total=25 allowed=25 failed=0 pytest_passed=9`.
- **Д-2** (`migrate_0_2.py --check`): 4 узла Даши (`эпизод_5fa…`, `рефлексия_5fa…`, `проект`, `граф`), созданные до работ 0.3 с `scope/origin = NULL`, заполнены штатной миграцией 0.2 (`scope=user`, `origin=legacy`) со свежим бэкапом вне репозитория (`%TEMP%\griga\backup-0.2\manifest.json`, sha256 `68b56863…`). Узлы/рёбра не добавлялись и не удалялись; `--check` → `CHECK OK`, `dasha 18/6`.
- `23-anton-fix-report.md` — описания фиксов; `24-dasha-recheck-report.md` — повторная приёмка: ТС-01…ТС-10 PASS, **0.3 — ПРИНЯТ**.

## 3. Фактические проверки на финале

- `pytest -q -o addopts=` → **1281 passed, 6 skipped, 0 failed**.
- `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → **9 passed**; 25 реплик: `allowed=25`, `failed=0`.
- `capture_regression_baseline.py --check` → **CHECK OK** (`json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`), baseline не изменён.
- `pyflakes griga scripts` — новых ошибок нет (4 известных `imported but unused`).
- Все `--check` 0.1 (`map_llm_traces`, `triage_debt`, `collect_dead_code`, `capture_regression_baseline`) — `CHECK OK`.
- `scripts/migrate_0_2.py --check` → **CHECK OK** (`dasha: 18/6`, `violations=[]`).
- `pytest -m pg -q -o addopts=` → **2 passed**.
- Графы (SQL-сверка): **Даша — 18 узлов / 6 рёбер** (5 `scope=user`, 1 `scope=session`), NULL scope/origin 0/0; **«пользователь» — 200 узлов / 258 рёбер** без изменений; три профиля (`пользователь`, `Саша`, `Даша`). Примечание: исходный ориентир 14/4 в старом плане устарел — 18/6 сложилось до работ 0.3 (сессии 30.12.2026 15:15–15:21); фактические числа зафиксированы в 22/23/24-отчётах.
- Git-гигиена: 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не в индексе; `main`/`origin/main` = `985463a` не тронуты; `feat(0.3)` запушен в `origin/foundation` (`79bdea4..01a419e`).

## 4. Артефакты

- `bug-reports/phase0-03/`: `00-source-plan-0.3.md`, `01…03` брифы, `10-stepa-plan.md`, `11-session-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`, `23-anton-fix-report.md`, `24-dasha-recheck-report.md`, `99-final-report.md`.
- `bug-reports/phase0-02/99-final-report.md` закоммичен ранее (`79bdea4`).

## 5. Известные ограничения и открытые пункты

- **ADR по контракту сессии** и **ADR по ACL** — пишет пользователь на базе `12-adr-input.md` (0.3) и `12-acl-input.md` (0.2); не блокируют 0.3.
- Остаточное ограничение (задача 0.4): новые узлы, создаваемые вне штатной миграции 0.2, могут получать `scope/origin = NULL`; в 0.3 код `scope/origin/ACL` не менялся (подробнее — `23-anton-fix-report.md` §4).
- Ранее зафиксированные ограничения 0.3: `DEBT-101` (транзакции), `idle_check_interval_seconds` — только параметр конфига без фонового планировщика, `api`/`telegram` — только значения enum/CHECK, адаптеров нет.
