# Итоговый отчёт: Phase 0 — блок 0.2 «Разграничение и достройка»

**Репозиторий:** `H:\GRISHA\griga-v01` · **Дата:** 29.12.2026 · **Ветка:** `foundation` (HEAD `e2c248b`, тег `v0.10.1` → `518569c`).
**main не тронут:** `main` = `origin/main` = `985463a`.
**Состояние:** реализация 0.2 выполнена в **рабочей копии**; коммит и пуш 0.2 **не выполнялись** (приёмка Даши = «не принят», есть блокеры). Миграция данных в PostgreSQL применена.

## 1. Вердикт приёмки

**0.2 НЕ ПРИНЯТ** (`22-dasha-report.md`): 8 из 10 ТС PASS, два блокера:
- **D-01 (P1):** DEBT-260 (минимальная часть: при наличии событий в контексте рефлексия не отбрасывает факты того же диалога) **не реализована** — прямая строка DoD §8 плана Стёпы.
- **D-02 (P2):** `griga/learning/reflection.py` (строки 315, 452, 457, 517, 692) и `griga/perception/materialize.py` (516, 533) по-прежнему пишут в обход `EdgeService` → ТС-02 частично FAIL.
- D-03 (P2): нет `tests/test_0_2_canon_mirror.py` и покрытия `sync_batch`/`failed`/`retry`.
- D-04 (P3): нет новых `[pg]`-тестов 0.2 (CHECK/фильтры); бэкап — JSON-fallback без автоматического restore.
- D-05 (P3): ACL-запрет не включается в легаси-контексте (`owner_id=None`) — риск-митигация плана.

## 2. Что сделано (артефакты и код)

### Планы и входы (Стёпа) — `bug-reports/phase0-02/`
- `10-stepa-plan.md` — решения по 12 вопросам: слои, `EdgeService`, промоушен, миграция, DoD.
- `11-schema-migration.md` — DDL, правила миграции, dry-run, бэкап, откат.
- `12-acl-input.md` — вход для матрицы ACL (ADR по ACL пишет пользователь; ADR не создавался).
- `13-dasha-requirements.md` — ТС-01…ТС-10.
- Брифы: `00-source-plan-0.2.md`, `01-brief-stepa.md`, `02-brief-anton.md`, `03-brief-dasha.md`.

### Реализация (Антон) — рабочая копия, `20-anton-report.md`
- **Новые файлы:** `griga/graph/edge_service.py` (`EdgeService`, `EdgeChange`, `BatchResult`: канон+зеркало, `ensure_mirror`, `sync_batch`, `reconcile_mirrors`, `promote`/`unpromote`, анонимизация), `griga/graph/self_view.py` (`SelfFactsProvider`), `scripts/migrate_0_2.py` (`--backup/--dry-run/--apply/--check`), `tests/test_0_2_acl.py` (ACL-01…ACL-12), `test_0_2_scope_origin.py`, `test_0_2_promotion.py`, `test_0_2_migration.py`, `test_0_2_self_path.py`.
- **Изменены:** `config.toml` (`[trust]`, `[promotion]`: `trust_threshold=0.7`, `min_distinct_owners=2`, `distinct_owner_weight=0.5`, `conflict_penalty=0.5`, `auto_promote=true`, `system_sources`), `griga/config.py`, storage (`schema.sql`: `scope`/`origin` + CHECK на nodes/edges, `graph_events.owner_id/scope`, индексы `(owner_id,type)`, `(owner_id,scope)`, `(owner_id,relation_type)`, частичные уникальные; `postgres.py`: `save_edges_batch`, `load_all_*` с `include_self`/`include_quarantine`, `ON CONFLICT (id)`; `memory.py`), граф (`edge.py`: `SCOPE_SELF`, `SCOPE_QUARANTINE`, `ORIGIN_*`, `ScopeViolationError`; `node.py`; `graph.py`: фильтры слоёв, ACL-запрет записи в general, `enforce_acl`), `spreader.py`, `materialize.py` (мировое из пользовательской сессии → `quarantine`, `origin`), `hebb.py`, `forgetting.py`, `supervised.py` (через `EdgeService`), `dialogue.py` (self-core `scope='global', origin='system'`, `SelfFactsProvider`), `verifier.py` (self-путь только в self-интенте), `generator.py` (DEBT-259 — все `CAN`/`CANNOT`), `cli.py` (`promote`/`unpromote` с аудитом `graph_events`), `tests/test_m21_functional.py` (ожидания под DEBT-259).
- **Миграция данных:** бэкап JSON-fallback (не `pg_dump`) — `C:\Users\vai-w\AppData\Local\Temp\griga\backup-0.2\0.2-20261229T145303Z.json` (2 861 963 байт, sha256 `8a0242cd…`); `--dry-run` → `11-migration-dryrun.json`; `--apply` → `11-migration-apply.json`; итог: totals до=после (3/995/1091/2892), `events_backfilled=493`, `--check` OK, идемпотентно; «Даша» **14 узлов / 4 ребра** до и после.
- **DEBT-257** закрыт по сути self-слоем; **DEBT-259** реализован; **DEBT-260** — не реализован (D-01).

### Приёмка (Даша) — `21-dasha-scenarios.md`, `22-dasha-report.md`
- ТС-01, 03, 04, 05, 06, 07, 08, 09, 10 — PASS (частично/с замечаниями); ТС-02 — FAIL (частично).
- Полный прогон: **1213 passed, 6 skipped, 0 failed**; новые тесты 0.2: 41 passed; 25 реплик → 9 passed; `capture_regression_baseline.py --check` → CHECK OK (`09b0c2a9…`, baseline не перегенерирован); 4 `--check` скриптов 0.1 → OK; `pyflakes griga` — только известные 3 unused; ACL-01…ACL-12 (5 обязательных отказных) зелёные; существующие `test_graph_postgres.py` — 7 passed.
- Подграф «Даша» не засорялся (все изоляционные/карантин/промоушен-сценарии — на временных пользователях/`MemoryStorage`).

## 3. Что осталось до «зелёного» 0.2
1. **Антон:** закрыть D-01 (DEBT-260 минимальная часть + тест), D-02 (`reflection.py`/`materialize.py` через `EdgeService`), D-03 (`tests/test_0_2_canon_mirror.py`, `sync_batch`/retry), по возможности D-04 (`[pg]`-тесты CHECK/фильтров).
2. **Даша:** повторный прогон ТС-02, ТС-10 и полного прогона; подтвердить вердикт.
3. **Лид:** точечные коммиты 0.2 в `foundation` (по плану коммитов `20-anton-report.md`, явные пути; 17 удалённых `bug-reports/*.md` и личный txt в `docs/` не трогать) и пуш `foundation`; затем `99-final-report.md`.

## 4. Решение пользователя: Даша общается с Гришей ТОЛЬКО через свой граф

Зафиксировано (`bug-reports/phase0-02/90-memory-notes.md`):
- Профиль «Даша» `id = d4b6fc2d-940e-4c40-8d75-3eeb7717d608` (14 узлов / 4 ребра). Все диалоги/сценарии Даши с Гришей идут только через её граф (`owner_id = Даша`, `python -m griga chat --user "Даша"`); без записи в чужие подграфы и без общих узлов; тестовые прогоны — `MemoryStorage`/временные пользователи.
- **Найдено при диагностике:** рёбра `имя`/`работать`/`works_as` в её графе имеют `scope=session` (остались от прошлой сессии) → в новой сессии не видны (`Кто я?` → «не понял»), поэтому подграф не растёт. Диалог при этом работает («Привет!», «Запомнил: тебя зовут Даша.»).
- **На будущее:** постоянные факты о Даше держать в `scope=user` (подтверждать `имя`/профессию в новой сессии или миграционно перевести их из `session` в `user`); не гонять её диалог через pytest-фикстуры (`MemoryStorage`).

## 5. Файлы
- `bug-reports/phase0-02/`: `00…13`, `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`, `11-migration-*.json`, `90-memory-notes.md`, этот `99-final-report.md`.
- Код 0.2: 18 изменённых + 5 новых файлов в рабочей копии (см. §2).
