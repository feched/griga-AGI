# Бриф приёмке — Даша. Pre-Phase 1 cleanups: пункты 2, 4, 5

**Роль:** Даша, приёмка Griga AGI. Рабочая папка `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `a9ff409` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.

**Вход:** `bug-reports/pre-phase1/00-brief-stepa.md`, `10-stepa-plan.md`, `13-dasha-requirements.md` (ТС-01…ТС-11), `20-anton-report.md`; код на рабочем дереве (новые `griga/interfaces/reflect_cli.py`, `tests/test_pre1_reflect_cli.py`, `tests/test_pre1_pg_delete_events.py`; изменены `griga/interfaces/cli.py`, `griga/interfaces/agent.py`, `tests/test_m13_events.py`, `tests/test_m16_context.py`; всё не закоммичено — это ожидаемо).

**Задача:** провести приёмку пунктов 2/4/5 по ТС-01…ТС-11 и записать результат в `bug-reports/pre-phase1/22-dasha-report.md` (таблица ТС: PASS/FAIL, фактические доказательства/вывод, что проверено; список дефектов/замечаний с приоритетом; итог). Только проверка, код и тесты не редактировать.

**Ключевые проверки (подробности в 10/13):**
- Пункт 2 P5 CLI `/reflect`: команды `/reflect [sleep|background|aggregate|general|help]` в `cli.py`/`agent.py`; API 0.7 (`Dialogue.sleep_replay`, `maybe_background_reflection`, `reflection_aggregate_delta`) доступны; вывод — счётчики/коды/короткие id, без текстов/owner_id/полных UUID; per-session guard для `sleep`/`aggregate`; легаси без SessionMeta/SessionRegistry и `reflection.enabled=false` — no-op; ошибки не роняют чат; top-level `python -m griga reflect --session` (M51) не изменён; тесты.
- Пункт 4 TZ-фикс: 3 теста `test_m13_events.py`/`test_m16_context.py` зелёные при `UTC`, `Europe/Moscow`, `Pacific/Kiritimati`, `America/Adak` (включая прогон около полуночи/без TZ); прод и `check_all.py` не менялись; `check_all.py` OK.
- Пункт 5 `[pg]`-тест `delete_graph_events`: новый `@pytest.mark.pg` тест (`tests/test_pre1_pg_delete_events.py`) только `GRIGA_TEST_DATABASE_URL`, без fallback и `truncate_all`; покрытие owner/entity/session/source/AND/no-filter/`entity_ids=[]`/повтор; `-m pg` → 8+ passed / 0 skipped; Postgres-ветка проверена.
- Полный `pytest -q -o addopts=` (TZ=UTC) → 1518+ passed / 0 failed / 0 skipped (Антон: 1530); регрессия 25 → 12 passed, allowed=25, failed=0; baseline `--check` CHECK OK (`09b0c2a9…`, не перезаписан); `pyflakes griga scripts` 0; `migrate_0_2/0_8 --check` OK; все `--check` 0.1 OK; LLM whitelist 3 / вне 0; `check_all.py` OK (и TZ=Europe/Moscow).
- Изоляция: тесты CLI/reflect и любые записи — только граф Даши (`--user "Даша"`, `owner_id=d4b6fc2d-940e-4c40-8d75-3eeb7717d608`; эталон Даша 18/6), `MemoryStorage`/временные пользователи с очисткой; `[pg]` — отдельная тестовая БД, `GRIGA_TEST_DATABASE_URL`, без `truncate_all`.
- Рабочая БД не менялась: Даша 18/6; «пользователь» 203/258 с оговоркой (pre-existing сессия `d9bc30c6…`: 3 answer_trace, 1 quarantine, 10 events, sessions=1, quota=1, pool 1/16 — не трогать); третий профиль (Саша) 5/4; 8 таблиц; `trust_sources=8`; `temp_users=0`; NULL `scope/origin` 0/0. SQL-снимок до/после совпал.
- Git: не коммитить/не пушить; `main`, тег, baseline, `.env`, 17 удалённых `bug-reports/*.md`, личный txt в `docs/`, docs (пункты 3/6 — пользователь) не трогать; артефакты Стёпы/Антона не перезаписывать.
- Если есть FAIL — описать точный воспроизводимый кейс и ожидание (не исправлять код); после исправления Антона будет повторная проверка (`24-dasha-recheck-report.md`).

Верни кратко: файл отчёта, сводку PASS/FAIL по ТС, список дефектов/замечаний, фактические числа и подтверждение изоляции/неизменности рабочей БД.