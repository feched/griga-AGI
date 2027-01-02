# ARCHITECTURE — Griga AGI

> Статус: актуально для **Phase 0 (блоки 0.1–0.9) и pre-Phase 1 (пункты 2/4/5)** на **02.01.2027**.
> Ветка `foundation`: HEAD `6a25a01` = `origin/foundation`; версия пакета — `0.10.1` (новый релиз не присваивался).
> Версия парадигмы: 0.1 (ADR-015).
> Связанные доки: [VISION.md](VISION.md), [GLOSSARY.md](GLOSSARY.md),
> [USAGE.md](USAGE.md), [ROADMAP.md](ROADMAP.md), [DEBT.md](DEBT.md),
> [`adr/`](adr/README.md), [`CHANGELOG.md`](../CHANGELOG.md).

Документ описывает, **как система устроена сейчас**: структуру графа,
модули, поток хода диалога и принятые ограничения. Исторические решения —
в ADR и CHANGELOG; нерешённые вопросы — в DEBT.

## 0. Парадигма

Гриша — **символическое ядро без LLM**:

- знания хранятся только в графе знаний (узлы и рёбра);
- мышление — распространение активации по графу (`Spreader`) и
  символический вывод по рёбрам; рефлексия пересматривает граф
  детерминированными операциями;
- обучение — изменение структуры графа: парсер и рефлексия создают факты
  и выведенные рёбра, Хебб усиливает существующие рёбра, забывание
  ослабляет их;
- ответ строит **`Realizer`** (`griga/speech/realizer.py`) из плана ответа
  `ResponsePlan` с эпистемическим статусом `know` / `suppose` / `unknown`;
  текст собирается из конструкций банка (данные) и слотов активных узлов
  графа;
- **Верификатор** (`griga/speech/verifier.py`) проверяет **текст
  realizer'а** до показа пользователю: safety → язык → claims/числа/
  stale/retracted/self; при вырезании нарушивших предложений действует
  `partial_drop`, при отказе — fallback из данных.

**Историческая справка.** До блока 0.5 (31.12.2026) в проекте
существовала локальная LLM-стилизация (Ollama, Saiga/Qwen; ADR-042) и
арбитр «symbolic vs LLM» по `fact_coverage`. В блоке 0.5 LLM-инфраструктура
**полностью удалена** (ADR-055): нет `stylist.py`, секции `[llm]`,
`--llm-stylist`, `requests`, промптов и LLM-событий логов;
`[generator] backend = "realizer"` — единственный допустимый backend.
Ollama/Saiga/Qwen/LLM-стилист/арбитр не используются в текущем коде.

Биология — метафора, не цель: нейроны и нейромедиаторы не моделируются.
Новые рёбра создают восприятие и рефлексия; Хебб только усиливает
существующие рёбра.

## 1. Граф знаний

### 1.1. Узлы

`Node` (`griga/graph/node.py`): `name`, `node_type`, `metadata`, `id`
(UUID), `owner_id` (UUID или `None` — общий/системный слой), `confidence`,
`created_at`, `updated_at`, `scope`, `origin`.

`NodeType`: `concept`, `relation`, `property`, `intent`, `construction`,
`user`, `self`, `event`, `pattern`. Типы — перечисление, а не фиксированная
онтология сущностей:

- `USER` — личный узел пользователя, `SELF` — узел Гриши, `EVENT` —
  эпизодическое событие/служебный узел-событие (`session_episode`,
  `reflection`, `answer_trace`, `gestalt`, `dream_replay`,
  `reflection_aggregate`, `general_reflection` — через `metadata.kind`);
- `CONSTRUCTION` (блок 0.5) и `PATTERN` (блок 0.9) — только системные
  in-memory графы (`construction_nodes.py`, `pattern_nodes.py`), в
  пользовательский граф и PostgreSQL не пишутся;
- `PROPERTY` — свойство/признак.

Метаданные узла — свободный JSON: `pos`/`form`, `source`, `seed`
(например, `self_model`), `language`, `scope`/`origin`, `kind`, `service`,
даты события и т. д. Узел-событие — обычный узел графа; отдельной таблицы
эпизодов нет.

### 1.2. Рёбра

`Edge` (`griga/graph/edge.py`): `source_id`, `target_id`, `relation_type`,
`weight` (`0.05…1.0`), `id`, `owner_id`, `metadata`, `created_at`,
`updated_at`, `scope`, `origin`.

`RelationType` (`griga/graph/relations.py`): `is_a`, `part_of`,
`has_property`, `related_to`, `synonym_of`, `causes`, `can`, `cannot`,
`works_as`, `works_in`, `includes`, `excludes`.

Служебные поля — в `metadata`:

- `status`: `asserted` / `confirmed` / `negated` / `retracted` / `strange` /
  `stale`. Активны только `asserted` и `confirmed`; остальные — история и
  не попадают в ответы, белый список Верификатора и волну. Отдельного
  булева «negation-флага» нет: отрицание — это `status=negated`.
- `label` (русская метка), `source`, `asserted_by`, `asserted_turn`,
  `confirmed_by`, `confirmed_turn`, `confirmed_session_id`,
  `retracted_by`/`retracted_turn`, `negated_by`,
  `validation`/`conflicts_with`/`conflict_reason`,
  `trust`/`distinct_owners`/`conflict`/`consent`, `session_id`
  (`scope=session`), `mirror_of`, `promoted_from`/`promoted_by`/
  `promoted_at`, `anonymized`, `kind`/`weak`, `seed`.

Повторное утверждение того же ребра не создаёт дубль: `Graph.add_edge`
находит существующее ребро и поднимает `asserted → confirmed` (M47.1).
Коррекция/отрицание переводит старое ребро в `negated`, а «я не X» о
личной идентичности — в `retracted` (M47.2); `restore_edge` возвращает
ребро.

### 1.3. Слои scope/origin и ACL (ADR-052, блок 0.2; D-05 закрыт в 0.9)

`scope` — слой видимости: **`global` / `user` / `session` / `self` /
`quarantine`**. Допустимые слои узлов — `global/user/self/quarantine`
(у узлов нет слоя `session`), рёбер — все пять.

| Слой | `owner_id` | Что лежит |
|---|---|---|
| `global` | `NULL` | мировые факты из ingest/системы/промоушена; self-core (`origin='system'`) |
| `user` | UUID пользователя | личные факты и постоянные сведения о пользователе |
| `session` | UUID пользователя или `NULL` | временные факты в рамках `session_id` |
| `self` | `NULL` | динамическая self-модель агента (не сид) |
| `quarantine` | `NULL` | «мировые» утверждения пользователя до промоушена |

`origin` — происхождение: **`system` / `legacy` / `user` / `promoted` /
`inferred`**. `shared` — легаси-слой M50: новые записи `shared` не
пишутся (нормализуются `EdgeService` или отклоняются CHECK в БД);
константа/фильтрация — заготовка (`DEBT-331`).

Срез чтения по умолчанию: `global` + `user:{я}` + `session:{моя сессия}`;
`include_self=False`, `include_quarantine=False`; `user:{other}` не
читается никогда. Self-путь (`SelfFactsProvider`, `griga/self_view.py`)
видит `self` только в self-ветке.

ACL по умолчанию — **`KnowledgeGraph(enforce_acl=True)`** (блок 0.9):
проверка записи действует **всегда**, независимо от `owner_id`;
`scope="global"` без владельца разрешён только при
`origin in {"system", "promoted"}` или явном `system_context=True`,
иначе `ScopeViolationError`. `system_context=True` вместе с `owner_id` →
`ValueError("system_context requires owner_id=None")`. `enforce_acl=False` —
только явный тестовый escape и в `griga/`/`tests/` не используется.
Мировые утверждения пользователя через `materialize` получают
`scope="quarantine"`, `owner_id=NULL`; промоушен поднимает их в `global`
(`origin="promoted"`) после проверки trust/согласия.

### 1.4. Канон, зеркало и `EdgeService`

`griga/graph/edge_service.py::EdgeService` — единая точка мутаций рёбер и
прослойка канона/зеркала (ADR-052):

- каноническое ребро живёт в слое владельца субъекта; зеркало — в целевом
  срезе с `metadata.mirror_of = canonical.id`;
- `ensure_mirror` создаёт/обновляет зеркало идемпотентно, `sync_batch`
  синхронизирует пакет, `reconcile_mirrors` чинит расхождения;
- `mirror_of` не считается отдельным фактом: дедупликация, trust и ответы
  не удваивают канон;
- через сервис идут `add_edge`, `confirm_edge`, `negate_edge`,
  `retract_edge`, `restore_edge`, `set_status`, `update_weight`,
  `promote`/`unpromote`, `compute_trust`;
- промоушен поднимает ребро из `quarantine` в `global` с
  `origin="promoted"`, событием `promote` и анонимизацией личных ключей
  (`source`/`session_id`/`contributors` удаляются, `anonymized=True`);
  `unpromote` возвращает в `quarantine`/`legacy`; системные рёбра
  (`origin="system"`) не промоутятся и не откатываются;
- авто-промоушен: только `quarantine`, `auto_promote=true`,
  `require_manual_confirm=false`, нет конфликта/ретракции,
  `distinct_owners >= min_distinct_owners (2)`,
  `trust >= trust_threshold (0.7)`, согласие `has_consent`, концы не
  персональные; при конфликте пишется `trust_penalty`, промоушен не
  выполняется.

### 1.5. Хранение

- Долговременное хранилище — **PostgreSQL** (`griga/storage/schema.sql`),
  **8 таблиц**: `users`, `nodes`, `edges`, `graph_events`, `sessions`,
  `user_quotas`, `resource_pool`, `trust_sources`. Метаданные — JSONB;
  `scope`/`origin` — колонки с CHECK-ограничениями.
- Индексы: `nodes` — `lower(name)`, `type`, `owner_id`, уникальные ключи
  по `(lower(name), type)` для `global`/`user`/`self`/`quarantine`;
  `edges` — `source_id`, `target_id`, `owner_id`, `relation_type`,
  частичные уникальные индексы по слоям; `graph_events` —
  `entity_type`/`entity_id`, `created_at`, `session_id`, `scope`.
- В процессе `KnowledgeGraph` (`griga/graph/graph.py`) держит узлы/рёбра
  в памяти с dict-индексами и фильтрует видимость по `owner_id`, `scope`,
  `session_id` (`for_session`, `find_visible_node`).
- **Pattern- и construction-узлы** живут только в системном in-memory
  графе (`MemoryStorage`, `system_context=True`, `scope="global"`,
  `origin="system"`, `service=True`, `owner_id=None`); в рабочей БД их 0.
- **JSONL-логи** пишутся в `logs/` (schema `griga.trace.v1`), **не в
  граф** (`DEBT-104`); текстовый trace — `logs/session_*.txt`.
- `graph_events` — журнал аудита изменений (не эпизодическая память):
  `entity_type`, `entity_id`, `action`, `before`, `after`, `source`,
  `session_id`, `owner_id`, `scope`, `created_at`. Для `action="create"`
  пишется белый список (`id`, тип/владелец/слой, `status`,
  `metadata_keys`, `metadata_sha256`, для узла `name_sha256`, для ребра
  `source_id`/`target_id`), `source` — короткий код или `redacted`;
  сырые `metadata.source`/`phrase` в самих фактовых узлах/рёбрах остаются
  остаточным ограничением Phase 0 (миграция — Phase 1+).
- Транзакционной атомарности записи графа и аудита нет; принято как
  ограничение single-process, подвисшие слоты закрываются
  `ResourceManager.reconcile` (`DEBT-101` закрыт в 0.9). Снапшотов/rollback
  и версии схемы нет (`DEBT-102`, `DEBT-103`).

### 1.6. Схема метаданных узлов и рёбер (DEBT-303)

Метаданные — свободный JSON; обязательные/типовые поля (блоки 0.2–0.9):

- **Узел** (`Node.metadata`): `source` (короткий код или исходный текст
  факта — остаточное ограничение Phase 0), `phrase`/`description` (текст
  происхождения), `pos`/`form`, `seed` (`self_model`), `azbuka_section`,
  `case_sensitive`, `language`, `scope`/`origin` (дублируются колонками,
  0.2/0.4), `kind` для служебных узлов (`gestalt`, `answer_trace`,
  `dream_replay`, `reflection`, `session_episode`, `reflection_aggregate`,
  `general_reflection`), `service: bool`, `created_at` (ISO для
  `answer_trace`), `date`/`date_label`/`time` (события M19),
  `action`/`action_form`, `schema`.
- **Ребро** (`Edge.metadata`): `status`, `label`, `source`,
  `asserted_by`/`asserted_turn`, `confirmed_by`/`confirmed_turn`/
  `confirmed_session_id`, `retracted_by`/`retracted_turn`, `negated_by`,
  `validation`/`conflicts_with`/`conflict_reason`, `trust` (0.8),
  `consent`, `distinct_owners`, `conflict`, `session_id`
  (`scope=session`), `mirror_of`, `promoted_from`/`promoted_by`/
  `promoted_at`, `anonymized`, `kind`/`weak`, `seed`, `inferred`.
- **Pattern-узел** (`NodeType.PATTERN`, только системный in-memory граф):
  `schema` (`griga.parser_patterns.v1`), `pattern_id`, `kind`
  (`lexicon|regex|syntax|ontology|frame`), `language`, `priority`,
  `enabled`, `match`, `emit`, `bank_version`, `source`, `order`,
  `service=True`.
- **Construction-узел** (`NodeType.CONSTRUCTION`, только системный
  in-memory граф): `intent`, `template`, `graph_pattern`, `slots`,
  `weight`, `emotion`, `yes_no`, `label`, `user_only`, `greeting`,
  `bank_version`, `source`, `order`.
- **Audit-событие create** (`graph_events.after`): белый список — `id`,
  тип/владелец/слой, `metadata_keys`, `metadata_sha256`; сырые значения
  metadata и имена не пишутся.

## 2. Активация и рабочая память

`Spreader` (`griga/thinking/spreader.py`) — численная модель «мышления»:

- параметры `config.toml [activation]`: `decay = 0.85`, `threshold = 0.1`,
  `max_depth = 3`, `clamp = 1.0`, `fan_effect = true`;
- передача: `A(neighbor) += A(current) * W(edge) * decay /
  max(2, log1p(degree))`, затем clamp до `1.0`;
- в волне участвуют только активные рёбра мира; рёбра азбуки,
  self-model-сида и `EXCLUDES` не проводят активацию, из азбуки
  проводится только `INCLUDES`;
- служебные узлы (`metadata.service=True` или `kind` из
  `answer_trace`/`session_episode`/`reflection`) исключаются из
  активации, тем и Верификатора (`griga/tracing/marks.py`);
- `top_k = 5` — размер рабочей памяти для генерации (`config.toml
  [memory]`).

### 2.1. Остаточная активация M50 (ADR-050)

Между ходами состояние не сбрасывается: `prior * lingering_decay (0.5)`,
значения ниже `lingering_threshold (0.02)` вытесняются (примерно 5–6
нейтральных ходов). Свежие seed-узлы текущей реплики добавляются с clamp
`1.0` и только они запускают волну; глубина волны ограничена
`lingering_max_depth = 8`. Отдельного детектора смены темы нет — окно
темы задаётся естественным затуханием и порогом.

`Dialogue` хранит `activation_state`, `session_history` (`TurnSnapshot`:
активные узлы top-k, активация, символический и финальный ответ, план
ответа) и `recent_facts`/`recent_events` (последние 6). Запрос «Все те же»
/ «Всё те же» / «Те же» восстанавливает прошлый финальный ответ из снимка
без вызова realizer'а. Хук `Spreader.on_activate(node, context)` — no-op по
умолчанию.

## 3. Восприятие

Два парсера (`griga/perception/`), оба — на декларативном банке паттернов
(блок 0.9, DEBT-328):

- **FastParser** (`parser.py`) — основной ход диалога: UDPipe
  (`data/models/russian-syntagrus-ud-2.5-191206.udpipe`, при отсутствии
  модели — эвристический fallback на pymorphy2) + pymorphy2 + правила из
  pattern-банка для вопросов, маркеров, определений, личных фактов,
  контекстных глаголов и т. д. (`ParseResult`: `nodes`/упоминания,
  `statements`, `markers`, `events`, `error`).
- **DeepParser** (`deep_parser.py`) — сложные конструкции для ingest и
  длинных реплик чата: придаточные, пассив, причины (`causes`),
  кореференция (внутри предложения и по `previous_tree` предыдущего
  предложения), составные термины (`оксид железа` через
  `nmod`/`compound`), владение «у X есть Y», события, ФИО и т. п.

Декларативный банк (`griga/perception/parser_patterns.json`, схема
`griga.parser_patterns.v1`): **202 паттерна** — `lexicon` 139, `regex` 43,
`ontology` 15, `frame` 5; все `language="ru"`, из них 76
`lexicon.runtime_*`. Pattern-узлы (`NodeType.PATTERN`) загружаются
`pattern_nodes.py` (`load_pattern_graph`, `sync_pattern_nodes`,
`pattern_from_node`) только в системный in-memory граф; кэш и компиляция
regex — `pattern_bank.py` (ключ `(resolved_path, mtime_ns, size)`), движок —
`pattern_engine.py` (язык-независимые `PatternContext`/матчеры/`emit`).
`enabled=false` отключает правило; изменение pattern-узла меняет разбор
без правки кода. `parser.py` и `deep_parser.py` не содержат кириллических
не-docstring литералов и `re.compile` (строгий AST-тест
`tests/test_0_9_parser_patterns.py`); `data/azbuka.json` остаётся
отдельным декларативным источником.

`apply_parse` (`materialize.py`) пишет в граф только утверждённые факты
из `statements`. По умолчанию (`include_all_mentions=False`) узел
создаётся только в момент создания ребра — для субъекта и объекта факта;
упоминания из вопросов и «шумные» слова в граф не попадают (M36).
Тип-чек M48 гасит несовместимые `is_a` в `status=strange`; повторные
факты дедуплицируются; `source`-aware правила M46 не дают чужому/LLM-тексту
создавать факты о пользователе/мире; новые записи получают ненулевые
`scope`/`origin` (дефолты `griga/graph/layers.py`).

Относительное время — `griga/session/relative_time.py`
(`resolve_relative`, `describe_relative`, `format_moment`,
`RelativeTimeResolver`): «сегодня/вчера/позавчера/завтра/послезавтра»,
длительности «через N минут/часов/дней/недель», дни недели, ISO-даты;
все вычисления от aware `now` через `TimeProvider`. **Ограничение:**
будущие события («концерт в субботу», «через час встреча») как факты
парсер пока не разбирает — доработка Phase 1.

### 3.1. Обучение в чате (M32 / M50.1)

`Dialogue._is_learning_text` выбирает режим хода:

1. сначала проверяются явный диалоговый запрос, эмоции и мета-разговор —
   они всегда остаются диалогом;
2. затем длина: ingest при `> 3` предложений или `> 200` символов, либо
   `≥ 2` предложений и `≥ 100` символов;
3. иначе — диалог.

Режим пишется в trace (`TURN_MODE: dialogue` / `ingest`), в
`TurnResult.mode` — `chat` / `ingest`. Длинная эмоциональная реплика
остаётся диалогом, длинный факт уходит в ingest.

## 4. Обучение, убеждения и рефлексия

- **Хебб** (`griga/learning/hebb.py`): после хода рёбра между узлами
  рабочей памяти усиливаются по `Δw = η * A_A * A_B`, `η = 0.05`; новые
  рёбра не создаются.
- **Коррекция** (`supervised.py`): `supervised_delta = 0.2`, вес зажат в
  `[0.05, 1.0]`.
- **Забывание** (`forgetting.py`): раз в `forgetting_every_turns = 1000`
  ходов все веса умножаются на `0.99`, не ниже `min_weight = 0.05`.
- **Убеждения** (M47.1): статусы в `Edge.metadata`, повтор повышает
  `asserted → confirmed`, Верификатор фильтрует белый список по активным
  статусам; ретракция/отрицание гасят рёбра, `trust` штрафуется через
  `TrustManager`.

### 4.1. Рефлексия v0 (M51, ADR-051)

Пост-сессионный пересмотр графа без генеративной модели по журналу
эпизода (`SessionEpisode` — `NodeType.EVENT`, `kind="session_episode"`).
Пять детерминированных операций: `repeat`, `conflict_triple`,
`conflict_slot`, `reaction`, `is_a_closure`. Рефлексия пишет узел-событие
`kind="reflection"` и идемпотентна по `episode_id`; запускается в
`Dialogue.close_session()` и вручную:

```powershell
python -m griga reflect --session <session_id>
```

### 4.2. Рефлексия v1 (блок 0.7, ADR-057)

- **Гештальты** — обычные узлы `NodeType.EVENT` с
  `metadata.kind="gestalt"`, `schema="griga.gestalt.v1"`, `scope="user"`,
  `owner_id`, `origin="inferred"`, `service=False`, opaque-имя
  `gestalt_<16hex>`, без контентных рёбер и seed; дедупликация по opaque
  `dedup_key` (хэши id/кодов), лимит `max_open_gestalts = 200`.
  Открытие — по `AnswerTrace` (verdict `unsupported`/`contradicted`/
  `unverified`/`dropped`) и `ReflectionReport` M51 (`conflict_triple`);
  закрытие — по `supported`/`soft` или подтверждению M51; переоткрытие без
  дубля.
- **«Зуд» (Зейгарник) и приоритет:**
  `itch = tension*itch_tension_weight + min(occurrences,12)*
  itch_occurrence_weight + min(age_hours,168)*itch_age_weight`; веса и
  потолки — в `[reflection]`. Зуд влияет только на приоритет и триггеры,
  не на активацию `Spreader` и не на ответы; `decide_priority` сортирует
  открытые гештальты по `(-itch, opened_at, gestalt_id)`.
- **Двухфазность:** фаза A в моменте — `MomentReflection.observe(...)`
  вызывается в `Dialogue._turn_body` сразу после `_record_answer_trace`
  до learning; фаза B в `close_session`: эпизод → `registry.close` → M51
  `Reflection.run` → пост-сессионная рефлексия v1 (чтение трасс сессии до
  purge, сверка гештальтов, сон-реплей) → `purge_answer_traces` 0.6.
- **Сон-реплей** (`DreamReplay`): читает `answer_trace` до purge;
  `gestalt_review`, `reinforce_supported` (вес × `1.05`, при
  `≥ dream_min_supported_mentions=2` различных упоминаниях
  `asserted → confirmed`), `soften_contradicted` (вес × `0.95`);
  `dream_max_ops = 50`; рёбра, затронутые M51, и `exclude_edge_ids` не
  трогаются; событие `NodeType.EVENT`, `kind="dream_replay"`,
  `service=True`, `scope="user"`, идемпотентность по `(owner_id,
  session_id)`. Триггер — решение-правило (в `close_session` или явный
  `Dialogue.sleep_replay()`), не таймер.
- **Фон по `is_idle` только явным вызовом:** источник —
  `SessionMeta.is_idle_at(now)` / `SessionRegistry.idle(now)`, порог
  `[sessions] idle_threshold_seconds = 1800`; проверка —
  `Dialogue.maybe_background_reflection()`, `BackgroundTrigger.check(...)`
  или CLI `/reflect background`. `Dialogue.turn` фон не проверяет; фонового
  цикла, потоков, таймеров и `sleep` нет (`Environment`/`BackgroundLoop` —
  заглушки, Phase 1/3). Решение: idle-сессия владельца + открытые
  гештальты + топ-`itch >= max(priority_threshold, background_min_itch)` +
  по сессии ещё не было `dream_replay`; иначе `skipped=True` с причинами,
  граф не меняется.
- **Частная и общая:** частная работает во владельческом графе (`user:{id}`
  и, по флагам, `self`/`quarantine`), пишет только `scope="user"`, ACL не
  обходит; общая (`GeneralReflection.run(AggregateSnapshot)`) читает только
  глобальные бакеты (`scope="global"`, `owner_id=None`,
  `kind="reflection_aggregate"`, `service=True`) с анонимными
  счётчиками/кодами — без UUID, имён, текста, `claim_hash`, `owner_id`,
  `session_id`; считает `totals`/`ratios`/`top_relation_code`. Запись
  глобальных бакетов/итога (`reflection_aggregate_global`,
  `general_reflection_global`) идёт через `system_context=True`.
- **CLI `/reflect`** (`griga/interfaces/reflect_cli.py`, общий для `chat` и
  `agent`): `/reflect` — сводка сессии,
  `/reflect [sleep|background|aggregate|general|help]` — сон-реплей,
  проверка простоя, запись анонимного агрегата, общая рефлексия, справка.
  В легаси-сессии без `SessionMeta`/`SessionRegistry` или при
  `[reflection] enabled=false` — guard-сообщение; вывод только счётчики,
  коды и короткие id.
- **Retention:** `[tracing] retention_days = 7` не меняется; автосвип
  отсутствует; `close_session` чистит трассы своей сессии после
  рефлексии; явный свип — `scripts/sweep_retention.py`.

## 5. Генерация ответа

`Generator` (`griga/speech/generator.py`) работает только по графу и
данным банка:

1. `choose_intent` (`intents.py`) выбирает намерение (`Intent`) по
   правилам/маркерам/состоянию графа; `IntentDecision.reason` объясняет
   выбор. Эмбеддингов и LLM-классификатора интентов нет.
2. Кандидаты строятся из конструкций `griga/speech/constructions.json`
   (данные: **175 конструкций, 36 интентов**) или специализированных
   методов генератора; слоты склоняются через pymorphy2; банк загружается
   в системный in-memory граф `construction`-узлов
   (`construction_nodes.py`), в рабочую БД не пишется.
3. Мониторинг (анти-повтор, согласованность с контекстом) до
   `max_attempts = 3`.

### 5.1. Realizer v0 и план ответа (блок 0.5, ADR-055)

`Realizer` (`griga/speech/realizer.py`) получает результат `Generator`,
рабочую память, контекст и строит `ResponsePlan` (`griga/speech/plan.py`,
schema `griga.response_plan.v1`):

- `PlanClaim`: субъект, отношение, объект, `label`, `epistemic`,
  `status`/`origin`/`scope`/`confidence`, `source_edge_id`,
  `source_node_ids`, `in_text`, `dropped_by_verifier`;
- `EpistemicStatus`: `know` / `suppose` / `unknown`; пороги —
  `config.toml [epistemic]`: `know_threshold = 0.7`,
  `suppose_threshold = 0.3` (`suppose <= know`, иначе `ValueError`);
  `unknown` — нет активного опорного ребра или `confidence <
  suppose_threshold`; `know` — `confirmed` или `origin in
  {system, promoted}`, либо `asserted` от `user`/`legacy` с
  `confidence >= know_threshold`; `suppose` — остальные активные claims
  (`inferred`, `confidence < know_threshold` и т. п.);
- `unknown`/`—` и `dropped_by_verifier` не входят в
  `ResponsePlan.allowed_statements()` — белый список Верификатора; статус
  не печатается маркерами в скобках: незнание идёт через конструкции
  `признать_незнание`/`уточнить`, оговорки — через `ответить_с_оговоркой`;
- **fallback из данных:** тема (`topic_node_id` → активный узел реплики →
  `used_node_ids[0]`) → активное видимое ребро темы → construction-узел с
  тем же отношением/направлением (`fallback="node_template"`) → при
  отсутствии ребра/конструкции construction-узел `признать_незнание`
  (`unknown_topic`/`unknown_generic`, `fallback="unknown"`). Строк-шаблонов
  ответа в `realizer.py` нет (проверяется сканером теста);
- `[generator] backend = "realizer"` — единственный допустимый backend;
  любое другое значение — `ValueError` при `load_config`;
- `TurnResult.plan` и `TurnSnapshot.plan` содержат план; в JSONL пишутся
  события `RESPONSE_PLAN` и `REALIZER_FALLBACK`;
- только русский MVP: `en`/`zh`-конструкций и заглушек нет (Phase 2).

### 5.2. Верификатор (M29/M40/M43/M44/M47.4; 0.5)

`Verifier` (`griga/speech/verifier.py`) проверяет **текст realizer'а** в
строгом режиме (`Dialogue._realize` вызывает
`verify(plan.text, allowed_facts=plan.allowed_statements(), intent=...,
mode=None, stale_facts=())`):

1. Safety — подстроки из `data/safety_rules.json`.
2. Язык — совпадение с языком сессии (`ru`).
3. `verify_facts`: снятие эмпатии/дискурсивных маркеров, разбор текста
   тем же парсером в claim'ы, канонизация лемм (`pymorphy2`), кореференция
   и алиасы, отбрасывание мета/служебных claim'ов; белый список — только
   активные claims/факты графа; индексы `synonym_of` (транзитивный) и
   `is_a` родителей; вердикты `supported` / `soft` / `unsupported` /
   `contradicted` / `stale`; жёсткие нарушения привязаны к предложениям.
4. Итог: если вырезаны все предложения — отказ (`allowed=False`, причина
   первого нарушения) и fallback realizer'а; если остались другие —
   `allowed=True`, `partial=True`, `reason="partial_drop"` и текст без
   вырезанных предложений; realizer помечает claims
   `dropped_by_verifier=true`, пересчитывает `in_text` и берёт
   `verification.text`. Нюанс `_template_only_drop`: дословные подстроки
   slotless-шаблонов банка (не знания графа) не считаются галлюцинацией;
   для остальных hard-claim `partial_drop` применяется штатно.

`SOFT_MODES` (`definition`, `tell_story`, `answer_why`, `small_talk`,
`dialogue_meta`) остаются прямым API Верификатора, но в потоке `Dialogue`
не используются (`mode=None`). `is_trusted_realization` допускает
шаблонную реализацию только при опоре слотов на словарь графа или
дословном совпадении с `metadata["source"]` ребра. `Verifier` read-only:
не пишет в граф и не меняет trust.

### 5.3. Историческая справка: LLM-стилист и арбитр

До блока 0.5 в коде были `LLMStylist` (Ollama: Saiga/Qwen; ADR-042),
промпты, роутер моделей и арбитр `_choose_response` (сравнение
символического и проверенного LLM-ответа по `fact_coverage`,
`SYMBOLIC_FIRST`; M47.5). В блоке 0.5 (ADR-055) LLM-инфраструктура
удалена полностью: `stylist.py`, `LLMConfig`, секция `[llm]`,
`requests`, LLM-события логов, `--llm-stylist` и ветки `dialogue.py`
отсутствуют. Историческая метка perception-источника `source="llm"` может
встречаться в `parser.py`/`verifier.py` и тестах (whitelisted), но новых
LLM-вызовов нет; `origin="llm"` в схеме `origin` не существует.

### 5.4. Трассировка ответа и объяснение (блок 0.6, ADR-056)

- **Разделение:** технический трейс — `.txt` + JSONL в `logs/` (не в
  графе); семантическая трассировка — `AnswerTrace` в сессии и сжатый
  узел `answer_trace` в пользовательском графе только по значимым ответам
  и только при `owner_id is not None`.
- **Узел `answer_trace`:** `NodeType.EVENT`, имя
  `answer_trace_<session_id>_<turn_id>`, `kind="answer_trace"`,
  `service=True`, `source="answer_trace"`, `scope="user"`,
  `origin="inferred"`, `confidence=1.0`; пишется через
  `AnswerTraceWriter` → `graph.add_node` (идемпотентно обновляет узел с
  тем же именем у владельца); в легаси `owner_id=None` узел не пишется,
  трасса остаётся в сессии и логе `ANSWER_TRACE`.
- **Критерий значимого ответа:** `claims_total > 0 or has_unsupported`;
  служебная болтовня `small_talk`/`dialogue_meta`/`поздороваться` и пустые
  `CLARIFY` не трассируются; `plan is None` (ingest/restore/legacy) и
  `[tracing] enabled=false` — тоже.
- **Claim-трасса:** `claim_hash` (sha256 от id/кодов, без текста/лемм;
  для безопорных — случайный opaque-токен), `edge_ids`, `node_ids`,
  `relation`, `activation`, `verdict`, `source`, `sentence_index`,
  `epistemic`, `in_text`, `dropped`; агрегаты (`claims_total`,
  `claims_supported`, `claims_unsupported`, `claims_contradicted`,
  `claims_stale`, `claims_soft`, `claims_dropped`, `has_unsupported`,
  `answer_source`, `epistemic_counts`, `turn_id`, `session_id`).
  `source` claim: `symbolic`, исторический `llm` (без ребра/узлов,
  принудительно `unsupported`), `mixed` — резерв.
- **Лимит и приоритет:** `[tracing] max_trace_claims = 8`; при
  превышении в узел попадают сначала `unsupported`/`contradicted`/
  `dropped`, затем ключевые по активации, остальные — хэшами
  (`other_claim_hashes`/`other_claims_count`); в сессии — все подробно.
- **Service-фильтр:** `is_service_node` (`metadata.service` или `kind` из
  `answer_trace`/`session_episode`/`reflection`) исключает узлы из
  `Spreader`, `find_visible_node`, `intents.py` и Верификатора.
- **Retention и каскад:** трассы живут до конца сессии + рефлексия;
  `Dialogue.close_session()` после `Reflection.run` и 0.7-рефлексии
  вызывает `purge_answer_traces(graph, owner_id=..., session_id=...)`;
  `purge_expired_answer_traces` с `retention_days=7` — верхняя граница
  для незакрытых сессий, только явным вызовом/скриптом
  `scripts/sweep_retention.py`; `purge_answer_traces_for_user` — хук
  `delete_user`.
- **Объяснение без LLM:** `griga/tracing/explain.py::
  format_answer_explanation(graph, trace)` по шаблонам
  `griga/tracing/explain_templates.json` (fail-fast при пропуске ключа)
  собирает читаемый текст: шапка → рёбра (по `edge_ids` в живом графе:
  имена, метка, вес; удалённое — «(сейчас недоступно)») → claims (имена/
  метка/эпистемический ярлык; «не подтверждено графом»/«противоречит
  графу»/«вырезано проверкой») → итог. Триггеры: `Dialogue.
  explain_last_answer(turn_id=None)`, узкая фраза в `Dialogue.turn`
  («Объясни, почему ты сказал X», «Почему ты так сказал?»), CLI `/why` в
  `griga chat`. Объяснение не пишет в граф, не создаёт `answer_trace`,
  не вызывает realizer/Verifier/LLM/сеть/часы; новые интенты/конструкции
  не добавляются (36/175); статусы `know`/`suppose`/`unknown` — «знаю
  точно»/«предполагаю»/«не знаю точно».

## 6. Память, профили, сессии и тело

- **Рабочая память** — `WorkingMemory` (top-k активных узлов) и
  состояние `Dialogue` (активация, история, recent-факты/события); живёт
  в рамках сессии, не в долговременном графе.
- **Долговременная память** — граф в PostgreSQL; общий слой
  (`owner_id = NULL`) и личные подграфы (`owner_id = UUID`).
- **Профиль** — запись в `users` (`UserDirectory`), язык профиля
  (`ru`/`en`/`zh`, M49), личный узел «пользователь».
- **Self-model** — идемпотентный глобальный сид из 10 фактов о Грише
  (`seed=self_model`, `scope="global"`, `origin="system"`); динамические
  self-факты — `scope="self"`; self-core не виден в обычном срезе как
  факт о мире, а работает через `SelfFactsProvider` (`DEBT-257` —
  общность сида для всех пользователей остаётся открытой).
- **Азбука** (`data/azbuka.json`, M48): ~100 фактов — типы, определения,
  несовместимости, служебные слова, мета-лексика, контекст
  (`INCLUDES`/`EXCLUDES`); идемпотентный `load_azbuka`
  (`scripts/load_azbuka.py`), факты пользователя приоритетнее фоновых.
- **Синонимы** (`data/synonyms.json`, 265 пар + азбука): двусторонние
  рёбра `synonym_of`, загружаются `scripts/load_synonyms.py`; LLM и
  pymorphy2 их не генерируют.
- **SessionMeta** (`griga/session/models.py`): frozen dataclass —
  `user_id`, `session_id`, `channel` (`cli`/`agent`/`api`/`telegram`/
  `test`), `timestamp`, `language`, `budget` (`SessionBudget`), `last_activity_at`,
  `idle_threshold_seconds`; `is_idle`/`is_idle_at(now)` вычисляются, в БД
  не хранятся; легаси-мета для тестов/legacy (`Channel.TEST`, нулевой
  бюджет). Meta передаётся параметром, не глобальной переменной.
- **SessionRegistry** — жизненный цикл поверх таблицы `sessions`:
  `register`, `touch`, `get`, `list`, `idle`, `close`; write-through кэш,
  источник истины — БД; `touch` на ходе в `Dialogue.turn`; сессия
  переживает перезапуск.
- **ResourceManager** — квоты и пул: таблицы `user_quotas` и
  `resource_pool`; `acquire(owner_id, channel, slots=1, disk_mb=0)` /
  `release(...)`; атомарность в пределах строки одним `UPDATE ... WHERE`,
  порядок «пользователь → пул» с компенсацией; `reconcile(dry_run=True)` +
  `ReconcileReport` сверяет квоты с открытыми сессиями, освобождает
  подвисшие слоты/диск и пересчитывает пул; `scripts/reconcile_slots.py`.
- **TimeProvider** — `SystemTimeProvider` (продакшн, CLI, agent) и
  `FakeTimeProvider` (тесты); прямые `datetime.now()`/`time.time()`/
  `date.today()` запрещены (allowlist и тест `test_0_3_no_direct.py`).
- **Логи** — текстовый `logs/session_*.txt` (полные тексты, git-ignore) и
  JSONL `logs/session_*.jsonl` (`SessionLogger`, schema
  `griga.trace.v1`: `seq`, `ts`, `session_id`, `channel`, `turn`,
  `event`, `dt_ms`, `data`); по умолчанию `include_text=false` (только
  метаданные/коды/счётчики/хэши), `max_event_chars=8192`; логи не в графе.
- **Тело/среда** — `griga/body/` (`Body`, `BodyStub` — фасад над
  `ResourceManager`; `supports_threads=False`, `supports_disk=False`,
  `spawn_thread`/`allocate_disk` → `NotImplementedError`, Phase 4) и
  `griga/environment/` (`Environment`, `BackgroundLoop`,
  `ManualEnvironment`, `NoopBackgroundLoop`; без потоков/таймеров/сна;
  фоновый цикл — Phase 1/3).

## 7. Доверие-минимум (блок 0.8, ADR-058)

- **Хранение:** `edges.metadata["trust"]` — число `[0,1]`,
  `round(..., 6)`; отдельной колонки нет. Агрегат источника —
  8-я таблица `trust_sources` (`source_key TEXT PK`, `trust REAL CHECK
  0..1`, `confirmation_count`, `conflict_count`, `updated_at`); ключи
  `origin:<origin>` (5 классов) и `user:<uuid>`. Trust не хранится в
  USER-узле; зеркала — проекция канона.
- **Начальные значения `[trust]`:** `system = 1.0`, `user = 0.5`,
  `legacy = 0.5`, `promoted = 0.8`, `inferred = 0.5`; `trust_threshold =
  0.7`, `min_distinct_owners = 2`, `distinct_owner_weight = 0.5`,
  `conflict_penalty = 0.5`. Новый пользователь стартует с `user:<uuid> =
  0.5`.
- **Единый `TrustManager`** (`griga/graph/trust.py`) внутри
  `EdgeService` — единственный рантайм-писатель `metadata["trust"]`:
  `on_edge_created`, `on_confirmation`, `report_conflict`,
  `compute_trust`, `evaluate_promotion`, `has_consent`, `is_conflict`.
  `Reflection`/`materialize` только сообщают о конфликтах; `Verifier`
  read-only; `answer_trace`, гештальты и сон на trust не влияют.
- **Формулы:** `compute_trust` берёт
  `base = min(1.0, distinct_owner_weight * distinct_owners)` (0 владельцев
  → начальное по `origin`); `system` = 1.0, `promoted` = 0.8; конфликт —
  умножение на `conflict_penalty` (идемпотентно на активный конфликт).
  Подтверждение повышает trust только по новому валидному `owner_id` для
  того же канонического триплета; сессии одного владельца, повторы,
  зеркала и `NULL`-владельцы не считаются. Агрегат источника:
  подтверждение `t' = min(1, t + 0.5*(1-t))`, конфликт `t' = t*0.5`,
  счётчики; `system` всегда 1.0. В 0.8 агрегат — наблюдаемый показатель,
  не дополнительный гейт промоушена; его использование — Phase 2.
- **`trust ≠ weight`:** `weight` — активация (Hebb/forgetting/supervised/
  рефлексия/сон-реплей), `trust` — надёжность/допуск к промоушену;
  `TrustManager`/`promote`/`unpromote` не вызывают `update_weight`.
- **Промоушен и согласие:** см. §1.4; `consent` в metadata — tri-state:
  `True` — согласие, `False` — отказ (блокирует авто и ручной `promote`
  без `admin`), отсутствие — согласие через утверждения
  `≥ min_distinct_owners` различных владельцев (совместимость 0.2);
  строгий `consent=True` — Phase 2. Ручной `promote` ставит `trust=0.8`,
  `origin="promoted"`, `scope="global"`; `unpromote` возвращает
  `trust=0.5`, `quarantine`/`legacy`. Журнал — `graph_events`
  `action="trust_change"` (before/after, reason, source_keys, source_before/
  after, `owner_id`, `scope`, без сырых текстов/имён).
- **Миграция:** `scripts/migrate_0_8.py` (`--backup`, `--dry-run` по
  умолчанию, `--apply` с проверкой sha256 бэкапа, `--check`); меняет
  только `edges.metadata["trust"]` и `trust_sources`.
- **Вне 0.8 (Phase 2):** история конфликтов, автоматическое
  восстановление trust, кросс-пользовательские конфликты, «скептичность
  по умолчанию», гормоны/отношения.

## 8. Safety shell (ADR-010)

Внешний слой (`griga/shell/`): классы действий `safe` / `guarded` /
`approval` / `forbidden`, одобрение внешних действий, пороги аномалий
одного хода (`max_new_nodes_per_turn=40`, `max_new_edges_per_turn=20`,
`max_conflicts_per_turn=1`), блокировка после `max_forbidden_attempts=3`,
запись решений в `graph_events` (`entity_type="safety"`). В CLI
approver'а нет — `approval`-действия запрещены. Секреты `.env` и
approval-gate для реальных инструментов — открытые долги (`DEBT-112`,
`DEBT-013`). Дополнительный слой защиты данных — ACL по умолчанию и
`ScopeViolationError` (§1.3), а также `delete_user`/retention/reconcile.

## 9. Интерфейсы, обслуживание и данные

- `python -m griga` (`griga/interfaces/cli.py`): команды `chat`, `ingest`,
  `status`, `visualize`, `users`, `history`, `safety`, `language`,
  `reflect`, `promote`, `unpromote`, `--version`; общие флаги `--config`,
  `--user`, `--language`; для `chat` — `--text` (один ход), `--resume`
  (последняя открытая CLI-сессия), `--session <id>` (конкретная открытая,
  приоритетнее `--resume`); для `reflect` — `--session <id>`.
- `griga chat` (без LLM): команды `/help`, `/?`, `/status`, `/why`
  (объяснить последний ответ), `/history [N]` (реплики), `/sessions`,
  `/graph`, `/reflect [sleep|background|aggregate|general|help]`,
  `/exit`/`/quit`; после хода — компактная строка состояния. Возврат
  сессии восстанавливает историю/эпизод, активация прошлых ходов не
  восстанавливается; повторный слот не запрашивается.
- `python -m griga.interfaces.agent` — agent-style REPL (без LLM; флаги
  `--user`, `--language`, `--no-learning`): `/help`, `/status`,
  `/history [N]`, `/graph`, `/export [путь]`, `/user <имя>`,
  `/language [код]`, `/reflect [sleep|background|aggregate|general|help]`,
  `/verbose on|off`, `/clear`, `/quit`/`/exit`; каждая сессия пишет trace
  в `logs/` (`.txt` + `.jsonl`). `/why` — команда `chat`, не `agent`.
- `griga/visualization/` — локальный HTTP-сервер (`127.0.0.1`, stdlib) и
  D3-страница (снимок графа, активный срез `set_memory`, админ-панель
  `?admin=true`); `[visualization] max_nodes = 500`; `/graph` поднимает
  фоновый сервер в процессе чата.
- `reflect_cli.py` — общий обработчик `/reflect`; подкоманды
  `sleep|background|aggregate|general|help`; без аргумента — сводка
  сессии; guard для `enabled=false` и легаси-сессии без
  `SessionMeta`/`SessionRegistry`; только счётчики/коды/короткие id.
- **Обслуживание данных:**
  - `scripts/delete_user.py` (`griga/memory/retention.py::delete_user_data`,
    `UserDirectory.delete_user`): dry-run по умолчанию, `--apply` только
    явно; полный каскад (узлы/рёбра владельца, включая гештальты,
    `answer_trace`, `dream_replay`, эпизоды, USER-узел; `graph_events`;
    `trust_sources user:<id>`; `sessions`; `user_quotas`; освобождение
    пула; строка `users` последней; для PG — одна транзакция); сирот 0,
    идемпотентно, `dry_run` ничего не меняет; сохраняются `origin:*`,
    анонимные глобальные агрегаты, чужие данные.
  - `scripts/sweep_retention.py`: dry-run по умолчанию, `--apply`,
    `--now`, `--retention-days`, `--owner-id`, `--json`; свип только
    явный, автосвип/таймеры отсутствуют.
  - `scripts/reconcile_slots.py`: dry-run по умолчанию, `--apply`,
    `--json`; `--dry-run` приоритетнее `--apply`; сверка квот/пула.
  - `scripts/check_all.py`: полный `pytest -q -o addopts=`, `pytest -m pg`,
    `pyflakes griga scripts`, отчёт `pyflakes tests`, регрессия
    `capture_regression_baseline.py --check`, `migrate_0_2.py --check`,
    `migrate_0_8.py --check`, SHA трёх baseline-артефактов, git-status;
    `--no-db`, `--quick`, `--json`; подпроцессам принудительно ставится
    `TZ=UTC`.
  - `scripts/migrate_0_2.py`, `scripts/migrate_0_8.py`; `--check` без
    записи в рабочую БД.
- Внешние мессенджеры (Telegram/VK/Discord/web) — вне scope v0.1
  (`DEBT-204`).

## 10. Тесты и eval

- `pytest -q -o addopts=` (TZ=UTC и TZ=Europe/Moscow): **1530 passed,
  0 failed, 0 skipped** (1518 после 0.9 + 12 новых pre-Phase 1: 11
  `test_pre1_reflect_cli.py` + 1 `test_pre1_pg_delete_events.py`).
- `pytest -q -o addopts= -m pg`: **8 passed, 1522 deselected, 0 skipped**
  при заданной тестовой БД `GRIGA_TEST_DATABASE_URL` (7 старых + 1
  новый); без DSN `[pg]`-тесты пропускаются.
- Блоки Phase 0: 0.2 — 51, 0.4 — 65, 0.5 — 18 (6/5/7), 0.6 — 48,
  0.7 — 74, 0.8 — 59, 0.9 — 52; pre-Phase 1 — 12 новых.
- Регрессия 25 реплик: `tests/test_0_5_realizer_regression.py` +
  `tests/test_m45_dialog_regression.py` — **12 passed**;
  `capture_regression_baseline.py --check` → **CHECK OK**,
  `total=25 allowed=25 failed=0`,
  `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`;
  baseline-файлы (`14-regression-baseline.json`/`.md`,
  `30-regression-realizer.json`) не перезаписаны.
- `scripts/check_all.py` — `ИТОГ: OK` (без TZ и при `TZ=Europe/Moscow`,
  а также `--no-db`); `pyflakes griga scripts` — 0; `migrate_0_2/0_8
  --check` — `CHECK OK`; все `--check` 0.1 — OK; LLM whitelist — 3
  строки / 0 вне (`test_0_5_no_llm.py` 6 passed).
- `run_multi_turn`: 5/5 сценариев, 64/64 хода, инварианты графа 2/2
  (in-memory, без PostgreSQL; проверено 02.01.2027). **Ограничение:**
  `scripts.run_eval` на HEAD `6a25a01` падает с `ScopeViolationError` —
  eval-раннер не переведён на ACL по умолчанию блока 0.9; в зачётные
  проверки 0.9/pre-Phase 1 он не входил, проходящий прогон `run_eval` не
  подтверждён. Наборы курированные (рукописные вопросы/сценарии с
  ожидаемыми интентами, словами и инвариантами); LLM-судей и измерений
  claim-precision на бенчмарке нет. Структурные JSONL-логи (`dt_ms`,
  счётчики) добавлены в 0.4; отдельные метрики/латентность — Phase 1.

## 11. Открытые вопросы

Полный реестр — [DEBT.md](DEBT.md) (130 уникальных ID, `closed=83`; блок
0.9 закрыл 7 долгов Phase 0.9 — `DEBT-004`, `DEBT-107`, `DEBT-110`,
`DEBT-111`, `DEBT-301`, `DEBT-303`, `DEBT-304` — и `DEBT-015`,
`DEBT-328`, `DEBT-101`, `DEBT-014`). Открытыми остаются, в частности:

- продуктово-юридические вопросы Phase 1: лицензия (`DEBT-001`),
  роли/approval-gate (`DEBT-013`, позже — Phase 1/2);
- причинность и заземление (`DEBT-003`, ADR-013 — TBD), критерии
  `это`/`часть`/`свойство` (`DEBT-007`, `DEBT-006`);
- снапшоты/rollback и версия схемы (`DEBT-102`, `DEBT-103`);
  атомарность графа+аудита принята как ограничение single-process
  (`DEBT-101` закрыт reconcile'ом); граф целиком в памяти (`DEBT-104`),
  один процесс без блокировок (`DEBT-105`);
- `scope=shared` и общий доступ (`DEBT-331`; новые записи `shared` не
  пишутся, старые переведены миграцией 0.2);
- мультиязычность парсера/шаблонов (`DEBT-205`; `en`/`zh` — Phase 2);
- остаточное ограничение Phase 0: сырой `metadata.source`/`phrase` в
  фактовых узлах/рёбрах (новые create-события очищены; миграция — Phase
  1+);
- будущее время в парсере («концерт в субботу»), фоновый цикл
  (`Environment`/`BackgroundLoop`), полная trust-модель, потоки/диск
  `Body` — Phase 1/2/3/4;
- `PyYAML` отсутствует: `.github/workflows/ci.yml` проверен структурно
  контрактным тестом, библиотечная YAML-валидация не выполнялась;
- `run_eval` не переведён на ACL по умолчанию (см. §10).

Все ADR Phase 0 (блоки 0.2–0.9) созданы и приняты 02.01.2027 как
ADR-052…059; ADR-007 — пропуск сохранён (`DEBT-004` закрыт в 0.9);
ADR-011–013 — TBD.

## 12. ADR (журнал решений)

| ID | Название | Статус | Файл |
|---|---|---|---|
| ADR-001 | Онтология графа | accepted | `adr/0001-ontology.md` |
| ADR-002 | Построение графа из текста | accepted | `adr/0002-text-parsing.md` |
| ADR-003 | Формулы активации и обучения | accepted | `adr/0003-activation.md` |
| ADR-004 | Выбор намерения и конструкции | accepted | `adr/0004-generation.md` |
| ADR-005 | Переход память | accepted | `adr/0005-memory-transition.md` |
| ADR-006 | Протокол модулей | accepted | `adr/0006-module-protocol.md` |
| ADR-007 | — | пропуск сохранён | — |
| ADR-008 | Валидация и eval-гейт | accepted | `adr/0008-validation.md` |
| ADR-009 | Банк намерений/конструкций | accepted | `adr/0009-constructions.md` |
| ADR-010 | Safety-пороги, approval-gate | accepted | `adr/0010-safety-shell.md` |
| ADR-011 | Лицензия | TBD → `DEBT-001` | — |
| ADR-012 | Один агент с ролями | TBD (решено: один) | — |
| ADR-013 | Модель мира: причинность и заземление | TBD → `DEBT-003` | — |
| ADR-014 | Память и приватность | accepted | `adr/0014-memory-privacy.md` |
| ADR-015 | Scope v0.1 | accepted | `adr/0015-scope-v0.1.md` |
| ADR-041 | Язык — параметр сессии | accepted | `adr/0041-language-as-parameter.md` |
| ADR-042 | Две модели: Saiga + Qwen (исторический LLM-этап; LLM удалена в 0.5) | accepted | `adr/0042-model-router.md` |
| ADR-043 | Умный Верификатор | accepted | `adr/0043-smart-verifier.md` |
| ADR-044 | Верификатор понимает язык | accepted | `adr/0044-language-aware-verifier.md` |
| ADR-045 | Честный диалог | accepted | `adr/0045-honest-dialogue.md` |
| ADR-046 | Source-aware perception | accepted | `adr/0046-source-aware-perception.md` |
| ADR-047 | Belief-state и Верификатор | accepted | `adr/0047-belief-state-and-verifier-granularity.md` |
| ADR-048 | Азбука | accepted | `adr/0048-azbuka.md` |
| ADR-050 | Контекст и остаточная активация | accepted | `adr/0050-context-and-lingering-activation.md` |
| ADR-051 | Reflection v0 — пост-сессионный пересмотр графа (M51) | accepted | `adr/0051-reflection-v0.md` |
| ADR-052 | Слои scope/origin и матрица ACL (блок 0.2) | accepted (02.01.2027) | [`adr/0052-scope-origin-acl.md`](adr/0052-scope-origin-acl.md) |
| ADR-053 | Контракт метаданных сессии (блок 0.3) | accepted (02.01.2027) | [`adr/0053-session-metadata.md`](adr/0053-session-metadata.md) |
| ADR-054 | Время, логи, среда и Тело v0 (блок 0.4) | accepted (02.01.2027) | [`adr/0054-body-v0.md`](adr/0054-body-v0.md) |
| ADR-055 | Realizer без LLM и эпистемический план ответа (блок 0.5) | accepted (02.01.2027) | [`adr/0055-realizer-no-llm.md`](adr/0055-realizer-no-llm.md) |
| ADR-056 | Семантическая трассировка ответа answer_trace (блок 0.6) | accepted (02.01.2027) | [`adr/0056-answer-trace.md`](adr/0056-answer-trace.md) |
| ADR-057 | Рефлексия v1: гештальты, фон, сон-реплей, частная и общая (блок 0.7) | accepted (02.01.2027) | [`adr/0057-reflection-v1.md`](adr/0057-reflection-v1.md) |
| ADR-058 | Доверие (минимум): trust, TrustManager, промоушен, миграция (блок 0.8) | accepted (02.01.2027) | [`adr/0058-trust-minimum.md`](adr/0058-trust-minimum.md) |
| ADR-059 | Хвосты Phase 0: мёртвый код, декларативные паттерны, delete_user, retention, reconcile, CI (блок 0.9) | accepted (02.01.2027) | [`adr/0059-phase0-tail-cleanup.md`](adr/0059-phase0-tail-cleanup.md) |

## 13. Ссылки

- [VISION.md](VISION.md) — что и зачем.
- [GLOSSARY.md](GLOSSARY.md) — термины.
- [USAGE.md](USAGE.md) — руководство по запуску.
- [ROADMAP.md](ROADMAP.md) — Phase 0 / pre-Phase 1 / план Phase 1 и история.
- [DEBT.md](DEBT.md) — долги и открытые вопросы.
- [`adr/README.md`](adr/README.md) — индекс ADR.
- [`CHANGELOG.md`](../CHANGELOG.md) — история и фактические итоги Phase 0 /
  pre-Phase 1.
- `bug-reports/phase0-09/99-final-report.md` — итог Phase 0 (блок 0.9).
- `bug-reports/pre-phase1/99-final-report.md` — итог pre-Phase 1 (2/4/5).
