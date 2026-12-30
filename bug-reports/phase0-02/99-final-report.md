# Итоговый отчёт: Phase 0 — блок 0.2 «Разграничение и достройка»

**Дата:** 29.12.2026 · **Репозиторий:** `H:\GRISHA\griga-v01` · **Ветка:** `foundation` · **HEAD:** `9041c4e` (запушен в origin: `refs/heads/foundation = 9041c4e9…`).
**main не тронут:** `main` = `origin/main` = `985463a`.
**Статус:** **0.2 ПРИНЯТ** повторной приёмкой Даши (`24-dasha-recheck-report.md`). Финальный коммит `feat(0.2)` и пуш выполнены.

## 1. Вердикт приёмки

- Первая приёмка (`22-dasha-report.md`): 8/10 ТС PASS, блокеры **D-01** (DEBT-260 не реализована), **D-02** (`reflection.py`/`materialize.py` писали в обход `EdgeService`), тест **D-03**, ограничения **D-04**, **D-05**.
- После правок Антона (`23-anton-fix-report.md`) повторная приёмка Даши (`24-dasha-recheck-report.md`): **0.2 ПРИНЯТ**, блокирующих дефектов нет:
  - **D-01 PASS** — `griga/speech/generator.py::_reflection_topic`: при наличии событий факты того же диалога учитываются (без двойного счёта), тесты `tests/test_0_2_debt_260.py` (2 passed).
  - **D-02 PASS** — `griga/learning/reflection.py` (EdgeService для весов/статусов/сохранения/inferred), `griga/perception/materialize.py` (`service` опционально в `apply_parse`/`_apply_statement`), `EdgeService.save_edge`; `dialogue.py` передаёт сервис при `owner_id`.
  - **D-03 PASS** — `tests/test_0_2_canon_mirror.py` (8 passed: канон, `mirror_of`, идемпотентность `sync_batch`, ошибка → `failed`/`retry`, `stop_on_error`, `reconcile_mirrors`).
  - **D-04 PASS (записано)** — `14-known-limitations.md`: нет новых `[pg]`-тестов 0.2 (CHECK/фильтры на `MemoryStorage`), бэкап JSON-fallback без авто-restore; план закрытия 0.4/0.9.
  - **D-05 PASS (записано)** — `14-known-limitations.md`: ACL-запрет не активен в легаси-контексте (`owner_id=None`), осознанная митигация; план закрытия 0.5/0.9.

## 2. Git-история 0.2

- `02f5e75 wip(0.2): implementation in progress, blockers D-01/D-02` — WIP-коммит всего кода и артефактов 0.2 (41 файл), запушен в origin.
- `9041c4e feat(0.2): scope/origin, ACL quarantine, EdgeService canon+mirror, self-path and Dasha fix` — финальный коммит закрытия блокеров (14 файлов: 6 кода, 2 тест-файла, 6 документов), запушен.
- `main`/`origin/main` = `985463a`; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не стейджились.

## 3. Что реализовано (0.2)

- **Схема/хранилище:** `scope`/`origin` (CHECK) на nodes/edges, `graph_events.owner_id/scope`, композитные индексы `(owner_id,type)`, `(owner_id,scope)`, `(owner_id,relation_type)`, частичные уникальные; `save_edges_batch`, `load_all_*` с `include_self`/`include_quarantine`.
- **Слои и ACL:** `SCOPE_SELF`, `SCOPE_QUARANTINE`, `ORIGIN_*`, `ScopeViolationError`, фильтры слоёв, запрет записи в general в пользовательском контексте (ACL-запрет в легаси — D-05); self-core `scope='global', origin='system'`, динамические self-рёбра `scope='self'`.
- **`EdgeService`** (`griga/graph/edge_service.py`): канон+зеркало, `ensure_mirror`, `sync_batch`, `reconcile_mirrors`, `promote`/`unpromote`, анонимизация; `SelfFactsProvider` (`self_view.py`), self-путь в `Verifier`, realizer `include_self=True` только в self-сессии.
- **Конфиг:** `[trust]`, `[promotion]` (`trust_threshold=0.7`, `min_distinct_owners=2`, ...), валидатор `min_distinct_owners >= 2`.
- **CLI:** `promote`/`unpromote` с аудитом `graph_events`.
- **Миграция:** `scripts/migrate_0_2.py` (`--backup/--dry-run/--apply/--check`); бэкап JSON-fallback; применено к PostgreSQL (995/1091/3 пользователя; `events_backfilled=493`; идемпотентно; `--check` CHECK OK).
- **Тесты:** `test_0_2_acl.py`, `_scope_origin.py`, `_promotion.py`, `_migration.py`, `_self_path.py`, `_debt_260.py`, `_canon_mirror.py` — **51 passed**; полный прогон **1223 passed, 6 skipped, 0 failed**; 25 реплик **9 passed**; baseline `--check` CHECK OK (`09b0c2a9…`).
- **Правила (12-acl-input.md §5):** (a) постоянные факты о пользователе → `scope=user`, а не `session` (задача 1.4); (b) «Даша общается только через свой граф» — только `owner_id=Даша`, без общих узлов и записи в чужие подграфы (вход для ADR, сам ADR пишет пользователь).

## 4. Профиль «Даша» (item 7)

- 3 ребра (`имя`, `works_as`/`работает`, `работать`) переведены из `scope=session` в `scope=user` (metadata.scope=user, session_id=null); `любить` уже был `user`; 4 сиротских audit-узла удалены.
- Состояние: **14 узлов / 4 ребра** до и после проверки; граф «пользователь» не изменён (200/258, 465 событий).
- Проверка через её профиль: «Кто я?» → **«Ты — Даша.»**, «Как меня зовут?» → **«Тебя зовут Даша.»**.
- Замечание из переприёмки: проверочный диалог через профиль Даши ожидаемо обновил веса её 4 рёбер и добавил 7 `update_weight`-событий в `graph_events` (owner=Даша); `--check` по-прежнему OK (`events_without_scope` вырос на 7).

## 5. Файлы

- `bug-reports/phase0-02/`: `00-source-plan-0.2.md`, `01-03` брифы, `04-brief-anton-fixes.md`, `10-stepa-plan.md`, `11-schema-migration.md`, `11-migration-dryrun.json`, `11-migration-apply.json`, `12-acl-input.md`, `13-dasha-requirements.md`, `14-known-limitations.md`, `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`, `23-anton-fix-report.md`, `24-dasha-recheck-report.md`, `91-dasha-graph-rule.md`, `99-final-report.md`.
- Код 0.2 — в коммитах `02f5e75` и `9041c4e`.
