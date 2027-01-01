# Бриф разработчику — Антон. Блок 0.9 «Хвосты» (последний блок Phase 0)

**Роль:** Антон, разработчик Griga AGI. Рабочая папка `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `81c4436` = origin/foundation (0.8 закоммичен/запушен); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.

**Вход:** `bug-reports/phase0-09/00-source-plan-0.9.md`, `01-brief-stepa.md`, `10-stepa-plan.md` (22 ответа, P1–P9, DoD), `11-0-9-contract.md` (канонический контракт), `12-adr-input.md`, `13-dasha-requirements.md`; артефакты 0.1–0.8; код на HEAD `81c4436`.

## Задача — реализовать 0.9 (P1–P9) по плану/контракту, тесты, отчёт `bug-reports/phase0-09/20-anton-report.md`

Ключевые решения Стёпы:
- **Парсер:** новый `NodeType.PATTERN = "pattern"` (не metadata/CONSTRUCTION), pattern-узлы только в системном in-memory графе; `griga/perception/parser_patterns.json`, `pattern_nodes.py`/`pattern_bank.py`/`pattern_engine.py`, кэш по `(path, mtime, size)`; `parser.py`/`deep_parser.py` — только алгоритмы; DEBT-328 закрыть; ru-данные, en/zh — Phase 2.
- **Мёртвый код:** по факту 27 candidate / 61 excluded_dynamic / 2 needs_manual (расхождение с 23/60/7 зафиксировано); 27 кандидатов пересчитать по HEAD и удалить; `working_ttl_turns` удалить (поле+ключ конфига), `xpos` оставить + тест; 61 excluded (включая LLM-атрибуты) не трогать; `pyflakes griga scripts` = 0; 1466 passed/0 skipped и регрессия 25 без изменений.
- **DEBT-015/delete_user:** `delete_user_data`/`UserDirectory.delete_user`/`scripts/delete_user.py` (dry-run по умолчанию): все узлы/рёбра владельца (гештальты, answer_trace, dream_replay, M51, эпизоды), `graph_events` по owner/entity_id/session_id (включая pre-existing create-аудит), `trust_sources user:<id>`, сессии/квоты с освобождением пула; `origin:*` и анонимные глобальные агрегаты остаются; сирот нет, идемпотентно; рабочую БД не трогать.
- **D-05:** ACL включён всегда при `enforce_acl=True`; `scope="global"` без owner только при `origin in {system,promoted}` или явном `system_context=True`; `system_context` с `owner_id` запрещён; `reflection/aggregates.py::_system_graph` получает флаг; легаси-фикстуры — на owner_id/`MemoryStorage` или явный `system_context=True` (регрессия 25 с флагом, baseline сохраняется); отдельный тест запрета записи в general без owner.
- **Свип и create-аудит:** свип только явный — `scripts/sweep_retention.py` (`--dry-run` по умолчанию/`--apply`), `retention_days=7` оставлен, автосвип не включать; create-аудит пишет только белый список (`metadata_keys`/`metadata_sha256`, короткий код source/`redacted`), без сырых metadata/фраз; старые события не переписываются (удаляются delete_user), сырой `metadata.source` фактов — остаточное ограничение.
- **CI и долги:** `scripts/check_all.py` + `.github/workflows/ci.yml` + `requirements-dev.txt` (pyflakes), тестовая PostgreSQL `GRIGA_TEST_DATABASE_URL`, критерий зелёного — сценарий; DEBT-101 — reconcile слота (`ResourceManager.reconcile`/`scripts/reconcile_slots.py`); DEBT-014 — тест критерия ADR-005; DEBT-107 закрыт логами 0.4; DEBT-111 — tomli сохранить, pymorphy2 warning отфильтровать; DEBT-001/013 — позже.
- **ADR/DEBT.md:** `docs/DEBT.md` обновить по 130 ID триажа (93 выкинуть = 72 closed + 21 open/partial, 11 Phase 1, 7 Phase 0.9 и т.д.), закрыть 7 Phase 0.9 + 015/328/101/014; ADR 0.2–0.8 пишет пользователь, 0.9 — только вход/индекс/пометка отсутствующих; живые README/CHANGELOG не трогать.

## Проверки (фактический вывод в отчёт)
- `pytest -q -o addopts=` → 0 failed; базово 1466 passed / 0 skipped + новые (фактические числа).
- Регрессия 25 (`test_m45_dialog_regression.py` 9 + `test_0_5_realizer_regression.py` 3) → 12 passed, allowed=25, failed=0; `capture_regression_baseline.py --check` → CHECK OK (`09b0c2a9…`), baseline не перезаписывать.
- `[pg]` 7 passed/skip; `pyflakes griga scripts` — 0 (или известные 0? проверить); `migrate_0_2.py --check` OK; `migrate_0_8.py --check` OK; все `--check` 0.1 OK; `test_0_3_no_direct`; grep LLM; новые тесты 0.9.
- SQL: Даша 18/6; «пользователь» 203/258 с оговоркой (pre-existing `d9bc30c6…`: 3 answer_trace, 1 quarantine, 10 events, sessions=1, quota=1, pool 1/16 — не трогать); три профиля; NULL 0/0; trust_sources 8; 8 таблиц; temp_users=0; не запускать `migrate_0_8 --apply` и не менять рабочую БД (delete_user/sweep только MemoryStorage/временные пользователи; dry-run/--check рабочей БД допустимо).
- `git status`/`git diff --stat`; main/тег/17 удалённых/личный txt/`.env` не тронуты; коммитов/пуша нет.

ОГРАНИЧЕНИЯ: не коммитить/не пушить; не делать Phase 1/2/Telegram/en/zh/LLM; не трогать main/тег/17 удалённых/личный txt/`.env`/рабочую БД; не перезаписывать артефакты Стёпы `00/01/10/11/12/13`; писать код/тесты/конфиг/скрипты/`docs/DEBT.md`/ADR-индекс и `20-anton-report.md`. При противоречии — зафиксировать в отчёте и предложить решение по контракту.

Верни кратко: что сделано P1–P9, фактические числа pytest/регрессии/pg/миграций/SQL, новые/изменённые файлы, отклонения/открытые вопросы, статус отчёта, подтверждение Phase 0 closure.