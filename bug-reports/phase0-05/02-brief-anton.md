# Бриф разработчику — Антон. Блок 0.5 «Генератор без LLM» (этап P0–P3)

**Роль:** Антон, разработчик Griga AGI. Рабочая папка `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `8aceef9` (`origin/foundation` = `8aceef9`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`).

**Вход:** `bug-reports/phase0-05/00-source-plan-0.5.md`, `01-brief-stepa.md`, `10-stepa-plan.md` (18 ответов, задачи P0–P4, DoD), `11-0-5-contract.md` (канонический контракт), `12-adr-input.md`, `13-dasha-requirements.md`; артефакты 0.1–0.4; код на HEAD `8aceef9`.

## Задача этого этапа: выполнить **P0–P3 и остановиться перед P4**

По плану Стёпы:
- **P0** — подготовка/инвентаризация, без изменения кода (прочитать контракт, зафиксировать план; убедиться в отсутствии construction-узлов; D-05 перенесён в 0.9).
- **P1** — realizer core: `griga/speech/plan.py` (`EpistemicStatus`, `PlanClaim`, `ResponsePlan`), `griga/speech/construction_nodes.py` (системный in-memory граф `NodeType.CONSTRUCTION` из `constructions.json`, без записи в пользовательский граф/БД), `griga/speech/realizer.py`, интеграция с существующим `Generator` (тексты/слоты), аддитивные поля `TurnResult.plan`/`TurnSnapshot.plan`; без LLM и без хардкода конструкций.
- **P2** — fallback, epistemic status (`know/suppose/unknown`, пороги `[epistemic]`), Verifier проверяет realizer, `partial_drop` сохраняется, `RESPONSE_PLAN`/логи; rule-based, не константы в коде.
- **P3** — feature-flag `[generator] backend = "llm" | "realizer"` (в P1–P3 дефолт `"llm"`, легаси не ломать), `Dialogue(generator_backend=)`, переходный CLI `--generator` (если по контракту), **прогон регрессии 25 с backend="realizer"** и сравнение с baseline; гейт: `allowed=25`, `failed=0`, `response_sha256` 25/25 = baseline, `capture_regression_baseline.py --check` OK, baseline `.json/.md` НЕ перезаписывать; артефакт `bug-reports/phase0-05/30-regression-realizer.json` (и `.md` при желании).
- **P4 (УДАЛЕНИЕ LLM) НЕ ВЫПОЛНЯТЬ на этом этапе.** План требует отдельного подтверждения пользователя по `.env` (ручная проверка, не сканировать `.env`) перед P4. Не удалять `stylist.py`, `[llm]`, `LLMConfig`, `--llm-stylist`, LLM-ветки/тесты/лог-события. Подготовь всё для P4 только в части, не удаляющей LLM-код (например, зафиксируй список в отчёте), и остановись.
- **D-05:** решение Стёпы — переносится в 0.9; в 0.5 не включать ACL-изменения для легаси.

## Тесты и проверки этапа P0–P3
- Новые тесты `tests/test_0_5_*.py` по контракту: realizer/конструкции, fallback, epistemic status, Verifier+realizer, feature-flag/легаси, регрессия 25 (включая `backend="realizer"`), отсутствие LLM-вызовов в realizer-ветке; `Dialogue.turn` контракт не сломан; легаси `Dialogue` без SessionMeta; `--text` без изменений; старые 1347 тестов + 6 skipped не сломать.
- `pytest -q -o addopts=` → 0 failed (базово 1347 passed/6 skipped + новые; фактические числа в отчёт).
- `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → 9 passed, allowed=25; `capture_regression_baseline.py --check` → CHECK OK; baseline не перезаписан.
- `pyflakes griga scripts` — без новых ошибок (4 известных unused).
- `scripts/migrate_0_2.py --check` → CHECK OK; все `--check` 0.1 → OK.
- `pytest -q -o addopts= -m pg` — PASS или явный skip.
- SQL-сверка: Даша 18/6 (5 user, 1 session; 4 legacy + 2 user origin), «пользователь» 200/258, три профиля, NULL 0/0; временные пользователи/сессии очищены.
- `git status`/`git diff --stat`; 17 удалённых и личный txt не в индексе; main не тронут; коммитов/пуша нет.

**Отчёт:** `bug-reports/phase0-05/20-anton-report.md` — что сделано по P0–P3, файлы/изменения, фактические проверки, результат regression-гейта, ограничения; явно укажи «P4 не начат — ожидает подтверждения `.env` от пользователя». Не перезаписывай артефакты Стёпы `10/11/12/13` и `00/01`.

## Ограничения
- Не коммитить и не пушить; коммиты/пуш — только лид после приёмки Даши/команды пользователя.
- Не трогать `main`/`origin/main`, тег `v0.10.1`, 17 удалённых `bug-reports/*.md`, личный untracked txt в `docs/`; `.env` НЕ читать/не цитировать.
- Не удалять мёртвый код (0.9), не делать `answer_trace` (0.6), рефлексию/гештальты (0.7), trust (0.8), потоки/диск/гормоны/фоновый цикл (Phase 1–4), обучение синонимов/мультиязычность (Phase 2), `en`/`zh`-заглушки.
- Не писать construction-узлы в пользовательский граф/PostgreSQL; не менять данные Даши/пользователя.
- Не добавлять новые зависимости.
- Если понадобится уточнение по P4 — не делать его самовольно; зафиксировать в отчёте.

В финале верни кратко: что сделано (P0–P3), фактические числа pytest/регрессии/гейта/pg, изменённые/новые файлы, подтверждение что LLM-код ещё не удалён и P4 ждёт `.env`-подтверждения, открытые вопросы.