# Бриф разработчику — Антон. Блок 0.6 «Трассировка причины (понимание «а»)»

**Роль:** Антон, разработчик Griga AGI. Рабочая папка `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `4164919` = `origin/foundation` (`main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`). Коммит 0.5 уже выполнен; 0.6 начинается с него.

**Вход:** `bug-reports/phase0-06/00-source-plan-0.6.md`, `01-brief-stepa.md`, `10-stepa-plan.md`, `11-0-6-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`; артефакты 0.1–0.5; код на HEAD `4164919`.

## Задача
Реализовать блок 0.6 по плану Стёпы (P1–P4) и контракту `11-0-6-contract.md`, написать юнит-тесты и отчёт `bug-reports/phase0-06/20-anton-report.md`.

**Ключевые требования (детали — в контракте):**
- Новый пакет `griga/tracing/`: `marks.py` (`is_service_node`), `builder.py` (`AnswerTraceBuilder`, `TraceClaim`, `AnswerTrace`, `claim_hash`), `service.py` (`AnswerTraceWriter`/`purge_answer_traces`/`purge_answer_traces_for_user`/`purge_expired_answer_traces`), `explain.py` + `explain_templates.json`.
- `Dialogue._turn_body` после `_realize` (после Verifier) вызывает `_record_answer_trace`; `Generator`/realizer и `Verifier` не пишут. При `owner_id=None` узел `answer_trace` не пишется (только сессия/лог) — защита легаси/регрессии 25.
- Критерий значимого ответа: `claims_total > 0 or has_unsupported`; `small_talk`/`dialogue_meta`/`поздороваться`/пустые `CLARIFY` не трассируются; граничные случаи по контракту.
- Узел: `NodeType.EVENT`, `metadata["kind"]="answer_trace"`, `metadata["service"]=True`, `scope="user"`, `origin="inferred"`, `owner_id`, `session_id`, `turn_id`; текст не дублировать — только id/хеши; `claim_hash` не восстанавливает текст; per claim: `edge_ids`, `activation`, `verdict`, `source` (`symbolic`/`llm`/`mixed`), `sentence_index`, `claim_hash`; для LLM-claim без ребра — `edge_ids=[]`, `verdict="unsupported"`, `source="llm"`.
- `[tracing] max_trace_claims = 8`, `retention_days = 7` в `config.toml`/`Config`; агрегаты всегда (`claims_total`, `claims_supported`, `claims_unsupported`, `answer_source`, `turn_id`, `session_id`); при `claims_total ≤ N` — все подробно; иначе приоритет unsupported/contradicted/dropped/исторический `llm` → `activation` ↓ → `claim_hash` ↑; остальные только хэши.
- `service=True` + дублирующая проверка `kind in {"answer_trace","session_episode","reflection"}`: фильтрация в `Spreader` (seed/prior/`_edge_allowed`/`_deliver`/`working_memory`/`_notify_active`), `find_visible_node`/`intents`; не сломать существующие тесты.
- Каскад/retention: `purge_answer_traces` по `owner_id`/`session_id` + удаление `graph_events` (`storage.delete_graph_events`), хук `purge_answer_traces_for_user` (DEBT-015); `close_session` удаляет трассы сессии после `Reflection.run`; `retention_days=7`+автосвип; полный DEBT-015 — 0.9.
- Объяснение без LLM: шаблоны `explain_templates.json`; `Dialogue.explain_last_answer()`, фразы «Объясни, почему ты сказал X»/«Почему ты так сказал?» (до ingest/parse, без записи в граф), CLI `/why` (по контракту); новый интент не вводить (36/175 сохранить); объяснение читаемое, рёбра → claims → epistemic/verdict.
- `source="llm"` — только историческая метка; новых LLM-вызовов нет; не сломать grep-белый список 0.5.
- Новые тесты `tests/test_0_6_*.py` по контракту: builder/claims/service, запись узла/критерий/лимит/приоритет, service-фильтр/активация, каскад/retention, объяснение, отсутствие текста/claim_hash, легаси 18/6 и 200/258, 25 реплик, 1285 passed/0 skipped, `[pg]` 7 passed, pyflakes, migrate `--check`.

**Ограничения:** не коммитить/не пушить; не трогать `main`/`origin/main`, тег `v0.10.1`, 17 удалённых `bug-reports/*.md`, личный txt в `docs/`, `.env`; не удалять мёртвый код (0.9), не делать 0.7/0.8/0.9/LLM/`en`/`zh`/потоки/диск/гормоны; не менять графы Даши/пользователя в рабочей БД (тесты — `MemoryStorage`/временные пользователи); писать только код/тесты/конфиг и `bug-reports/phase0-06/20-anton-report.md` (артефакты Стёпы `10/11/12/13`, `00/01` не перезаписывать).

**Проверки (фактический вывод в отчёт):** полный `pytest -q -o addopts=` (базово 1285 passed/0 skipped + новые, 0 failed), регрессия 25 (`test_m45_dialog_regression.py` 9 passed + `test_0_5_realizer_regression.py`, `allowed=25`, `failed=0`, baseline `--check` OK, `09b0c2a9…`, baseline не перезаписывать), `pytest -q -o addopts= -m pg` (7 passed/skip), `pyflakes griga scripts` (4 известных), `migrate_0_2.py --check`, все `--check` 0.1, `test_0_3_no_direct`, grep-белый список 0.5, SQL-сверка Даша 18/6, «пользователь» 200/258, NULL 0/0, три профиля, `answer_trace` в БД 0, `sessions_total=0`, `temp_users=0`, пул 0/16; git status и отсутствие коммитов/пуша.

В финале верни: что сделано P1–P4, фактические числа pytest/регрессии/pg/grep/SQL, новые/изменённые файлы, открытые вопросы/отклонения, статус отчёта.