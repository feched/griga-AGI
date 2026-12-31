# Бриф разработчику — Антон. Блок 0.4 «Тело v0»

**Роль:** Антон, разработчик Griga AGI. Рабочая папка `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `64d1772` (`main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`).
**Вход:** `bug-reports/phase0-04/00-source-plan-0.4.md`, `01-brief-stepa.md`, `10-stepa-plan.md`, `11-0-4-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`; артефакты 0.1–0.3.

## Задача
Реализовать блок 0.4 полностью по архитектурному плану Стёпы (`10-stepa-plan.md` §12, задачи P1–P8) и контракту `11-0-4-contract.md`, включая юнит-тесты. Работать самостоятельно, аккуратно, аддитивно, без ломки существующего.

**Обязательные результаты:**
1. `griga/session/relative_time.py` + интеграция `timeutil`/парсером (P1).
2. `[logging]`/`[visualization]` в конфиге; `StructuredLogger`/`SessionLogger` JSONL schema v1 (P2).
3. `griga/environment/` (`Environment`, `BackgroundLoop`, `ManualEnvironment`, `NoopBackgroundLoop`) и `griga/body/` (`Body`, `BodyStub`) + встройка в CLI/agent (P3).
4. `scope`/`origin` не-NULL во всех точках создания узлов/рёбер (P4).
5. CLI-диалог: `/status`, `/history [N]`, `/sessions` (если по плану), `/help`, `/exit`, строка состояния, `--resume`/`--session`, восстановление истории из эпизода, `Dialogue(resume_episode=...)`, `EpisodeJournal(episode=...)`, общие `commands.py` при необходимости (P5).
6. D3 live-срез, `set_memory`, `/graph`, `max_nodes`, кнопка `Активный срез` (P6).
7. Новые тесты `tests/test_0_4_*.py` (включая `[pg]` D-04, если БД доступна; skip — честно фиксировать), дополнение сканера обратных импортов/runtime-mock (P7).
8. Отчёт `bug-reports/phase0-04/20-anton-report.md` с фактическим выводом всех проверок (P8).

**Обязательные проверки (фактический вывод — в отчёт):**
- `pytest -q -o addopts=` → 0 failed; базово `1281 passed / 6 skipped` + новые passed; зафиксировать фактические числа.
- `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → `9 passed`, 25 реплик `allowed=25`.
- `capture_regression_baseline.py --check` → `CHECK OK`; baseline `.json/.md` НЕ перезаписывать.
- `pyflakes griga scripts` — без новых ошибок (известные 4 `imported but unused`).
- `scripts/migrate_0_2.py --check` → `CHECK OK`; все `--check` скриптов 0.1 → OK.
- `pytest -q -o addopts= -m pg` — PASS или явный skip; не выдавать skip за PASS.
- SQL-сверка: «Даша» = **18 узлов / 6 рёбер** (5 `scope=user`, 1 `scope=session`), «пользователь» = **200 / 258**, три профиля (`пользователь`, `Саша`, `Даша`) — не изменять.
- `git status --porcelain`, `git diff --stat`; зафиксировать, что 17 удалённых `bug-reports/*.md` и личный txt в `docs/` не в индексе; `main` не тронут; коммитов/пуша нет.

**Ограничения:**
- НЕ трогать `main`/`origin/main`, 17 удалённых `bug-reports/*.md`, личный untracked txt в `docs/`, `.env` (не читать и не цитировать).
- НЕ коммитить и НЕ пушить — только лид после приёмки Даши.
- НЕ удалять мёртвый код, НЕ трогать LLM (0.5), `answer_trace` (0.6), рефлексию/гештальты (0.7), trust (0.8), потоки/диск/гормоны/фоновый цикл (Phase 1–4), `DEBT-015/014`, шифрование.
- Не ломать `Dialogue` без `SessionMeta` (легаси), `--text`, 0.2 ACL/карантин/канон+зеркало/self; `SessionMeta` — параметр, не глобальная; никаких прямых `time.time()`/`datetime.now()` (кроме allowlist).
- Писать можно в код/тесты/конфиг/`bug-reports/phase0-04/`; всё аддитивно, стиль проекта.
- Если обнаружится противоречие/невозможность — не выдумывать; описать в отчёте и предложить рабочее решение в рамках контракта.

**Результат:** рабочая реализация 0.4, зелёные проверки, `bug-reports/phase0-04/20-anton-report.md`. В финальном сообщении — 3–5 пунктов: что сделано, фактические числа тестов, отклонения/блокеры.
