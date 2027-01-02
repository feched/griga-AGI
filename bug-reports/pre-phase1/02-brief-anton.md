# Бриф разработчику — Антон. Pre-Phase 1 cleanups: пункты 2, 4, 5

**Роль:** Антон, разработчик Griga AGI. Рабочая папка `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `a9ff409` = `origin/foundation` (0.9 закоммичен/запушен); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.

**Вход:** `bug-reports/pre-phase1/00-brief-stepa.md`, `10-stepa-plan.md` (решения/задачи/DoD), `13-dasha-requirements.md` (ТС-01…ТС-11); код на HEAD `a9ff409`.

## Задача — реализовать 3 пункта из плана Стёпы, тесты, отчёт `bug-reports/pre-phase1/20-anton-report.md`

1. **P5 CLI `/reflect`:** новый общий обработчик `griga/interfaces/reflect_cli.py::handle_reflect_command(dialogue, config, argument, state=...)`; синтаксис `/reflect [sleep|background|aggregate|general|help]` встроить в `cli.py` (`_run_chat`, `CHAT_HELP_LINES`) и `agent.py` (`main`, `HELP_LINES`, сброс `state` в `/user`). Top-level `python -m griga reflect --session` (M51) не менять. API 0.7 должны быть доступны из CLI/agent: `Dialogue.sleep_replay`, `maybe_background_reflection`, `reflection_aggregate_delta`. Вывод — только счётчики/коды/короткие id, без текстов, `owner_id`, полных UUID; `/reflect aggregate` и `/reflect sleep` — per-session guard от двойного учёта; легаси без SessionMeta/SessionRegistry и `reflection.enabled=false` — no-op; ошибки не роняют чат.
2. **TZ-фикс:** причина — `PerceptionParser` по умолчанию использует UTC-часы (`parser.py:418–433` → `SystemTimeProvider.now` UTC), а 3 pre-existing теста сравнивают с локальной `date.today()` (`tests/test_m13_events.py:155`, `tests/test_m16_context.py:77,92`). Исправить ТОЛЬКО тесты: фиксированный aware-UTC `FIXED_NOW` через `PerceptionParser(..., clock=lambda: FIXED_NOW)` и сравнение с `FIXED_NOW.date().isoformat()`; продакшн/`check_all.py` не менять. Прямой pytest без `TZ=UTC` около полуночи должен быть зелёным.
3. **`[pg]`-тест `delete_graph_events`:** новый `@pytest.mark.pg` тест (в `tests/test_graph_postgres.py` или отдельном файле) только на `GRIGA_TEST_DATABASE_URL`, без fallback на `GRIGA_DATABASE_URL` и без `truncate_all`; проверки owner/entity/session/source/AND/no-filter/`entity_ids=[]`/повтор; уборка по уникальному `source` и временным пользователям; ожидаемо `-m pg` 8+ passed / 0 skipped.

**Проверки (фактический вывод в отчёт):**
- `pytest -q -o addopts=` (TZ=UTC) → 0 failed; базово 1518 passed/0 skipped + новые (фактические числа).
- Регрессия 25 (`test_m45_dialog_regression.py` 9 + `test_0_5_realizer_regression.py` 3) → 12 passed, allowed=25, failed=0; `capture_regression_baseline.py --check` → CHECK OK (`09b0c2a9…`), baseline не перезаписывать.
- `pytest -q -o addopts= -m pg` → 8+ passed / 0 skipped (или явно skip, если тестовая БД недоступна — зафиксировать).
- `scripts/check_all.py` → OK (в т.ч. с TZ=Europe/Moscow/без TZ); `pyflakes griga scripts` 0; `migrate_0_2/0_8 --check` OK; все `--check` 0.1 OK; `test_0_3_no_direct`; grep LLM 0.5.
- SQL: рабочая БД не менять; Даша 18/6; «пользователь» 203/258 с оговоркой (pre-existing `d9bc30c6…`: 3 answer_trace, 1 quarantine, 10 events, sessions=1, quota=1, pool 1/16 — не трогать); три профиля, NULL 0/0, trust_sources=8, 8 таблиц, temp_users=0.
- Git: main/тег/17 удалённых/личный txt/`.env`/docs не тронуты; коммитов/пуша нет.

**Ограничения:** не коммитить/не пушить; не править docs/README/CHANGELOG/USAGE/Home/VISION/ROADMAP (пункты 3/6 — пользователь); не трогать main/тег/17 удалённых/личный txt/`.env`/рабочую БД/сессию d9bc30c6/baseline; не делать Phase 1/2/LLM/en/zh; писать код/тесты/`bug-reports/pre-phase1/20-anton-report.md`; артефакты Стёпы `00/10/13` не перезаписывать. При противоречии — зафиксировать в отчёте и предложить решение.

Верни кратко: что сделано по 2/4/5, фактические числа pytest/регрессии/pg/check_all/SQL, новые/изменённые файлы, отклонения/открытые вопросы, статус отчёта.