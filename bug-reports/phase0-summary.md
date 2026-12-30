# Сводный отчёт по Phase 0 проекта Griga AGI (блоки 0.1–0.3)

**Дата:** 30.12.2026 · **Репозиторий:** `H:\GRISHA\griga-v01` · **Ветка:** `foundation`
**Текущее состояние:** `foundation` = `origin/foundation` = `17bd152` (`docs(phase0.03): final report`); `main`/`origin/main` = `985463a` (не тронуты); тег `v0.10.1` → `518569c`.
**Удалённый репозиторий:** https://github.com/feched/griga-AGI

## 1. Статус блоков

| Блок | Содержание | Статус | Итоги приёмки | Ключевые коммиты |
|---|---|---|---|---|
| **0.1** | Инвентаризация и заморозка | **ПРИНЯТ** (29.12.2026) | Даша ТС-01…ТС-07 — PASS | `bc38729`, `e63d7bd`, `9faa9b5`, `2883571`, `d26d214`, `e2c248b` |
| **0.2** | Разграничение и достройка (scope/origin, ACL, канон+зеркало, self-путь) | **ПРИНЯТ** повторной приёмкой (29.12.2026) | Даша ТС-01…ТС-10 — PASS | `02f5e75` (wip), `9041c4e` (feat), `79bdea4` (final report) |
| **0.3** | Контракт метаданных сессии | **ПРИНЯТ** повторной приёмкой (30.12.2026) | Даша ТС-01…ТС-10 — PASS после фиксов Д-1/Д-2 | `01a419e` (feat), `17bd152` (final report) |

Все три блока выполнены по единому процессу: исходный план → брифы → архитектор Стёпа → реализация Антона → приёмка Даши → фиксы по FAIL → повторная приёмка → точечный коммит → пуш `foundation`.

## 2. Блок 0.1 — «Инвентаризация и заморозка»

- **Заморозка:** аннотированный тег `v0.10.1` на `518569c`, ветка `foundation`; `main` не тронут.
- **Карта LLM-следов:** `12-llm-traces.csv`/`.md` — 1661 совпадение в 271 файле (`код` 1060/70, `конфиг` 11/1, `документация` 143/10, `история` 447/30); `.env` не сканировался; sha256 `713d7956…`.
- **Триаж DEBT:** 130 уникальных ID: `архив` 72, `Phase 1` 22, `выкинуть` 10, `Phase 0.9` 7, `Phase 0.3` 6, `Phase 0.4` 5, `Phase 0.5` 3, `Phase 0.2` 3, `Phase 0.8` 2; без зависших пунктов.
- **Baseline регрессии 25 реплик:** `regression_baseline_v0.10.1` — 25/25 `allowed`, 25 PASS, 0 FAIL; `pytest` 9 passed; детерминированный нормализованный `json_sha256` = `09b0c2a9…`; критерий `criterion_v1`.
- **Мёртвый код:** 90 записей (23 `candidate`, 60 `excluded_dynamic`, 7 `needs_manual`), с доказательствами; ничего не удалялось.
- **Self-model:** тактика перехода от статического seed к динамике зафиксирована к переносу в 0.2 (`16-self-model-note.md`, ссылки на DEBT-257/259/260).
- **Попутные исправления:** синхронизирована версия `__version__ = 0.10.1`; импорт `Mention` в `generator.py` (D-03); нормализованный хеш baseline.
- **Проверки на этапе:** полный `pytest` — 1171 passed, 6 skipped; baseline `--check` OK; приёмка Даши — PASS.
- **Артефакты:** `bug-reports/phase0-01/` (`99-final-report.md` и др.).

## 3. Блок 0.2 — «Разграничение и достройка»

- **Схема и данные:** `scope`/`origin` (CHECK) на `nodes`/`edges`; `graph_events.owner_id/scope`; индексы и частичные уникальные; `save_edges_batch`; `load_all_*` с `include_self`/`include_quarantine`.
- **Слои и ACL:** `global`/`user`/`session`/`self`/`quarantine`; `ScopeViolationError`; запрет записи в `general` в пользовательском контексте; self-core `global/system`, динамические self-рёбра `scope=self`.
- **`EdgeService`:** канон + зеркало (`mirror_of`), `ensure_mirror`, `sync_batch`, `reconcile_mirrors`, `promote`/`unpromote` с аудитом, анонимизация; `SelfFactsProvider`, self-путь в `Verifier` и realizer только в self-сессии.
- **Конфиг:** секции `[trust]`, `[promotion]` (`trust_threshold=0.7`, `min_distinct_owners=2`).
- **CLI:** `promote` / `unpromote` с аудитом `graph_events`.
- **Миграция 0.2:** `scripts/migrate_0_2.py` (`--backup/--dry-run/--apply/--check`), JSON-fallback-бэкап; применена к PostgreSQL (995/1091/3 пользователя, `events_backfilled=493`, идемпотентно; `--check` OK).
- **Тесты и регрессия:** 51 новый тест 0.2; полный `pytest` — 1223 passed, 6 skipped; 25 реплик — 9 passed; baseline `--check` OK.
- **Приёмка:** первая приёмка дала D-01…D-05; после фиксов Антона повторная — **0.2 ПРИНЯТ**. D-01 (DEBT-260) и D-02 закрыты; D-03 закрыт тестами `test_0_2_canon_mirror.py`; D-04 и D-05 зафиксированы как известные ограничения с планами 0.4/0.5/0.9.
- **Профиль «Даша» (item 7):** после 0.2 — 14 узлов / 4 ребра (все рёбра `scope=user`); граф «пользователь» — 200/258 без изменений; проверка через её профиль: «Ты — Даша.» / «Тебя зовут Даша.».
- **Вход для ADR:** `12-acl-input.md` (в т.ч. правило «постоянные факты о пользователе → `scope=user`», «Даша работает только через свой граф»); ADR пишет пользователь.
- **Артефакты:** `bug-reports/phase0-02/` (`99-final-report.md`, `14-known-limitations.md`, `12-acl-input.md`, отчёты 20–24 и др.).

## 4. Блок 0.3 — «Контракт метаданных сессии»

- **Новый пакет `griga/session/`:**
  - `models.py`: `Channel(StrEnum)` (cli/agent/api/telegram/test; неизвестный → `ValueError`), `SessionBudget` (вычисляемые `slots_free`/`disk_free_mb`), `SessionMeta` (вычисляемый `is_idle`; `is_idle_at`, `with_budget`, `with_timestamp`, `touched`, `legacy`).
  - `time_provider.py`: `TimeProvider`, `SystemTimeProvider`, `FakeTimeProvider`.
  - `registry.py`: `SessionRegistry` (`register/touch/get/list/idle/close`, write-through кэш, переживает перезапуск).
  - `resources.py`: `ResourceManager` (`acquire`/`release`, `QuotaExceededError`, персональная квота → глобальный пул, компенсация, атомарный `UPDATE … WHERE used + cost <= limit … RETURNING`, `release` с `GREATEST(0, …)`).
  - `__init__.py`: публичные экспорты.
- **Конфиг:** `SessionConfig` в `griga/config.py`, секция `[sessions]` в `config.toml`.
- **Хранилище:** DDL `sessions`, `user_quotas`, `resource_pool`; примитивы в `postgres.py` и `memory.py`.
- **Прокидывание `SessionMeta`:** `Dialogue`, `KnowledgeGraph`, `Spreader`, `perception/*`, `learning/episode.py`, CLI (`Channel.CLI`), agent (`Channel.AGENT`); легаси-вызовы без `SessionMeta` работают; `Dialogue.turn` обновляет `last_activity_at`.
- **Запрет прямых чтений:** `parser.py`, `timeutil.py`, `episode.py` переведены на `TimeProvider`; `tests/test_0_3_no_direct.py` — статический сканер + runtime-mock с allowlist.
- **Тесты:** 7 файлов `tests/test_0_3_*.py` — 58 новых тестов; полный `pytest` — **1281 passed, 6 skipped, 0 failed**; 25 реплик — 9 passed; `[pg]` — 2 passed.
- **Приёмка:** первичная `22-dasha-report.md` — ТС-01…ТС-09 PASS, ТС-10 FAIL (Д-1, Д-2); после фиксов и повторной приёмки `24-dasha-recheck-report.md` — **0.3 ПРИНЯТ**.
  - **Д-1:** `capture_regression_baseline.py --check` — заморожены часы на дате `created_at` снимка при `--check`; baseline `.json`/`.md` не перезаписаны; `CHECK OK`, 25/25 реплик.
  - **Д-2:** 4 узла Даши с `scope/origin = NULL` (`эпизод_…`, `рефлексия_…`, `проект`, `граф`) заполнены штатной миграцией 0.2 (`scope=user`, `origin=legacy`) со свежим бэкапом вне репозитория; `migrate_0_2.py --check` — `CHECK OK` (`dasha 18/6`).
- **Фактическое состояние графов:** Даша — **18 узлов / 6 рёбер** (5 `scope=user`, 1 `scope=session`), NULL scope/origin — 0; «пользователь» — **200/258** без изменений; три профиля. (Ориентир 14/4 из раннего плана устарел: граф стал 18/6 ещё до работ 0.3 — сессии 30.12.2026 15:15–15:21; фактические числа зафиксированы в 22/23/24-отчётах.)
- **Артефакты:** `bug-reports/phase0-03/` (`00…24`, `99-final-report.md`, `11-session-contract.md`, `12-adr-input.md`).

## 5. Обязательные проверки на финале Phase 0

| Проверка | Результат |
|---|---|
| `pytest -q -o addopts=` | **1281 passed, 6 skipped, 0 failed** |
| `pytest tests/test_m45_dialog_regression.py -o addopts= -q` | **9 passed**; 25 реплик: `allowed=25`, `failed=0` |
| `capture_regression_baseline.py --check` | **CHECK OK**, exit 0; `json_sha256=09b0c2a9…`; baseline не изменён |
| `scripts/migrate_0_2.py --check` | **CHECK OK**, exit 0 (`dasha 18/6`, `violations=[]`) |
| `pytest -m pg -q -o addopts=` | **2 passed** |
| `pyflakes griga scripts` | новых ошибок нет (4 известных `imported but unused`) |
| Все `--check` 0.1 (`map_llm_traces`, `triage_debt`, `collect_dead_code`, `capture_regression_baseline`) | **CHECK OK** |
| Графы (SQL-сверка) | Даша 18/6 (5 user + 1 session); «пользователь» 200/258; NULL узлов/рёбер 0/0; три профиля |
| Git | `foundation` = `origin/foundation` = `17bd152`; `main`/`origin/main` = `985463a`; 17 удалённых `bug-reports/*.md` и личный txt в `docs/` не в индексе |

## 6. Открытые пункты после Phase 0

1. **ADR по ACL** — пишет пользователь (вход: `bug-reports/phase0-02/12-acl-input.md`).
2. **ADR по контракту сессии** — пишет пользователь (вход: `bug-reports/phase0-03/12-adr-input.md`).
3. **Задача 0.4 (выявлено в 0.3):** проставлять `scope`/`origin` при создании новых узлов вне штатной миграции 0.2 (сейчас новые узлы могут получать NULL); также `[pg]`-тесты 0.2 по D-04.
4. **Закрытие D-05 (ACL-legacy)** — план 0.5/0.9; **триаж DEBT** — правка `docs/DEBT.md` в 0.9 по решениям 0.1.
5. **Ранее зафиксированные ограничения 0.3:** `DEBT-101` (транзакции), `idle_check_interval_seconds` — параметр конфига без фонового планировщика, `api`/`telegram` — только значения enum/CHECK без адаптеров.

## 7. Ссылки на детальные отчёты

- `bug-reports/phase0-01/99-final-report.md` — итог 0.1
- `bug-reports/phase0-02/99-final-report.md` — итог 0.2
- `bug-reports/phase0-03/99-final-report.md` — итог 0.3
- `bug-reports/phase0-03/24-dasha-recheck-report.md` — повторная приёмка 0.3 («0.3 — ПРИНЯТ»)
- `bug-reports/phase0-03/23-anton-fix-report.md` — фиксы Д-1/Д-2
