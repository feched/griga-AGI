# Бриф разработчику — Антон. Блок 0.3 «Контракт метаданных сессии»

**Роль:** Антон, разработчик Griga AGI. Рабочая папка `H:\GRISHA\griga-v01`, ветка `foundation` (HEAD `9041c4e`).
**Вход:** `bug-reports/phase0-03/00-source-plan-0.3.md`, `10-stepa-plan.md` (главный приказ — прочитай первым), `12-acl-input.md`, `bug-reports/phase0-02/14-known-limitations.md`, `tests/test_m45_dialog_regression.py`, `tests/test_0_2_*.py`.

## Задача
Реализовать блок 0.3 строго по плану Стёпы: `SessionMeta`, `SessionBudget`, `Channel(StrEnum)`, `TimeProvider` (интерфейс + `SystemTimeProvider` + fake), `SessionRegistry` (PostgreSQL `sessions` + кэш, `register/touch/get/list/idle/close`), `ResourceManager` + `user_quotas` (`acquire`/`release`, атомарность), `[sessions]` в `config.toml` / `SessionConfig` в `griga/config.py`, прокидывание `SessionMeta` во все точки входа (CLI, agent, тесты; `Dialogue`, `KnowledgeGraph`, `Spreader`, парсер), ADR/вход, тесты.

**Области кода (уточнить по плану Стёпы):** новый пакет `griga/session/` (или по плану), `griga/config.py`, `config.toml`, `griga/storage/schema.sql`, `griga/storage/postgres.py` / `memory.py` (таблицы `sessions`, `user_quotas`), `griga/dialogue.py` (приём `session_meta`, `touch` в начале/конце `turn`, `ResourceManager`), `griga/interfaces/cli.py` (`Channel.CLI`, `SystemTimeProvider`), `griga/interfaces/agent.py` (`Channel.AGENT`), `griga/thinking/spreader.py`, `griga/perception/*`, тесты `tests/test_0_3_*.py`.

## Проверки
- `pytest -q -o addopts=` (до 0.3 — 1223 passed, 6 skipped) — зафиксировать фактические числа, новые тесты зелёные;
- `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → 9 passed; `capture_regression_baseline.py --check` → CHECK OK (`09b0c2a9…`), baseline не перезаписывать;
- `pyflakes griga scripts`; `--check` скриптов 0.1 (`map_llm_traces`, `triage_debt`, `collect_dead_code`, `capture_regression_baseline`);
- `scripts/migrate_0_2.py --check` → CHECK OK; `[pg]`-тесты / проверка новых таблиц `sessions`, `user_quotas` на PostgreSQL (миграция аддитивная, `ADD TABLE IF NOT EXISTS`);
- проверить, что подграф «Даша» = **14 узлов / 4 ребра**, все 4 ребра `scope=user`, граф «пользователь» (200/258) не затронут; `python -m griga users` — три профиля;
- проверить, что после прокидывания `SessionMeta` существующие вызовы `Dialogue` без него продолжают работать (обратная совместимость) и CLI/agent работают;
- `git diff` — список изменённых файлов; ничего не коммитить и не пушить (коммиты и пуш — лид после приёмки Даши).

## Ограничения
- Только `foundation`; `main` не трогать; не удалять мёртвый код/LLM; не делать потоки/диск/гормоны/Telegram-адаптер; не трогать логику `Dialogue` (только прокидывание `SessionMeta`, `touch`, получение разрешения); не писать ADR по ACL.
- Не делать `git add -A`/`.`, `git commit -a`, `git restore .`, `git stash`, `git clean`. 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не трогать/не стейджить; `.env` не читать.
- **Даша — только её граф** (`owner_id=d4b6fc2d-940e-4c40-8d75-3eeb7717d608`); её подграф не засорять тестовыми данными; тесты — `MemoryStorage`/временные пользователи.
- Отчёт: `bug-reports/phase0-03/20-anton-report.md` — изменённые/новые файлы, DDL, результаты проверок, план коммитов (`feat(0.3)`), ограничения, открытые вопросы.
