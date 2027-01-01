# Бриф разработчику — Антон. Блок 0.7 «Рефлексия v1 (гештальты)»

**Роль:** Антон, разработчик Griga AGI. Рабочая папка `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `b1059cf` = origin/foundation (0.6 закоммичен/запушен); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.

**Вход:** `bug-reports/phase0-07/00-source-plan-0.7.md`, `01-brief-stepa.md`, `10-stepa-plan.md` (20 ответов, P1–P5, DoD), `11-0-7-contract.md` (канонический контракт), `12-adr-input.md`, `13-dasha-requirements.md`; артефакты 0.1–0.6; код на HEAD `b1059cf`.

## Задача
Реализовать **P1–P4 (и P5 CLI, если по контракту; урезаемо при затягивании)** блока 0.7, тесты `tests/test_0_7_*.py`, отчёт `bug-reports/phase0-07/20-anton-report.md`.

Ключевое (детали — в плане/контракте):
- **Гештальты:** `NodeType.EVENT` + `kind="gestalt"`, `scope="user"`, `owner_id`, `origin="inferred"`, `service=False` (обычный узел; не service); пишутся только при `owner_id is not None`; metadata `griga.gestalt.v1` без текста/лемм/имён; открытие по `AnswerTrace` (unsupported/contradicted/unverified/dropped) и `conflict_triple` M51; закрытие по `supported/soft` с тем же `dedup_key`/подтверждению ребра M51; `max_open_gestalts`; `itch_score` вычисляемый (tension/occurrences/age, веса `[reflection]`), влияет только на сортировку/триггеры, не на `Spreader`; `service`-фильтр 0.6 и `marks.py` не меняются.
- **«Гриша решает»:** простое правило `decide_priority`/`should_act`/`should_run_dream` с порогом, не мышление Phase 3; не таймер.
- **Фон:** `SessionMeta.is_idle_at`/`SessionRegistry.idle`, `[sessions] idle_threshold_seconds`; только явный вызов `maybe_background_reflection`/`BackgroundTrigger.check`, без потока/цикла/таймера; решение за Гришей.
- **Сон-реплей:** `DreamReplay` читает `answer_trace` до purge в `close_session`, меняет веса/статусы без LLM, идемпотентен, исключает рёбра M51; событие `dream_replay` (`service=True`); не дублировать M51.
- **Двухфазность:** `MomentReflection.observe` (Phase A) в `Dialogue._turn_body` после `_record_answer_trace`; пост-сессия — M51 → 0.7-сверка/сон до purge; `Dialogue.turn`/`TurnResult` и контракт 0.4–0.6 не менять; легаси — no-op.
- **Частная vs общая и агрегаты:** частная — владельческий граф/ACL, пишет `user`; общая — чистая `GeneralReflection.run(AggregateSnapshot)` только по глобальным бакетам `reflection_aggregate` (`scope="global"`, `owner_id=None`, `service=True`), без `user:{id}`, UUID, имён, текста; запись `global` через системный безвладельческий контекст; ACL/карантин не сломать.
- **Retention:** `retention_days=7` и purge в `close_session` сохраняются; 0.7 читает трассы до purge; автосвип не включается; межсессионный носитель — гештальты.
- **Конфиг `[reflection]`:** пороги/лимиты из контракта (`max_open_gestalts`, веса зудa, пороги решений, `dream`, `aggregates` и т.д.); валидация, дефолты, старые конфиги работают.
- **Тесты 0.7:** гештальты (открыт/закрыт/зуд/приоритет/закрытие по выполнении), триггеры гештальт/фон/сон, не таймер, двухфазность, чтение answer_trace до purge, частная/общая (общая не читает user:{id}), агрегаты, retention, service-фильтр 0.6 не сломан, `Dialogue.turn` контракт, легаси; `[pg]` где применимо.

## Проверки (фактический вывод в отчёт)
- `pytest -q -o addopts=` → 0 failed; базово 1333 passed / 0 skipped + новые (фактические числа).
- Регрессия 25: `test_m45_dialog_regression.py` 9 passed + `test_0_5_realizer_regression.py`; `allowed=25`, `failed=0`; `capture_regression_baseline.py --check` → `CHECK OK` (`09b0c2a9…`); baseline не перезаписывать.
- `pytest -q -o addopts= -m pg` (7 passed/skip); `pyflakes griga scripts` (4 известных); `migrate_0_2.py --check` OK; все `--check` 0.1 OK; `test_0_3_no_direct`; grep-белый список LLM 0.5; `test_0_5_*`/`test_0_6_*` живы.
- SQL: Даша 18/6, «пользователь» 200/258, NULL 0/0, три профиля, construction/answer_trace/gestalt в рабочей БД 0, sessions_total=0, temp_users=0, пул 0/16; тесты на MemoryStorage/временных пользователях.
- Git: HEAD `b1059cf` = origin/foundation; main = `985463a`; 17 удалённых и личный txt не в индексе; коммитов/пуша нет.

## Ограничения
- Не коммитить/не пушить; не трогать `main`/тег/17 удалённых/личный txt/`.env`; не править `docs/`; не делать Phase 2/3, trust/0.8, хвосты/0.9, LLM/en/zh/потоки/диск/гормоны; не менять графы Даши/пользователя в рабочей БД.
- Писать код/тесты/конфиг и `bug-reports/phase0-07/20-anton-report.md`; артефакты Стёпы `10/11/12/13`, `00/01` не перезаписывать.
- При противоречии/невозможности — зафиксировать в отчёте и предложить решение в рамках контракта.

Верни кратко: что сделано P1–P4/P5, фактические числа pytest/регрессии/pg/SQL, новые/изменённые файлы, отклонения/открытые вопросы, статус отчёта.