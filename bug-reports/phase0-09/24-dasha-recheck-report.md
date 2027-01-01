# 24-dasha-recheck-report.md — Повторная проверка 0.9 после исправлений (D-09-01…D-09-04, TZ)

- **Дата:** 02.01.2027. **Исполнитель:** Даша, тестировщик Griga AGI.
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `81c4436` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Основание:** `bug-reports/phase0-09/22-dasha-report.md` (15 PASS / 3 FAIL: ТС-06, ТС-07, ТС-17), `23-anton-fix-report.md`, `13-dasha-requirements.md`, `11-0-9-contract.md`.
- **Объём:** повторная проверка ТС-06, ТС-07, ТС-17 + регрессия остальных ТС 0.9; проверка исправлений D-09-01…D-09-04 и TZ; полный pytest, `[pg]`, регрессия 25/baseline, pyflakes, миграции, `--check` 0.1, LLM-критерий, SQL-снимок до/после, git-неизменность.
- **Итог повторной проверки:** **D-09-01 — исправлен; D-09-02 — исправлен; D-09-03 — исправлен; D-09-04 — исправлен; TZ — исправлен. ТС-06 PASS, ТС-07 PASS, ТС-17 PASS. Общий итог всех ТС 0.9: 18/18 PASS, FAIL 0.**
- **Не изменялось Дашей:** код/тесты/конфиг/`docs/`; `00–13/20/21/22/23` не перезаписывались; создан только этот файл `24-dasha-recheck-report.md`; коммитов/стейджинга нет.

---

## 1. Решения по дефектам

| Дефект | Решение | Факт / доказательство |
|---|---|---|
| **D-09-01** (ТС-06): русские литералы в `parser.py`/`deep_parser.py`, DEBT-328 закрыт преждевременно | **ИСПРАВЛЕН** | Независимый AST-скан всех не-docstring `ast.Constant(str)` с кириллицей: `parser.py` — **0**, `deep_parser.py` — **0**; `re.compile` — **0** в обоих; `parser_patterns.json` — **202** паттерна (`lexicon 139 / regex 43 / ontology 15 / frame 5`), все `language="ru"`, из них **76** `lexicon.runtime_*`; `load_pattern_graph()` — 202 узла (`MemoryStorage`, `system_context=True`, все `NodeType.PATTERN`), `load_patterns_from_graph` 202, `load_pattern_bank` 202, `sync_pattern_nodes` идемпотентен. Строгий тест `test_parser_sources_have_no_hardcoded_regex_or_russian_tables` обходит **все** `ast.Constant` (исключая docstring-узлы) и проверяет кириллицу в любых строках/аргументах `re.*`; добавлен `test_runtime_words_live_in_pattern_data` (проверяет runtime-константы в банке/графе и `>=200` паттернов). `test_0_9_parser_patterns.py` — 10 passed; `test_parser.py`/`test_m31_deep_parser.py` и регрессия 25 зелёные. `docs/DEBT.md`: DEBT-328 `closed`, запись исправлена — убрана старая формулировка M49/`UserDirectory.set_language`, указано «202 паттерна, строгий AST-тест, en/zh — Phase 2». |
| **D-09-02** (ТС-07): `delete_user` перерасходует пул за закрытую сессию | **ИСПРАВЛЕН** | `griga/memory/retention.py::delete_user_data` считает возврат пула по фактической `user_quotas` (`slots_used`, `disk_used_mb`) с ограничением текущим пулом, а не по бюджетам всех сессий. Ручной сценарий MemoryStorage: A — закрытая сессия budget 1/10, квота A 0/0; B — открытая сессия и квота 1/10; пул 1/10. `delete_user_data(A)` → `sessions=1, quotas=1, pool_slots_released=0, remaining_orphans=0`; пул остался **1/10**; квота B **1/10**; данные B целы. Тест `test_delete_user_does_not_release_closed_session_budget_again` (в составе 5 тестов `test_0_9_delete_user.py`) passed. |
| **D-09-03** (ТС-07): не освобождается пул при квоте без сессий | **ИСПРАВЛЕН** | Ручной сценарий MemoryStorage: A — квота `slots_used=2, disk=20`, сессий нет; B — `1/10`; пул `3/30`. `delete_user_data(A)` → `sessions=0, quotas=1, pool_slots_released=2, remaining_orphans=0`; пул стал **1/10**; повторный вызов → `pool_slots_released=0`, пул остался 1/10. Тест `test_delete_user_releases_quota_without_sessions` passed. |
| **D-09-04** (ТС-07): `--apply --dry-run` выполнял удаление/применение | **ИСПРАВЛЕН** | `scripts/delete_user.py:49` и `scripts/reconcile_slots.py:52`: `dry_run = bool(args.dry_run) or not bool(args.apply)`. Ручные проверки MemoryStorage: `delete_user` с `--json` (по умолчанию) → `dry_run=true`, пользователь на месте, rc=0; `--apply --dry-run` → `dry_run=true`, пользователь на месте, rc=0; `--dry-run --apply` → `dry_run=true`, пользователь на месте, rc=0; `--apply` → `dry_run=false`, пользователь удалён, rc=0. `reconcile_slots` с `--apply --dry-run` и `--dry-run --apply` → `mode=dry-run`, квота не изменилась (2), rc=0. Тесты `test_delete_user_cli_dry_run_wins_over_apply` и расширенный `test_reconcile_script_dry_run_and_apply` passed. |
| **TZ** в `scripts/check_all.py` | **ИСПРАВЛЕН** | `_run()` после слияния env явно ставит `run_env["TZ"] = "UTC"`; `run_checks()` — `env["TZ"] = "UTC"`. Тест `test_check_all_forces_utc_even_with_non_utc_parent_env` passed (в составе 8 тестов `test_0_9_ci_contract.py`). Фактически: `TZ=Europe/Moscow python scripts/check_all.py` → **ИТОГ: OK, rc=0**, полный pytest **1518 passed** (в не-UTC окружении 3 date-boundary теста упали бы — значит подпроцессы реально получили UTC); `TZ=Europe/Moscow python scripts/check_all.py --no-db` → **ИТОГ: OK, rc=0**, `1518 passed`, явная строка `[OK] pytest -m pg: пропущено в --no-db: [pg] может быть skipped…`. |

**Дополнительно по `delete_user` (полный каскад):**
- Ручной полный сценарий MemoryStorage: dry-run отчёт `nodes=7, edges=1, graph_events=12, sessions=1, quotas=1, trust_sources=1, pool_slots_released=1, orphans=0`, хранилище не изменилось (`unchanged=True`); apply — те же ненулевые счётчики, `remaining_orphans=0`; pre-existing create-событие с сырым metadata удалено; повтор → все нули, `orphans=0`; `UserDirectory.delete_user` dry-run не меняет, apply удаляет (`find=None`, `orphans=0`).
- Отдельная проверка сохранности общих данных: после `delete_user_data(A)` 5 ключей `origin:*` на месте (`origin:inferred/legacy/promoted/system/user`), оба глобальных агрегата (`reflection_aggregate_global`, `general_reflection_global`) на месте, `user:<B>` и пользователь B сохранены.
- Все тесты `test_0_9_delete_user.py` (5) и `test_0_9_slots_reconcile.py` (4) — passed; только `MemoryStorage`/временные `uuid4()`.

## 2. Итог по ТС 0.9

| ТС | Статус после фиксов | Краткий факт |
|---|---|---|
| ТС-01…ТС-05 | PASS (подтверждено регрессией) | SQL до/после совпал; Даша 18/6; dead code/61 excluded/`working_ttl_turns`/`xpos`/LLM — без изменений, полный pytest 1518 |
| **ТС-06** | **PASS** | AST 0/0 кириллицы, `re.compile` 0, 202 паттерна (76 runtime), строгий AST-тест, DEBT-328 closed с корректной записью |
| **ТС-07** | **PASS** | D-09-02/03/04 исправлены и подтверждены вручную и тестами; полный каскад/идемпотентность/origin/global/B — OK |
| ТС-08…ТС-16 | PASS (подтверждено регрессией) | ACL/retention/create-аудит/DEBT-101,014,111/docs/ADR/CI/тесты/мультиязычность — полный pytest 1518, pg 7, 0.2/0.4/0.5/0.6/0.7/0.8 зелёные |
| **ТС-17** | **PASS** | Все DoD 0.9 и данные/git-гигиена подтверждены; Phase 0 closure по приёмке Даши достигнут (18/18 PASS) |
| ТС-18 | PASS | `24-dasha-recheck-report.md` создан; `21/22/23` и артефакты Стёпы не перезаписывались |

**Общий итог всех ТС 0.9: 18/18 PASS, FAIL 0.** Замечаний, блокирующих приёмку, нет; остаточные ограничения перечислены в §5.

## 3. Фактические проверки и числа

| Проверка | Результат |
|---|---|
| Полный `pytest -q -o addopts=` (TZ=UTC) | **1518 passed, 0 failed, 0 skipped** (`102.06s`; 1466 базовых + 52 новых) |
| Новые `tests/test_0_9_*.py` (9 файлов) | **52 passed**: `acl_default` 9, `ci_contract` 8, `create_audit_privacy` 4, `dead_code` 5, `delete_user` 5, `memory_criterion` 3, `parser_patterns` 10, `retention_sweep` 4, `slots_reconcile` 4 |
| `pytest -q -o addopts= -m pg` | **7 passed, 0 skipped**, 1511 deselected (`1.28s`) |
| Целевые блоки | 0.2 — 51 passed; 0.4 — 65 passed; 0.5 (`no_llm`/`russian_only`/`construction_nodes`) — 6/5/7 (18 passed); 0.6 — 48 passed; 0.7 — 74 passed; 0.8 — 59 passed; `test_0_3_no_direct` — 6 passed |
| Регрессия 25 | `test_0_5_realizer_regression.py` + `test_m45_dialog_regression.py`: **12 passed** (`5.17s`) |
| Baseline | `capture_regression_baseline.py --check`: **CHECK OK**, `total=25 allowed=25 failed=0`, `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; baseline не перезаписан; SHA: json `2A0E43EA…`, md `AAE9B2BC…`, realizer `AB63E059…` — совпали |
| `pyflakes` | `griga scripts` — **0** предупреждений (rc=0); `tests` — **38** информационных |
| `scripts/check_all.py` (TZ=Europe/Moscow) | **ИТОГ: OK, rc=0**; pytest **1518 passed** (`102.62s`), `-m pg` 7 passed/0 skipped, pyflakes 0, baseline CHECK OK, migrate_0_2/0_8 CHECK OK, 3 SHA OK |
| `scripts/check_all.py --no-db` (TZ=Europe/Moscow) | **ИТОГ: OK, rc=0**; pytest **1518 passed** (`102.19s`); явно `[OK] pytest -m pg: пропущено в --no-db: [pg] может быть skipped…`; migrate checks CHECK OK |
| `migrate_0_2.py --check` / `migrate_0_8.py --check` | **CHECK OK** / **CHECK OK** (только `--check`) |
| 0.1 `--check` | `collect_dead_code.py --check` OK (`items=90 candidates=27`, sha `61af5bc2…`); `triage_debt.py --check` OK (`rows=130 sha256=688285b2…`); `map_llm_traces.py --check` OK (`rows=1661 sha256=713d7956…`); `capture_regression_baseline.py --check` OK |
| LLM-критерий | 285 файлов, **3** whitelist-строки / **0** вне whitelist (`test_0_5_no_llm.py` 6 passed) |
| Parser/bank | 202 паттерна (`lexicon 139 / regex 43 / ontology 15 / frame 5`), 76 `lexicon.runtime_*`, все `ru`; graph/bank 202; AST кириллицы 0/0; `re.compile` 0; pattern-узлов в рабочей БД 0 |
| DEBT.md | 130 уникальных ID, 130 строк основной таблицы, `closed=83`; DEBT-328 closed, запись обновлена (202 паттерна, строгий AST-тест, en/zh — Phase 2); `13-debt-triage.csv` sha `688285b2…`, `15-dead-code.json` sha `61af5bc2…`, `0051-reflection-v0.md` sha `fb79dce8…` не изменены |

### SQL read-only (рабочая БД; до = после)

- Снимок до/после: `core_sha256=f4c2e980eef484bc922f61ba33e697eb3c6b59fc9233a9f4f75459a26f0934fb` — совпал; совпадает и со снимком предыдущей приёмки (рабочая БД не менялась ни Антоном, ни Дашей).
- Таблицы (8): `edges, graph_events, nodes, resource_pool, sessions, trust_sources, user_quotas, users`.
- Итоги: `users=3, nodes=1002, edges=1094, graph_events=2960, sessions=1, user_quotas=1, resource_pool=1, trust_sources=8`; `temp_users=0`, `temp_user_keys=0`; `NULL scope/origin` 0/0.
- **Даша** (`d4b6fc2d-…`) — **18/6**; **«пользователь»** (`a4a19732-…`) — **203/258** с оговоркой (3 `answer_trace`, pre-existing); **третий профиль** (`9ed291b6-…`) — **5/4**.
- Сессия `d9bc30c63080479cac86887c267fddfa`: `status=open`, `started_at=2026-12-31T21:54:32.429196+03:00`, `last_activity_at=2026-12-31T21:55:29.224043+03:00`; `sessions=1`, `user_quotas=1` (1/4, disk 0/512), пул 1/16, `answer_trace=3`, карантин 1 ребро/0 узлов, события 2973–2982 — 10 (8 с `session_id=d9bc…`, 2 `safety allow` без session_id; `session_events=8`). Не удалялась/не закрывалась/не менялась.

## 4. Git-неизменность

- Ветка `foundation`; HEAD `81c4436` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`; staged пуст.
- 17 удалённых `bug-reports/*.md` — только ` D` вне индекса; личный txt — untracked, не в индексе; `.env` не в индексе/не изменялся; `logs/`/`*.jsonl` в `.gitignore`; baseline-файлы, `13-debt-triage.*`, `15-dead-code.*` не изменены.
- `bug-reports/phase0-09/00…13, 20, 21, 22, 23` не перезаписывались (mtime/размеры прежние; `10/11/13` не изменялись — обновления объёма 202/76 внесены в `23-anton-fix-report.md` и `docs/DEBT.md`); `99-final-report.md` отсутствует; Дашей создан только `24-dasha-recheck-report.md`.
- Код/тесты/конфиг/`docs/` Дашей не правились; временные скрипты проверки — вне репозитория (`%TEMP%\gigatool`).

## 5. Остаточные ограничения и замечания (не блокируют приёмку)

1. **ru-only:** данные паттернов ru-ориентированные; en/zh-контент — Phase 2 (в 0.9 не делался).
2. **Pre-existing сессия `d9bc30c6…` и 3 `answer_trace`:** оставлены; «пользователь» — 203/258 с обязательной оговоркой; 200/258 — только по отдельной команде лида.
3. **Сырой `metadata.source` фактов** в узлах/рёбрах остаётся остаточным ограничением Phase 0; новые create-события очищены (белый список/`redacted`), старые события не переписываются и удаляются `delete_user`.
4. **ADR 0.2–0.8 и живые доки** — зона пользователя; в 0.9 не создавались/не менялись; вход в `12-adr-input.md`.
5. `scripts/check_all.py` теперь принудительно ставит `TZ=UTC` подпроцессам — замечание из `22-dasha-report.md` снято (подтверждено фактическим прогоном с `TZ=Europe/Moscow` и тестом).
6. `PyYAML` в окружении отсутствует; `ci.yml` проверяется структурно/контрактным тестом, без библиотечного YAML-парсера (как в 22).

**Вывод:** исправления D-09-01…D-09-04 и TZ подтверждены; ТС-06, ТС-07, ТС-17 — **PASS**; общий итог 0.9 — **18/18 PASS, FAIL 0**. Приёмка Даши пройдена; финальный `99-final-report.md` — за архитектором; коммит/пуш — только по команде лида/пользователя.
