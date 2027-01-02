# Changelog

Формат — [Keep a Changelog](https://keepachangelog.com/ru/1.1.0/),
версии — [SemVer](https://semver.org/lang/ru/).

> **Историческая пометка (02.01.2027):** записи версий **≤ 0.10.1** относятся
> к историческому этапу, когда в проекте использовалась локальная LLM как
> стилист (Ollama, Saiga, Qwen, `[llm]`, `--llm-stylist`, арбитр
> symbolic vs LLM). В блоке 0.5 Phase 0 LLM полностью удалена; актуальный
> режим — символический realizer без LLM (`[generator] backend = "realizer"`),
> только русский MVP. Старые записи сохранены как история и не описывают
> текущий код.

## [Phase 0] - 02.01.2027

Версия пакета остаётся `0.10.1`; новый релиз не присвоен. Ниже — фактические
итоги Phase 0 (блоки 0.1–0.9) и pre-Phase 1 (пункты 2/4/5). Ветка
`foundation`: HEAD `6a25a01` = `origin/foundation`; `main`/`origin/main` =
`985463a`; тег `v0.10.1` → `518569c` (не тронуты).

### Phase 0, блок 0.1 — инвентаризация и заморозка (29.12.2026)

- **Добавлено/зафиксировано:** заморозка на теге `v0.10.1` (`518569c`);
  карта LLM-следов `bug-reports/phase0-01/12-llm-traces.*` (1661 совпадение
  в 271 файле); триаж DEBT `13-debt-triage.*` (130 уникальных ID, решение
  `93/11/7/6/5/3/3/2`); baseline регрессии 25 реплик
  `14-regression-baseline.*` (`json_sha256=09b0c2a9…`); инвентаризация
  мёртвого кода `15-dead-code.*` (90 записей: 27 candidate /
  61 excluded_dynamic / 2 needs_manual); `16-self-model-note.md`.
- **Итог:** блок принят (ТС-01…ТС-07 PASS); на этапе 1171 passed / 6 skipped;
  baseline `--check` OK; ничего не удалялось.

### Phase 0, блок 0.2 — разграничение и достройка (29.12.2026)

- **Добавлено:** колонки `scope`/`origin` (CHECK) на `nodes`/`edges`;
  ACL-01…ACL-12, `ScopeViolationError`, карантин, слои
  `global/user/session/self/quarantine`, `EdgeService` (канон+зеркало,
  `promote`/`unpromote`, анонимизация, аудит); self-путь
  (`SelfFactsProvider`, `include_self`); `[trust]`/`[promotion]`;
  `scripts/migrate_0_2.py` (`--backup/--dry-run/--apply/--check`);
  CLI `promote`/`unpromote`.
- **Итог:** 51 новый тест; блок принят (ТС-01…ТС-10 PASS); D-01…D-03
  закрыты, D-04/D-05 зафиксированы (D-05 закрыт в 0.9); ADR-052 —
  `docs/adr/0052-scope-origin-acl.md` (создан 02.01.2027).

### Phase 0, блок 0.3 — контракт метаданных сессии (30.12.2026)

- **Добавлено:** пакет `griga/session/`: `Channel`, `SessionBudget`,
  `SessionMeta` (`is_idle`), `TimeProvider`/`SystemTimeProvider`/
  `FakeTimeProvider`, `SessionRegistry`, `ResourceManager`
  (`acquire/release`, `QuotaExceededError`); таблицы `sessions`,
  `user_quotas`, `resource_pool`; `SessionConfig`/`[sessions]`; запрет
  прямых часов в `parser.py`/`timeutil.py`/`episode.py`
  (`tests/test_0_3_no_direct.py`).
- **Итог:** 58 новых тестов; на этапе 1281 passed / 6 skipped; блок принят
  (ТС-01…ТС-10 PASS после фиксов Д-1/Д-2); Даша 18/6; ADR-053 —
  `docs/adr/0053-session-metadata.md` (создан 02.01.2027).

### Phase 0, блок 0.4 — тело v0: CLI, время, логи, среда (30.12.2026)

- **Добавлено:** `griga/session/relative_time.py` (`resolve_relative`,
  `describe_relative`, `format_moment`, `RelativeTimeResolver`);
  `StructuredLogger`/`SessionLogger` (JSONL schema `griga.trace.v1`,
  `dt_ms`, приватность `include_text=false`); `griga/environment/`
  (`Environment`, `BackgroundLoop`, `ManualEnvironment`,
  `NoopBackgroundLoop` — заглушки без потоков/таймеров); `griga/body/`
  (`Body`, `BodyStub` — фасад над `ResourceManager`); `chat
  --resume/--session`, команды `/status`, `/history`, `/sessions`,
  `/graph`, `/help`, `/exit`; live-визуализация D3 (`owner_id=live`,
  подсветка рабочей памяти); заполнение `scope`/`origin` на всех путях
  создания; `[visualization] max_nodes=500`, `[logging]`.
- **Итог:** 65 новых тестов; блок принят (ТС-01…ТС-11 PASS); ADR-054 —
  `docs/adr/0054-body-v0.md` (создан 02.01.2027).

### Phase 0, блок 0.5 — realizer v0 без LLM (31.12.2026)

- **Добавлено:** `ResponsePlan`/`PlanClaim`/`EpistemicStatus` (`griga/speech/plan.py`),
  `Realizer` (`griga/speech/realizer.py`), системный in-memory граф `construction`-узлов
  (`griga/speech/construction_nodes.py`), `[generator] backend = "realizer"`, `[epistemic]`,
  `TurnResult.plan`/`TurnSnapshot.plan`, логи `RESPONSE_PLAN`/`REALIZER_FALLBACK`;
  регрессия 25 с realizer'ом — `allowed=25`, `failed=0`, `response_sha256` 25/25 = baseline.
- **Удалено:** `griga/speech/stylist.py`, `LLMConfig`/`[llm]`, `--llm-stylist`, переходный
  `--generator`, LLM-ветки `Dialogue`/`logger`/`cli`/`agent`, `requests` из `requirements.txt`,
  `en`-ветки `relative_time.py`, LLM-специализированные тесты; закрыты `DEBT-326/327/329`.
- **Итог:** блок принят (ТС-01…ТС-12 PASS, ТС-10 после DEF-05-01);
  `test_0_5_no_llm/russian_only/construction_nodes` — 6/5/7 = 18 passed;
  на этапе 1285 passed / 0 failed / 0 skipped; 175 конструкций / 36 интентов;
  ADR-055 — `docs/adr/0055-realizer-no-llm.md` (создан 02.01.2027).

### Phase 0, блок 0.6 — трассировка ответа и объяснение (31.12.2026)

- **Добавлено:** `griga/tracing/` (`builder.py`, `marks.py`, `service.py`,
  `explain.py`, `explain_templates.json`); `AnswerTrace`/`TraceClaim`
  (`griga.answer_trace.v1`); узел `answer_trace` (`NodeType.EVENT`,
  `kind="answer_trace"`, `service=True`, `scope="user"`,
  `origin="inferred"`); `service`-фильтр в `Spreader`/`find_visible_node`/
  интентах; критерий значимого ответа и лимит `[tracing]
  max_trace_claims=8`; объяснение без LLM: `Dialogue.explain_last_answer()`,
  фраза «объясни, почему ты сказал…», `/why` в `chat`; `[tracing]
  enabled/retention_days=7`; `purge_answer_traces` в `close_session` после
  рефлексии; `purge_expired_answer_traces`.
- **Итог:** 48 новых тестов; на этапе 1333 passed / 0 failed / 0 skipped;
  блок принят (12/12 PASS); ADR-056 — `docs/adr/0056-answer-trace.md`
  (создан 02.01.2027).

### Phase 0, блок 0.7 — рефлексия v1 (01.01.2027)

- **Добавлено:** `griga/reflection/` (`models.py`, `gestalt.py`,
  `moment.py`, `dream.py`, `background.py`, `aggregates.py`);
  гештальты (`kind="gestalt"`, `scope="user"`, `origin="inferred"`),
  `itch_score` и приоритет; `MomentReflection.observe` в ходе;
  `BackgroundTrigger.check`/`Dialogue.maybe_background_reflection` по
  `is_idle` только явным вызовом (без потоков/таймеров); сон-реплей
  `DreamReplay` по `answer_trace` до purge (`kind="dream_replay"`,
  `service=True`, идемпотентно по `owner_id`/`session_id`); частная и общая
  рефлексия (`AggregateStore`, `GeneralReflection`, глобальные
  `kind="reflection_aggregate"`/`general_reflection`, `service=True`);
  двухфазность; `[reflection]`; purge 0.6 и retention не менялись.
- **Итог:** 74 новых теста; на этапе 1407 passed / 0 failed / 0 skipped;
  блок принят (15/15 PASS после фикса ТС-02 п.5); ADR-057 —
  `docs/adr/0057-reflection-v1.md` (создан 02.01.2027).

### Phase 0, блок 0.8 — доверие-минимум (01.01.2027)

- **Добавлено:** `griga/graph/trust.py` (`TrustManager`, `TrustChange`,
  `PromotionDecision`), `edges.metadata["trust"]` (число 0…1), таблица
  `trust_sources` (`source_key`, `trust`, `confirmation_count`,
  `conflict_count`, `updated_at`) — 8-я таблица; начальные значения
  `[trust]`: `system=1.0`, `user=0.5`, `legacy=0.5`, `promoted=0.8`,
  `inferred=0.5`; формулы `base=min(1, distinct_owner_weight*distinct_owners)`,
  конфликт — умножение `*conflict_penalty` идемпотентно, подтверждение —
  только новый валидный `owner_id`; согласие tri-state (`consent`) и
  промоушен (`trust>=0.7`, `min_distinct_owners>=2`, без конфликта/
  ретракции); `promote` → trust 0.8, `unpromote` → 0.5; аудит
  `trust_change`; `scripts/migrate_0_8.py` (`--backup/--dry-run/--apply/
  --check`); `trust ≠ weight`.
- **Итог:** 59 новых тестов; блок принят (14/14 PASS); baseline
  `09b0c2a9…` не перезаписан; ADR-058 —
  `docs/adr/0058-trust-minimum.md` (создан 02.01.2027).

### Phase 0, блок 0.9 — хвосты и закрытие Phase 0 (01.01.2027)

- **Добавлено/исправлено:** мёртвый код (27 candidate разобраны: 25
  удалено + 2 устарели; `working_ttl_turns` удалён, `xpos` оставлен;
  `pyflakes griga scripts = 0`); `griga/memory/retention.py` +
  `scripts/delete_user.py` (DEBT-015, полный каскад, dry-run по
  умолчанию, идемпотентно, Postgres в одной транзакции); ACL по умолчанию
  (D-05: `enforce_acl=True`, `system_context`; 276 вызовов в `tests/`);
  `scripts/sweep_retention.py` (явный свип, автосвипа нет);
  приватность create-аудита (whitelist/`metadata_sha256`/`redacted`);
  `ResourceManager.reconcile` + `scripts/reconcile_slots.py` (DEBT-101);
  `DEBT-014/107/110/111`; декларативный парсер: `NodeType.PATTERN`,
  `griga/perception/parser_patterns.json` (202 паттерна: lexicon 139,
  regex 43, ontology 15, frame 5; 76 `lexicon.runtime_*`; все `ru`),
  `pattern_nodes.py`/`pattern_bank.py`/`pattern_engine.py`, pattern-узлы
  только в системном in-memory графе, `parser.py`/`deep_parser.py` без
  кириллических литералов и `re.compile` (строгий AST-тест, DEBT-328);
  `scripts/check_all.py`, `.github/workflows/ci.yml`,
  `requirements-dev.txt` (`pyflakes==4.0.3`); `docs/DEBT.md` по триажу
  0.1 (130 ID, 83 closed), точечная синхронизация `docs/ARCHITECTURE.md`
  §2.4/§10/§11, `docs/README.md`, `docs/adr/README.md`.
- **Итог:** 52 новых теста (9 файлов `tests/test_0_9_*.py`);
  **1518 passed / 0 failed / 0 skipped**; `-m pg` — 7 passed / 0 skipped
  на тестовой БД; регрессия 25 — 12 passed, `allowed=25`, `failed=0`,
  baseline `09b0c2a9…` не перезаписан; блок принят (18/18 PASS, FAIL 0);
  **Phase 0 (0.1–0.9) закрыта**; коммит `a9ff409`; ADR-059 —
  `docs/adr/0059-phase0-tail-cleanup.md` (создан 02.01.2027).
  Тексты ADR 0.2–0.8 и живые доки на момент коммита 0.9 ещё не были
  созданы/обновлены (зона пользователя).

### Pre-Phase 1 — чистки 2/4/5 (02.01.2027)

- **П. 2 — CLI `/reflect`:** `griga/interfaces/reflect_cli.py`
  (`handle_reflect_command`, `REFLECT_SUBCOMMANDS`), `/reflect` и строка
  `/help` в `griga/interfaces/cli.py` и `griga/interfaces/agent.py`,
  подкоманды `sleep|background|aggregate|general`; `sleep` и `aggregate`
  защищены от повтора в сессии, легаси/`enabled=false` — no-op; вывод
  только счётчики/коды/короткие id; 11 тестов
  (`tests/test_pre1_reflect_cli.py`); top-level
  `python -m griga reflect --session` (M51) не изменён.
- **П. 4 — TZ-фикс:** только `tests/test_m13_events.py` и
  `tests/test_m16_context.py` переведены на фиксированные aware-UTC часы
  (`FIXED_NOW`); продакшн и `scripts/check_all.py` не менялись; 3 теста
  зелёные при UTC, Europe/Moscow, Pacific/Kiritimati, America/Adak.
- **П. 5 — `[pg]`-тест `delete_graph_events`:** новый
  `tests/test_pre1_pg_delete_events.py`; только
  `GRIGA_TEST_DATABASE_URL`, без fallback на рабочую БД и без
  `truncate_all`; уборка своих строк по `source`/временным пользователям.
- **Итог:** **1530 passed / 0 failed / 0 skipped** (база 1518 + 12 новых:
  11 + 1); `pytest -m pg` — **8 passed, 1522 deselected, 0 skipped**;
  регрессия 25 — 12 passed; `capture_regression_baseline.py --check` →
  `CHECK OK`, `total=25 allowed=25 failed=0`,
  `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`;
  три baseline-файла SHA совпали и не перезаписаны; `scripts/check_all.py`
  — `ИТОГ: OK` (в т.ч. `TZ=Europe/Moscow`); `pyflakes griga scripts = 0`;
  `migrate_0_2/0_8 --check` — `CHECK OK`; рабочая БД не менялась
  (`core_sha256=f4c2e980…`; 8 таблиц; Даша 18/6; «пользователь» 203/258 с
  оговоркой о pre-existing сессии `d9bc30c6…`; `trust_sources=8`); коммит
  `6a25a01` = `origin/foundation`; `main`/`origin/main` = `985463a`, тег
  `v0.10.1` → `518569c` не тронуты. Живые доки обновлены 02.01.2027;
  ADR-052…059 созданы 02.01.2027.

## [0.10.1] — 2026-12-27

### Исправлено

- **Dialogue P0 — чистый граф и быстрый ход (BUG-012/013/014/015/020):**
  - **BUG-014:** `related_to` больше не catch-all — онтология типовых глагольно-предложных
    связей (`ходить_в`, `приехать_в`, `бывать_в`, `жить_в`, `работать_в`, `любить`, `иметь`)
    в `metadata["kind"]`; нераспознанные связи остаются `RELATED_TO` с `metadata["weak"] = True`
    и исключаются из контекста LLM. Перечисление `RelationType` не менялось.
  - **BUG-015:** негация роли пользователя («я не доказал, что я создатель») переводит
    активное role/identity-ребро `пользователь — роль` в `status=retracted` (вес не тронут);
    имя/место/weak-рёбра не затрагиваются.
  - **BUG-020:** «Создатель» не подставляется в приветствие без подтверждённого ребра:
    роль из ребра «имя»/роли используется только при `status=confirmed`, иначе `greet_hello`
    «Привет! Я Гриша. Что расскажешь?».
  - **BUG-012:** `_llm_context` ограничен 8 фактами (`_LLM_CONTEXT_MAX_FACTS`), weak и
    retracted исключаются всегда; `LLMConfig.timeout` и `config.toml` снижены с 60 с до 20 с;
    `narrative_start` добавлен в `SYMBOLIC_FIRST` и не вызывает LLM.
  - **BUG-013:** проверено интеграционным сценарием ходов 1–4 — «ты ведь магазин продуктов»
    не проходит, факта «пользователь — магазин» в контексте нет.

## [0.10.0] — 2026-12-25

### Добавлено

- **M51 — Reflection v0 (ADR-051):** пост-сессионный пересмотр весов и
  статусов существующих рёбер графа без LLM и без списков тем/слов;
  новые типы узлов не вводятся (создаются только `inferred`-рёбра
  `is_a`).
  - **Журнал эпизода (`griga/learning/episode.py`):**
    `TurnRecord`, `SessionEpisode`, `EpisodeJournal`;
    `is_session_end_text` («пока», «спать», «до встречи», «до
    свидания», «выход», `exit`, `quit`, `/end`, `/close`, `/exit`,
    `/quit`). Эпизод хранится как `NodeType.EVENT` с
    `kind="session_episode"` и пишется при закрытии сессии;
    `load_episode`/`load_latest_episode` восстанавливают его из графа.
  - **Рефлексия (`griga/learning/reflection.py`):**
    `Reflection(kg, *, repeat_boost=1.10, conflict_penalty=0.95,
    reaction_penalty=0.90, max_is_a_depth=2).run(episode) ->
    ReflectionReport`; `ReflectionEdgeChange`. Пять операций:
    `repeat` (≥2 ходов → вес ×1.10, `asserted → confirmed`),
    `conflict_triple` (тот же слот с другим объектом →
    `validation="conflict"` и вес ×0.95 у обоих; аксиомы
    азбуки/самомодели исключены), `conflict_slot` (функциональный слот
    идентичности: старое `stale`, новое `asserted` по хронологии
    эпизода), `reaction` (негативный маркер парсера в следующей
    реплике → рёбра хода с источником `SELF` ×0.90), `is_a_closure`
    (двустороннее замыкание активных `is_a` вокруг новых рёбер до
    глубины 2, `inferred=True`, вес `min` пути). Слот —
    `relation_type` + `metadata["label"]` для `related_to`.
  - **Аудит и идемпотентность:** узел `NodeType.EVENT` с
    `kind="reflection"` хранит `episode_id`, `session_id`,
    `operations`, `modified_edge_ids`, `created_edge_ids`, `timestamp`,
    `changes`; повторный `run(episode)` возвращает восстановленный
    отчёт без повторных изменений.
  - **Статус `stale`:** `STATUS_STALE = "stale"` в `griga/graph/edge.py`
    (неактивный статус, `is_negated == True`, вес `MIN_WEIGHT`);
    публичная обёртка `KnowledgeGraph.is_user_identity_edge(edge)`.
  - **Диалог и следующий ход:** `Dialogue` ведёт `EpisodeJournal`,
    пишет `TurnRecord` в `turn`/`_turn_learning`, закрывает сессию по
    «пока»/«спать»/команде или явным `close_session()`; `TurnResult`
    расширен полем `reflection`. Следующая сессия одноразово поднимает
    концы активных изменённых/созданных рёбер (`reflection_seed_nodes`)
    в `Spreader.step` и добавляет их в `_llm_context`; `stale`-рёбра
    сидов не дают.
  - **CLI и agent:** `python -m griga reflect --session <id>` печатает
    `ReflectionReport` (коды возврата 0/1/2); `chat`/`--text` и agent
    CLI закрывают сессию при выходе, печатают `Сессия: <id>` и итог
    рефлексии.
  - **Тесты:** `tests/learning/test_reflection.py` (10 unit) и
    `tests/integration/test_reflection_flow.py` (3 integration).
  - **Документация:** ADR-051, `docs/reports/REFLECTION_V0_REPORT.md`.

### Изменено

- `griga.__version__` → `0.10.0`; README/ROADMAP/Home/USAGE и индекс
  ADR актуализированы под v0.10.0.

### Гейты v0.10.0

- `pytest`: 1040 passed, 6 skipped, 0 failed (1046 тестов = 1033
  базовых + 13 новых M51; 6 локальных replay-тестов M46/M47.2/M48
  пропущены из-за отсутствующих логов).
- `run_eval`: 20/20; `run_multi_turn`: 64/64 ходов (5/5 сценариев),
  инварианты графа 2/2.

## [0.9.1] — 2026-12-24

### Исправлено

- **M50.1 — роутер: длинная эмоциональная реплика остаётся диалогом:**
  `Dialogue._is_learning_text` проверяет явный запрос диалога
  (`_DIALOGUE_REQUEST_RE`: «поговори со мной», «поболтаем»,
  «обсудим», «выслушай», «поддержи меня», «мне плохо/грустно/тяжело/
  обидно/больно/страшно», «я чувствую», «я думаю», «мне кажется»,
  «что ты думаешь», «расскажи о себе») и эмоцию (`_emotion_markers`
  парсера + `_EMOTIONAL_WORDS_RE`: «люблю», «ненавижу», «плакать»,
  «обидно», «больно», «бесит», «противоречивые чувства» и др.) **до**
  порога длины. Длинная эмоциональная реплика («поговори со мной,
  я очень люблю группу слот…») остаётся диалогом и не уходит в
  ingest; длинный фактический текст без этих маркеров по-прежнему
  ingest. В trace диалогового пути добавлен `TURN_MODE: dialogue`
  (ingest уже писал `TURN_MODE: ingest`).
- **Тесты:** новый `tests/test_m50_1_turn_router.py` (26 тестов):
  монолог, «поговори со мной», анекдот, явные маркеры, эмоции,
  длинный факт → ingest, короткие реплики, trace `TURN_MODE`.
- **Гейты v0.9.1:** `pytest` — 995 passed, 6 skipped, 0 failed
  (1001 тест = 975 базовых + 26 новых; 6 локальных replay-тестов
  M46/M47.2/M48 пропущены через `skipif`, потому что игнорируемые git
  логи `logs/session_2026-12-14/16/17*` отсутствуют в рабочей копии);
  `pytest -k "hallucination"` — 13 passed; `run_eval` — 20/20;
  `run_multi_turn` — 64/64 (инварианты графа 2/2); replay 2026-12-19 —
  маршрутизация без регрессий: прежний ingest-ход 12 (`AGE_INGEST`)
  остаётся ingest, остальные ходы — диалог (полный исходный лог в
  рабочей копии отсутствует).

## [0.9.0] — 2026-12-23

### Добавлено

- **M50 — контекст и остаточная активация (ADR-050):**
  - **M50.1:** `ActivationConfig` и `config.toml` получили
    `lingering_decay = 0.5`, `lingering_threshold = 0.02`,
    `lingering_max_depth = 8` (валидация диапазонов в `load_config`).
    `Spreader.step(...)` считает один ход с остаточной активацией:
    `prior_state` затухает, свежие узлы реплики добавляются с `clamp`
    и только они запускают волну, узлы ниже порога вытесняются;
    состояние и память доступны как `last_activation`/`last_memory`.
    `Dialogue.activation_state` хранит состояние между ходами.
  - **M50.2:** взвешенная волна по `edge.weight` с порогом
    (`lingering_threshold`) и предохранителем
    `lingering_max_depth`; `RelationType.INCLUDES` («включает») и
    `RelationType.EXCLUDES` («исключает»); секция `context` в
    `data/azbuka.json` (ЕГЭ включает профильную математику и базу,
    исключает высшую; всего фактов азбуки 100, 3 контекстных ребра с
    метаданными `azbuka`/`label`/`context_relation`). `Spreader`
    пропускает из азбуки только `INCLUDES`, `EXCLUDES` не
    распространяется никогда. Парсер строит типизированные факты
    контекстных глаголов без лишних `has_property`; конструкции
    `ack_includes`/`ack_excludes`.
  - **M50.3:** `TurnSnapshot` и `Dialogue.session_history` (снимки
    каждого содержательного хода, включая ingest: активные узлы top-k,
    активация, символический и финальный ответы). «Все те же» /
    «Всё те же» / «Те же» (`restore_context`) возвращают последний
    не-restore снимок: ответ, активные узлы и активацию, без вызова
    стилиста; `_restore_activation` клампит уровни и даёт fallback для
    активных узлов без уровня.
  - **M50.4:** персональный подграф активного события/действия:
    `ANSWER_PERSONAL_SUBGRAPH` / `answer_personal_subgraph` для
    «Кто?» / «Какие?» / «Кто такие?» / «Кто сдает ЕГЭ?»;
    `personal_subgraph_targets` и `is_human_node` учитывают активные
    видимые рёбра области `user`/`session`/`shared`, пропускают
    азбуку, self-model, отрицания и общие типы («человек», «люди»,
    «пользователь», «Гриша»); сортировка по вкладу и top-5.
    `SCOPE_SHARED = "shared"` — заготовка (`DEBT-331`); `Spreader` и
    подграф фильтруют `scope=user` по `user_id`/`owner_id` и
    `scope=session` по `session_id`. `topic_node` не подставляет
    отсутствующий явный концепт, поэтому уточнение события M25 после
    остаточной памяти сохранено.
  - **M50.5:** хук `Spreader.on_activate(node, context)` (no-op по
    умолчанию); в контексте `node_id`, `turn_index`, `activation`,
    `source` (`fresh`/`lingering`/`spread`), `user_id`, `session_id`,
    пользовательские поля; хук не меняет активацию.
  - Тесты: 7 файлов `tests/test_m50_activation.py`,
    `tests/test_m50_weighted_spread.py`,
    `tests/test_m50_context_edges.py`, `tests/test_m50_history.py`,
    `tests/test_m50_personal_subgraph.py`,
    `tests/test_m50_shared_scope.py`, `tests/test_m50_dialog_regression.py`
    (90 тестов).
  - Ограничение: полная логика общего доступа и выводы/транзитивность
    вынесены в M51 «выводы» (`DEBT-331`); associative memory/Hebb/
    co-occurrence/контекстные подузлы в M50 не входят.
- Гейты v0.9.0: `pytest` — 975 passed, 0 failed, 0 skipped;
  `pytest -k "hallucination"` — 13 passed; `run_eval` — 20/20;
  `run_multi_turn` — 64/64 (инварианты графа 2/2); replay 2026-12-19 —
  без новых регрессий и BAD-строк, прежний LLM-блок один (ход 15,
  `DEBT-330`).

### Исправлено

- **M47.3, пропуск в `agent` CLI:** `griga/interfaces/agent.py` создаёт
  `Dialogue` через `_new_dialogue` с явным `session_id=uuid4().hex` (как
  `chat` в CLI), поэтому asserted-идентичность («я саша») не протекает
  между запусками `agent` и после `/user`. Регрессия —
  `test_agent_cli_dialogues_are_isolated_sessions` в
  `tests/test_m47_3_session.py`.

### Документация

- `docs/adr/0050-context-and-lingering-activation.md` — ADR-050 принят
  (accepted); обновлены `docs/adr/README.md`, `docs/Home.md`.
- `docs/ROADMAP.md`: M50 «контекст и остаточная активация» закрыта в
  v0.9.0; M51 «выводы» запланирована следующей; убрана прежняя
  формулировка M50 «ассоциативная память».
- `docs/DEBT.md`: ревизия v0.9.0, заведён `DEBT-331` (`scope=shared` —
  заготовка, полный общий доступ в M51); `DEBT-330` остаётся open.
- `README.md`: версия v0.9.0, описание M50 и 975 тестов.

## [0.8.0] — 2026-12-22

### Добавлено

- **M49 — мультиязычность профиля и сессии (v0.8.0):**
  - `griga/speech/language.py`: `SUPPORTED_LANGUAGES = ("ru", "en", "zh")`,
    `normalize_language` (регистр, `en-US`/`zh_CN`, человеческие названия),
    `coerce_language` для старых/битых профилей.
  - `UserDirectory.ensure(..., language=...)` и
    `UserDirectory.set_language(user_or_name, code)`: язык хранится в
    `metadata["language"]` профиля, остальные метаданные сохраняются;
    `_as_user` мягко нормализует значение.
  - CLI: команда `griga language ru|en|zh --user <имя>` и флаг
    `--language` для `chat` (обновляет профиль), в `griga users`
    показывается язык; agent: флаг `--language`, команда `/language [код]`,
    язык в баннере и `/status`. Ошибки кода языка завершаются кодом 2.
  - `Dialogue.language` стал свойством: смена языка сразу обновляет
    `Verifier.language`; `Dialogue(language="en-US")` нормализует код.
  - Арбитр M47.5 в не-русской сессии предпочитает разрешённый LLM-ответ
    на языке сессии русскоязычному symbolic (`ARBITER.reason="language"`),
    даже для интентов из `SYMBOLIC_FIRST`. Русские сессии не затронуты.
  - Тесты: `tests/test_m49_language_profile.py` (25 тестов).
  - Ограничение: UDPipe-модель, парсер и символические шаблоны остаются
    русскоязычными (`DEBT-328` — partial); `en`/`zh` работают через язык
    профиля, Верификатор, промпт/retry стилиста и разрешённый LLM-ответ.
- Гейты v0.8.0: `pytest` — 884 passed, 0 failed, 0 skipped;
  `pytest -k "hallucination"` — 13 passed; `run_eval` — 20/20;
  `run_multi_turn` — 64/64 (инварианты графа 2/2); replay 2026-12-19 —
  целевые фиксы подтверждены, BAD-строки отсутствуют, прежний LLM-блок
  один (ход 15).

### Изменено

- `docs/DEBT.md` (ревизия v0.7.1): сверены открытые долги с кодом после
  M47.4–M47.5; уточнены частично закрытые `DEBT-003`, `DEBT-006`,
  `DEBT-007`, `DEBT-103`, `DEBT-113`, `DEBT-205`; заведены `DEBT-326`
  (уровень предложения и эвристика чисел), `DEBT-327` (`fact_coverage`
  и эмоциональный tie-break), `DEBT-328` (язык профиля/парсер/символика
  для M49), `DEBT-329` (`unsupported` в мягких режимах).

## [0.7.1] — 2026-12-22

### Добавлено

- **M47.4 — claim-level Верификатор (ADR-047 §6):**
  - `ClaimVerdict` и поля `VerificationResult`: `claims`, `text`,
    `dropped_sentences`, `partial`; вердикты
    `supported | contradicted | unsupported | stale | soft`.
    Claim'ы группируются по предложениям исходного ответа
    (`source_text` + fallback `_SENTENCE_SPLIT_RE`), числа привязаны к
    своему предложению.
  - `contradicted` и `stale` вырезают предложение; `unsupported`
    вырезается в строгом режиме и остаётся в `SOFT_MODES`; если текст
    остался — `allowed=True`, `partial=True`, `reason="partial_drop"`,
    `text` — склеенные уцелевшие предложения; если ничего не осталось —
    `allowed=False` с причиной первого hard-нарушения. Safety и язык
    по-прежнему проверяются по всему тексту и остаются hard.
  - `Dialogue._stylize` показывает `verification.text` при `partial` и
    пишет `VERIFIER_DROP` в trace; `last_llm_verification` сохраняет
    полный список вердиктов.
- **M47.5 — арбитр symbolic vs LLM (ADR-047 §7):**
  - `SYMBOLIC_FIRST = {confirm_relation, confirm_creator,
    answer_identity, answer_belief}`, `_choose_response` и
    `fact_coverage(text, allowed)` — число различных троек `allowed`,
    у которых леммы субъекта и объекта встречаются в нормализованном
    тексте.
  - Жёсткие случаи: `verification.allowed is False`, пустой LLM, интент
    из `SYMBOLIC_FIRST`, `partial` с
    `fact_coverage(llm) < fact_coverage(symbolic)` → symbolic. Иначе
    побеждает большее покрытие; при равенстве LLM побеждает только с
    новой эмоциональной меткой из `_EMOTION_LEXICON`, которой нет в
    symbolic; иначе symbolic.
  - `ARBITER` (`winner`, `coverage_symbolic`, `coverage_llm`, `reason`)
    пишется только через `_trace`, без stdout и `logger.info`.
- **Тесты:** `tests/test_m47_4_claim_verifier.py` (15 тестов) и
  `tests/test_m47_5_arbiter.py` (15 тестов). `pytest` — 859 passed,
  0 failed, 0 skipped; `-k "hallucination"` — 13 passed; `run_eval` —
  20/20; `run_multi_turn` — 64/64, инварианты графа 2/2; replay
  2026-12-19 — целевые фиксы подтверждены, BAD-строки отсутствуют,
  прежние LLM-блоки сократились до 1 (ход 15) благодаря partial.

### Изменено

- Тесты, ожидавшие безусловный показ LLM-ответа при равном покрытии или
  блокировку всего многосоставного ответа, обновлены под M47.4/M47.5:
  ошибочное предложение вырезается (`partial`), а при равном покрытии
  без новой эмоции побеждает symbolic.

## [0.7.0] — 2026-12-21

### Добавлено

- **M47.3 — изоляция сессий (ADR-047 §5, DEBT-309/DEBT-310 закрыты):**
  - `Dialogue(..., session_id=None)` — по умолчанию `uuid4().hex`;
    явный `session_id` (в том числе в CLI) включает фильтрацию
    session-рёбер графа. `apply_parse`/`Dialogue.ingest` штампуют
    `scope` и `session_id` в `Edge.metadata`: мировые факты —
    `global`, идентичность USER (`имя`, `is_a`, `works_as`,
    `works_in`) при `asserted` — `session`, при `confirmed` — `user`,
    `has_property` («я устал») — всегда `session`, остальные личные
    факты и владение — `user`.
  - `KnowledgeGraph(..., session_id=None)` и `for_session(session_id)`:
    `reload()`/`add_edge` индексируют только видимые рёбра; скрытые
    session-рёбра сохраняются в `_all_edges` для подтверждения и
    повтора. Без `session_id` (`for_session(None)`) фильтра нет —
    поведение тестов/eval прежнее.
  - `confirm_edge`/auto-confirm из другой сессии повышают
    asserted-идентичность до `scope="user"` с `session_id=None` и
    `confirmed_session_id`; `has_property` остаётся сессионным и при
    повторе в новой сессии переезжает в неё. `restore_edge` в новой
    сессии наследует scope нового утверждения.
  - Audit: `graph_events.session_id` (миграция `ALTER TABLE ... ADD
    COLUMN IF NOT EXISTS` в `schema.sql`), `MemoryStorage.log_event` и
    `PostgresStorage.log_event` принимают `session_id`; событие
    `confirm` пишет `confirmed_session_id` и итоговый `scope`.
- **Тесты:** `tests/test_m47_3_session.py` (14 тестов). `pytest` — 829
  passed, 0 failed, 0 skipped; `-k "hallucination"` — 13 passed;
  `run_eval` — 20/20; `run_multi_turn` — 64/64, инварианты 2/2; replay
  2026-12-19 — целевые фиксы подтверждены, BAD-строки отсутствуют.

### Документация

- ADR-047: статус и нарезка M47.3–M47.5 перенесены на v0.7.0/v0.7.1,
  добавлена запись о реализации M47.3; `docs/ROADMAP.md` — v0.6.1/v0.6.2
  и v0.7.0/v0.7.1; `docs/DEBT.md` — DEBT-309 и DEBT-310 закрыты.

## [0.6.2] — 2026-12-20

### Исправлено

- **M48 по логу 2026-12-19:** «чего ты перепутал» — вопрос и `CLARIFY`,
  а не факт/утверждение; «сколько мне лет?» отвечает по извлечённому
  возрасту (`answer_age`, парсер «в 21 год» → возраст 21); «Привет, я
  саша» и приветствует, и записывает имя; символические ответы
  сохраняют регистр сокращений («ПО»); replay 2026-12-19 не даёт «Уля»
  на «я улей». 13 тестов в `tests/test_m48_v062_fixes.py`.

## [0.6.1] — 2026-12-19

### Добавлено

- **M48:** типы азбуки из узлов-типов парсятся как `is_a`
  (`azbuka.py`/`parser.py`), тесты `tests/test_m48_type_check.py`.

## [0.6.0] — 2026-12-19

### Добавлено

- **M48 — азбука: понимание языка через знания (ADR-048):**
  - `data/azbuka.json` — 97 фактов: типы с родителями, определения,
    несовместимости, 42 служебных слова (`service_words`) и 8 единиц
    мета-лексики (`meta_lexicon`). `load_azbuka` идемпотентно загружает
    их в граф как доверенные (`asserted_by="azbuka"`, `confirmed`, вес
    1.0, `metadata.azbuka=True`) и не перезаписывает пользовательские
    рёбра; `scripts/load_azbuka.py`; `azbuka_ancestors` и
    `azbuka_incompatibilities` читают типы и запреты из графа.
  - Служебные слова и мета-лексика скрыты из `find_visible_node`;
    рёбра азбуки исключены из волны активации `Spreader`;
    `GraphValidator` допускает `is_a`-иерархию по `azbuka_ancestors`;
    `Dialogue` загружает азбуку и гасит старые `works_as` для имён.
  - Type check только для утвердительных `is_a`-фактов: «человек — это
    действие», «я — улей/ночь/обзор» получают `status="strange"`
    (`STATUS_STRANGE` в `INACTIVE_STATUSES`/`VALID_STATUSES`, вес 0.05,
    `strange_reason="type_incompatibility"`, ребро остаётся историей и
    не используется в выводе). Старые `works_as` с именем
    (`works_as_name`) также помечаются `strange`.
  - P0.1: «вообще-то я обзор» парсится (`пользователь is_a обзор`),
    дискурсивный маркер «вообще-то» не съедается до разбора.
  - P0.2: сокращения (2+ заглавных буквы: «ПО», «МГУ», «РФ») —
    регистрозависимые `PROPERTY`; «ПО - это сокращение» →
    `ПО is_a сокращение`; «по - предлог» → отдельный `CONCEPT` `по`
    без `unknown=('предлог',)`.
  - P0.4: междометия «блин», «ой» — служебные слова азбуки, не
    `unknown_words` и не субъекты-шум; длинная реплика сохраняет факты.
  - P0.5: мета-лексика («известно», «по сообщению», «кажется»,
    «наверное», «вероятно», «по-моему», «по-твоему», «по твоему
    сообщению») не становится фактами о мире и не блокирует ответы;
    `Verifier._is_meta_or_service_claim` исключает такие claims, а
    `definition_edges` отдаёт приоритет пользовательским определениям
    над фоновыми фактами азбуки.
  - P1.2: Saiga не здоровается в каждом ответе — правило промпта
    стилиста смягчено; P1.3: «ты чувствуешь себя живым?» больше не даёт
    belief-шаблон «я не оперирую верой»; P1.4: `CLARIFY` получает
    мягкий режим `small_talk`, длинные реплики не теряют факты из-за
    одного unknown.
  - Тесты: `tests/test_m48_azbuka.py` (6), `test_m48_type_check.py`,
    `test_m48_service_words.py`, `test_m48_parser_fixes.py`,
    `test_m48_verifier_meta.py`, `test_m48_dialog_regression.py`; всего
    796 тестов.

### Документация

- **ADR-048 принят:** азбука в графе, type check и `strange`,
  служебные слова/сокращения/мета-лексика, парсерные и диалоговые
  фиксы; DEBT-317…DEBT-325 закрыты в `docs/DEBT.md`; ROADMAP: v0.6.0 =
  M48, M47.3–M47.5 перенесены в v0.6.1.

### Тесты

- `pytest`: 796 passed, 0 failed, 0 skipped; `pytest -k
  "hallucination"`: 13 passed. `run_eval`: 20/20; `run_multi_turn`:
  64/64 (2/2 инварианта графа). Replay `session_2026-12-14_19-55-41`
  (14 ходов): 0 блоков, `FINAL == RAW` на allowed-ходах. Replay
  `session_2026-12-17_15-07-50.txt` (первые 17 ходов с seed
  персистентной истории): 0 блоков, нет «По — выходной», «Привет» не в
  каждом ответе.

## [0.5.0] — 2026-12-17

### Добавлено

- **M47.2 — ретракция идентичности и кореференция имён (ADR-047,
  DEBT-308 и DEBT-316 закрыты):**
  - `KnowledgeGraph.retract_edge`/`restore_edge` и статусы
    `retracted`/`negated` → `asserted`; `add_edge` восстанавливает
    погашенное ребро при положительном повторе, auto-confirm больше не
    трогает неактивные рёбра.
  - «Я не обзор»/«я не преподаватель» → `retracted`, ответ
    «Понял, больше не считаю тебя преподавателем.»; положительное
    «я преподаватель» после отмены возвращает ребро в строй.
  - Верификатор: имена пользователя из активных `related_to`/`имя`
    резолвятся в `пользователь`, `related_to` с метками
    `работать_в`/`работать` канонизируются в `WORKS_IN`/`WORKS_AS`
    (в claim'ах, белом списке и stale-фактах); новая причина
    `stale_reference`, один retry с подсказкой и fallback «Я больше не
    считаю, что ты …».
  - Служебная и модально-оценочная лексика (`вопрос`, `помощь`,
    `нужно`, `нужный`, модальные `has_property`) не блокирует ответ;
    имена в эвристическом парсере пишутся как `related_to`/`имя`, а не
    `works_as`; symbolic-ответы `answer_identity`/`occupation` берут
    только активные рёбра и не выводят профессию из `works_in`.
  - 54 теста в `tests/test_m47_2_retraction.py`,
    `test_m47_2_coreference.py`, `test_m47_2_identity.py`,
    `test_m47_2_stale_reference.py`, `test_m47_2_dialog_regression.py`.

### Документация

- **ADR-047 обновлён:** зафиксирована реализация M47.2 (ретракция,
  `stale_reference`, кореференция в Верификаторе, фильтры лексики);
  DEBT-308 и DEBT-316 закрыты в `docs/DEBT.md`; ROADMAP: v0.5.0 =
  M47.1 + M47.2, M47.3 перенесён в v0.5.1.

### Тесты

- `pytest`: 741 passed, 0 failed; `pytest -k "hallucination"`:
  13 passed. `run_eval`: 20/20; `run_multi_turn`: 64/64 (2/2
  инварианта графа). Лог `session_2026-12-14_19-55-41`: 0/14 блоков,
  `FINAL == RAW` на всех allowed-ходах. Лог
  `session_2026-12-16_21-08-32` с фактами персистентной сессии: 0/2
  блоков, ответ не содержит «преподаватель»; свежий replay также не
  говорит «преподаватель».

## [0.4.8] — 2026-12-16

### Добавлено

- **M47.6 — эмпатия и служебные слова разделены (ADR-047):**
  `strip_fillers` разложен на `strip_empathy_clauses` («Понимаю, что…»,
  «Рад…», «Извини…») и `strip_discourse_markers` («Слушай, …», «Короче,
  …», просьбы уточнить). Совместимая обёртка `strip_fillers` оставлена и
  равна их композиции. Верификатор вызывает обе функции явно; `Dialogue`
  по-прежнему не трогает финальный текст LLM. 12 тестов в
  `tests/test_m47_preprocessor.py`.
- **M47.7 — `CAUSES` из «из-за того что» (DEBT-315, закрыто):**
  «Я устал из-за того, что плохо спал» теперь даёт причину-глагол из
  придаточного, а не служебное `то --CAUSES--> устать`. Точечный фикс в
  `_causal_pair`: для `ADP "из-за"` при `cause.lemma == "то"` берётся
  глагол `acl`-придаточного; «потому что» не задето. 4 теста в
  `tests/test_m47_causes.py`.

### Документация

- **ADR-047 принят:** belief-state в `Edge.metadata`, ретракция,
  изоляция сессий, claim-level Верификатор и арбитр symbolic vs LLM;
  M47.1–M47.5 запланированы на v0.5.x, DEBT-316 (восстановление после
  `negated`) заведён для M47.2.

### Тесты

- `tests/test_m47_preprocessor.py` (12), `tests/test_m47_causes.py` (4);
  всего 672 passed. `run_eval` 20/20, `run_multi_turn` 64/64 (2/2
  инварианта графа), лог `session_2026-12-14_19-55-41`: 0/14 блоков,
  `FINAL == RAW` на всех allowed-ходах.

## [0.4.7] — 2026-12-15

### Добавлено

- **Retrieval определений (M46.3, ADR-046, вариант A):** `_llm_context`
  добавляет `is_a`-рёбра, инцидентные активным узлам, даже если второй
  конец не попал в top-K. На ходе 9 «Ты можешь назвать меня другом?» при
  `top_k=5` в промпте теперь есть «друг — это человек» и «дружба — это
  отношение». `Spreader` и `top_k` не менялись; отрицательные рёбра
  отсеиваются, дубликаты не появляются, другие факты не вытесняются.

### Изменено

- **P1.3 закрыт регрессией:** «забота о другом человеке» больше не даёт
  `человек has_property другой`. Артефакт был тем же классом, что «на
  рабочий лад»: `amod` при `nmod` с предлогом, и `_is_adjunct_modifier`
  уже отсекал его после M46.1. v0.4.7 фиксирует поведение тестами для
  `user`, `llm` и `ingest`; отдельного правила для падежей не требуется.

### Тесты

- `tests/test_m46_retrieval.py` — 4 сценария: `is_a` при неактивном
  втором конце, отрицательное ребро, дедупликация, отсутствие вытеснения
  других фактов. `test_m46_dialog_regression.py` проверяет контекст хода 9;
  `test_m46_source_llm.py` и `test_m46_ingest.py` — предложный падеж.
  Всего 656 passed. Лог `session_2026-12-14_19-55-41`: 0/14 блоков,
  `FINAL == RAW` на всех allowed-ходах; `run_eval` 20/20;
  `run_multi_turn` 64/64 ходов, 2/2 инварианта.

## [0.4.6] — 2026-12-15

### Добавлено

- **Source-aware perception (M46.1, ADR-046):** `PerceptionParser.parse`
  принимает `source` (`user`/`llm`/`ingest`). Ответ LLM больше не создаёт
  фактов о мире: мета-действия, события и утверждения от первого лица
  отбрасываются, «ты» в ответе означает пользователя, а `HAS_PROPERTY`
  остаётся под проверкой Верификатора. `DeepParser.parse_deep`
  протягивает `source`.
- **Ingest без первого лица (M46.2):** ingested-текст («Я бы сказала
  так…») не пишет `пользователь related_to общение`; события и
  мета-действия ingest сохраняются как факты о мире. Тем же правилом
  закрыт P1.2: причастный оборот «связанный с кем-то дружбой» не создаёт
  ребро пользователя.
- **Согласие на социальную роль (M46.2):** «Ты можешь назвать меня
  другом?» — новый интент `confirm_relation`. Символический ответ «Да, я
  могу называть тебя другом.» — согласие на обращение, а не запись факта
  в граф.

### Изменено

- **Роутинг: вопрос важнее эмоции (M46.2):** «Супер, ты можешь назвать
  меня другом?» больше не уходит в `выразить_эмпатию`; эмоция остаётся
  стилевым сигналом, но не съедает вопрос.
- **Финальный текст LLM не режется (M46.2):** `strip_fillers` остаётся
  только в Верификаторе. Пользователь видит эмоцию и вежливость («Супер!
  Рад за тебя.»), а не сухое утверждение.
- **Извлечение свойств (M46.1):** `amod` в предложных оборотах («на
  рабочий лад», «к новым задачам») и обращения (`parataxis`) не
  становятся свойствами субъекта; настоящие сказуемые-свойства
  сохраняются.

### Тесты

- `tests/test_m46_source_llm.py`, `test_m46_ingest.py`,
  `test_m46_routing.py`, `test_m46_dialog_regression.py` — 26 сценариев;
  всего 648 passed. Лог `session_2026-12-14_19-55-41`: 0/14 блоков,
  `FINAL_RESPONSE == LLM_RAW_OUTPUT` на всех allowed-ходах.

## [0.4.5] — 2026-12-14

### Добавлено

- **Честный диалог (M45, ADR-045):** три инварианта — не блокировать
  сказанное пользователем, не писать речевые акты в граф и не терять
  факты из-за эмоции или мусорного разбора. На живом логе из 25 реплик
  все ответы проходят Верификатор (было 7 ложных блоков).
- **Речь — не факт (M45):** whitelist речевых предикатов («говорить»,
  «верить», «обсуждать», «перейти на вы»), пропуск сводок инжеста и
  second-person restatement («ты — честный» = «я честен»). «давай
  поговорим» и короткие реплики — `small_talk`; «давай без приколов» не
  отказ, потому что в реплике нет глагола действия.
- **Метаразговор (M45):** новый интент `dialogue_meta` для «ты перешёл
  на вы», «ты не следишь за контекстом», «мы только что обсуждали…».
  Такие реплики не уходят в `ingest` и не создают рёбра; «что мы
  обсуждали?» остаётся пересказом контекста.
- **Честные пробелы (M45):** `Dialogue.last_unknown_words` помнит
  неразобранные слова; «ты понял?» / «тебе всё понятно?» —
  `check_understanding` с ответом «Не всё: nothing и phone я не
  разобрал», а «что конкретно не понятно?» — конкретным словом вместо
  «да, всё понятно».
- **Морфология без ложных лемм (M45):** POS-aware `normal_form`,
  латиница не лемматизируется («bioshock», не «биоток»), уверенный
  разбор не исправляется как опечатка, имена сохраняют `proper_name`
  («Уля», не «уль»).
- **Факты о личности (M45):** «я саша» → ребро `имя`; «я твой
  создатель» → роль `создатель`; «у тебя есть создатель, и это я» →
  владение плюс роль; «кто я?» и «кто такой Саша?» отвечают именем;
  «Где я работаю?» — отдельный `answer_occupation` по `WORKS_IN`.
- **Определения и мусор (M45):** запятая перед «это» не мешает `is_a`
  («Создатель, это человек»), оборот «в данном случае» не создаёт
  ребро через «случай», оценочные состояния («мне сложно») не
  становятся свойством пользователя.
- **M45 tests:** `tests/test_m45_dialog_regression.py` (все 25 реплик
  лога), `test_m45_intents.py`, `test_m45_verifier.py`,
  `test_m45_perception.py`, `test_m45_routing.py` — 47 сценариев.
- **Верификатор, который понимает язык (M44, ADR-044):** обе стороны
  сравнения проходят через каноническую лемму `pymorphy2`, поэтому
  «мелатонин» и «мелатонина» — одно понятие.
- **Мягкие режимы (M44):** `definition`, `tell_story`, `answer_why` и
  `small_talk`. Определение и рассказ разрешают развёрнутые описания,
  эмпатию и свойства; блокируется только подмена `is_a` и отрицание
  известного факта. «Почему» при наличии `CAUSES` считает ответ
  пересказом, а без причины не режет общие слова.
- **Интенты болтовни (M44):** «давай поговорим» и короткие реплики без
  факта/вопроса — `small_talk` с конструкциями `small_talk_invite`,
  `small_talk_ack`, `small_talk_open`; «ты пока не знаешь X» получает
  «Понял, спасибо.». «Расскажи всё, что знаешь» — `tell_about_self`.
- **Число из инжеста (M44):** `DeepParser` сохраняет
  `metadata["count"]` («около восьми часов» → `8`); «Сколько часов?»
  отвечает цитатой из текущей реплики, а не из старой памяти.
- **M44 tests:** `tests/test_m44_verifier_lemmatization.py`,
  `test_m44_soft_modes.py`, `test_m44_intents.py`, `test_m44_count.py` —
  22 сценария (лемматизация, режимы, интенты, число).
- **Умный Верификатор (M43, ADR-043):** self-интенты проверяются мягко —
  свойства и умения Гриши это самоописание, блокируется только подмена
  `is_a` («я — человек»). Придаточные «которые» перепривязываются к
  антецеденту, работает наследование гиперонима (`динозавр is_a
  рептилия`), а «миллион» и «миллион лет» считаются одним фактом.
- **Seed Self-Model (M43):** у `[Гриша]` теперь десять фактов: класс
  `ии-собеседник`, свойства `дружелюбный` и `русскоязычный`, умения
  `отвечать по графу` и `искать причины` вдобавок к прежним.
- **Препроцессор шума (M43):** вырезает «как X, так и Y», схлопывает
  повторы, снимает ведущие заполнители (`прям`, `ну`, `вот`) и заменяет
  первое лицо на `[Гриша]` в ответах о себе. «Прям о себе рассказать?»
  больше не уходит в «не знаю, что такое прям».
- **Гипотезы и «это» (M43):** сослагательные ответы не сверяются по
  фактам; «Да, это X!» привязывается к теме вопроса. На «Трицератопс?»
  выдумка Saiga блокируется, и Гриша честно отвечает «не знаю».
- **M43 tests:** `tests/test_m43_smart_verifier.py` и
  `tests/test_m43_seed_self_model.py` — 19 сценариев (self-описание,
  подмена `is_a`, Safety, кореференция, гипероним, «как X, так и Y»,
  местоимения, заполнители, повторы, гипотезы, демонстратив, seed).
- **Битва моделей и роутер Saiga/Qwen (M42, ADR-042):** на одном графе
  и одном seed-тексте сравнены `qwen2.5:7b` и
  `ilyagusev/saiga_llama3:latest`. Оба — 0/4 языковых дрейфов; Saiga
  точнее по фактам (4/4 против 3/4) и живее (4/4 против 3/4), Qwen
  быстрее при прогретой модели (1.02 s против 9.10 s в среднем). Выбран
  вариант B: Saiga отвечает за живой чат и факты, Qwen — за быстрые
  «почему». Живой прогон: 3/4 ответов прошли Верификатор (у Qwen — 1/4).
- **Мультимодельный стилист (M42):** `config.toml` получил
  `reasoning_model` и `router`; `LLMStylist.choose_model(intent)`
  маршрутизирует `answer_why` в Qwen, остальное — в Saiga. Намерение
  передаётся чистым именем (`intent_name`), без строки-подсказки с
  маркерами. `last_model_name` и трасса `LLM_MODEL` показывают, какая
  модель ответила.
- **Мягкий откат модели (M42):** если reasoning-модель не скачана или
  Ollama не отвечает, запрос повторяется на основной модели — диалог не
  падает из-за отсутствия одной модели.
- **Таймаут LLM 60 s (M42):** Saiga 8B на CPU тратит до ~20 s на
  «расскажи историю»; прежние 30 s давали ложные отказы.
- **M42 tests:** `tests/test_m42_model_choice.py` — 14 сценариев
  (константы ADR-042, чистка имени интента, выбор модели, HTTP-контракт,
  откат, интеграция с `Dialogue` и валидация конфига).
- **Мультиязычность как параметр сессии (M41, ADR-041):**
  `griga/speech/language.py` с `detect_language` (`ru / en / zh /
  unknown`) и `language_name`. Поле `User.language` и
  `metadata["language"]` (по умолчанию `ru`); `Dialogue(language=...)`
  передаёт язык в Верификатор и промпт стилиста. Хардкод «иероглифы
  запрещены» удалён: ответ на языке сессии разрешён, на другом —
  блокируется с `reason="language"`.
- **Один retry при языковом сбое (M41):** если Верификатор отклонил
  ответ по причине `language`, `Dialogue` делает одну повторную попытку
  с подсказкой «ответь на языке сессии», затем откатывается в Fallback.
- **Мета-роутер просьб (M41):** «расскажи / объясни / помоги / подскажи /
  покажи / найди / давай» всегда ведут в чат, даже если текст длинный.
  «Я устал, расскажи про вулканы» больше не уходит в ingest.
- **Отрицания без ложных галлюцинаций (M41):** `NEGATED`-факт, для
  которого в графе нет связи, пропускается; отрицание существующего
  утвердительного факта по-прежнему блокируется.
- **Fallback по текущей реплике (M41):** тема берётся из узлов и
  незнакомых слов последней реплики, а не из активной памяти. Если X уже
  есть в графе, ответ не говорит «не знаю, что такое X».
- **Шаблоны «Сколько X у Y?» (M41):** `answer_count_known` и
  `answer_count_unknown`; цитата используется только при известном числе.
  «Сколько кратеров у вулкана?» не даёт «Кратер ест у вулкана».
- **Причина из «поэтому» (M41):** `DeepParser` сохраняет исходную
  причинную часть (`cause_phrase`), поэтому ответ на «Почему?» звучит
  «Потому что магма поднимается из глубины Земли».
- **Препроцессор просьб уточнить (M41):** вырезаются «объясни
  подробнее», «уточни», «расскажи поподробнее», «пожалуйста, объясни»,
  «что ты имеешь в виду».
- **M41 tests:** `tests/test_m41_language.py` и
  `tests/test_m41_dialog_quality.py` — 35 сценариев (язык, retry, профиль,
  мета-роутер, отрицания, Fallback, «сколько», «поэтому», препроцессор).
- **Стальной Верификатор (M40):** из `verifier.py` удалены `SOFT_LEMMAS`
  и «прощение прилагательных». Каждая тройка (S, R, O) сверяется с
  разрешёнными фактами, числа проверяются по `metadata["count"]`
  («сердце — три» ≠ «сердце — четыре»), подмена субъекта блокируется.
- **Препроцессор вежливости (M40):** `griga/speech/preprocessor.py`
  вырезает вводные обороты («Понимаю, что…», «Извини…», «Рад…»,
  «К сожалению…», «Слушай, …») до сверки фактов. Пустой результат не
  показывается — остаётся шаблонный ответ.
- **Синонимы в данных (M40):** `data/synonyms.json` (265 пар) и
  `scripts/load_synonyms.py` создают двусторонние рёбра `synonym_of` в
  общем графе. Верификатор расширяет тройки транзитивно по этим рёбрам.
- **CAUSES из «помогает» и «если … то …» (M40):** «Осьминог меняет цвет.
  Это помогает ему прятаться» → `менять_цвет --CAUSES--> прятаться`;
  «Если осьминог теряет щупальце, оно отрастает» →
  `терять_щупальце --CAUSES--> отрастать`.
- **Честный Fallback и ответы по графу (M40):** «Осьминог — это рыба?»
  при известном узле отвечает «У меня нет ответа… но я знаю, что такое
  осьминог», а неизвестное слово — «Я пока не знаю, что такое X».
  «Сколько сердец?», «Зачем меняют цвет?» и «Что будет, если …?»
  отвечаются цитатой известного факта и целью из `CAUSES`.
- **M40 tests:** `tests/test_m40_verifier_v2.py` — 12 сценариев (числа,
  подмена субъекта, синонимы, Fallback, CAUSES, ответы по графу).

### Изменено

- **Мягкий Верификатор M39 заменён строгим контрактом M40.**
  `SOFT_LEMMAS`, `_is_soft_claim` и прощение прилагательных удалены;
  старые тесты «описательное не галлюцинация» переписаны в проверку,
  что неподтверждённая тройка блокируется.
- **Документация:** README и CHANGELOG описывают M40/M41; счётчик
  тестов — 522. Добавлены ADR-041 и `docs/ROADMAP.md` (v0.7 —
  «Мультиязычность»).
- **Языковые проверки M39/M30.3 обновлены (M41):** тесты больше не
  требуют хардкод «только по-русски / иероглифы запрещены», а проверяют
  язык сессии в промпте.

- **Защита от языкового сбоя Qwen (M39):** системный промпт стилиста
  начинается с требования говорить только по-русски, а в `options`
  Ollama добавлены `stop: ["用户", "助手"]`. Ответ с иероглифами
  по-прежнему отсекает Верификатор.
- **Падежи в Fallback (M39):** `answer_verb_noprep` учитывает управление
  глагола. «Пингвин питается …» ставит объект в творительный падеж:
  «Пингвин питается рыбой», а не «рыбу».
- **«Расскажи про X» (M39):** когнитивные просьбы (`расскажи`, `объясни`,
  `покажи`, `найди` + «про/о/почему/как…») получают интент `tell_story`,
  а не `refuse_action`. LLM видит факты о теме и может написать рассказ.
- **Мягкий Верификатор (M39, заменён в M40):** тогда были добавлены `вид`,
  `оперение`, `полушарие`, `большой`, `черно-белый`, `ядерный`, `реактор`,
  `свет`, а утвердительное прилагательное при известном субъекте
  прощалось. В M40 этот механизм удалён ради строгой сверки троек.
- **M39 tests:** `tests/test_m39_penguins.py` — 10 сценариев про
  пингвинов и Солнце.
- **Хирургическая точность парсера (M36):**
  - FastParser не создаёт событие из неглагольной формы: «ты мелено»
    больше не превращается в событие «молить/мелить», слово уходит в
    `unknown_words`.
  - Верификатор M36 считал мягкими репликами `возможный`, `неудобство`,
    `добрый`, `шутка`, `дружелюбный`, `ИИ`, `рад`, `помочь`, `быстрее`,
    `медленно` и их формы. В M40 список удалён: мягкость заменена
    препроцессором вежливости и строгой сверкой фактов.
  - DeepParser разделяет предлог и определение: «Марс — это планета от
    Солнца» даёт `марс --IS_A--> планета` и
    `марс --RELATED_TO--> солнце`.
  - Составные термины («оксид железа») остаются одним узлом, а не
    двумя обрывками.
  - Союз «поэтому» строит ребро `CAUSES`, как «потому что».
  - В результат попадают только узлы, на которые ссылается факт; имена,
    ставшие узлами, не показываются как непонятые слова.
- **Эталонный абзац (M36):** `tests/fixtures/golden_paragraph.txt` и
  `tests/test_m36_golden_parser.py` проверяют ровно 12 фактов и
  отсутствие мусорных узлов.
- **Админ-панель из CLI:** `python -m griga visualize --admin` открывает
  визуализатор сразу с `?admin=true` — список пользователей и
  переключение миров (`VisualizerServer.admin_url()`).
- **Ярлыки на рабочем столе:** `interfaces/create-shortcuts.ps1` создаёт
  «Griga Chat (LLM)» (оболочка с `--llm-stylist=on` по умолчанию) и
  «Griga Graph (admin)» (визуализатор с админ-панелью) вместо старых
  «Griga CLI» и «Griga Graph».

## [0.4.0] — 2026-12-08

### Добавлено

- **Чистка графа:** `python -m scripts.cleanup_graph_junk` убирает
  possession-дубли `part_of`, обратные «спутник — Фобос» и узлы-опечатки
  имён («фобосой», «демос»). Скрипт идемпотентен, есть `--dry-run`.
- **Правило владения (M33):** `DeepParser` понимает «У Марса есть
  спутники», «Марс имеет два спутника», «Марс обладает спутниками»
  и «Марс включает атмосферу». Факт пишется от предмета владения к
  владельцу: `спутник --RELATED_TO--> марс` — так же, как его разбирает
  FastParser, поэтому пересказ LLM проходит Верификатор.
- **Имена-приложения (M33):** «спутники Фобос и Деймос» и «спутники,
  которые называются Фобос и Деймос» дают отдельные узлы `фобос` и
  `деймос` с рёбрами `IS_A → спутник`. Ошибочное обратное определение
  «спутник — это Фобос» от родительского парсера отбрасывается.
- **Перечисление экземпляров (M33):** на вопрос «Какие спутники у
  Марса?» символический ответ перечисляет известные имена — «Это Фобос
  и Деймос», — а не только свойство «маленькие».
- **Посессивные местоимения (M33):** «Марс — это планета. У него есть
  спутники.» — владелец определяется по теме предыдущего предложения
  (Марс), а не остаётся безымянным «него».
- **Леммы редких имён (M33):** если pymorphy2 принимает имя за
  прилагательное («Фобос» → «фобосой»), DeepParser берёт лемму UDPipe.
  Для обычных имён («Ульяна») сохраняется прежняя начальная форма.
- **Meta-Router (M32):** `Dialogue.turn` сам определяет режим хода.
  Длинный текст без вопроса (больше трёх предложений или больше
  200 символов, а также две-три содержательные фразы от 100 символов)
  уходит в режим обучения; короткая реплика и любой вопрос с `?` —
  в обычный разговор с FastParser.
- **Ingest прямо в чате:** в режиме обучения `DeepParser` разбирает
  текст, а факты пишутся в общий слой графа (`owner_id = None`) — так же,
  как у команды `griga ingest`. Ответ шаблонный: «Я прочитал этот текст.
  Узнал N новых фактов. Главная тема: …», без пересказа через LLM.
  Загруженные факты сразу доступны следующим вопросам через активацию.
- **Длинные определения:** FastParser для определений длиннее пяти слов
  оставляет только главное существительное: «Марс — это четвёртая
  планета от Солнца» → `марс is_a планета`, без мусорного узла
  «четвёртая планета солнце».
- **Символьный Deep Parser (M31):** `DeepParser` читает длинные тексты
  (статьи, книги, документацию) без LLM и извлекает узлы и связи.
  Поверх `PerceptionParser` работают три правила: относительные
  придаточные (`acl:relcl`, «специалист, который передаёт знания»),
  причинно-следственные связи (`advcl` + `mark`, «промок, потому что шёл
  дождь» → `дождь --CAUSES--> промокнуть`) и кореференция местоимений
  «он/она/оно/они» по роду и числу предыдущего предложения (M31).
- **`python -m griga ingest --file <txt>`:** пишет факты в общий граф
  (`owner_id = None`), печатает статистику (предложения, факты, новые
  рёбра и узлы). Повторный ingest не дублирует рёбра; события с датой
  разбора отбрасываются как артефакт диалогового парсера, служебные
  части речи не становятся узлами.
- **Трассировка диалога (M30.2):** `TraceLogger` пишет каждый ход в
  `logs/session_<дата>_<время>.txt` (каталог в `.gitignore`). В логе —
  вход пользователя, узлы и факты парсера, активация, интент,
  символический ответ, system-промпт, сырой ответ LLM и вердикт
  Верификатора. Путь печатается при старте `griga chat` и
  `griga.interfaces.agent`; логи всегда лежат в корне проекта.
- **Богатый промпт (M30.3):** `LLMStylist.build_rich_prompt()` передаёт
  LLM ситуацию, базовое намерение, факты графа и список незнакомых слов,
  а также требует русского языка и запрещает придумывать истории.
- **Неизвестные слова:** `ParseResult.unknown_words` собирает слова вне
  словаря pymorphy2; `Dialogue` добавляет к ним сущности, которых нет в
  графе, и передаёт их в промпт.
- **Мягкий Верификатор (M30.3):** речевые обороты и субъективные оценки
  («понимаю», «извини», «тяжело», «сочувствую») больше не считаются
  галлюцинациями; эмпатия к известному событию проходит. Ответы с
  иероглифами или не на русском отклоняются (`reason = language`).
- **`--llm-stylist=on|off`** добавлен в `griga.interfaces.agent`.

## [0.3.0] — 2026-12-07

### Добавлено

- **Гибридный разум (M30):** локальная LLM (`qwen2.5:7b` через Ollama)
  оформляет факты из графа в живой ответ. Символическое ядро остаётся
  источником знаний, модель — только «рот».
- **`LLMStylist`:** клиент Ollama `/api/chat` с жёстким системным промптом
  («не добавляй фактов»), пониженной температурой и безопасным откатом
  при недоступности сервера.
- **Связка Graph → LLM → Verifier:** ответ модели проходит через
  `Verifier.verify(text, allowed_facts=...)`. Разрешено — текст подменяет
  шаблон; отклонено — лог и проверенный символический ответ.
- **Конфиг и CLI:** секция `[llm]` (`use_llm_stylist`, `model`, `url`,
  `timeout`), флаг `--llm-stylist[=on|off]`.

### Добавлено (M29)

- **Щит безопасности и галлюцинаций:** `Verifier` с проверкой запрещённых
  паттернов (`data/safety_rules.json`), сверкой фактов с белым списком и
  контролем полярности.
- **Парсер:** правило притяжательных конструкций с приложением
  («Твоя девушка Ульяна» → `ульяна is_a девушка`).

### Проверки

- `pytest`: 402 passed.
- `run_eval`: 20/20.
- `run_multi_turn`: 5/5 сценариев · 64/64 ходов, инварианты 2/2.
- Живой прогон: LLM-ответ пойман Верификатором на выдуманном факте и
  заменён проверенным шаблонным ответом.

## [0.2.3] — 2026-12-06

### Добавлено

- **Визуализатор v2:** Админ-панель (`?admin=true`), разделение на
  «Общий мир», подграфы пользователей и Self-Model Гриши.
- **API:** Эндпоинт `/api/users` и фильтрация графа по `owner_id`.

### Исправлено

- **M27:** Модальность («должна быть уникальной»), имена собственные
  («Ульяна вредная»), винительный падеж неодушевленных
  («соберёшь граф»).

### Проверки

- `pytest`: 382 passed.

## [0.2.2] — 2026-12-05

### Добавлено

- **Мета-вопросы и профессии (M24):** вопросы о значении слов, профессия
  и место работы, прилагательные и придаточные «который».
- **Личность и диалог (M25):** ответы «Кем я работаю?» и «Кто я такой?»,
  рассказ о себе, уточнение события, сленговые приветствия и предлоги
  событий.
- **Парсер (M26):** цепочки действий, эллипсис подлежащего, границы
  отрицания, инверсия притяжательных и чистые приветствия.

### Исправлено

- Отрицание больше не распространяется на соседние придаточные и
  сочинённые клаузы.
- «Доброе утро» и другие чистые приветствия больше не создают узлы
  «утро»/«добрый».
- «Ульяна моя девушка» даёт «Ульяна — твоя девушка», а не
  «Девушка — Ульяна».

### Проверки

- `pytest`: 360 passed.
- `run_eval`: 20/20.
- `run_multi_turn`: 64/64 ходов (5/5 сценариев), инварианты 2/2.

## [0.2.0] — 2026-12-04

### Добавлено

- **Эпизодическая память:** уникальные события с привязкой к датам (M19),
  понимание времени («вчера», «сегодня»).
- **Причинность:** поиск причин («Почему?») и транзитивные цепочки
  (M20, M21).
- **Самосознание (Self-Model):** Гриша знает, кто он, что умеет и чего
  не умеет (M21).
- **Рефлексия:** способность анализировать тему диалога и историю
  беседы (M21).
- **Эмпатия:** адекватная реакция на длинные истории (M17).
- **Инфраструктура:**
  - статистика изменений графа в консоли (M17);
  - умная коррекция отрицанием с учётом категорий (M12);
  - обработка ФИО, опечаток и порядковых числительных (M22);
  - кореференция «я/ты» и местоимений в вопросах (M18).

### Исправлено

- Множество багов парсера (сложные союзы, дубли времени, склейка
  составных концептов).
- Ошибки роутинга намерений (приветствие-захватчик, отказ на
  «смотри/слушай»).

### Изменено

- База знаний разделена на Глобальный граф и Личные подграфы (ADR-014).

### Подробный журнал

#### Added

- **Многоходовые сценарии (M11)** — `eval/multi_turn/scenarios.json`
  (5 сценариев по 12–14 ходов), `griga/evaluation/multi_turn.py`,
  `scripts/run_multi_turn.py`, тесты. Каждый сценарий идёт на чистом
  in-memory графе; проверяются намерения, слова и инварианты графа.
- `MemoryStorage` — in-memory хранилище с тем же API, что PostgreSQL.
- `griga/evaluation/text.py` — сравнение слов с учётом склонения.
- **Личные факты и местоимения (M12, DEBT-207)** — «я / меня / мой»
  разбираются в узел `пользователь`; «Меня зовут Саша» даёт ребро
  `пользователь -[имя]-> Саша`; приветствие возвращает имя; открытые
  вопросы («Что я люблю?», «Где я живу?») ищут рёбра по глаголу вопроса.
- **Коррекция отрицанием (M12, DEBT-209)** — «Нет, трава зелёная»
  распознаётся как коррекция (в т.ч. с запятой), старое ребро получает
  `weight=0.05` и `metadata.status="negated"`, новое пишется с обычным
  весом. Погашенные рёбра не участвуют в ответах, поиске и валидации;
  для `related_to` коррекция гасит только рёбра той же метки («Нет, я
  люблю чай» не трогает имя и город).
- Новые конструкции `greet_named` и `ack_name`; тесты `tests/test_personal.py`.
- **Определения (M12, DEBT-215)** — «Что такое X?» отвечает по исходящим
  `is_a`/`part_of`, входящее `is_a` («квазар → галактика») больше не
  выдаётся за определение. Если исходящих нет, допускается слабый ответ
  по входящей не-`is_a` связи («Солнце даёт свет»).
- **Составные термины (M12, DEBT-211)** — «Что такое чёрная дыра?»:
  прилагательное-определение (`amod`) не превращается в проверку
  свойства, термин склеивается в концепт `черная дыра`; «Чёрная дыра —
  это объект» сохраняется и потом отвечается.
- **Второе лицо (M12, DEBT-217)** — личные факты рендерятся как «Ты
  любишь кофе», «Запомнил: ты любишь кофе», «Тебя зовут Саша», имена
  собственные капитализируются («Привет, Саша!»). Добавлены поля
  конструкции `label`/`user_only` и `answer_name`.
- **Агрегация свойств (M12, DEBT-208)** — «Какая трава?» отдаёт все
  свойства сразу: «Трава — зелёная и мягкая». При повторном вопросе
  порядок меняется, чтобы ответ не был дословным повтором.
- **Ответы «нет» и оговорки (M12, DEBT-210)** — погашенное коррекцией
  ребро даёт «Нет, трава не синяя»; конфликт `is_a` — «Нет, трава — это
  растение, а не животное»; низкий вес — оговорка «Скорее всего, да…».
  Отсутствие связи по-прежнему честное «У меня нет такой связи».
- **Транзитивный вывод (M12, DEBT-213)** — «Саша живёт в Москве» +
  «Москва — город» отвечает на «Саша живёт в городе?»: «Да, Саша живёт
  в Москве (город)». v0.1: только `related_to` + `is_a`.
- **Капитализация имён (M12, DEBT-218)** — `pymorphy2` определяет имена
  собственные (`Name`, `Geox`, …), даже если UDPipe пометил слово как
  NOUN: «Запомнил, что Саша живёт в Москве».
- **Банк уточнений (M12, DEBT-214)** — четыре новые `clarify`-конструкции
  («Можешь переформулировать?», «Расскажи по-другому?» и др.).
  Анти-повтор уточнений учитывает последние пять реплик: «Абракадабра»
  три раза подряд даёт три разные фразы, без `fallback`. Банк вырос до
  58 конструкций (закрыт DEBT-010, цель 50+).
- **Умная коррекция (M12, DEBT-216)** — офлайн-словарь категорий
  свойств (цвет, форма, размер, вкус, температура, материал, текстура).
  «Нет, яблоко зелёное» гасит только `красное`, а `круглое` остаётся;
  если категория неизвестна — гасится самое свежее свойство. Заодно
  исправлено: вводное «Нет» больше не превращает прилагательное в
  отрицание («Нет, яблоко сухое» — это коррекция, а не «не сухое»).

- **Фаза 5: живые реплики (M12)** — исправлены пять провалов
  `dialog.txt`. Опечатки («рассказтть» → «рассказать») чинятся по
  словарю pymorphy2 (одна правка по Левенштейну), а не списком фраз;
  модальный глагол + инфинитив («хочу рассказать…») даёт намерение
  `начать_рассказ`; вопрос «что тебе не понятно?» отвечает из
  `ParseError` последней реплики («Я не знаю слова …», «… не нашёл
  факта»); определение «день — это промежуток времени от …» склеивает
  вершину с родительным падежом и хранит хвост в `description`;
  «конкретный промежуток времени» раскладывается на `is_a`,
  `has_property` и `part_of`; визуализатор отдаёт `label`/`group`,
  узел пользователя больше не называется «пользователь пользователь».
  Банк конструкций — 66.
- **M13: узел [Гриша] и события.** Второе лицо («ты/тебе/тебя/тобой»)
  разбирается в отдельный узел `гриша` типа `self`, а не в «неизвестный
  концепт»: «что такое ты?» и «что тебе рассказать?» отвечают о себе.
  `начать_рассказ` теперь требует модальный глагол + инфинитив **глагола
  речи**; «собираюсь устроить уборку» — это факт-действие. Появилось
  извлечение событий: прошедшее время от первого лица даёт узел
  `[Событие: проснулся]` типа `event`, рёбра
  `пользователь -[совершил]-> событие`, `событие -[время]-> 12:00` и
  `событие -[объект]-> …`; ответ — «Ты проснулся сегодня в 12:00. А что
  было дальше?». Добавлены конструкции `ответить_о_себе` и
  `запомнить_событие`; визуализатор знает типы `self` и `event`.
  Чистка дублей USER-узлов: `UserDirectory.cleanup_user_nodes` сливает
  рёбра и удаляет лишние узлы, скрипт
  `python -m scripts.cleanup_user_nodes` (идемпотентен, есть `--dry-run`).
  Схема хранения получила `delete_node`/`delete_edge` (PostgreSQL и
  in-memory). Банк конструкций — 72.
- **Живой граф рядом с чатом.** `VisualizerServer(live=True)` перечитывает
  граф из PostgreSQL на каждый запрос, D3-страница опрашивает его раз в
  ~2.5 с, сохраняет позиции узлов и не перезапускает раскладку, если
  граф не изменился. Добавлен ярлык **Griga Graph** и лаунчеры
  `interfaces/start-graph.ps1`/`.cmd`: повторный клик открывает уже
  запущенный визуализатор вместо падения на занятом порту. Команда
  `/graph` в agent CLI теперь запускает сервер в фоне и возвращает
  управление чату. В статистике появилось время последнего обновления.
- **Гибкость к абстрактным словам (M14).** Наречие/частица перед
  приветствием больше не ломают его: «снова привет» → приветствие.
  Связка «X это Y» для наречий и прилагательных даёт `synonym_of`, а не
  `is_a`: «снова это заново», «Снова — это заново», «быстрый это
  скорый». Объяснение слова («снова это типа ещё раз», «Забыть —
  перестать помнить…») получает честную границу вместо «Не понял»:
  «Похоже, ты объясняешь слово…», а пример внутри объяснения не
  превращается в событие. Вопрос «Что такое X?» для неизвестного слова
  называет именно его: «Я пока не знаю, что такое снова». Просьба
  объяснить, встроенная в предложение («давай разберём, что такое
  снова»), распознаётся как вопрос об определении, а не как команда, и
  не упирается в отказ от действий. Первый человек
  теперь пишется в канонический USER-узел; `cleanup_user_nodes` сливает
  и старый личный концепт «пользователь», поэтому в графе остаётся один
  узел. Добавлены `answer_synonym`, `yes_synonym`, `ack_synonym`,
  `clarify_word_definition`; тесты `tests/test_m14_abstraction.py`.
- **Структурные синонимы и мета-вопросы (M15).** Связка «X — это Y» с
  разными частями речи (наречие + существительное) теперь даёт
  `synonym_of`, а не ошибку разбора: «опять - повторение». Сочинительные
  части предложения разбираются как отдельные клаузы («снова это опять, а
  опять это повторение» → два факта). Конструкция «слово X обозначает Y»
  пишет `X -[is_a]-> Y`, используя приложение/зависимое слово, а не
  служебное «слово». Вопросы «что значит / что означает …» принудительно
  считаются вопросами об определении и не уходят в yes/no. Вопросы о вере
  и мнении («ты в это веришь?», «что ты думаешь?») больше не отвечают
  справкой о Грише, а честно говорят: «Я не оперирую верой, я оперирую
  фактами». Тесты `tests/test_m15_language.py`.
- **Несколько событий, контекст и грамматика (M16).** Сочинительные
  глаголы делят общее подлежащее: «я сегодня и поспал и поел» даёт два
  события и два ребра `пользователь -[совершил]-> …`. Время события
  (`сегодня`, `07:00`) больше не создаёт узел `[сегодня в 07:00]`, а
  хранится в метаданных узла события и показывается в подсказке D3.
  Вопросы «о чём мы говорили?», «что мы обсуждали?», «что я рассказывал?»
  получают намерение `summarize_context` и пересказ до трёх последних
  событий/фактов: «Мы говорили о том, что ты поспал, а затем поел».
  Вопросы с грамматическими терминами («что такое глагол?», «какой
  падеж…?») получают `linguistic_limit`: «Я не разбираюсь в грамматике.
  Я — модель мира, я понимаю только факты и события». Тесты
  `tests/test_m16_context.py`.
- **Время без дублей, истории и статистика графа (M17).** Повторяющиеся
  части времени схлопываются с сохранением порядка: «сегодня утром
  сегодня в 7» → «сегодня утром в 07:00», и ответ больше не звучит как
  «Ты проснулся сегодня сегодня». Длинный рассказ (>25 слов) с
  событиями получает намерение `ack_story` и эмпатичные конструкции
  («Звучит как насыщенный день…», «Понимаю, это выматывает…»), а не
  короткое «А что было дальше?» на первую фразу. `TurnResult.stats`
  хранит `nodes_added`, `edges_added`, `nodes_activated`, а трасса CLI
  показывает `[граф: +N узлов, +M связей · активно: K]`. Тесты
  `tests/test_m17_story_stats.py`.
- **Приветствие с историей, «я» в вопросах и личные факты (M18).**
  «Привет бро, а я уже дома…» больше не обрывается коротким «Привет!»:
  если в реплике больше 15 слов или несколько событий, намерение —
  `ack_story`, конструкция `ack_story_with_greeting` («Привет! Ого, у
  тебя был насыщенный день…»). Короткое «Привет» остаётся приветствием.
  В вопросах «я/меня» сводится к узлу `пользователь`, а не `[я]`.
  Новый интент `answer_personal_fact`: «Где я сегодня был?», «Что я
  делал?», «Куда я зашел?» ищут прошедшие события пользователя и
  отвечают «Ты зашел в магазин», «Ты поел суп»; если событий нет —
  честное незнание. «По пути» не считается местом, а «живу в Москве»
  остаётся фактом, а не событием. Тесты `tests/test_m18_personal.py`.
- **Абсолютные даты, уникальные события и вопросы по времени (M19).**
  Относительные даты («сегодня», «вчера», «позавчера») и ISO-даты
  превращаются в абсолютную дату (`griga/perception/timeutil.py`).
  Узел события теперь называется `поел_2026-12-02` (или
  `поел_2026-12-02_12:00` при известном часе), поэтому одинаковая форма
  действия в разные дни больше не перезаписывает событие. Дата и
  подпись хранятся в метаданных (`date`, `date_label`), а объект события
  получает семантическое свойство: «поел суп» → `еда`, «зашел в
  магазин» → `место`. `answer_personal_fact` фильтрует события по дате
  из вопроса и отвечает «Вчера ты поел суп», «Сегодня ты зашел в
  магазин»; если за этот день событий нет — честное незнание.
  Добавлены конструкции `{WHEN} ты …`. Тесты
  `tests/test_m19_timeline.py`.
- **Причинно-следственные связи и ответ на «Почему?» (M20).**
  Новый тип связи `CAUSES` («вызывает»): причина — отдельное событие,
  следствие — событие или факт. Парсер находит «потому что», «так как»,
  «поскольку», «из-за» и «из-за того что», берёт главную часть как
  следствие, зависимую как причину и строит ребро
  `причина --CAUSES--> следствие`. У причины сохраняется готовая фраза
  (`metadata.phrase`) и дата, первое лицо переводится во второе:
  «мне нужна справка» → «тебе нужна справка». Новый интент
  `answer_why`: «Почему я пошел в военкомат?» → «Потому что тебе нужна
  справка.», «Из-за чего …?» → «Из-за того, что …». Если причины нет —
  честное «Я не знаю, почему это произошло». Конструкции
  `answer_why_cause`, `answer_why_reason`, `answer_why_unknown`; тесты
  `tests/test_m20_causality.py`.
- **Самосознание, транзитивные причины и рефлексия (M21).**
  При инициализации `Dialogue` создаётся узел `[Гриша]` и идемпотентная
  сид-модель себя: `IS_A → сущность`, `HAS_PROPERTY → разговорчивый`,
  `CAN → запоминать факты`, `CANNOT → писать код`, `CANNOT → ходить`.
  Новые связи `CAN` («умеет») и `CANNOT` («не_умеет»); сид-рёбра
  помечены `metadata.seed="self_model"` и не участвуют в волне активации.
  Интент `answer_abilities`: «Что ты умеешь?» → «Я Гриша. Я умею
  запоминать факты.», «Что ты не умеешь?» → «Я пока не умею писать код,
  я ведь модель мира.», «Кто ты?» объединяет обе стороны. `answer_why`
  теперь рекурсивно идёт по входящим `CAUSES` до трёх шагов и отвечает
  цепочкой «Потому что …, из-за этого …, а затем …». Интент
  `reflect_on_dialogue` («Что ты думаешь о нашем разговоре?», «Как тебе
  беседа?») находит самый частый объект последних событий/фактов и
  отвечает «Мне кажется, мы много говорили про …» либо «Мне запомнилась
  тема …». Новые конструкции `answer_abilities*`, `answer_why_chain*`,
  `reflect_*`; тесты `tests/test_m21_functional.py`.
- **ФИО, дискурсивные маркеры и «это» при коррекции (M22).**
  «Меня зовут Васильев Александр Ильич» и «Моё имя …» склеивают
  последовательность имён собственных в один узел
  `[Васильев Александр Ильич]`; отдельные части ФИО в граф не пишутся.
  Императивы восприятия «смотри / слушай / представь / гляди» в начале
  реплики считаются дискурсивными маркерами: они не создают интент
  отказа, а следующая за ними фраза разбирается как обычный факт.
  Глаголы речи в будущем времени («расскажу», «поведаю», «поделюсь») с
  «как» или «о» запускают `начать_рассказ`. Порядковое числительное
  перед существительным даёт составной узел `[второе имя]`, а не
  свойство `amod`. Для имён собственных расширена коррекция опечаток:
  «Алеександр» → «Александр», при этом обычные слова и корректные имена
  не меняются. Коррекция «Нет, это …» привязывает новый концепт к
  последнему объекту предыдущего хода: `[Васильев Александр Ильич]` —
  `is_a` → `[фамилия]`. Тесты `tests/test_m22_functional.py`.

### Known issues (M14)

- Baseline M14: **64/64 ходов (100%)**, все 5 сценариев проходят,
  инварианты графа 2/2, eval 20/20, `pytest` — 234 теста.
  Открытые долги — вне сценариев, см. `docs/DEBT.md`.

### Known issues (M15)

- Baseline M15: **64/64 ходов (100%)**, все 5 сценариев проходят,
  инварианты графа 2/2, eval 20/20, `pytest` — 247 тестов.
  Открытые долги — вне сценариев, см. `docs/DEBT.md`.

### Known issues (M16)

- Baseline M16: **64/64 ходов (100%)**, все 5 сценариев проходят,
  инварианты графа 2/2, eval 20/20, `pytest` — 259 тестов.
  Открытые долги — вне сценариев, см. `docs/DEBT.md`.

### Known issues (M17)

- Baseline M17: **64/64 ходов (100%)**, все 5 сценариев проходят,
  инварианты графа 2/2, eval 20/20, `pytest` — 267 тестов.
  Открытые долги — вне сценариев, см. `docs/DEBT.md`.

### Known issues (M18)

- Baseline M18: **64/64 ходов (100%)**, все 5 сценариев проходят,
  инварианты графа 2/2, eval 20/20, `pytest` — 275 тестов.
  Открытые долги — вне сценариев, см. `docs/DEBT.md`.

### Known issues (M19)

- Baseline M19: **64/64 ходов (100%)**, все 5 сценариев проходят,
  инварианты графа 2/2, eval 20/20, `pytest` — 285 тестов.
  Открытые долги — вне сценариев, см. `docs/DEBT.md`.

### Known issues (M20)

- Baseline M20: **64/64 ходов (100%)**, все 5 сценариев проходят,
  инварианты графа 2/2, eval 20/20, `pytest` — 294 теста.
  Причина извлекается по одному маркеру на предложение; транзитивный
  вывод причин и отрицательные события — вне сценариев, см.
  `docs/DEBT.md`.

### Known issues (M21)

- Baseline M21: **64/64 ходов (100%)**, все 5 сценариев проходят,
  инварианты графа 2/2, eval 20/20, `pytest` — 308 тестов.
  Цепочка причин ограничена тремя шагами и не объясняет ветвления;
  рефлексия опирается на последние 6 событий/фактов и не учитывает тон
  беседы; сид-модель себя общая для всех пользователей, см.
  `docs/DEBT.md`.

### Known issues (M22)

- Baseline M22: **64/64 ходов (100%)**, все 5 сценариев проходят,
  инварианты графа 2/2, eval 20/20, `pytest` — 329 тестов.
  Кореференция «это» упрощена до последнего объекта прошлого хода и не
  различает типы местоимений; расширенная коррекция имён ограничена
  словарём pymorphy2 и длиной до 12 символов, см. `docs/DEBT.md`.

## [0.1.0] — 2026-11-25

Первый релиз v0.1: граф знаний, активация, обучение, диалог на русском,
визуализатор, приватность, валидация, safety shell и eval.

### Added

- **Граф и хранилище (M0–M1)** — PostgreSQL-схема `users / nodes / edges`,
  модели `Node`/`Edge`, `KnowledgeGraph` с дедупликацией и индексами,
  `PostgresStorage` с upsert.
- **Восприятие (M2)** — `PerceptionParser` на UDPipe + pymorphy2 с
  эвристическим fallback; узлы, утверждения, маркеры; в граф пишутся
  только факты (не вопросы, не отрицания, не «наверное»).
- **Активация (M3)** — `Spreader` с формулой ADR-003, clamp, fan-effect,
  рабочая память top-K.
- **Диалог и генерация (M4)** — намерения `Intent`, банк конструкций
  `griga/speech/constructions.json`, мониторинг и максимум 3 попытки,
  grounded generation, CLI `griga chat`.
- **Обучение (M5)** — Хебб, `confirm/deny`, забывание; `Dialogue.learning`,
  `TurnResult.learned/forgotten`.
- **Визуализатор (M6)** — D3-страница активного графа, локальный
  HTTP-сервер на stdlib, CLI `griga visualize`.
- **Личные подграфы (M7)** — `UserDirectory`, изоляция по `owner_id`,
  CLI `griga users`, `--user` для чата и визуализатора.
- **Валидация и аудит (M8)** — `GraphValidator` (конфликты `is_a`/`part_of`
  получают низкую уверенность), таблица `graph_events`, CLI `griga history`.
- **Safety shell (M9)** — классы действий, approval-gate, блокировка после
  запрещённых попыток, пороги аномалий, CLI `griga safety`.
- **Eval (M10)** — `eval/corpus.txt`, `eval/questions.json`,
  `griga/evaluation`, `scripts/run_eval.py`; 20/20 вопросов.

### Docs

- ADR-001–006, 008–010, 014, 015 — accepted; ADR-009 дополнен полной
  схемой конструкций.
- README: быстрый старт, разделы по каждому модулю, структура проекта.

### Tests

- 144 теста: граф, PostgreSQL, парсер, активация, генерация, обучение,
  память, визуализация, валидация, аудит, safety, eval.

### Known limitations

- Один пользователь и только русский язык (ADR-015).
- Нет веб-поиска, исполнения кода и самоизменения — запрещено политикой.
- ADR-011 (лицензия), ADR-012 (один агент с ролями), ADR-013
  (причинность) остаются TBD и не блокируют v0.1.
- Рассказ о дне и сценарии диалога в eval — следующий этап.
