# Бриф тестировщику — Даша. Приёмка блока 0.6 «Трассировка причины (понимание «а»)»

**Роль:** Даша, тестировщик Griga AGI. Рабочая папка `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `4164919` = `origin/foundation`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.

**Правило пользователя:** работать только в своём графе/консоли — профиль «Даша» (`id=d4b6fc2d-940e-4c40-8d75-3eeb7717d608`), не смешивать с «пользователем»/чужими подграфами. Эталон на входе/выходе: **Даша 18 узлов / 6 рёбер** (5 `scope=user`, 1 `scope=session`; `origin`: 4 `legacy` + 2 `user`), **«пользователь» 200/258**, три профиля, NULL `scope/origin` 0/0, `construction_nodes=0`, `answer_trace_total=0`, `sessions_total=0`, `temp_users=0`, пул `0/16`. Все проверки записи/новых узлов/сессий/трасс — на `MemoryStorage`, pytest и временных пользователях Postgres с очисткой; в профиле Даши — только безопасное чтение/`/status`/`/history` без ходов. После проверок — SQL-сверка.

**Вход:**
- `bug-reports/phase0-06/00-source-plan-0.6.md`, `10-stepa-plan.md`, `11-0-6-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md` (ТС-01…ТС-12 — главный чек-лист)
- `bug-reports/phase0-06/20-anton-report.md`
- `bug-reports/phase0-05/` (формат предыдущей приёмки)
- код/тесты 0.6 на HEAD `4164919` + рабочие изменения 0.6.

## Задача
1. Написать формальные тест-кейсы в `bug-reports/phase0-06/21-dasha-scenarios.md` по всем ТС-01…ТС-12 из `13-dasha-requirements.md`.
2. Фактически прогнать все ТС (PowerShell `-Encoding utf8`, `.\.venv\Scripts\python.exe`, из корня `H:\GRISHA\griga-v01`):
   - `AnswerTraceBuilder`/`TraceClaim`/`AnswerTrace`/`claim_hash`: критерий `claims_total > 0 or has_unsupported`, граничные случаи, лимит `max_trace_claims=8` и приоритет unsupported/contradiction → активация ↓ → `claim_hash`, агрегаты, отсутствие текста;
   - `answer_trace`-узел: `NodeType.EVENT`, `kind="answer_trace"`, `service=True`, `scope="user"`, `origin="inferred"`, `owner_id/session_id/turn_id`, запись только из `Dialogue` после финализации, при `owner_id=None` не пишется; `answer_trace` в рабочей БД 0;
   - `service`-фильтр: трасса не всплывает в `Spreader`/`intents`/`working_memory`/`find_visible_node`; дублирующая проверка по `kind`; существующие тесты/регрессия не сломаны;
   - каскад/retention: удаление по `owner_id`/`session_id`, `graph_events`, `purge_answer_traces_for_user`, удаление трасс сессии после `Reflection.run`, `retention_days=7` + `purge_expired_answer_traces`;
   - объяснение без LLM: «Объясни, почему ты сказал X»/«Почему ты так сказал?», `explain_last_answer`, `/why`, читаемый текст (не JSON), рёбра → claims → epistemic/verdict, статусы `know/suppose/unknown`, без записи в граф;
   - `source` per-claim (`symbolic`/`llm`/`mixed`), исторический `source="llm"` только как метка; grep-белый список 0.5 сохранён;
   - полный pytest, регрессия 25 (baseline не перезаписан), `[pg]`, pyflakes, migrate `--check`, все `--check` 0.1, `test_0_3_no_direct`, SQL-сверка, git-гигиена.
   - Проверь наблюдение из `20`: в owner-контексте новый факт может уйти в `quarantine`; граничные сценарии `unknown`/`unsupported` и объяснения с `know`; проверь `delete_graph_events` (если нет `[pg]`-теста — зафиксируй как ограничение, не PASS для непроверенного).
3. Записать результаты в `bug-reports/phase0-06/22-dasha-report.md`: таблица `ТС | PASS/FAIL | факт | доказательство` + фрагменты. PASS только при полном воспроизводимом выполнении; частичное = FAIL; skip — непроверенное, не PASS. Дефекты — с шагами воспроизведения, ожидаемым/фактическим; сама не исправляй.
4. Для живых интерактивных проверок используй консоль Даши/её профиль; если консоли нет — зафиксируй и выполни через `chat --user "Даша"` (без ходов)/временного пользователя/`MemoryStorage`.

ОГРАНИЧЕНИЯ: не править `griga/`, `tests/`, `scripts/`, `docs/`, `config.toml`, `.env` не открывать/не цитировать; писать только `bug-reports/phase0-06/21-dasha-scenarios.md` и `22-dasha-report.md`; не создавать коммиты/теги/ветки; не стейджить; не трогать 17 удалённых `bug-reports/*.md`, личный txt в `docs/`, main/тег; не копировать сырые личные тексты из `logs/` — только пути/схема/счётчики/хэши; после проверок подтвердить неизменность графов и очистку временных записей.

В финале верни: итог по ТС (PASS/FAIL), найденные дефекты с шагами, фактические числа pytest/регрессии/pg/grep, статус отчётов и подтверждение неизменности графов.