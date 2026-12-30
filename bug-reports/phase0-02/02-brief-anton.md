# Бриф разработчику — Антон. Блок 0.2 «Разграничение и достройка»

**Роль:** Антон, разработчик Griga AGI. Рабочая папка `H:\GRISHA\griga-v01`, ветка `foundation` (HEAD `e2c248b`).
**Вход:** `bug-reports/phase0-02/00-source-plan-0.2.md`, `10-stepa-plan.md` (главный приказ — прочитай первым), `bug-reports/phase0-01/16-self-model-note.md`, `13-debt-triage.csv`, `14-regression-baseline.json`.

## Задача
Реализовать блок 0.2 строго по плану Стёпы: слой self, канон+зеркало, shared→карантин/global, origin, карантин+trust+промоушен, матрица ACL (вход), аудит+индексы, миграция, тесты на отказы, верификатор self-путь.

Ключевые области:
- `griga/storage/schema.sql`, `griga/storage/postgres.py`, `griga/storage/memory.py` — колонки `scope`/`origin` (CHECK), `graph_events.owner_id/scope`, индексы, миграция аддитивная + backfill, бэкап + dry-run;
- `griga/graph/edge.py`, `griga/graph/graph.py`, `griga/graph/node.py` — `SCOPE_SELF`/`SCOPE_QUARANTINE`, `include_self`, фильтрация срезов, `user:{other}` запрещено, self-узел не факт о мире;
- сервис записи (`EdgeService`/`GraphMutator` — по плану Стёпы): `mirror_of`, batch-синхронизация, вызовы из Hebb/Reflection/ретракции;
- `griga/config.py` + `config.toml` — `PromotionConfig`/`TrustPolicy` (порог trust, min_distinct_owners);
- промоушен `quarantine→global` + CLI `promote`/`unpromote` (`griga/interfaces/cli.py`), `graph_events`;
- Верификатор и Realizer: отдельный self-путь (`include_self=True` только в self-сессии);
- миграция существующих данных: self-model → `scope='self'` (self-core → `origin='system'`), shared, origin по seed;
- pytest-тесты на отказы и разрешения (перечень из плана Стёпы).

## Проверки
- `pytest -q -o addopts=` (полный; до 0.2 — 1172 passed, 6 skipped) — зафиксировать фактические числа; все новые тесты зелёные;
- `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → 9 passed; `capture_regression_baseline.py --check` → `CHECK OK`, хеши baseline не хуже baseline (существующий снимок не перезаписывать без плана);
- `pyflakes griga`; все `--check` скриптов 0.1;
- миграция: dry-run на копии/тестовой БД, бэкап; проверка, что существующие данные Даши (14 узлов, 4 ребра) и других пользователей не потеряны/не утекли;
- `git diff` — зафиксировать все изменённые файлы; ничего не коммитить и не пушить (коммиты и пуш делает лид после приёмки Даши).

## Ограничения
- Только `foundation`; `main` не трогать; не удалять мёртвый код (0.9) и LLM (0.5); не делать три хранилища, не строить полную trust-модель (0.8), не делать анонимизацию агрегатов (0.7); ADR по ACL не писать (пишет пользователь; готовим вход).
- Не делать `git add -A`/`.`, `git commit -a`, `git restore`/`stash`/`clean`. 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не трогать/не стейджить. `.env` не читать.
- Бережно с БД: миграция с бэкапом и dry-run; не ломать подграф «Даша» и данные пользователей.
- Отчёт: `bug-reports/phase0-02/20-anton-report.md` — изменённые файлы/строки, DDL, результаты миграции/dry-run/бэкапа, план коммитов, результаты проверок, ограничения, открытые вопросы.
