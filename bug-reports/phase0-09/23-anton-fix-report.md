# 23-anton-fix-report.md — Отчёт об исправлении дефектов 0.9 (D-09-01…D-09-04, TZ)

- **Дата:** 02.01.2027. **Исполнитель:** Антон, разработчик Griga AGI.
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `81c4436` = `origin/foundation`; `main` / `origin/main` = `985463a`; тег `v0.10.1` → `518569c`. Коммитов/пуша нет.
- **Основание:** `bug-reports/phase0-09/22-dasha-report.md` (15 PASS / 3 FAIL: ТС-06, ТС-07, ТС-17), `21-dasha-scenarios.md`, `13-dasha-requirements.md`, `11-0-9-contract.md`, `10-stepa-plan.md`.
- **Статус:** D-09-01…D-09-04 и TZ исправлены; целевые и полные проверки зелёные; `00–03/10–13/20/21/22` не перезаписывались; рабочая БД/графы/сессия `d9bc30c6…` не изменялись.

## D-09-01 (ТС-06) — парсер полностью на декларативных паттернах

- Повторный AST-скан подтвердил исходные 152 кириллических не-docstring литерала в `parser.py` и 26 в `deep_parser.py`.
- Все они вынесены в pattern-данные: добавлено **76** новых lexicon-паттернов `lexicon.runtime_*` (строковые значения `runtime_*`) в `griga/perception/parser_patterns.json`; всего паттернов теперь **202**. В `parser.py` заменено **149** констант + 3 f-строки (`f"в {clock}"`/`f"в {word}"`) вручную, в `deep_parser.py` — **26**; доступ через `_C("_RUNTIME_…")` → `PatternBank` (лексиконы читаются из pattern-узлов, не из литералов).
- Строгий AST-скан после правки: `parser.py` — **0**, `deep_parser.py` — **0** кириллических констант вне docstring (включая компоненты f-строк и аргументы regex-вызовов); `re.compile` в этих файлах отсутствует.
- Тест `tests/test_0_9_parser_patterns.py::test_parser_sources_have_no_hardcoded_regex_or_russian_tables` усилен: обходит **все** `ast.Constant` (исключая только docstring-узлы), проверяет кириллицу в любых строках и аргументах `re.*`-вызовов; добавлен `test_runtime_words_live_in_pattern_data` (проверка `runtime_*` в банке/графе, `>=200` паттернов). Ложная зелёность устранена.
- `docs/DEBT.md`: `DEBT-328` остаётся `closed`, но запись исправлена — убрана старая формулировка про M49/`UserDirectory.set_language`, указан реальный объём (202 паттерна, строгий AST-тест, en/zh — Phase 2).
- Поведение не изменилось: `test_parser.py`, `test_m31_deep_parser.py`, `DeepParser`, все 1518 тестов зелёные; регрессия 25/baseline JSON sha `09b0c2a9…` совпали.

## D-09-02 (ТС-07) — не освобождать пул повторно за закрытые сессии

- `griga/memory/retention.py::delete_user_data` больше не суммирует бюджеты всех сессий: объём возврата пула считается по фактической строке `user_quotas` (`slots_used`, `disk_used_mb`) и дополнительно ограничивается текущим использованием пула.
- Закрытая сессия (уже освобождённая, квота `0/0`) ничего не возвращает; чужие ресурсы пула остаются нетронутыми.
- Регрессионный тест `tests/test_0_9_delete_user.py::test_delete_user_does_not_release_closed_session_budget_again`: A закрыт с бюджетом 1/10 и квотой 0/0, B открыт 1/10, пул 1/10 → после удаления A `pool_slots_released=0`, пул остаётся **1/10**, отчёт `remaining_orphans=0`.
- Существующий тест каскада приведён к согласованному пулу (2/20 на A+B; после удаления A остаётся квота B 1/10).

## D-09-03 (ТС-07) — освобождать квоту без сессий

- Если у пользователя есть `user_quotas` (`slots_used=2, disk=20`), но нет сессий, `delete_user_data` освобождает пул на эти 2 слота/20 MB (ограничение по текущему пулу), затем удаляет квоту.
- Регрессионный тест `test_delete_user_releases_quota_without_sessions`: A квота 2/20 без сессий, B 1/10, пул 3/30 → после удаления A `pool_slots_released=2`, пул **1/10**, повтор идемпотентен (`0`), сирот 0.

## D-09-04 (ТС-07) — приоритет `--dry-run` над `--apply`

- `scripts/delete_user.py`: `dry_run = bool(args.dry_run) or not bool(args.apply)`.
- `scripts/reconcile_slots.py`: `dry_run = bool(args.dry_run) or not bool(args.apply)`.
- При одновременных `--apply --dry-run` скрипты остаются в dry-run, ничего не меняют, возвращают rc=0; приоритет как в `sweep_retention.py`.
- Тесты: `test_delete_user_cli_dry_run_wins_over_apply` (проверка JSON `dry_run=true`, пользователь на месте; затем `--apply` удаляет) и расширенный `test_reconcile_script_dry_run_and_apply` (после `--apply --dry-run` квота не изменилась).

## TZ в `scripts/check_all.py`

- `_run()` после слияния env **явно** ставит `run_env["TZ"] = "UTC"` (перекрывает унаследованный не-UTC TZ); `run_checks()` также выставляет `env["TZ"] = "UTC"`.
- Добавлен тест `test_check_all_forces_utc_even_with_non_utc_parent_env`: `_run(..., env={"TZ":"Europe/Moscow"})` печатает `UTC`.
- Фактически проверено: `TZ=Europe/Moscow python scripts/check_all.py` → **ИТОГ: OK, rc=0**; `TZ=Europe/Moscow python scripts/check_all.py --no-db` → **ИТОГ: OK, rc=0**.

## Фактические проверки

| Проверка | Результат |
|---|---|
| Полный `pytest -q -o addopts=` (TZ=UTC) | **1518 passed, 0 failed, 0 skipped** (1466 базовых + 52 новых; 104.38 с) |
| Новые `tests/test_0_9_*.py` (9 файлов) | **52 passed** |
| Регрессия 25: `test_m45_dialog_regression.py` (9) + `test_0_5_realizer_regression.py` (3) | **12 passed** |
| `capture_regression_baseline.py --check` | **CHECK OK**, `total=25 allowed=25 failed=0`, `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; baseline не перезаписан |
| `pytest -m pg` | **7 passed, 1511 deselected, 0 skipped** |
| `pyflakes griga scripts` | **0** (`tests` — 38 предупреждений, информационно) |
| `scripts/migrate_0_2.py --check` | **CHECK OK** |
| `scripts/migrate_0_8.py --check` | **CHECK OK** (`import`/`--apply` не запускались) |
| `scripts/check_all.py` (TZ=Europe/Moscow) | **ИТОГ: OK**, rc=0; pytest 1518 passed, pg 7 passed, baseline OK, миграции OK, SHA OK |
| `scripts/check_all.py --no-db` (TZ=Europe/Moscow) | **ИТОГ: OK**, rc=0 |
| `test_0_3_no_direct.py` + `test_0_5_no_llm.py` | **12 passed** (grep LLM 0 вне whitelist) |
| Baseline SHA | `14-regression-baseline.json` `2A0E43EA…`, `.md` `AAE9B2BC…`, `30-regression-realizer.json` `AB63E059…` — без изменений |

### SQL read-only до/после (рабочая БД не изменялась)

Снимок до исправлений и после совпал:
- users=3, nodes=1002, edges=1094, graph_events=2960, sessions=1, user_quotas=1, resource_pool=1, trust_sources=8; таблиц 8.
- Даша (`d4b6fc2d…`) — **18/6**; пользователь (`a4a19732…`) — **203/258** (3 `answer_trace`, слои без изменений); Саша (`9ed291b6…`) — **5/4**; NULL scope/origin — **0/0**.
- trust_sources: `origin:inferred/legacy/promoted/system/user` + `user:<3>` = 8.
- `temp_users=0`, `temp_user_keys=0`.
- Сессия `d9bc30c6…` не тронута: sessions=1, quota=1, pool `global` 1/16 слотов / 0/4096 MB, budget 1/4, answer_trace=3, события 2973–2982 (10 строк, 8 с `session_id=d9bc…`), `quarantine`: узлов 0, рёбер 1, событий 1.
- На рабочей БД запускались только read-only SELECT; `--apply` миграций/delete_user/sweep/reconcile не выполнялись.

## Изменённые файлы (в дополнение к 20-anton-report.md)

- Код/данные: `griga/perception/parser.py`, `deep_parser.py`, `parser_patterns.json` (202 паттерна); `griga/memory/retention.py`; `scripts/delete_user.py`, `scripts/reconcile_slots.py`, `scripts/check_all.py`.
- Тесты: `tests/test_0_9_parser_patterns.py` (строгий AST-скан + runtime-тест), `tests/test_0_9_delete_user.py` (D-09-02/03 + CLI), `tests/test_0_9_slots_reconcile.py` (CLI dry-run), `tests/test_0_9_ci_contract.py` (UTC-тест).
- Док: `docs/DEBT.md` (исправлена запись/статус `DEBT-328` — closed, реальный объём).
- Отчёт: этот файл `bug-reports/phase0-09/23-anton-fix-report.md`.
- Не изменялись: `00–03/10–13/20/21/22`, ADR-файлы/живые README/CHANGELOG/USAGE, `.env`, 17 удалённых `bug-reports/*.md`, baseline-файлы, `13-debt-triage.*`, `15-dead-code.*`, рабочая БД/графы/сессия `d9bc30c6…`.

## Остаточные замечания

- Данные паттернов — ru-ориентированные; en/zh-контент — Phase 2 (в рамках 0.9 не делался).
- Сырой `metadata.source` фактов в узлах/рёбрах остаётся остаточным ограничением 0.9; create-аудит новых событий — белый список/`redacted`.
- Dasha: для повторной приёмки требуется `24-dasha-recheck-report.md` и `18/18 PASS`; со стороны разработки дефекты D-09-01…D-09-04 и TZ закрыты, проверки зелёные, коммитов/пуша нет.
