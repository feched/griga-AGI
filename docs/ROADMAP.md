# Roadmap

Короткий план развития. Подробные архитектурные решения — в
[`adr/`](adr/README.md), незакрытые долги — в [`DEBT.md`](DEBT.md).

> Статус на **02.01.2027**: **Phase 0 (блоки 0.1–0.9) закрыта; pre-Phase 1
> cleanups (пункты 2/4/5) приняты и закоммичены; следующая — Phase 1.**
> Ветка `foundation`: HEAD `6a25a01` = `origin/foundation`;
> `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c` (не тронуты).
> Версия пакета — `0.10.1`; новый релиз не присвоен; итоги — в
> [`CHANGELOG.md`](../CHANGELOG.md) (`[Unreleased]`).

## Phase 0 (0.1–0.9) — закрыта

Подробно — отчёты `bug-reports/phase0-0X/99-final-report.md`; сводка —
`bug-reports/phase0-09/99-final-report.md`. Итог: **1518 passed / 0 failed /
0 skipped** на 0.9 (после pre-Phase 1 — **1530 passed**), `-m pg` — 7 →
**8 passed**, регрессия 25 — 12 passed, `allowed=25`, `failed=0`, baseline
`09b0c2a9…` не перезаписан; **8 таблиц**; Даша **18/6**; «пользователь» —
**203/258** с оговоркой о pre-existing сессии `d9bc30c6…`; рабочая БД не
менялась (`core_sha256=f4c2e980…`); коммит 0.9 — `a9ff409`.

- **0.1 — инвентаризация и заморозка (29.12.2026):** тег `v0.10.1`, карта
  LLM-следов (`12-llm-traces.*`, 1661 совпадение в 271 файле), триаж
  130 DEBT (`13-debt-triage.*`), baseline 25 реплик
  (`14-regression-baseline.*`), инвентаризация мёртвого кода
  (`15-dead-code.*`, 90 записей: 27 candidate / 61 excluded_dynamic /
  2 needs_manual), self-model note; принят (ТС-01…ТС-07 PASS). ADR-052…
  059 ещё не существовали; входы — `bug-reports/phase0-01/…`.
- **0.2 — разграничение и достройка (29.12.2026):** `scope`/`origin`
  (CHECK) на `nodes`/`edges`, ACL-01…ACL-12, `ScopeViolationError`,
  карантин, слои `global/user/session/self/quarantine`, `EdgeService`
  (канон+зеркало, `promote`/`unpromote`, анонимизация), self-путь,
  `[trust]`/`[promotion]`, `scripts/migrate_0_2.py`; 51 новый тест;
  принят (ТС-01…ТС-10 PASS); **ADR-052** —
  [`adr/0052-scope-origin-acl.md`](adr/0052-scope-origin-acl.md).
- **0.3 — контракт метаданных сессии (30.12.2026):** пакет
  `griga/session/` (`SessionMeta`, `SessionBudget`, `Channel`,
  `TimeProvider`, `SessionRegistry`, `ResourceManager`), квоты/пул,
  таблицы `sessions`/`user_quotas`/`resource_pool`, `[sessions]`, запрет
  прямых часов (`test_0_3_no_direct.py`); 58 новых тестов; принят
  (ТС-01…ТС-10); **ADR-053** —
  [`adr/0053-session-metadata.md`](adr/0053-session-metadata.md).
- **0.4 — тело v0 (30.12.2026):** `relative_time.py`, JSONL-логи
  `griga.trace.v1`, `Environment`/`BackgroundLoop`/`Body` (заглушки),
  live-визуализатор D3, `chat --resume/--session`, команды `/status`,
  `/history`, `/sessions`, `/graph`, `/help`, `/exit`, `[logging]`,
  `[visualization]`; 65 новых тестов; принят (ТС-01…ТС-11); **ADR-054** —
  [`adr/0054-body-v0.md`](adr/0054-body-v0.md).
- **0.5 — realizer v0 без LLM (31.12.2026):** `ResponsePlan`/`PlanClaim`/
  `EpistemicStatus` (`griga/speech/plan.py`), `Realizer`
  (`griga/speech/realizer.py`), эпистемика `know/suppose/unknown`,
  `[generator] backend = "realizer"`, `[epistemic]`, 175 конструкций /
  36 интентов, только русский MVP; LLM полностью удалена (`stylist.py`,
  `[llm]`, `--llm-stylist`, `requests`); 18 целевых тестов
  (`no_llm`/`russian_only`/`construction_nodes` — 6/5/7); принят
  (ТС-01…ТС-12); **ADR-055** —
  [`adr/0055-realizer-no-llm.md`](adr/0055-realizer-no-llm.md).
- **0.6 — трассировка и объяснение (31.12.2026):** `answer_trace`
  (`NodeType.EVENT`, `kind="answer_trace"`, `service=True`), `service`-фильтр,
  объяснение без LLM (`/why`, «объясни, почему…»,
  `explain_templates.json`), purge/retention `retention_days = 7`;
  48 новых тестов; принят (12/12); **ADR-056** —
  [`adr/0056-answer-trace.md`](adr/0056-answer-trace.md).
- **0.7 — рефлексия v1 (01.01.2027):** гештальты (`kind="gestalt"`),
  «зуд» и приоритет, фон по `is_idle` только явным вызовом, сон-реплей по
  `answer_trace`, частная и общая (анонимные агрегаты) рефлексия,
  двухфазность; 74 новых теста; принят (15/15); **ADR-057** —
  [`adr/0057-reflection-v1.md`](adr/0057-reflection-v1.md).
- **0.8 — доверие-минимум (01.01.2027):** `edges.metadata["trust"]`,
  `trust_sources` (8-я таблица), `TrustManager`, начальные значения по
  `origin`, формулы, согласие и промоушен, аудит `trust_change`,
  `scripts/migrate_0_8.py`; 59 новых тестов; принят (14/14); **ADR-058** —
  [`adr/0058-trust-minimum.md`](adr/0058-trust-minimum.md).
- **0.9 — хвосты и закрытие Phase 0 (01.01.2027):** мёртвый код (25
  удалено + 2 устарели, `pyflakes griga scripts = 0`); `delete_user.py`
  (DEBT-015), ACL по умолчанию (D-05), `sweep_retention.py`, приватность
  create-аудита (whitelist/`metadata_sha256`/`redacted`),
  `reconcile_slots.py` (DEBT-101), DEBT-014/107/110/111, декларативный
  парсер (202 паттерна, `parser_patterns.json`, `NodeType.PATTERN` только
  системный in-memory граф, 76 `lexicon.runtime_*`, строгий AST-тест,
  DEBT-328), `scripts/check_all.py` + `.github/workflows/ci.yml` +
  `requirements-dev.txt`, `docs/DEBT.md`; 52 новых теста; принят
  (18/18 PASS); **ADR-059** —
  [`adr/0059-phase0-tail-cleanup.md`](adr/0059-phase0-tail-cleanup.md).

## Pre-Phase 1 cleanups — завершены (02.01.2027)

Приняты и закоммичены (`6a25a01` = `origin/foundation`); пункты 3 (живые
доки) и 6 (ADR 0.2–0.9) — зона пользователя, закрыты 02.01.2027
параллельно.

- **п. 2 — CLI `/reflect`:** `griga/interfaces/reflect_cli.py`; `/reflect`
  и `/help` в `cli.py`/`agent.py`; подкоманды
  `sleep|background|aggregate|general`; вывод — только счётчики/коды/
  короткие id; легаси и `enabled=false` — no-op; 11 тестов; top-level
  `python -m griga reflect --session` (M51) не изменён.
- **п. 4 — TZ-фикс:** только `tests/test_m13_events.py` и
  `tests/test_m16_context.py` переведены на фиксированные aware-UTC часы
  (`FIXED_NOW`); продакшн и `check_all.py` не менялись.
- **п. 5 — `[pg]`-тест `delete_graph_events`:** `tests/test_pre1_pg_delete_events.py`,
  только `GRIGA_TEST_DATABASE_URL`, без fallback и `truncate_all`;
  `-m pg` — 8 passed / 0 skipped.
- **Итог:** **1530 passed / 0 failed / 0 skipped** (1518 + 12 новых);
  `-m pg` — **8 passed, 1522 deselected, 0 skipped**; регрессия 25 —
  12 passed, `total=25 allowed=25 failed=0`, `json_sha256`
  `09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f` не
  перезаписан; `scripts/check_all.py` — `ИТОГ: OK`; рабочая БД не менялась;
  `main`/`origin/main` = `985463a`, тег `v0.10.1` → `518569c` не тронуты.

## Phase 1 — следующая

Фундамент готов (декларативный парсер, ACL по умолчанию, `delete_user`,
явный retention, безопасный create-аудит, CI/`check_all.py`). Вход —
`bug-reports/pre-phase1/99-final-report.md`; реестр — [`DEBT.md`](DEBT.md).
Пункты:

- **Остаточное ограничение Phase 0:** сырой `metadata.source`/`phrase`
  фактов в узлах/рёбрах (новые create-события очищены
  whitelist/`metadata_sha256`/`redacted`, старые не переписываются);
  миграция формата metadata фактов — Phase 1+ при необходимости.
- **Парсер:** future-tense и фразы вида «концерт в субботу»/«через час
  встреча» как факты (ограничение 0.4); `DEBT-106` (UDPipe-модель/анафора),
  `DEBT-113` (события/время), `DEBT-228` (метаязыковые объяснения).
- **Архитектурные и продуктовые долги:** `DEBT-001` (лицензия),
  `DEBT-003` (причинность и заземление), `DEBT-007` (критерии
  это/часть/свойство), `DEBT-013` (approval-gate/роли; Phase 1/2),
  `DEBT-005`, `DEBT-006`, `DEBT-009`, `DEBT-011`, `DEBT-102`
  (снапшоты/rollback), `DEBT-103` (версия схемы), `DEBT-112`
  (секреты/`.env`).
- **Инженерные хвосты:** отдельные метрики (после закрытия `DEBT-107` в
  0.9); `DEBT-109` (eval на PostgreSQL/регрессионный гейт); `DEBT-105`
  (конкурентный доступ); TZ date-boundary закрыт тестами в pre-Phase 1.

## Phase 2/4 — отложено

- **Мультиязычность (en/zh):** `DEBT-205`/`DEBT-328` — ru-паттерны и
  шаблоны; en/zh-контента и полной мультиязычности нет; Phase 2.
- **Полная trust-модель:** восстановление trust, история конфликтов,
  «скептичность по умолчанию», влияние `answer_trace`/Верификатора,
  кросс-пользовательские конфликты — Phase 2 (в 0.8 только минимум).
- **Масштабирование графа:** `DEBT-104` (граф целиком в памяти, нет
  пагинации/стриминга) — Phase 2/4.
- **Интерфейсы:** Telegram/VK/Discord/web (`DEBT-204`) — Phase 2/4.
- **CI:** библиотечная YAML-валидация `.github/workflows/ci.yml`
  (PyYAML отсутствует; сейчас структурный контрактный тест) — Phase 2/4.
- **Прочее:** фоновый цикл (`Environment`/`BackgroundLoop` — заглушки;
  Phase 1/3), потоки/диск `Body` (Phase 4), полная админка/роли
  (`DEBT-013`).

## История: релизы v0.4–v0.10 и LLM-этап (историческая справка)

> **Историческая пометка (02.01.2027):** разделы ниже описывают вехи до
> Phase 0. Упоминания LLM-стилиста, Ollama, Saiga, Qwen, `--llm-stylist`,
> `[llm]` и арбитра symbolic vs LLM относятся к историческому этапу
> версий ≤ 0.10.1. В блоке 0.5 Phase 0 LLM полностью удалена; актуальный
> режим — символический realizer без LLM (`[generator] backend =
> "realizer"`), только русский MVP. Эти разделы не являются текущим
> планом; см. ADR-055 ([`adr/0055-realizer-no-llm.md`](adr/0055-realizer-no-llm.md))
> и [`CHANGELOG.md`](../CHANGELOG.md).

## v0.4 — символическое ядро + LLM-стилист

- Граф знаний, волна активации, эпизодическая память.
- Строгий Верификатор и честный Fallback (M40).
- Обучение прямо в чате, «хирургический» парсер (M31–M36).

## v0.4.5 — Честный диалог (M45, закрыто)

- **Речь не становится фактом** (ADR-045): whitelist речевых
  предикатов, пропуск сводок инжеста, `dialogue_meta` для разговора о
  самом разговоре.
- **Не блокировать сказанное:** second-person restatement, `small_talk`
  для приглашений, отказ только при глаголе действия.
- **Честные пробелы:** `last_unknown_words` и интенты
  `check_understanding` / `объяснить_непонимание`; «да, всё понятно»
  после шумного текста больше не звучит.
- **Морфология без ложных лемм:** POS-aware `normal_form`, латиница,
  guard опечаток, `proper_name` для имён.
- **Личность:** имя и роль создателя — факты; «кто я?» отвечает именем;
  «Где я работаю?» отдельно от профессии.
- Живой лог M45: 25/25 ответов проходят Верификатор (было 7 блоков).
- Регрессия: 622 теста, `run_eval` 20/20, `run_multi_turn` 64/64.

## v0.4.6 — Source-aware dialogue (M46.1–M46.2, закрыто)

- **Source-aware perception** (ADR-046): `source="llm"` не создаёт фактов
  из мета-действий, событий и утверждений от первого лица; «ты» в ответе
  означает пользователя, а `HAS_PROPERTY` остаётся под Верификатором.
- **Ingest без первого лица:** «Я бы сказала так…» не пишет факты о
  пользователе; события и мета-действия ingest сохраняются. P1.2 закрыт
  тестом: «связанный с кем-то дружбой» не даёт ребро пользователя.
- **Routing:** вопрос важнее эмоции; «Ты можешь назвать меня другом?» —
  интент `confirm_relation` с ответом-согласием без записи рёбер.
- **Финальный текст LLM** не режется `strip_fillers`; филлеры остаются
  только в Верификаторе.
- Живой лог M46: 0/14 блоков, `FINAL == RAW` на всех allowed-ходах.
- Регрессия: 648 тестов, `run_eval` 20/20, `run_multi_turn` 64/64.

## v0.4.7 — Retrieval (M46.3, закрыто)

- **P1.1 — `is_a` в контексте:** `_llm_context` добавляет `is_a`-рёбра,
  инцидентные активным узлам, даже если второй конец не в top-K. На ходе 9
  при `top_k=5` в контексте есть `друг is_a человек` и
  `дружба is_a отношение`; тест — `tests/test_m46_retrieval.py`.
- **P1.3 — падежи в извлечении (закрыто):** «человеке — другом» из «забота
  о другом человеке» уже отсекался `_is_adjunct_modifier` после M46.1;
  добавлены регрессионные тесты для `user`/`llm`/`ingest`, отдельное
  правило не понадобилось.
- **P2.5 — `CAUSES` из «из-за того что»** перенесён в v0.5/M47: это
  отдельная болезнь извлечения, не retrieval (DEBT-253, DEBT-315).
- Регрессия: 656 тестов, `run_eval` 20/20, `run_multi_turn` 64/64, лог
  0/14 блоков.

## v0.4.8 — Quick wins M47 (закрыто)

- **M47.6 — `strip_fillers` разделён:** `strip_empathy_clauses` («Понимаю,
  что…», «Рад…») и `strip_discourse_markers` («Слушай, …», «Короче, …»)
  — разные функции; `strip_fillers` остаётся совместимой композицией.
  Диалог по-прежнему не режет финальный текст LLM; Верификатор снимает
  эмпатию отдельно от служебных слов. 12 тестов в
  `tests/test_m47_preprocessor.py`.
- **M47.7 — `CAUSES` из «из-за того что» (DEBT-315, закрыто):** реальный
  пример «Я устал из-за того, что плохо спал» давал `то --CAUSES-->
  устать` вместо причины из придаточного. В `_causal_pair` для «из-за
  того, что…» причина — глагол `acl`-придаточного, следствие — от
  «того»: служебное «то» больше не становится причиной; «потому что» не
  задето. 4 теста в `tests/test_m47_causes.py`.
- Регрессия: 672 теста, `run_eval` 20/20, `run_multi_turn` 64/64, лог
  0/14 блоков.

## v0.5 — Belief-state, ретракция и Верификатор (M47.1–M47.5, ADR-047)

**v0.5.0 — M47.1 + M47.2 (сделано):** 741 тест, `run_eval` 20/20,
`run_multi_turn` 64/64, лог 2026-12-14 — 0/14 блоков, лог 2026-12-16 с
персистентными фактами — 0/2 блоков и без «преподаватель».

- **M47.1 — Belief-ядро (сделано, код + тесты):** статусы
  `asserted`/`confirmed`/`negated`/`retracted` в `Edge.metadata` (без
  миграций), `Edge.status`/`is_active`/`is_retracted` (legacy
  `is_negated`), API графа `set_status`/`get_status`/`is_active` и
  `confirm_edge`; auto-confirm `asserted → confirmed` в `add_edge` при
  повторе в другом ходу (`asserted_by`/`asserted_turn`,
  `confirmed_by`/`confirmed_turn`/`confirmed_session_id`); Верификатор
  фильтрует белый список по активным статусам; новый интент
  `answer_belief` по статусам. 15 тестов в `tests/test_m47_1_belief.py`.
- **M47.2 — Ретрактция (сделано, код + тесты):** «я не обзор» →
  `retracted` (`retract_edge`/`restore_edge`, DEBT-308 и DEBT-316
  закрыты); `stale_reference` вместо галлюцинации, один retry и
  fallback «Я больше не считаю, что ты …»; кореференция имени
  пользователя и меток `работать`/`работать_в` в Верификаторе;
  `identity_target`/`occupation_target`/`profile_target` читают только
  активные рёбра, имя важнее профессии; служебная и модально-оценочная
  лексика не блокируется; имена в эвристическом парсере —
  `related_to`/`имя`, не `works_as`. 54 теста в `tests/test_m47_2_*.py`.
- **M47.3 — Изоляция сессий (v0.7.0):** `session_id`, scope
  `global`/`user`/`session`; `asserted`-идентичность сессионная,
  `confirmed` — пользовательская (DEBT-309).
- **M47.4 — Гранулярность Верификатора (v0.7.1):** claim-level,
  вырезание предложений, `partial=True`; эмпатия — мягкое содержание,
  не факт.
- **M47.5 — Арбитр symbolic vs LLM (v0.7.1):** `fact_coverage`,
  `SYMBOLIC_FIRST`, лог `ARBITER` только через `_trace`.

Остаётся в backlog (не входит в v0.5.0/v0.6.1):

- **Понимание во времени:** «ты понял?» смотрит на все реплики со
  времени последнего явного подтверждения, а не только на последний
  инжест (DEBT-311).
- **Оценки в обычных утверждениях:** «задача сложная» остаётся
  свойством, «мне сложно» — нет (DEBT-312).
- **`works_in` vs профессия** — перенесено из старого M46-плана.
- Мета-роутер: просьбы и эмоции всегда остаются в чате.
- Отрицания: «X — не Y» не требует несуществующей связи в графе.
- Fallback отвечает по узлам текущей реплики, а не по памяти.
- Шаблоны «Сколько X у Y?».
- Вложенные и многоклаузные причины (DEBT-253).

## v0.6 — Азбука: понимание языка через знания (M48, ADR-048)

**v0.6.0 — M48 (сделано):** 796 тестов, `pytest -k "hallucination"` 13
passed, `run_eval` 20/20, `run_multi_turn` 64/64, replay 2026-12-14 —
0/14 блоков, replay 2026-12-17 (первые 17 ходов с seed) — 0 блоков.

- **M48.1–M48.2 — азбука в графе:** `data/azbuka.json` (97 фактов:
  типы, определения, несовместимости, 42 служебных слова, 8 мета-лексем);
  идемпотентный `load_azbuka` (`asserted_by="azbuka"`, `confirmed`, вес
  1.0) не перезаписывает факты пользователя; `azbuka_ancestors`,
  `azbuka_incompatibilities`, `scripts/load_azbuka.py`. Служебные слова
  и мета-лексика скрыты из `find_visible_node`, рёбра азбуки не входят
  в волну активации `Spreader`; `GraphValidator` понимает иерархию
  `is_a` азбуки.
- **P0.1–P0.5 — парсер, типы и мета-лексика:** «вообще-то» не съедается
  до разбора; сокращения («ПО», «МГУ») — регистрозависимые `PROPERTY`,
  «по» — отдельный `CONCEPT`; междометия «блин», «ой» — служебные слова,
  не `unknown_words` и не субъекты; type check только для `is_a`:
  несовместимые рёбра получают `status="strange"` (неактивны, но
  остаются историей), «человек — действие», «я — улей/ночь/обзор»
  гасятся; мета-обороты («известно», «по сообщению», «кажется»,
  «наверное», «вероятно», «по-моему», «по-твоему») не становятся
  фактами и не блокируют ответы в Верификаторе.
- **P1.1–P1.4 — регрессии диалога:** старые `works_as` для имён
  помечаются `strange`; Saiga не здоровается в каждом ответе;
  «ты чувствуешь себя живым?» больше не даёт шаблон про веру; длинная
  реплика с одним unknown сохраняет факты, `CLARIFY` получает мягкий
  режим `small_talk`. Пользовательское определение приоритетнее
  фонового факта азбуки.
- **Тесты:** `test_m48_azbuka.py` (6), `test_m48_type_check.py`,
  `test_m48_service_words.py`, `test_m48_parser_fixes.py`,
  `test_m48_verifier_meta.py`, `test_m48_dialog_regression.py`; всего 796.

**v0.6.1 — M48: типы азбуки как is_a (сделано):** `load_azbuka` пишет
иерархию типов рёбрами `is_a`, парсер понимает типы азбуки как `is_a`;
3 новых теста в `tests/test_m48_type_check.py`.

**v0.6.2 — логи 2026-12-19 (сделано):** вопрос «чего ты перепутал» →
`CLARIFY`, а не факт; «сколько мне лет?» → `answer_age` по извлечённому
возрасту; «Привет, я саша» — приветствие и запись имени; регистр
сокращений («ПО») сохраняется в символических ответах; replay 2026-12-19
подтверждает фиксы. 13 тестов в `tests/test_m48_v062_fixes.py`.

## v0.7 — M47.3–M47.5 (ADR-047)

**v0.7.0 — M47.3: изоляция сессий (сделано):**
`Dialogue.session_id` (по умолчанию `uuid4().hex`), `scope`
`global`/`user`/`session` в `Edge.metadata`, `KnowledgeGraph.session_id` и
`for_session`; asserted-идентичность и `has_property` сессионны,
confirmed-идентичность — `user`, мировые и остальные личные факты видны
всем сессиям владельца. Подтверждение из другой сессии повышает scope и
пишет `confirmed_session_id`; audit-события получают `session_id`
(миграция `graph_events.session_id`). DEBT-309 и DEBT-310 закрыты.
15 тестов в `tests/test_m47_3_session.py`; в v0.8.x добавлен явный
`session_id` для `agent` CLI (раньше его не было, и asserted-имя могло
протекать между запусками `agent`).

**v0.7.1 — M47.4 + M47.5: claim-level Верификатор и арбитр (сделано):**
`ClaimVerdict` и поля `VerificationResult.claims`, `text`,
`dropped_sentences`, `partial`; вердикты
`supported | contradicted | unsupported | stale | soft`; предложения с
`contradicted`/`stale` (и `unsupported` в строгом режиме) вырезаются,
остаток отдаётся как `partial=True` / `reason="partial_drop"`;
`VERIFIER_DROP` и `ARBITER` пишутся только в trace. Арбитр
`_choose_response` сравнивает symbolic и LLM по `fact_coverage`,
`SYMBOLIC_FIRST = {confirm_relation, confirm_creator, answer_identity,
answer_belief}`, tie-break — новая эмоция LLM из `_EMOTION_LEXICON`,
иначе symbolic. 30 тестов в `tests/test_m47_4_claim_verifier.py` и
`tests/test_m47_5_arbiter.py`.

## v0.8 — M49: Мультиязычность

**v0.8.0 — M49 (сделано):** язык — параметр сессии (ADR-041): `language`
в профиле пользователя (по умолчанию `"ru"`), детектор
`ru / en / zh / unknown` и сверка языка в Верификаторе, промпт стилиста
на языке сессии и один retry при языковом сбое. M49 закрывает разрыв
между профилем и интерфейсами: `SUPPORTED_LANGUAGES`,
`normalize_language`/`coerce_language`, `UserDirectory.ensure(language=)`
и `set_language`, CLI `griga language ru|en|zh [--user ...]` и
`chat --language`, agent `--language` и `/language [код]`, язык в
`griga users`/баннере/`/status`, свойство `Dialogue.language` с
немедленным обновлением Верификатора. В не-русской сессии арбитр
предпочитает разрешённый LLM-ответ на языке сессии русскоязычному
symbolic (`ARBITER.reason="language"`). 25 тестов в
`tests/test_m49_language_profile.py`. Ограничение: UDPipe-модель,
парсер и символические шаблоны остаются русскоязычными (`DEBT-328`
partial); `en`/`zh` работают через профиль, Верификатор, промпт/retry
стилиста и разрешённый LLM-ответ.

## v0.9 — M50: Контекст и остаточная активация

**v0.9.0 — M50 (сделано, ADR-050):** контекст между ходами без
ассоциативной памяти и новых сущностей — только остаточная активация
поверх существующих рёбер графа.

- **M50.1:** `Spreader.step` и `Dialogue.activation_state`:
  `lingering_decay = 0.5`, `lingering_threshold = 0.02`,
  `lingering_max_depth = 8`. Прошлое состояние затухает, свежие узлы
  текущей реплики добавляются с clamp и только они запускают волну;
  узлы ниже порога вытесняются. Окно темы — естественное затухание
  (5–10 нейтральных ходов), а не фиксированный счётчик.
- **M50.2:** взвешенная волна по `edge.weight` с порогом и
  предохранителем глубины; типизированные `INCLUDES` («включает») /
  `EXCLUDES` («исключает»), секция `context` в `data/azbuka.json`
  (ЕГЭ → профильная математика/база включает, высшая исключает;
  всего фактов азбуки 100); парсер и конструкции `ack_includes` /
  `ack_excludes`.
- **M50.3:** `TurnSnapshot`, `Dialogue.session_history` (включая
  ingest), восстановление «Все те же» / «Всё те же» / «Те же»:
  прошлый финальный ответ, активные узлы top-k и активация без
  вызова стилиста; restore-ходы пропускаются.
- **M50.4:** персональный подграф активного события/действия —
  «Кто?» / «Какие?» / «Кто такие?» / «Кто сдает ЕГЭ?» →
  `answer_personal_subgraph`: люди из активных узлов, исключая
  общие типы и self-model; области `user`/`session`/`shared`
  фильтруются; `SCOPE_SHARED = "shared"` — заготовка (`DEBT-331`).
- **M50.5:** хук `Spreader.on_activate(node, context)` (no-op по
  умолчанию; `source` = `fresh`/`lingering`/`spread`, `node_id`,
  `turn_index`, `activation`, `user_id`, `session_id`, доп. контекст).
- 7 тестовых файлов `tests/test_m50_*.py` (90 тестов).
- **v0.9.1 — фикс роутера (M50.1):** явный запрос диалога и эмоции
  проверяются до длины; длинная эмоциональная реплика остаётся
  диалогом, длинный факт — ingest; `TURN_MODE: dialogue` в trace;
  `tests/test_m50_1_turn_router.py` (26 тестов).
- Мультиязычный профиль и сессии M49 (v0.8.0) сохранены; сессионные и
  пользовательские факты не протекают между сессиями/пользователями
  (M47.3).

## v0.10 — M51: Выводы, Reflection v0 (закрыто)

**M51 (v0.10.0, ADR-051):** пост-сессионная рефлексия без LLM и без
списков тем/слов; 5 операций (`repeat`, `conflict_triple`,
`conflict_slot`, `reaction`, `is_a_closure`), журнал эпизода
(`session_episode`) и аудит-событие `reflection` в графе, статус
`stale`, `python -m griga reflect --session <id>`, видимость изменённых
рёбер в `WorkingMemory` следующей сессии, 13 новых тестов (10 unit +
3 integration), отчёт `docs/reports/REFLECTION_V0_REPORT.md`.

Отложено на следующие вехи: полноценная логика общего доступа
(`scope=shared`, `DEBT-331`), подписчики на `Spreader.on_activate` и
выводы сверх `is_a`-замыкания. M50 (контекст и остаточная активация)
закрыта в v0.9.0; ассоциативная память, co-occurrence и Hebb-рёбра в
план не входят.

## Ранее реализовано — Битва моделей (M42)

- **Две локальные модели: Saiga для речи, Qwen для «почему»** (ADR-042).
- Saiga `ilyagusev/saiga_llama3:latest` — живой чат, эмпатия, точные
  факты; Qwen `qwen2.5:7b` — быстрый причинный ответ.
- Роутер по интенту в `LLMStylist.choose_model`; `router = false`
  оставляет одну модель.
- Мягкий откат на основную модель, если reasoning-модель недоступна.
- Таймаут 60 s под 8B-модель на CPU и трасса `LLM_MODEL`.

## Ранее реализовано — Умный Верификатор (M43)

- **Self-модель в графе** (ADR-043): десять фактов о Грише — класс,
  свойства, умения и ограничения; seed идемпотентен.
- **Мягкий режим self-интентов:** свойства и биография не сверяются,
  блокируется только подмена `is_a`.
- **Кореференция:** «которые» перепривязывается к антецеденту,
  гипероним подтверждает факт о ребёнке.
- **Препроцессор шума:** «как X, так и Y», повторы, ведущие
  заполнители, первое лицо в self-ответах.
- **Гипотезы и демонстратив:** «если бы» не сверяется по фактам,
  «Да, это X!» привязывается к теме вопроса.
- Живой лог M41: 4/4 ранее заблокированных правильных ответа прошли.

## Ранее реализовано — Верификатор, который понимает язык (M44)

- **Лемматизация сравнения** (ADR-044): `pymorphy2` выравнивает
  «мелатонин» и «мелатонина»; составные леммы и даты не трогаются.
- **Мягкие режимы:** `definition`, `tell_story`, `answer_why`,
  `small_talk`; жёсткими остаются Safety, язык и подмена класса.
- **Интенты болтовни:** «давай поговорим», короткая реплика,
  «ты пока не знаешь X»; «расскажи всё, что знаешь» — о себе.
- **Число из инжеста:** «около восьми часов» → `count = 8`;
  «Сколько часов?» отвечает по текущей реплике.
- Живой лог сна: 10/10 ранее заблокированных правильных ответов прошли.
