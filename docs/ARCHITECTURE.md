# ARCHITECTURE — Griga AGI

> Статус: актуально для **v0.9.1** (24.12.2026).
> Версия парадигмы: 0.1 (ADR-015), поверх неё реализованы вехи M11–M50.1.
> Связанные доки: [VISION.md](VISION.md), [GLOSSARY.md](GLOSSARY.md),
> [ROADMAP.md](ROADMAP.md), [DEBT.md](DEBT.md), [`adr/`](adr/README.md).

Документ описывает, **как система устроена сейчас**: структуру графа,
модули, поток хода диалога и принятые ограничения. Исторические решения —
в ADR и CHANGELOG; нерешённые вопросы — в DEBT.

## 0. Парадигма

Гриша — **символическое ядро + локальный LLM-стилист**, а не LLM с памятью:

- знания хранятся только в графе знаний (узлы и рёбра);
- мышление — распространение активации по графу (`Spreader`) и
  символический вывод по рёбрам;
- обучение — изменение структуры графа (парсер пишет новые факты, Хебб
  усиливает существующие рёбра, забывание ослабляет их);
- локальная LLM (Ollama: Saiga + Qwen) **не источник знаний**, а стилист:
  переформулирует уже найденные символом факты, а её текст до показа
  пользователю проходит Верификатор.

Биология — метафора, не цель: нейроны и нейромедиаторы не моделируются.
Ассоциативная память, co-occurrence и Hebb-рёбра как новые связи в план
не входят (см. ROADMAP, M51).

## 1. Граф знаний

### 1.1. Узлы

`Node` (`griga/graph/node.py`): `name`, `node_type`, `metadata`, `id`
(UUID), `owner_id` (UUID или `None` — общий слой), `confidence`,
`created_at`, `updated_at`.

`NodeType`: `concept`, `relation`, `property`, `intent`, `construction`,
`user`, `self`, `event`. Типы — это перечисление, а не фиксированная
онтология сущностей: `USER` — личный узел пользователя, `SELF` — узел
Гриши, `EVENT` — эпизодическое событие (например, «проснулся» с датой),
`PROPERTY` — свойство/признак.

Метаданные узла — свободный JSON: часть речи и форма (`pos`, `form`),
`source`, `seed` (например, `self_model`), `language`, даты события и т. д.
Узел-событие — это обычный узел графа; отдельной таблицы эпизодов нет.

### 1.2. Рёбра

`Edge` (`griga/graph/edge.py`): `source_id`, `target_id`, `relation_type`,
`weight` (`0.05…1.0`), `id`, `owner_id`, `metadata`, `created_at`,
`updated_at`.

`RelationType` (`griga/graph/relations.py`): `is_a`, `part_of`,
`has_property`, `related_to`, `synonym_of`, `causes`, `can`, `cannot`,
`works_as`, `works_in`, `includes`, `excludes`.

Служебные поля — в `metadata`:

- `status`: `asserted` / `confirmed` / `negated` / `retracted` / `strange`.
  Активны только `asserted` и `confirmed`; остальные — история и не
  попадают в ответы, белый список Верификатора и волну. Отдельного
  булева «negation-флага» нет: отрицание — это `status=negated`.
- `scope`: `global` / `user` / `session` (M47.3); `shared` — заготовка
  M50 (`DEBT-331`).
- `label` (русская метка для промпта/ответа), `source`, `asserted_by`,
  `asserted_turn`, `confirmed_by`, `confirmed_turn`,
  `confirmed_session_id`, `validation`/`conflicts_with`/`conflict_reason`,
  `seed`.

Повторное утверждение того же ребра не создаёт дубль: `Graph.add_edge`
находит существующее ребро и поднимает `asserted → confirmed` (M47.1).
Коррекция/отрицание переводит старое ребро в `negated`, а «я не X» о
личной идентичности — в `retracted` (M47.2).

### 1.3. Хранение

- Долговременное хранилище — **PostgreSQL** (`griga/storage/schema.sql`):
  `users`, `nodes`, `edges`, `graph_events`. Метаданные — JSONB.
- Индексы: `nodes` — `lower(name)`, `type`, `owner_id`, уникальные ключи
  по `(lower(name), type)` для глобального и пользовательского слоёв;
  `edges` — `source_id`, `target_id`, `owner_id`, `relation_type`;
  `graph_events` — `entity_type`/`entity_id`, `created_at`, `session_id`.
- В процессе `KnowledgeGraph` (`griga/graph/graph.py`) держит узлы/рёбра
  в памяти с dict-индексами и фильтрует видимость по `owner_id` и
  `session_id` (`for_owner`, `for_session`, `find_visible_node`).
- `graph_events` — журнал аудита изменений (не эпизодическая память):
  `entity_type`, `entity_id`, `action`, `before`, `after`, `source`,
  `session_id`, `created_at`.

Транзакционной атомарности записи графа и аудита нет (`DEBT-101`),
снапшотов/rollback нет (`DEBT-102`), версии схемы нет (`DEBT-103`).

## 2. Активация и рабочая память

`Spreader` (`griga/thinking/spreader.py`) — численная модель «мышления»:

- параметры `config.toml [activation]`: `decay = 0.85`, `threshold = 0.1`,
  `max_depth = 3`, `clamp = 1.0`, `fan_effect = true`;
- передача: `A(neighbor) += A(current) * W(edge) * decay /
  max(2, log1p(degree))`, затем clamp до `1.0`;
- в волне участвуют только активные рёбра мира; рёбра азбуки,
  self-model-сида и `EXCLUDES` не проводят активацию, из азбуки
  проводится только `INCLUDES`;
- `top_k = 5` — размер рабочей памяти для генерации (`config.toml [memory]`).

### 2.1. Остаточная активация M50 (ADR-050)

Между ходами состояние не сбрасывается: `prior * lingering_decay (0.5)`,
значения ниже `lingering_threshold (0.02)` вытесняются (примерно 5–6
нейтральных ходов). Свежие seed-узлы текущей реплики добавляются с clamp
`1.0` и только они запускают волну; глубина волны ограничена
`lingering_max_depth = 8`. Отдельного детектора смены темы нет — окно
темы задаётся естественным затуханием и порогом.

`Dialogue` хранит `activation_state`, `session_history` (`TurnSnapshot`:
активные узлы top-k, активация, символический и финальный ответ) и
`recent_facts`/`recent_events` (последние 6). Запрос «Все те же» / «Всё
те же» / «Те же» восстанавливает прошлый финальный ответ из снимка без
вызова стилиста. Хук `Spreader.on_activate(node, context)` — no-op по
умолчанию, точка расширения для M51.

### 2.4. Схема метаданных узлов и рёбер (DEBT-303)

Метаданные — свободный JSON; обязательные/типовые поля (блок 0.2–0.9):

- **Узел** (`Node.metadata`): `source` (короткий код или исходный текст факта — остаточное
  ограничение Phase 0), `phrase`/`description` (текст происхождения), `pos`/`form` (часть речи
  и форма), `seed` (`self_model`), `azbuka_section`, `case_sensitive`, `language`,
  `scope`/`origin` (дублируются колонками, блок 0.2/0.4), `kind` для служебных узлов
  (`gestalt`, `answer_trace`, `dream_replay`, `reflection`, `session_episode`,
  `reflection_aggregate`, `general_reflection`), `service: bool`, `created_at` (ISO для
  `answer_trace`), `date`/`date_label`/`time` (события M19), `action`/`action_form`,
  `schema`.
- **Ребро** (`Edge.metadata`): `status` (`asserted`/`confirmed`/`negated`/`retracted`/`strange`),
  `label`, `source`, `asserted_by`/`asserted_turn`, `confirmed_by`/`confirmed_turn`/
  `confirmed_session_id`, `retracted_by`/`retracted_turn`, `negated_by`,
  `validation`/`conflicts_with`/`conflict_reason`, `trust` (0.8), `consent` (0.8),
  `session_id` (scope=session), `kind`/`weak` (weak-метки BUG-014), `seed`.
- **Pattern-узел** (`NodeType.PATTERN`, только системный in-memory граф): `schema`,
  `pattern_id`, `kind` (`lexicon|regex|syntax|ontology|frame`), `language`, `priority`,
  `enabled`, `match`, `emit`, `bank_version`, `source`, `order`, `service=True`.
- **Audit-событие create** (`graph_events.after`): белый список — `id`, тип/владелец/слой,
  `metadata_keys`, `metadata_sha256`; сырые значения metadata и имена не пишутся.

## 3. Восприятие

Два парсера (`griga/perception/`):

- **FastParser** (`parser.py`) — основной ход диалога: UDPipe
  (`data/models/russian-syntagrus-ud-2.5-191206.udpipe`, при отсутствии
  модели — эвристический fallback на pymorphy2) + pymorphy2 + regex-правила
  для вопросов, маркеров, определений, личных фактов, контекстных
  глаголов и т. д. (`ParseResult`: `nodes`/упоминания, `statements`,
  `markers`, `events`, `error`).
- **DeepParser** (`deep_parser.py`) — сложные конструкции для ingest и
  длинных реплик чата: придаточные, пассив, причины (`causes`),
  кореференция (внутри предложения и по `previous_tree` предыдущего
  предложения), составные термины (`оксид железа` через
  `nmod`/`compound`), владение «у X есть Y», события, ФИО и т. п.

`apply_parse` (`materialize.py`) пишет в граф только утверждённые факты
из `statements`. По умолчанию (`include_all_mentions=False`) узел
создаётся только в момент создания ребра — для субъекта и объекта факта;
упоминания из вопросов и «шумные» слова в граф не попадают (M36).
Тип-чек M48 гасит несовместимые `is_a` в `status=strange`; повторные
факты дедуплицируются; `source`-aware правила M46 не дают тексту LLM
создавать факты о пользователе/мире.

### 3.1. Обучение в чате (M32 / M50.1)

`Dialogue._is_learning_text` выбирает режим хода:

1. сначала проверяются явный диалоговый запрос, эмоции и мета-разговор —
   они всегда остаются диалогом;
2. затем длина: ingest при `> 3` предложений или `> 200` символов, либо
   `≥ 2` предложений и `≥ 100` символов;
3. иначе — диалог.

Режим пишется в trace (`TURN_MODE: dialogue` / `ingest`), в
`TurnResult.mode` — `chat` / `ingest`. Длинная эмоциональная реплика
остаётся диалогом (фикс v0.9.1), длинный факт уходит в ingest.

## 4. Обучение

- **Хебб** (`griga/learning/hebb.py`): после хода рёбра между узлами
  рабочей памяти усиливаются по `Δw = η * A_A * A_B`, `η = 0.05`; новые
  рёбра не создаются.
- **Коррекция** (`supervised.py`): `supervised_delta = 0.2`, вес зажат в
  `[0.05, 1.0]`.
- **Забывание** (`forgetting.py`): раз в `forgetting_every_turns = 1000`
  ходов все веса умножаются на `0.99`, не ниже `min_weight = 0.05`.
- **Убеждения** (M47.1): статусы в `Edge.metadata`, повтор повышает
  `asserted → confirmed`, Верификатор фильтрует белый список по активным
  статусам.

## 5. Генерация ответа

`Generator` (`griga/speech/generator.py`) работает только по графу:

1. `choose_intent` (`intents.py`) выбирает намерение (`Intent`) по
   правилам/маркерам/состоянию графа; `IntentDecision.reason` объясняет
   выбор. Эмбеддингов и LLM-классификатора интентов нет.
2. Кандидаты строятся из конструкций `griga/speech/constructions.json`
   (данные, не код) или специализированных методов генератора; слоты
   склоняются через pymorphy2.
3. Мониторинг (анти-повтор, согласованность с контекстом) до
   `max_attempts = 3`; при неудаче — `_FALLBACK_TEXT`.
4. Верификатор проверяет LLM-версию; если LLM выключена или её ответ
   отклонён, остаётся символический шаблон.

### 5.1. LLM-стилист и роутер (M30/M42)

`LLMStylist` (`griga/speech/stylist.py`) общается с Ollama:
`ilyagusev/saiga_llama3:latest` (по умолчанию) и `qwen2.5:7b` для
`answer_why` (единственный в `REASONING_INTENTS`). При недоступности Qwen —
откат на Saiga. Промпт: системное сообщение с репликой, фактами
человекочитаемыми строками, неизвестными словами, подсказкой интента и
языком; запрет добавлять факты вне списка, ответ в 1–3 предложениях.
Температура `0.3`, `top_p 0.9`, таймаут 60 с (`config.toml [llm]`).

`_llm_context` в `dialogue.py` собирает факты: новые факты хода,
`recent_facts` (до 6), рёбра между активными узлами (top-k) и `is_a`
определения активных узлов; при отсутствии фактов — top-K узлов как
темы. Числового лимита на все активные рёбра нет.

### 5.2. Верификатор (M29/M40/M43/M44/M47.4)

`Verifier` (`griga/speech/verifier.py`) получает сырой текст LLM:

1. Safety — подстроки из `data/safety_rules.json`.
2. Язык — совпадение с языком сессии (`M41/M49`).
3. `verify_facts`: снятие эмпатии/дискурсивных маркеров, разбор текста
   тем же парсером в claim'ы, канонизация лемм (`pymorphy2`), кореференция
   и алиасы, отбрасывание мета/служебных claim'ов; белый список — только
   активные факты графа; индексы `synonym_of` (транзитивный) и `is_a`
   родителей; вердикты `supported` / `soft` / `unsupported` /
   `contradicted` / `stale`; жёсткие нарушения привязаны к предложениям.
4. Итог: если вырезаны все предложения — отказ (`allowed=False`, причина
   первого нарушения); если остались другие — `allowed=True`,
   `partial=True`, `reason="partial_drop"` и текст без вырезанных
   предложений. Один retry — при языковом сбое и `stale_reference`.

Мягкие режимы: `definition`, `tell_story`, `answer_why`, `small_talk`,
`dialogue_meta`. В `small_talk`/`dialogue_meta` факты не проверяются
вовсе (только Safety и язык); `CLARIFY` маппится в `small_talk` — это
осознанное ограничение, при котором модель теоретически может ответить
из своих знаний на неизвестное определение.

### 5.3. Арбитр symbolic vs LLM (M47.5)

`_choose_response` сравнивает символический и проверенный LLM-ответ по
`fact_coverage`; `SYMBOLIC_FIRST = {confirm_relation, confirm_creator,
answer_identity, answer_belief, answer_personal_subgraph,
restore_context}`. При равном покрытии побеждает symbolic, кроме
языковой сессии (LLM на языке пользователя) и tie-break по новой эмоции
(эвристика `_EMOTION_LEXICON`, `DEBT-327`). Решение пишется в trace
(`ARBITER`).

## 6. Память, профили и сессии

- **Рабочая память** — `WorkingMemory` (top-k активных узлов) и
  состояние `Dialogue` (активация, история, recent-факты/события);
  живёт в рамках сессии, не в долговременном графе.
- **Долговременная память** — граф в PostgreSQL; общий слой
  (`owner_id = NULL`) и личные подграфы (`owner_id = UUID`).
- **Профиль** — запись в `users` (`UserDirectory`), язык профиля
  (`ru`/`en`/`zh`, M49), личный узел «пользователь».
- **Scope рёбер** (M47.3): `global`, `user`, `session`; asserted-идентичность
  и `has_property` сессионны, confirmed-идентичность — пользовательская.
  Сессия задаётся `session_id` (`uuid4().hex` в agent/CLI).
- **Self-model** — идемпотентный глобальный сид из 10 фактов о Грише
  (2 `is_a`, 3 свойства, 3 `can`, 2 `cannot`) с `seed=self_model`;
  редактируется только кодом, общий для всех пользователей (`DEBT-257`).
- **Азбука** (`data/azbuka.json`, M48): ~100 фактов — типы, определения,
  несовместимости, служебные слова, контекст (`INCLUDES`/`EXCLUDES`);
  идемпотентный `load_azbuka`.
- **Синонимы** (`data/synonyms.json`, 265 пар + азбука): двусторонние
  рёбра `synonym_of`, загружаются `scripts/load_synonyms.py`; LLM и
  pymorphy2 их не генерируют.

## 7. Safety shell (ADR-010)

Внешний слой (`griga/shell/`): классы действий `safe` / `guarded` /
`approval` / `forbidden`, одобрение внешних действий, пороги аномалий
одного хода (`max_new_nodes_per_turn=40`, `max_new_edges_per_turn=20`,
`max_conflicts_per_turn=1`), блокировка после
`max_forbidden_attempts=3`, запись решений в `graph_events`
(`entity_type="safety"`). В CLI approver'а нет — `approval`-действия
запрещены. Секреты `.env` и approval-gate для реальных инструментов —
открытые долги (`DEBT-112`, `DEBT-013`).

## 8. Интерфейсы

- `python -m griga` (`griga/interfaces/cli.py`): `chat`, `ingest`,
  `visualize`, `users`, `history`, `safety`, `language`, `--version`.
- `python -m griga.interfaces.agent` — agent-style REPL: `/status`,
  `/history`, `/graph`, `/export`, `/user`, `/language`, `/verbose`,
  `/clear`, `/quit`; каждая сессия пишет trace в `logs/`.
- `griga/visualization/` — локальный HTTP-сервер и D3-страница
  (снимок графа, активация, админ-панель `?admin=true`).
- Внешние мессенджеры (Telegram/VK/Discord/web) — вне scope v0.1.

## 9. Тесты и eval

- `pytest`: **995 passed, 6 skipped** (все 6 — replay-тесты M46/M47.2/M48,
  которым нужны локальные git-игнорируемые логи `logs/session_2026-12-14/16/17*`).
- `pytest -k "hallucination"`: 13 passed. `run_eval`: 20/20 (18 фактов,
  20 golden-вопросов). `run_multi_turn`: 64/64 хода, 5 сценариев,
  инварианты графа 2/2.
- Наборы курированные (рукописные вопросы/сценарии с ожидаемыми
  интентами, словами и инвариантами); LLM-судьи и измерения
  claim-precision на бенчмарке нет. Наблюдаемость/латентность —
  `DEBT-107`.

## 10. Открытые вопросы

Полный реестр — [DEBT.md](DEBT.md) (триаж 0.1: 130 уникальных ID; блок 0.9 закрыл
7 долгов Phase 0.9 — `DEBT-004`, `DEBT-107`, `DEBT-110`, `DEBT-111`, `DEBT-301`,
`DEBT-303`, `DEBT-304` — и `DEBT-015`, `DEBT-328`, `DEBT-101`, `DEBT-014`).
Открытыми остаются, в частности:

- продуктово-юридические вопросы Phase 1: лицензия (`DEBT-001`), роли/approval-gate
  (`DEBT-013`, позже — Phase 1/2);
- причинность и заземление (`DEBT-003`, ADR-013 — TBD), критерии
  `это`/`часть`/`свойство` (`DEBT-007`, `DEBT-006`);
- снапшоты/rollback и версия схемы (`DEBT-102`, `DEBT-103`; атомарность
  графа+аудита принята как ограничение single-process, `DEBT-101` закрыт);
- `scope=shared` и общий доступ (`DEBT-331`);
- мультиязычность парсера/шаблонов (`DEBT-205`; `DEBT-328` закрыт для ru-движка,
  en/zh-данные — Phase 2).
ADR 0.2–0.8 отсутствуют — их текст пишет пользователь (входы в
`bug-reports/phase0-0X/12-adr-input.md`, индекс — `bug-reports/phase0-09/12-adr-input.md`).

## 11. ADR (журнал решений)

| ID | Название | Статус | Файл |
|---|---|---|---|
| ADR-001 | Онтология графа | accepted | `adr/0001-ontology.md` |
| ADR-002 | Построение графа из текста | accepted | `adr/0002-text-parsing.md` |
| ADR-003 | Формулы активации | accepted | `adr/0003-activation.md` |
| ADR-004 | Выбор намерения | accepted | `adr/0004-generation.md` |
| ADR-005 | Переход память | accepted | `adr/0005-memory-transition.md` |
| ADR-006 | Протокол модулей | accepted | `adr/0006-module-protocol.md` |
| ADR-008 | Валидация и eval-гейт | accepted | `adr/0008-validation.md` |
| ADR-009 | Банк намерений/конструкций | accepted | `adr/0009-constructions.md` |
| ADR-010 | Safety-пороги, approval-gate | accepted | `adr/0010-safety-shell.md` |
| ADR-011 | Лицензия | TBD → `DEBT-001` | — |
| ADR-012 | Один агент с ролями | TBD (решено: один) | — |
| ADR-013 | Модель мира: причинность и заземление | TBD → `DEBT-003` | — |
| ADR-014 | Память и приватность | accepted | `adr/0014-memory-privacy.md` |
| ADR-015 | Scope v0.1 | accepted | `adr/0015-scope-v0.1.md` |
| ADR-041 | Язык — параметр сессии | accepted | `adr/0041-language-as-parameter.md` |
| ADR-042 | Две модели: Saiga + Qwen | accepted | `adr/0042-model-router.md` |
| ADR-043 | Умный Верификатор | accepted | `adr/0043-smart-verifier.md` |
| ADR-044 | Верификатор понимает язык | accepted | `adr/0044-language-aware-verifier.md` |
| ADR-045 | Честный диалог | accepted | `adr/0045-honest-dialogue.md` |
| ADR-046 | Source-aware perception | accepted | `adr/0046-source-aware-perception.md` |
| ADR-047 | Belief-state и Верификатор | accepted | `adr/0047-belief-state-and-verifier-granularity.md` |
| ADR-048 | Азбука | accepted | `adr/0048-azbuka.md` |
| ADR-050 | Контекст и остаточная активация | accepted | `adr/0050-context-and-lingering-activation.md` |
| ADR-051 | Reflection v0 — пост-сессионный пересмотр графа (M51) | accepted | `adr/0051-reflection-v0.md` |
| ADR 0.2–0.8 | Блоки Phase 0 «Разграничение», «Сессии», «Время/логи», «Realizer без LLM», «Трассировка», «Рефлексия v1», «Доверие» | отсутствует (текст — за пользователем) | — |
| ADR 0.9 | «Хвосты» — вход/проект решений (не ADR) | отсутствует (за пользователем) | `bug-reports/phase0-09/12-adr-input.md` |

## 12. Ссылки

- [VISION.md](VISION.md) — что и зачем.
- [GLOSSARY.md](GLOSSARY.md) — термины.
- [USAGE.md](USAGE.md) — руководство по запуску.
- [ROADMAP.md](ROADMAP.md) — план (следующая веха M51 «выводы», planned).
- [DEBT.md](DEBT.md) — долги и открытые вопросы.
