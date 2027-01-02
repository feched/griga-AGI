# 11-0-9-contract.md — Канонический контракт блока 0.9 «Хвосты» (Phase 0 — закрытие)

- **Дата:** 01.01.2027. **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `81c4436` = `origin/foundation` (0.8 закоммичен/запушен); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Статус:** канон для Антона (P1–P9) и Даши (`13-dasha-requirements.md`). Не отменяет контракты 0.2–0.8; всё аддитивно, «не сносить — надстраивать».
- **Вход:** `00-source-plan-0.9.md`, `01-brief-stepa.md`, `10-stepa-plan.md`, артефакты 0.1–0.8, код HEAD `81c4436`.
- **Общие инварианты:** не делать Phase 1/2, Telegram, en/zh, LLM; не трогать `main`, тег, 17 удалённых `bug-reports/*.md`, личный txt в `docs/`, `.env`, baseline-файлы, `13-debt-triage.*`, `15-dead-code.*`, `30-regression-realizer.json`; не запускать повторный `migrate_0_8.py --apply`; не чистить/не менять pre-existing сессию `d9bc30c6…`; коммитов/пуша нет; рабочая PostgreSQL — только read-only (`--check`/SELECT), все новые тесты/сценарии — `MemoryStorage` + временные `uuid4()`. `docs/DEBT.md` обновляется (это часть 0.9); живые README/CHANGELOG/исторические доки не трогаются. В этом шаге архитектор создал только `bug-reports/phase0-09/10…13`; `00/01` не перезаписывались.

---

## 1. Итоговая карта 0.9 (что и где меняется)

| Область | Код/данные | Скрипты | Тесты | Доки |
|---|---|---|---|---|
| Мёртвый код | удаление 27 кандидатов + `MemoryConfig.working_ttl_turns`/ключ config; `xpos` остаётся | `scripts/demo_validation.py` (импорт) | удаление 14 импортов; `tests/test_0_9_dead_code.py` | `20-anton-report.md` |
| DEBT-015 | `griga/memory/retention.py` (новый), `griga/memory/users.py`, `griga/graph/trust.py`, `griga/storage/{memory,postgres}.py`, `griga/tracing/service.py` | `scripts/delete_user.py` | `tests/test_0_9_delete_user.py` (+опц. `[pg]`) | ADR-вход, DEBT.md |
| D-05 | `griga/graph/graph.py`, `griga/reflection/aggregates.py`, фикстуры тестов | — | `tests/test_0_9_acl_default.py` | ADR-вход, DEBT.md |
| Свип retention | `griga/tracing/service.py` (без изменения поведения), опц. `Dialogue.sweep_expired_answer_traces` | `scripts/sweep_retention.py` | `tests/test_0_9_retention_sweep.py` | DEBT.md/ADR-вход |
| Create-аудит | `griga/graph/graph.py` (`_audit` + `add_node`/`add_edge`) | — | `tests/test_0_9_create_audit_privacy.py` | ADR-вход |
| DEBT-101 | `griga/session/resources.py` (`reconcile`), storage при необходимости | `scripts/reconcile_slots.py` | `tests/test_0_9_slots_reconcile.py` | DEBT.md/ADR-вход |
| DEBT-014/111 | тест критерия; `griga/perception/morphology.py` warning-фильтр | — | `tests/test_0_9_memory_criterion.py`, тест pymorphy2 | DEBT.md |
| Парсер/DEBT-328 | `griga/perception/parser_patterns.json` (новый), `pattern_nodes.py`, `pattern_bank.py`, `pattern_engine.py` (новые), `parser.py`, `deep_parser.py` | — | `tests/test_0_9_parser_patterns.py` | ADR-вход, DEBT.md |
| CI | `requirements-dev.txt` (новый), `.github/workflows/ci.yml` (новый) | `scripts/check_all.py` (новый) | CI-прогон всех | — |
| Документы | — | — | — | `docs/DEBT.md`, точечно `docs/ARCHITECTURE.md`, `docs/README.md`, `docs/adr/README.md` (без ADR 0.2–0.8!) |

Новых таблиц/DDL/миграций БД в 0.9 **нет** (схема остаётся 8 таблиц).

---

## 2. Pattern-узлы и парсер на декларативных паттернах (DEBT-328)

### 2.1. Решение по типу узла
- В `griga/graph/node.py` добавить член перечисления **`NodeType.PATTERN = "pattern"`** (аддитивно; порядок/существующие значения не менять). `NodeType.CONSTRUCTION` не переиспользовать (сломает `construction_nodes.py:88–212` и `test_0_5_construction_nodes.py`: 175/36); metadata на `CONCEPT` не использовать (смешение с пользовательским графом/фильтрами).
- `NodeType.PATTERN` — **только системный in-memory граф** (`KnowledgeGraph(MemoryStorage(), system_context=True)`), `scope="global"`, `origin="system"`, `owner_id=None`, `confidence=1.0`, `metadata["service"]=True`. В PostgreSQL/пользовательские графы не пишутся (`load_all_nodes` пользователя их не видит; БД `nodes.type TEXT` без CHECK — новых DDL нет). `SERVICE_NODE_KINDS` (`griga/tracing/marks.py:12`) не расширять (тесты `test_0_6_service_filter.py:92`, `test_0_7_gestalt_model.py:504–512` фиксируют точный frozenset); `is_service_node` читает `metadata["service"]=True`.

### 2.2. Схема данных: `griga/perception/parser_patterns.json`
Корневой объект:
```json
{
  "schema": "griga.parser_patterns.v1",
  "bank_version": "parser-patterns.v1",
  "language": "ru",
  "source": "parser_patterns.json",
  "patterns": [
    {
      "id": "lex.greeting", "kind": "lexicon", "language": "ru",
      "priority": 100, "enabled": true,
      "match": {"section": "greeting", "words": ["привет", "..."], "lemma": true},
      "emit": {"role": "lexicon"},
      "example": "привет"
    }
  ]
}
```
Обязательные ключи pattern: `id` (уникальный, `^[a-z0-9_]+(\.[a-z0-9_]+)*$`), `kind` ∈ `{"lexicon","regex","syntax","ontology","frame"}`, `language`, `priority` (int; меньше — раньше; tie-break по `id`), `enabled` (bool), `match` (object), `emit` (object), опционально `example`, `notes`, `debt_ref`. Валидация fail-fast с сообщением `parser pattern <id>: ...` (как `constructions.py`/`construction_nodes.py`). `metadata` узла: `schema="griga.parser_pattern.v1"`, `pattern_id`, `kind`, `language`, `priority`, `enabled`, `match`, `emit`, `example` (опц.), `bank_version`, `source="parser_patterns.json"`, `order` (int), `service=True`; roundtrip `pattern_from_node(node) -> PatternSpec` и `pattern_to_metadata(spec, order) -> dict` равносильны JSON-элементу.

Кinds и что переносим из кода (полный перечень — инвентаризация P6.0; обязательный минимум):
- **`lexicon`:** все словесные множества/словари `parser.py:85–960` — `_GREETING_LEMMAS`, `_QUESTION_WORDS`, `_BARE_QUESTION_WORDS/_LEAD`, `_EMOTION_LEXICON` (значение = метка эмоции), `_UNCERTAINTY_WORDS`, `_ATTRIBUTION_LEMMAS`, `_COPULA_LEMMAS`, `_CONTAINER_LEMMAS`, `_ONTOLOGY_*_VERBS`, `_ONTOLOGY_LOCATIVE_PREPOSITIONS`, `_CONTEXT_VERB_LEMMAS`, `_PART_LEMMAS`, `_META_MEANING_LEMMAS/_FORMS`, `_BELIEF_LEMMAS`, `_LINGUISTIC_TERMS`, `_META_WORD_LEMMAS`, `_NOMINAL_POS`, `_FILLER_WORDS`, `_CAUSAL_MARKER_WORDS`, `_FIRST_PERSON_FORMS`, `_FIRST_TO_SECOND`, `_FIRST_PERSON_POSSESSIVES`, `_POSSESSIVE_DETERMINERS`, `_ANAPHORIC_PRONOUNS`, `_DISCOURSE_MARKERS`, `_HUMAN_NOUNS`, `_HUMAN_SUFFIXES`, `_ROLE_NOUNS`, `_PROPERTY_POS`, `_NAME_VERBS`, `_SECOND_PERSON_FORMS` и т.п.; в `deep_parser.py:51–156` — `_ABBREVIATIONS`, `_THIRD_PERSON_PRONOUNS`, `_CAUSE_MARKERS`, `_VERB_POS`, `_POSSESSION_VERB_LEMMAS`, `_POSSESSION_EST_FORMS`, `_FUNCTION_POS`, `_PREPOSITIONAL_LABELS`, `_EFFECT_MARKERS`, `_LIGHT_EFFECT_VERBS`, `_NUMBER_WORDS` (значение = число).
- **`regex`:** все 32 `re.compile` в `parser.py` (`_AGE_RE:134`, `_DASH_RE:316`, `_COPULA_RE:317`, `_DEFINITION_RE:324`, `_DEFINITION_CUE_RE:330`, `_META_DEFINITION_RE:335`, `_META_MEANING_SENTENCE_RE:347`, `_SUMMARY_CONTEXT_RE:361`, `_CONNECTION_QUESTION_RE:370`, `_DEFINITION_HEAD_RE:407`, `_DEFINITION_CONTINUATION_RE:414`, `_WORD_RE:422`, `_LATIN_WORD_RE:424`, `_REPEAT_RE:443`, `_LEADING_FILLER_RE:449`, `_ABBREVIATION_RE:454`, `_CONJ_FLIP_RE:456`, `_SENTENCE_SPLIT_RE:489`, `_RELATIVE_CLAUSE_RE:492`, `_COORDINATION_SPLIT_RE:499`, `_COPULAR_COORDINATION_RE:505`, `_CAUSAL_CLAUSE_RE:512`, `_CAUSAL_NOUN_RE:518`, `_TERMINAL_RE:544`, `_NEGATION_RE:548`, `_CORRECTION_RE:552`, `_RETRACTION_CLAUSE_RE:558`, `_DISCOURSE_MARKER_RE:733`, `_EXPLAIN_FAILURE_RE:806`, `_UNDERSTANDING_CHECK_RE:811`, `_CLOCK_RE:908`, динамический pattern в `_strip_meta_phrases:479`) и 3 `re.compile` в `deep_parser.py:51,83,89` (+`_POSSESSIVE_PRONOUN_RE`, `_DATE_STAMPED_EVENT_RE`); `match` = `{"pattern": "...", "flags": ["IGNORECASE"|...], "purpose": "<код>"}`; `emit` = `{"role":"regex","purpose":"..."}`.
- **`ontology`:** соответствия «глагол/предлог/падеж → `kind`/`RelationType`/направление» (`parser.py:228–314`, `_verb_ontology_metadata:2313`, `_verb_relation:2348`, `_ONTOLOGY_KIND_*`), правила событий (`EventInfo`), профессий, possession, дат/времени (где таблицы).
- **`syntax`:** правила по дереву зависимостей (UPOS/deprel/признаки/роли): `_parse_tree` (3443), `_profession_statements` (3860), `_possession_statements` (4036), `_nominal_predicate` (4234), `_parse_dash` (4361), `_parse_copula` (4487), `_synonym_copula` (4619), `_meta_meaning_statement` (4688), `_causal_tree` (2544), `_causal_tree_statements` (2707), `_event_time_tree` (2814), `_event_statements` (2911), `_possessive_statements` (3147), `_appositive_possessive_statements` (3211), `_name_statement` (3274) и т.д. — в декларативном виде: `match` = `{tokens: [{role/upos/deprel/features...}], constraints: [...]}`, `emit` = `{statements:[{relation, subject:{role:...}, object:{role:...}, label, polarity, metadata}], mentions:[...], events:[...]}`.
- **`frame`:** многошаговые/лексико-синтаксические шаблоны, которые не сводятся к одному правилу: возраст (`_AGE_RE` → `имеет_свойство возраст`), имя/ФИО (`_NAME_VERBS`, `PROPN`-склейка), определение (`_DEFINITION_RE`/`_parse_dash`/`_parse_copula`), коррекция/ретракция (`_CORRECTION_RE`, `_RETRACTION_CLAUSE_RE`), причины (`_CAUSAL_CLAUSE_RE`, `_parse_causal_heuristic`, `_causal_pair`), события/время (`_event_*`, `date/date_label/action_form`), вопросы (`_QUESTION_WORDS`, `open_question`), дискурс/вежливость (`_DISCOURSE_MARKER_RE`), `_heuristic_event_mention`/`_parse_heuristic` (эвристический fallback — тоже через pattern-узлы, без русских таблиц в коде).
- **`azbuka`:** `data/azbuka.json` остаётся отдельным декларативным источником (`azbuka_*`, `load_azbuka_data`); pattern-банк может ссылаться на секции азбуки в `match`/`emit` (`azbuka_section`), но **не копировать** её данные. Новых копий слов в JSON и в коде не дублировать.

### 2.3. Загрузка, кэш, API
`griga/perception/pattern_nodes.py`:
- `PATTERN_BANK_VERSION = "parser-patterns.v1"`, `PATTERN_SCHEMA = "griga.parser_pattern.v1"`, `PATTERN_SOURCE = "parser_patterns.json"`, `DEFAULT_PATTERNS_PATH = Path(__file__).resolve().parent / "parser_patterns.json"`, `PATTERN_METADATA_KEYS`.
- `@dataclass(frozen=True) PatternSpec` (id/kind/language/priority/enabled/match/emit/example/order) + `PatternSyncReport(created, updated, unchanged, total)`.
- `pattern_to_metadata(spec, *, order=0) -> dict`; `pattern_from_node(node: Node) -> PatternSpec` (проверяет `NodeType.PATTERN`, обязательные ключи, kind, priority/enabled, `language`; `ValueError` с id).
- `load_pattern_graph(path=None) -> KnowledgeGraph`: `KnowledgeGraph(MemoryStorage(), system_context=True)` + `sync_pattern_nodes`; идемпотентно (create/update/unchanged), порядок по `order`/`priority`/`id`; ничего не пишет в PostgreSQL/пользовательские графы.
- `load_patterns_from_graph(graph) -> tuple[PatternSpec, ...]`: только `NodeType.PATTERN`, `scope="global"`, `origin="system"`, непустой банк иначе `ValueError("pattern graph is empty: expected NodeType.PATTERN nodes")`; сортировка по `(order, pattern_id)`.
- `sync_pattern_nodes(graph, path=None) -> PatternSyncReport`.

`griga/perception/pattern_bank.py`:
- `PatternBank` (frozen/immutable view): `patterns`, `version`, `language`, `lexicon(section) -> frozenset[str]`, `lexicon_map(section) -> Mapping[str, Any]`, `regex(purpose) -> re.Pattern`, `ontology_*`, `syntax_rules`, `frames`; предкомпиляция всех regex и построение индексов один раз.
- `load_pattern_bank(path: str | Path | None = None, *, graph: KnowledgeGraph | None = None) -> PatternBank`: при `graph` — из `load_patterns_from_graph`, иначе файл; кэш на процесс `@lru_cache` по `(resolved_path, mtime_ns, size)` (или эквивалент; при изменении файла кэш пересоздаётся; тест на инвалидацию с временным файлом/tmp_path). Ошибки загрузки — fail-fast (`ValueError`), не тихий fallback на старые константы.

`griga/perception/pattern_engine.py`:
- `PatternContext` (sentence, `SyntaxTree | None`, normalized words, `Morphology`, `source`, `is_first_person/second_person` callbacks, `clock`);
- matchers по видам (`match_lexicon`, `match_regex`, `match_ontology`, `match_syntax`, `match_frames`) и единый `emit` (создание `Mention`/`Statement`/`EventInfo`/`Markers` по декларативному `emit`, с проверкой ролей/типов);
- движок не содержит русских слов/регулярок/онтологических таблиц; только алгоритмы сопоставления и сборки.

### 2.4. Интеграция в парсер и совместимость
- `PerceptionParser.__init__(..., patterns: PatternBank | None = None)`; `self.patterns = patterns or load_pattern_bank()`; `DeepParser.__init__` пробрасывает/наследует; `parse(text, *, source="user") -> ParseResult` и `DeepParser.parse_deep(text, *, source="user") -> ParseResult` — сигнатуры и формат результата не меняются.
- Все обращения парсера к таблицам/регуляркам/онтологии идут через `self.patterns`; после P6 в `griga/perception/parser.py` и `deep_parser.py` не должно остаться `re.compile` с литеральными русскими паттернами и русских словарных литералов (технические константы вроде `re.IGNORECASE`/идентификаторов — можно); допускаются адаптеры совместимости:
  - `_EMOTION_LEXICON` и `_has_negation` импортируются `griga/learning/reflection.py:57`; оставить в `parser.py` тонкие обёртки (ленивый mapping/функция поверх `load_pattern_bank()`), либо перевести `reflection.py` на публичные `emotion_lexicon()`/`has_negation()` с сохранением имён-алиасов для тестов. Значения/поведение те же.
  - Публичные `Mention/Statement/ParseResult/Markers` и `apply_parse` не менять.
  - `griga/perception/timeutil.py`, `morphology.py` не менять по поведению (кроме DEBT-111 warning-фильтра).
- Язык: банк помечен `language="ru"`; движок не привязан к русскому коду; при `language != "ru"` используются только паттерны языка сессии (в 0.9 их нет → текущее поведение: 0 фактов/русский fallback); en/zh-данных/веток/заглушек не добавлять. `griga/speech/language.py` не менять.
- **DEBT-328:** закрыть как «движок язык-независим, правила — декларативные данные с языковым тегом; остаточная мультиязычность (ru-модель UDPipe, en/zh-контент) — Phase 2/DEBT-205». Текст `docs/DEBT.md` для DEBT-328 обновить (closed с этой формулировкой), триаж-артефакт не менять.

### 2.5. Поэтапная миграция P6 (без слома 1466/регрессии 25)
1. **P6.0 Инвентаризация:** выгрузить все константы/`re.compile`/таблицы `parser.py`/`deep_parser.py` в таблицу «symbol → kind → pattern_id → место использования»; собрать корпус для дифференциальной проверки (фразы из существующих тестов парсера/диалога/регрессии 25 + примеры) и снять JSON-снимок `ParseResult` (statements/mentions/markers/errors) на текущем коде (вне git/bug-reports или в `20-anton-report.md` как факт; файл снимка не коммитить без решения).
2. **P6.1 Pattern-узлы и загрузчик:** `NodeType.PATTERN`, `parser_patterns.json` (первая порция — lexicon + regex), `pattern_nodes.py`, `pattern_bank.py`, `tests/test_0_9_parser_patterns.py` (roundtrip/валидация/idempotent/кэш/изменение pattern-узла меняет поведение); пока парсер использует старые константы — тесты банка отдельно.
3. **P6.2 Lexicon/regex:** перевести чтение всех словарных множеств/регулярок на `self.patterns`; удалить дубли из кода; прогнать полный pytest + regression 25 + дифференциальный снимок.
4. **P6.3 Ontology/frames:** онтология глаголов/предлогов, события/время, имена/определения/коррекция/причины → `ontology`/`frame`-узлы; снова полный прогон + снимок.
5. **P6.4 Syntax/deep_parser:** синтаксические правила `parser.py` и `deep_parser.py` → `syntax`-узлы; `deep_parser` без собственных таблиц; полный прогон + снимок; при расхождении — чинить движок/данные до совпадения (не подгонять тесты и не переписывать baseline).
6. **P6.5 Зачистка/DEBT-328:** `grep`/AST-тест отсутствия русских таблиц/regex в `parser.py`/`deep_parser.py`; `test_0_9_parser_patterns.py` дополняется проверкой «изменение временного pattern-файла/графа меняет разбор без правки кода», «disabled pattern отключает правило», «bank cache инвалидируется»; закрыть DEBT-328; полный `pytest` 1466 passed/0 skipped, 0.2/0.4/0.5 и regression 25 baseline.
- **Откат/безопасность:** каждый шаг — отдельный набор изменений; при регрессе возврат к предыдущему шагу; старые константы удаляются только после зелёного полного прогона; тесты не редактируются под новое поведение (кроме случаев, где тест проверяет конкретную внутреннюю константу — тогда тест переводится на публичный API/банк с сохранением проверяемого смысла; число тестов не уменьшать).
- **Границы:** не менять `Dialogue.turn`, `ResponsePlan`, `Realizer`, `Verifier`, `materialize`, `graph`; не менять `data/azbuka.json` и `constructions.json`; не добавлять en/zh; никаких БД/часов/сети в новых модулях (`test_0_3_no_direct.py`); `test_0_5_no_llm.py` (3 строки whitelist/0 вне), `test_0_5_russian_only.py` (JSON не сканируется тестом, но в .py новых русских «заглушек» нет), `test_0_5_construction_nodes.py` (175/36) зелёные.

---

## 3. Мёртвый код: сверка, полный список, решения

### 3.1. Сверка чисел (обязательно зафиксировать в `20-anton-report.md`)
- Исходный 0.1 (до pre0.2): **23 candidate / 60 excluded_dynamic / 7 needs_manual** — числа из `00-source-plan-0.9.md`/брифа.
- `pre0.2/10-stepa-decisions.md`: §5 — все 7 needs_manual переведены в `excluded_dynamic`; §7 — 4 записи `excluded_dynamic` → `candidate` (`GraphPattern` в `generator.py`, `azbuka_case_sensitive_words`, `for_owner`, `neighbors`), 2 записи `excluded_dynamic` → `needs_manual` (`working_ttl_turns`, `xpos`).
- Канон артефакта 0.1 (HEAD): **27 candidate / 61 excluded_dynamic / 2 needs_manual**, sha256 `61af5bc2…`; `collect_dead_code.py --check` ожидает `items=90 candidates=27`.
- **На HEAD `81c4436` часть кандидатов уже неактуальна:** `tests/test_m47_5_arbiter.py` удалён в 0.5 (запись `Verifier` из него — moot), `tests/test_m48_dialog_regression.py` уже без `json`; part строк сдвинулась; pyflakes на HEAD: `pyflakes griga scripts` = 4 известных, `pyflakes griga scripts tests` = 52 предупреждения. P1 обязан пересчитать по HEAD (static+dynamic+AST) и удалить только реально оставшееся; по каждому пункту — строка в `20-anton-report.md`.

### 3.2. Кандидаты (`status=candidate` в 0.1 JSON; 27 записей)

| # | символ | файл:строка (0.1 / HEAD) | вид | Решение 0.9 |
|---:|---|---|---|---|
| 1 | `_data` | `griga/graph/azbuka.py:334` / `:343` | function | удалить (0 вызовов; `_default_data` используется напрямую) |
| 2 | `azbuka_case_sensitive_words` | `griga/graph/azbuka.py:395` / `:404` | function | удалить (только docs) |
| 3 | `for_owner` | `griga/graph/graph.py:86` / `:124` | method | удалить (только docs; `for_session`/`KnowledgeGraph(owner_id=)` живые) |
| 4 | `neighbors` | `griga/graph/graph.py:317` / `:386` | method | удалить (только vendor d3) |
| 5 | `Edge` | `griga/learning/forgetting.py:14` | import | удалить импорт |
| 6 | `SELF_NAME_LABEL` | `griga/perception/models.py:34` | constant | удалить |
| 7 | `EVENT_TIME_LABEL` | `griga/perception/models.py:40` | constant | удалить |
| 8 | `_best_event_object` | `griga/perception/parser.py:2524` / `:2528` | method | удалить (используется только `_best_event_object_pair`) |
| 9 | `adjectives_of` | `griga/perception/syntax.py:166` | method | удалить |
| 10 | `lru_cache` | `griga/speech/constructions.py:13` | import | удалить импорт |
| 11 | `GraphPattern` | `griga/speech/generator.py:38` / pyflakes `:39` | import | удалить импорт (многострочный импорт; не путать с живым `constructions.py`) |
| 12 | `_numeric_claims` | `griga/speech/verifier.py:803` / `:806` | method | удалить (оставить `_numeric_claims_with_spans`) |
| 13 | `RelationType` | `scripts/demo_validation.py:14` | import | удалить импорт |
| 14 | `RelationType` | `tests/integration/test_reflection_flow.py:12` | import | удалить импорт |
| 15 | `uuid` | `tests/test_m13_events.py:7` | import | удалить импорт |
| 16 | `Statement` | `tests/test_m45_verifier.py:8` | import | удалить импорт |
| 17 | `Edge` | `tests/test_m47_2_coreference.py:6` | import | удалить импорт |
| 18 | `STATUS_ASSERTED` | `tests/test_m47_2_coreference.py:6` | import | удалить импорт |
| 19 | `Node` | `tests/test_m47_2_coreference.py:8` | import | удалить импорт |
| 20 | `NodeType` | `tests/test_m47_2_coreference.py:8` | import | удалить импорт |
| 21 | `RelationType` | `tests/test_m47_2_coreference.py:9` | import | удалить импорт |
| 22 | `apply_parse` | `tests/test_m47_2_identity.py:16` | import | удалить импорт |
| 23 | `Verifier` | `tests/test_m47_5_arbiter.py:21` | import | файла нет на HEAD (удалён в 0.5) — moot, зафиксировать |
| 24 | `json` | `tests/test_m48_dialog_regression.py:5` | import | на HEAD нет этого импорта (файл изменён) — пересчитать; если есть аналог — удалить |
| 25 | `User` | `tests/test_m49_language_profile.py:24` | import | удалить импорт |
| 26 | `NodeType` | `tests/test_m50_shared_scope.py:22` | import | удалить импорт |
| 27 | `Polarity` | `tests/test_validation.py:6` | import | удалить импорт |

### 3.3. `needs_manual` (канон 2) и исторические 7
- **`working_ttl_turns`** (`griga/config.py:58` / `:73`, чтение `:363`; `config.toml` `[memory] working_ttl_turns = 20`) — **удалить** поле `MemoryConfig.working_ttl_turns`, чтение в `load_config`, ключ из `config.toml`. Проверить: тесты конфига не ссылаются (по grep — только config.py/config.toml); `Config.memory.top_k` живёт.
- **`xpos`** (`griga/perception/syntax.py:33`, заполнение `:202`) — **оставить** как публичное поле `SyntaxToken` (данные UDPipe CoNLL-U; может использоваться pattern-правилами); закрепить тестом `test_0_9_dead_code.py::test_syntax_token_keeps_xpos` (parse_conllu → `token.xpos == fields[4]`).
- Исторические 7 (уже `excluded_dynamic` в каноне, не трогать): `CONSTRUCTION` (`node.py:17`, публичный Enum), `exc_type`/`tb` (`storage/postgres.py:276`, протокол `__exit__`), `daemon_threads`/`allow_reuse_address`/`log_message`/`do_GET`/`do_POST` (`visualization/server.py:258–332`, фреймворк-колбэки; `format` — параметр callback). Итого `needs_manual` после P1 = 0.

### 3.4. `excluded_dynamic` (61 запись) — **не трогать**
Полный состав канона 0.1 (сгруппировано; по файлам и символам; 61 запись):
- `griga/dialogue.py`: `last_llm_text` ×3, `last_llm_verification` ×5, `last_activation` ×1, `last_memory` ×1 (строки 453/454/736/737/841/842/1477/1521/1589).
- `griga/evaluation/multi_turn.py`: `first_failure`.
- `griga/graph/azbuka.py`: `facts_total`.
- `griga/graph/edge.py`: `created_at`, `updated_at`.
- `griga/graph/graph.py`: `get_status`, `iter_nodes`.
- `griga/graph/node.py`: `RELATION`, `INTENT`, `CONSTRUCTION`, `created_at`, `updated_at`.
- `griga/graph/relations.py`: `BASE_RELATION_TYPES`.
- `griga/learning/episode.py`: `is_closed`, `load_latest_episode`.
- `griga/learning/reflection.py`: `last_report` ×3.
- `griga/learning/supervised.py`: `confirm`, `deny`.
- `griga/memory/users.py`: `graph_for`.
- `griga/perception/models.py`: `WEAK_RELATION_WEIGHT`, `is_weak`, `relation_kind`, `is_emotional`, `node_names`, `concept_names`, `find_statement`.
- `griga/perception/syntax.py`: `is_punctuation`, `available`.
- `griga/speech/constructions.py`: `has_edge`.
- `griga/speech/intents.py`: `anchor`.
- `griga/speech/preprocessor.py`: `strip_fillers`.
- `griga/speech/verifier.py`: `check_safety`, `_violation_result`, `generate_and_verify`.
- `griga/storage/memory.py`: `truncate_all`.
- `griga/storage/postgres.py`: `autocommit`, `truncate_all`, `exc_type`, `tb`.
- `griga/thinking/spreader.py`: `is_empty`, `last_activation` ×2, `last_memory` ×2.
- `griga/validation/validator.py`: `accepted`.
- `griga/visualization/server.py`: `daemon_threads`, `allow_reuse_address`, `format`, `log_message`, `do_GET`, `do_POST`.
Итого 61. Эти символы имеют статические/динамические ссылки (протокол/фреймворк/публичный Enum/совместимость); 7 бывших `needs_manual` вошли сюда после pre0.2. **LLM-атрибуты (`last_llm_*`) не удалять повторно** (0.5 уже удалил LLM-инфраструктуру; grep-whitelist 3 строки).

### 3.5. Процедура P1
1. Пересчитать кандидатов по HEAD: для каждого — `git grep -n -w "<sym>" -- griga scripts tests` (0 ссылок кроме определения/импорта) + dynamic-grep 9 паттернов + AST (enum/атрибуты/локальные не удалять без ревью). Для импортов — поиск в области файла.
2. Удалить подтверждённые символы/импорты; `working_ttl_turns` — поле/чтение/ключ config; `xpos` — оставить + тест. Не изменять 61 excluded.
3. `pyflakes griga scripts` → 0 (4 известных исчезают). `pyflakes griga scripts tests` — удалённые 0.1-кандидаты исчезают; прочие предупреждения тестов 0.2–0.8 (не входят в инвентарь 0.1) зафиксировать в отчёте, не удалять код тестов пачкой без ревью.
4. `pytest -q -o addopts=` → 1466 passed/0 failed/0 skipped; `capture_regression_baseline.py --check` OK (`total=25 allowed=25 failed=0`, sha `09b0c2a9…`); `test_0_5_no_llm/russian_only/construction_nodes` зелёные; `test_0_9_dead_code.py` (xpos, `working_ttl_turns` отсутствует в Config, удалённые символы не импортируются — точечно).
5. `15-dead-code.json/.md` и инструмент 0.1 не перезаписывать; результат — раздел в `20-anton-report.md`.

---

## 4. DEBT-015 / `delete_user` — канонический каскад

### 4.1. Публичный API
Новый `griga/memory/retention.py`:
```python
@dataclass(frozen=True)
class DeleteUserReport:
    user_id: uuid.UUID
    dry_run: bool = False
    nodes: int = 0
    edges: int = 0
    graph_events: int = 0
    sessions: int = 0
    quotas: int = 0
    trust_sources: int = 0
    pool_slots_released: int = 0
    remaining_orphans: int = 0  # должно быть 0

def delete_user_data(storage_or_graph, user_id: uuid.UUID | str, *, dry_run: bool = False) -> DeleteUserReport
```
- `UserDirectory.delete_user(user_or_name: User | str | uuid.UUID, *, dry_run: bool = False) -> DeleteUserReport` в `griga/memory/users.py` (работает и с `MemoryStorage`, и с `PostgresStorage`; тип storage расширить/принимать duck-typing).
- CLI `scripts/delete_user.py`: `--user <имя|uuid>`, `--dry-run` (по умолчанию при отсутствии `--apply`), `--apply` (выполняет; без него только план), `--json` опционально; на рабочей БД в 0.9 **не запускать** (только MemoryStorage/тестовая БД/по команде лида).
- Storage API (реализовать в `MemoryStorage` и `PostgresStorage`): `delete_user(user_id: uuid.UUID) -> None` (удаление users row), `delete_sessions_for_user(owner_id) -> int`, `delete_quota(owner_id) -> int`, `delete_trust_source(source_key: str) -> int`, `delete_graph_events(..., session_id: str | None = None)` (расширить существующий фильтр; без фильтров — 0, как сейчас); при необходимости `load_sessions(owner_id=...)` уже есть (проверить сигнатуры memory/postgres `load_sessions`). Транзакционность: для Postgres `delete_user_data` выполняет удаление в одной транзакции (локально `conn.autocommit=False` с `commit/rollback` и восстановлением, однопроцессный режим; или единый SQL-пакет), чтобы не оставить полуудалённое состояние; для MemoryStorage — последовательно, с идемпотентностью.

### 4.2. Что удаляется (полный список)
1. **Узлы владельца:** все `nodes` с `owner_id=user_id` — включая `kind="gestalt"` (хук `purge_gestalts_for_user`, `gestalt.py:555–574`), `kind="answer_trace"` (`purge_answer_traces_for_user`, `tracing/service.py:259–261`), `kind="dream_replay"` (`dream.py:493–502`), `kind="reflection"`/M51 (`learning/reflection.py:749–757`), `kind="session_episode"` (`episode.py:252–260`), USER-узел, концепты/события/свойства. Порядок: специализированные хуки → общий обход оставшихся узлов владельца (`graph.delete_node` для памяти + `storage.delete_node`), предварительно собрав их id для очистки событий.
2. **Рёбра:** инцидентные удаляемым узлам и все `edges.owner_id=user_id` (в Postgres удаляются каскадом по узлам/owner; в MemoryStorage — явно `storage.delete_edge`; `graph.delete_node` уже убирает инцидентные из памяти, но в MemoryStorage `delete_node` удаляет и рёбра в хранилище — проверить и дополнить при необходимости).
3. **`graph_events`:** удалить все события: (а) `owner_id=user_id`; (б) `entity_id` ∈ id удаляемых узлов/рёбер (включая pre-existing create-события 0.2 с metadata/source и события answer_trace/gestalt/dream); (в) `session_id` ∈ сессии владельца (для событий без owner_id, но привязанных к его сессиям). Других событий не трогать. События `trust_change`/`promote`/`unpromote` владельца попадают в (а)/(б).
4. **`trust_sources`:** удалить `user:<uuid>` (персональный ключ; `trust.py:217–224` формат). `origin:system/user/legacy/promoted/inferred` (5 строк шаблона) и чужие `user:*` **не удалять**. Метод `TrustManager.forget_user(user_id)` (очистить `_local_sources` от `user:<id>`), если экземпляр существует; новые экземпляры читают из storage.
5. **Сессии/квоты/пул:** удалить `sessions` с `owner_id=user_id` и `user_quotas` этой строки; освободить ресурсы: `slots/disk` из `sessions.metadata.budget` (или по `SessionBudget.from_dict`), вызвать `storage.release_quota`/`release_pool` (с `GREATEST(0, …)`) либо пересчитать счётчики; в результате `resource_pool.slots_used` не должен держать слоты удалённого пользователя. (Порядок: снять/учесть бюджет → удалить сессии/квоту → удалить пользователя.)
6. **`users`:** удалить строку пользователя последней (после events/sessions, чтобы `ON DELETE SET NULL` не оставил сирот). `users` удаляется по id.
7. **Что НЕ удаляется:** `origin:*` в `trust_sources`; анонимные глобальные узлы `reflection_aggregate_global` / `general_reflection_global` (`owner_id=None`, `scope="global"`, `service=True`, только счётчики/коды; см. `aggregates.py:34–36,85–125,229–295`) — не содержат UUID/имён/текста; другие пользователи/их узлы/рёбра/сессии/квоты/события; общие системные узлы/рёбра (`owner_id=None`) без связи с пользователем (например, azbuka/seed); конструкторные/паттерн-графы (in-memory).
8. **Pre-existing create-аудит 0.2:** события `action="create"` с `after.metadata`/`source` содержат сырые данные (см. §7); delete_user обязан удалить их для удаляемого владельца/его сущностей (п.3) — тест с искусственным pre-existing create-событием и metadata `{"source": "сырая личная фраза"}`.
9. **Сироты/идемпотентность:** после операции `remaining_orphans == 0`; проверки SQL/MemoryStorage: нет `nodes/edges/sessions/user_quotas` с owner=id; нет `graph_events` с owner=id/entity_id/session_id удалённых; нет `trust_sources` с `user:<id>`; повторный вызов `delete_user_data` возвращает нулевые счётчики и не падает. `dry_run=True` ничего не меняет и возвращает план.

### 4.3. Тесты `tests/test_0_9_delete_user.py` (MemoryStorage, временные `uuid4()`)
- Полный каскад на пользователе с: USER-узлом, личными фактами, гештальтом, answer_trace, dream_replay, M51-рефлексией/эпизодом, сессией+квотой (с `SessionBudget`), `trust_sources user:<id>` + `origin:system`/`origin:user`, `graph_events` (create/trust_change/promote/update) и pre-existing create с сырым source; второй пользователь с данными; глобальные агрегаты `reflection_aggregate_global`/`general_reflection_global`.
- Проверки: всё перечисленное в §4.2 удалено; второй пользователь/`origin:*`/глобальные агрегаты целы; `remaining_orphans==0`; `dry_run` не меняет; повтор идемпотентен; `UserDirectory.delete_user` и `delete_user_data` работают на `MemoryStorage`.
- Опционально `@pytest.mark.pg` тест на тестовой БД (`GRIGA_TEST_DATABASE_URL`, не рабочая): создать временного пользователя, удалить, проверить отсутствие сирот; затем удалить тестовые данные; временные пользователи в рабочей БД не создаются.
- Не сломать: `test_0_8_*` (59), 0.7 (74), 0.6 (48), 0.2 (51), `test_0_7_gestalt_model.py::test_apply_trace_and_purge_gestalts_for_user`, 0.6 cascade тесты, весь `pytest` 1466 passed/0 skipped.

---

## 5. D-05 — ACL по умолчанию

### 5.1. Изменение `KnowledgeGraph`
- `griga/graph/graph.py::KnowledgeGraph.__init__`: добавить параметр **`system_context: bool = False`**; сохранить `enforce_acl: bool = True` (дефолт) и `include_self/include_quarantine=False`; пробросить `system_context` в `for_owner`/`for_session`/`reload`/копии (как `enforce_acl`).
- `_is_user_context`/`_check_acl_write`: ACL активен при `enforce_acl=True` **всегда**, независимо от `owner_id`:
```python
def _check_acl_write(self, *, scope, origin, session_id=None):
    if not self.enforce_acl:
        return
    if scope != SCOPE_GLOBAL:
        return
    if origin in {ORIGIN_SYSTEM, ORIGIN_PROMOTED}:
        return
    if self.system_context:
        return
    raise ScopeViolationError("direct write to general is forbidden; use quarantine/promotion")
```
(если `system_context` внутри пользовательского графа — запретить комбинацию `owner_id is not None and system_context` в `__init__` `ValueError("system_context requires owner_id=None")`, чтобы не было дыры).
- `_is_user_context()` больше не основан на `owner_id is not None`; можно оставить как `return not self.system_context` для обратной совместимости внутренних вызовов, но `_check_acl_write` не должен возвращаться к `owner_id`-условию.
- Запрет распространяется на `add_node`, `add_edge` (включая `metadata["scope"]`/`metadata["origin"]`), а значит на `materialize.apply_parse`/`Dialogue` без owner: попытка записать `global` с `origin=user/legacy/inferred` → `ScopeViolationError` (в пользовательском контексте materialize по-прежнему уводит мировые факты в `quarantine`, `materialize.py:327–371` — не ломать).
- `enforce_acl=False` оставить только как явный тестовый escape (сейчас в тестах не используется; в новом коде не применять).

### 5.2. Кто обязан передать `system_context=True`
- `griga/reflection/aggregates.py::_system_graph` (`aggregates.py:45–51`): `KnowledgeGraph(storage, owner_id=None, system_context=True)` — системная запись глобальных анонимных агрегатов (`origin="inferred"`); иначе `record_reflection_aggregate`/`run_general_reflection` сломаются.
- Тестовые фикстуры «мировой граф без пользователя» (чистые unit-тесты графа/парсера/материализации, где факты — мир, а не пользователь): `KnowledgeGraph(MemoryStorage(), system_context=True)` — явный системный контекст.
- Тесты регрессии 25 (`tests/test_0_5_realizer_regression.py`, `tests/test_m45_dialog_regression.py` и их фикстуры): `system_context=True`, чтобы сохранить baseline `09b0c2a9…` без изменения ответов; owner_id остаётся None, поведение легаси-мира сохраняется, но дыра закрыта явным флагом.
- Системные загрузчики с `origin="system"` (`azbuka.py`, `load_synonyms`, seed) флага не требуют (разрешены по origin); если где-то пишут `origin="legacy"/"inferred"` без owner — явно `system_context=True` или перевод на owner/системный origin.
- `episode.save_episode`/`learning/reflection._write_event` при `owner_id=None` пишут `scope="global", origin="inferred"` — легаси-путь; в тестах с `system_context=True` он разрешён; в продакшене все диалоги с owner_id (пользователь/временный). Не менять их сигнатуры; если тест намеренно проверяет отказ без owner — ожидать `ScopeViolationError`.

### 5.3. Миграция легаси-фикстур
- Базовая оценка: 355 вызовов `KnowledgeGraph(...)` в тестах, 277 без аргумента `owner_id`, 109 файлов (скан по AST/строке до закрывающей скобки); не все пишут global — после включения ACL править только падающие тесты.
- Правила выбора:
  1. **Пользовательские/диалоговые/trust/reflection/AG-тесты** (`Dialogue(owner_id=...)` или временный `UserDirectory.ensure` на `MemoryStorage`) — перевести граф на `owner_id=uuid4()`/временного пользователя, `scope` по 0.2 (`user`/`quarantine`/`session`); проверить, что ожидания теста не завязаны на глобальную видимость чужих фактов.
  2. **Чисто мировые unit-тесты** (парсер/материализация/граф без диалога, где пользователь не участвует) — `system_context=True` (явный мировой контекст), либо `origin="system"` только если это действительно системный факт.
  3. **Регрессия 25** — `system_context=True` (baseline не перезаписывать).
  4. **Тесты, намеренно проверяющие ACL-отказ** — ожидать `ScopeViolationError` (новый тест + при необходимости существующие `test_0_2_acl.py`).
- Не использовать `enforce_acl=False` для обхода; не ослаблять ACL; не менять baseline-файлы/`30-regression-realizer.json`.
- `tests/test_0_9_acl_default.py`: `KnowledgeGraph(MemoryStorage())` + `Node(..., scope="global", origin="user")` → `ScopeViolationError`; то же для `Edge` (нужны узлы, созданные в system_context или через owner) → `ScopeViolationError`; `system_context=True` → успех; `origin="system"` без флага → успех; owner-граф: general с `origin=user` → отказ, `quarantine`/`user` → успех; передача `scope` через `metadata` тоже проверяется; `system_context=True` с `owner_id` → `ValueError`.
- Приёмка: `pytest -q -o addopts=` 1466 passed/0 skipped; `capture_regression_baseline.py --check` OK; `test_0_4_scope_origin` (включая `[pg]` на тестовой БД) зелёный.

---

## 6. Свип retention — явный вызов/команда

- **Функция:** `purge_expired_answer_traces(graph, *, now: datetime, retention_days: int, owner_id: uuid.UUID | None = None) -> int` остаётся в `griga/tracing/service.py:264–294` (поведение: удаляет узлы `answer_trace` с `created_at + retention_days < now`, отсутствующий/нечитаемый `created_at` — тоже; удаляет их `graph_events` через `_delete_trace_nodes`). `now` — aware; naive нормализуется в UTC (как сейчас); без фильтров по owner — все владельцы, с `owner_id` — только его.
- **Скрипт `scripts/sweep_retention.py`:** argparse: `--dry-run` (по умолчанию, если не `--apply`), `--apply`, `--now ISO8601` (опционально; иначе `SystemTimeProvider().now()`; naive → UTC или ошибка — зафиксировать), `--retention-days N` (по умолчанию `Config().tracing.retention_days` / `load_config().tracing.retention_days` = 7; валидация `>=1`), `--owner-id UUID` (опционально), `--json` опционально; открывает `PostgresStorage` (или `MemoryStorage` только для внутренних тестов), `KnowledgeGraph(storage, owner_id=None, system_context=True)`; dry-run считает кандидатов без удаления (можно через ту же логику/обход узлов), apply вызывает `purge_expired_answer_traces`. На рабочей БД в 0.9 не запускать; только тестовая БД/по команде лида.
- **Явный метод (опционально, рекомендуется):** `Dialogue.sweep_expired_answer_traces(*, now: datetime | None = None) -> int` — вызывает `purge_expired_answer_traces(self.graph, now=now or self.clock.now(), retention_days=self.config.tracing.retention_days, owner_id=self.owner_id)`; **никогда** не вызывается из `__init__`/`turn`/`close_session`.
- **Конфиг:** `[tracing] retention_days = 7` (`config.toml`, `config.py:177–184`, валидация `>=1` в `config.py:561–562`) **не менять**; тест `test_0_7_two_phase_retention.py:208–212` остаётся зелёным.
- **Запрет автосвипа:** никаких потоков/таймеров/`sleep`/фоновых вызовов; `purge_expired_answer_traces` не вызывается из `Dialogue.__init__/turn/close_session` (spy count 0); `close_session` по-прежнему чистит только трассы своей сессии после 0.7-рефлексии (`dialogue.py:1883–1889`).
- **Тесты `tests/test_0_9_retention_sweep.py`:** (1) явный вызов функции удаляет просроченные узлы и их события, свежие/чужие не трогает, `owner_id` фильтрует; (2) отсутствие/битый `created_at` удаляется; (3) `--dry-run` скрипта (через импорт функции/CLI runner на MemoryStorage) не меняет граф, `--apply` удаляет; (4) `retention_days=7` в Config/load_config/config.toml; (5) spy на `purge_expired_answer_traces` при создании `Dialogue`, `turn`, `close_session` = 0; (6) существующие 0.6/0.7 тесты зелёные.

---

## 7. Create-аудит: приватность

### 7.1. Проблема (факт)
`graph.add_node` (`graph.py:444–452`) и `add_edge` (`graph.py:542–552`) вызывают `_audit("node"/"edge", id, "create", after=node.to_row()/edge.to_row(), source=node.metadata.get("source")/edge.metadata.get("source"))`. `to_row()` включает `metadata` целиком; `materialize.py:382–384` кладёт в metadata `source=statement.source_text` (это исходное предложение, `parser.py:2305–2307`), в узлах — `description`/`phrase`/`source` (`materialize.py:155–200`). Итог: `graph_events action="create"` хранит сырые личные фразы в `after.metadata` и в `source`. Наблюдение 0.8 §5.1 подтверждено.

### 7.2. Решение (код)
- В `KnowledgeGraph` ввести `_audit_entity_payload(entity_type: str, row: dict) -> dict` (или для node/edge отдельно) и передавать его в `after` для `create` (и при желании для других событий создания):
  - **node:** `id`, `type`, `confidence`, `scope`, `origin`, `owner_id`, `metadata_keys` (отсортированные имена ключей metadata, без значений), `metadata_sha256` (sha256 канонического `json.dumps(metadata, sort_keys=True, ensure_ascii=False)`); **без `name`** (может быть личным именем) — допустимо `name_sha256`; **без `metadata`**.
  - **edge:** `id`, `source_id`, `target_id`, `relation_type`, `weight`, `status`, `scope`, `origin`, `owner_id`, `metadata_keys`, `metadata_sha256`; **без `metadata`**.
  - `before` для create отсутствует.
- **Поле `source` события (`graph_events.source`):** не брать сырой `metadata["source"]` (может быть предложением). Функция `_audit_source_code(metadata)` → строка из белого списка коротких кодов (`"answer_trace"`, `"gestalt"`, `"dream_replay"`, `"reflection"`, `"azbuka"`, `"self_model"`, `"seed"`, `"analysis"`? — только существующие реальные коды) или `metadata.get("source_code")`; если значение не короткий код (`^[a-z0-9_:-]{1,32}$`) или это `statement.source_text` — `"redacted"` (+ опционально `source_sha256` в payload). Тесты 0.6/0.7/0.8 ждут на create event `source`: `"answer_trace"` (`test_0_6_answer_trace_node.py:153`), `"gestalt"` (`test_0_7_gestalt_model.py:225`), `"dream_replay"` (`test_0_7_dream_replay.py:202`), `"reflection"` — эти короткие коды сохраняются.
- **Другие события:** `trust_change`/`promote`/`unpromote` (`trust.py:884+`, `edge_service.py:577+`), `update_weight`, `confirm`, `negate`, `retract`, `restore`, `set_status` — уже пишут ограниченные поля/коды; не менять. `EdgeService._audit_event` — проверить, что не добавляет metadata целиком.
- **Фактовые metadata не менять:** `edges.metadata["source"]` с фразой и `metadata["phrase"]` остаются моделью происхождения факта (нужны для парсера/регрессии); 0.9 устраняет дублирование в аудит. Остаточный риск (сырой текст в metadata факта) зафиксировать в `12-adr-input.md`/DEBT.md как осознанное ограничение Phase 0 (удаляется вместе с узлом/ребром/`delete_user`); отдельная миграция формата metadata — Phase 1+.
- **Старые события:** не переписывать в рабочей БД; для удаляемого пользователя они удаляются `delete_user_data`; в тестах создать искусственное pre-existing create-событие с сырым metadata и проверить его удаление.

### 7.3. Тесты `tests/test_0_9_create_audit_privacy.py`
- `graph.add_node`/`add_edge` с `metadata={"source": "сырая личная фраза", "phrase": "ещё текст"}` → `storage.load_events`: `action="create"`, в `after` нет `metadata` со значениями, нет подстроки «сырая личная фраза», есть `metadata_keys`/`metadata_sha256`; `source` события — не «сырая личная фраза» (короткий код/`redacted`).
- Короткие коды `source="answer_trace"`/`"gestalt"`/`"dream_replay"`/`"reflection"` сохраняются (существующие тесты 0.6/0.7 зелёные).
- `delete_user` удаляет pre-existing create-событие с сырым metadata для владельца; чужое не тронуто.
- Полный `pytest` — 1466 passed/0 skipped; 0.2/0.6/0.7/0.8 зелёные.

---

## 8. CI и единая команда

- **`requirements-dev.txt`** (новый): `pyflakes==4.0.3` (pytest уже в `requirements.txt`; runtime requirements не менять; vulture/coverage в CI не обязательны).
- **`scripts/check_all.py`** — единая команда (`python scripts/check_all.py`; опции `--no-db`/`--quick`):
  1. `pytest -q -o addopts=` (полный; при заданном `GRIGA_TEST_DATABASE_URL` или доступной тестовой БД; при `--no-db` печатает, что `[pg]` может скипнуть, и **не** считает skip ошибкой только в этом режиме).
  2. `pytest -q -o addopts= -m pg` (если БД доступна; требует `passed`, **0 skipped**, **0 failed**).
  3. `pyflakes griga scripts` → 0 предупреждений; `pyflakes tests` — допустимы только зафиксированные в отчёте остатки (после P1 список должен совпасть с зафиксированным; для gate использовать `pyflakes griga scripts` как жёсткий 0 и `pyflakes tests` как отчёт).
  4. `python bug-reports/phase0-01/tools/capture_regression_baseline.py --check` → `CHECK OK`, `total=25 allowed=25 failed=0`, `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; проверить SHA-256 baseline-файлов (`2A0E43EA…`, `AAE9B2BC…`, `AB63E059…`).
  5. `python scripts/migrate_0_2.py --check` (если БД доступна) и `python scripts/migrate_0_8.py --check` (только `--check`, **никогда `--apply`**) → `CHECK OK`.
  6. Проверка SHA/неизменности baseline-файлов (`14-regression-baseline.json/.md`, `30-regression-realizer.json`), git-гигиены (нет staged/запрещённых файлов) — предупреждающе/жёстко по решению; печатать итог.
  Код возврата 0 только при всех обязательных OK; вывод — человекочитаемый + `--json` при желании.
- **`.github/workflows/ci.yml`** (новый; `.github` сейчас нет):
  - `name: ci`; `on: [push, pull_request]`;
  - `runs-on: windows-latest` (текущее окружение/зависимости; при проблемах — `ubuntu-latest`, но зафиксировать проверенный вариант);
  - `services`/PostgreSQL: на GitHub Actions для Windows `services` не поддерживается как на Linux — использовать шаг установки/запуска PostgreSQL (choco/официальный installer) или выбрать `ubuntu-latest` с `services: postgres:16`; рабочий вариант определить при P8 и проверить локально; в любом случае тестовая БД `griga_v01_test`, env `GRIGA_TEST_DATABASE_URL=postgresql://griga:griga@localhost:5432/griga_v01_test`, **без** `GRIGA_DATABASE_URL` и без LLM-ключей/секретов; `.env` не создавать/не использовать;
  - steps: `actions/checkout@v4`, `actions/setup-python@v5` (`python-version: "3.10"`), `pip install -r requirements.txt -r requirements-dev.txt`, `python scripts/check_all.py` (с тестовой БД);
  - никаких `migrate --apply`/`delete_user --apply`/свипа на рабочей БД; только тестовая.
- **Критерий зелёного — сценарий:** CI/`check_all.py` зелёный = полный pytest (1466 + новые) passed / 0 failed / 0 skipped; `-m pg` passed / 0 skipped; regression 25 12 passed и baseline не перезаписан; сценарные проверки (регрессия диалога/25 + сценарии Даши) подтверждают, что Гриша ответил по сценарию; только unit-зелёный без сценарного блока не считается зелёным. В `20-anton-report.md` — фактические команды/вывод; в `13-dasha-requirements.md` — ТС на CI.

---

## 9. ADR, `docs/DEBT.md`, документация

### 9.1. ADR
- Тексты ADR 0.2–0.8 пишет пользователь; 0.9 не пишет ADR и не подменяет их. `12-adr-input.md` содержит: индекс блоков Phase 0 (0.2–0.8 — «отсутствует, текст — за пользователем»; существующие 001–006, 008–010, 014, 015, 041–048, 050, 051; ADR-007 — пропуск по DEBT-004), рекомендуемые свободные номера 0052–0058 (не жёстко), вход/проект 0.9 (контекст/решения/альтернативы/последствия/проверка).
- В `docs/adr/README.md` (если пользователь подтвердит на P7): строки-пометки «ADR 0.2–0.8 — отсутствует (текст пишет пользователь)» без выдумывания названий/номеров; в `docs/README.md`/`docs/ARCHITECTURE.md` синхронизировать статусы существующих ADR и §10/§2.4 (DEBT-301/303/304) фактическими сведениями; ADR-050/051/041–048 уже есть в `docs/adr/` — подтянуть таблицы, не менять текст ADR.
- Живые README/CHANGELOG/USAGE/Home/VISION/ROADMAP/DIALOG_REGRESSION и исторические LLM-описания **не трогать** — зона пользователя, зафиксировано в 12-adr-input.

### 9.2. `docs/DEBT.md`
- Обновить по триажу 0.1 (CSV/MD не переписывать; sha `688285b2…` сохраняется): все **130 уникальных ID** (19 дублей закрытых — одна запись, как в CSV), разделы A/B/C/C2–C8/D/Закрытые долги; сохранить исходные статусы и добавить решения триажа (`выкинуть` 93 = 72 closed + 21 open/partial «не делаем/объединено»; `Phase 1` 11; `Phase 0.9` 7; `0.3` 6; `0.4` 5; `0.5` 3; `0.2` 3; `0.8` 2). Не менять решения триажа без отдельного решения; не переоткрывать closed.
- **Закрыть в 0.9:** 7 Phase 0.9 — `DEBT-004` (пропуск ADR-007 оставить, зафиксировать), `DEBT-107` (поглощён 0.4: JSONL-логи/`dt_ms`/счётчики; отдельные метрики — Phase 1), `DEBT-110` (CI/`check_all.py`), `DEBT-111` (tomli оставлен для 3.10; pymorphy2 warning отфильтрован узко), `DEBT-301` (§10 актуализирован), `DEBT-303` (схема metadata задокументирована), `DEBT-304` (статусы ADR синхронизированы; отсутствующие 0.2–0.8 помечены за пользователем); плюс `DEBT-015` (delete_user), `DEBT-328` (pattern-парсер, переопределение Phase 1 → closed 0.9), `DEBT-101` (reconcile + принятая не-ACID атомарность), `DEBT-014` (критерий ADR-005 + тест). `D-05`/create-аудит — отразить в закрытых/примечании (строки D-05 в DEBT.md не было — не ломать 130 ID; можно добавить примечание в §A/Закрытые).
- `DEBT-001` — остаётся Phase 1; `DEBT-013` — остаётся open/позже (Phase 1/2; роли/админка не в 0.9); `DEBT-205` — по триажу поглощено DEBT-328/выкинуть; `DEBT-328` закрыт 0.9 с пометкой, что en/zh-контент — Phase 2.
- После обновления `python bug-reports/phase0-01/tools/triage_debt.py --check` не запускать как gate изменения файла (он проверяет исходный 518569c); проверять вручную/своим скриптом: 130 ID, 7 Phase 0.9 closed, дубли не размножены, триаж-файлы не изменены.

---

## 10. Тесты 0.9 (новые и обязательные)

Новые файлы (все на `MemoryStorage`, временные `uuid4()`; имена можно уточнять, число тестов не уменьшать):
- `tests/test_0_9_dead_code.py` — xpos сохранён; `working_ttl_turns` отсутствует в Config/загрузке; удалённые символы не импортируются (точечные import-проверки).
- `tests/test_0_9_delete_user.py` — §4.3.
- `tests/test_0_9_acl_default.py` — §5.3.
- `tests/test_0_9_retention_sweep.py` — §6.
- `tests/test_0_9_create_audit_privacy.py` — §7.3.
- `tests/test_0_9_slots_reconcile.py` — `ResourceManager.reconcile`/`scripts/reconcile_slots.py`: dry-run/apply, освобождение подвисшего слота, чужие квоты/пул не ломаются, идемпотентность; `MemoryStorage` (+опц. `[pg]`).
- `tests/test_0_9_memory_criterion.py` — DEBT-014: asserted-факт → durable (`Statement.is_fact`/граф), вопрос/эмоция не пишутся.
- `tests/test_0_9_parser_patterns.py` — §2.5.
- `tests/test_0_9_ci_contract.py` (или проверки в `check_all.py`) — наличие `.github/workflows/ci.yml`, `scripts/check_all.py`, `requirements-dev.txt`; команда запускается; в `ci.yml` нет секретов/LLM/опастных `--apply`.

Обязательные существующие прогоны: полный `pytest -q -o addopts=` (**1466 + новые passed, 0 failed, 0 skipped**), `pytest -q -o addopts= -m pg` (**7 + новые passed, 0 skipped** на тестовой БД), regression 25 файлов (`12 passed`, `capture_regression_baseline.py --check` OK, hash `09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`), 0.2 (51), 0.6 (48), 0.7 (74), 0.8 (59), `test_0_3_no_direct.py`, `test_0_5_no_llm.py` (3/0), `test_0_5_russian_only.py`, `test_0_5_construction_nodes.py` (175/36). Baseline-файлы не перезаписывать; новые тесты не заменяют старые; число базовых 1466 не уменьшается.

---

## 11. Карта файлов (изменения Антона)

**Новые файлы (код/данные/скрипты):** `griga/memory/retention.py`, `griga/perception/parser_patterns.json`, `griga/perception/pattern_nodes.py`, `griga/perception/pattern_bank.py`, `griga/perception/pattern_engine.py`, `scripts/delete_user.py`, `scripts/sweep_retention.py`, `scripts/reconcile_slots.py`, `scripts/check_all.py`, `.github/workflows/ci.yml`, `requirements-dev.txt`.
**Изменяемые (код):** `griga/graph/node.py` (`NodeType.PATTERN`, удаление констант), `griga/graph/graph.py` (ACL/system_context, delete_user-хуки/audit, удаление `for_owner`/`neighbors`, `delete_node` при необходимости), `griga/graph/trust.py` (`forget_user`/delete source), `griga/graph/azbuka.py` (удаления), `griga/learning/forgetting.py` (импорт), `griga/perception/models.py` (удаления), `griga/perception/syntax.py` (удаление `adjectives_of`, `xpos` остаётся), `griga/perception/parser.py`, `griga/perception/deep_parser.py`, `griga/perception/morphology.py` (warning-фильтр), `griga/speech/constructions.py` (импорт), `griga/speech/generator.py` (импорт), `griga/speech/verifier.py` (удаление метода), `griga/reflection/aggregates.py` (`system_context=True`), `griga/storage/memory.py`, `griga/storage/postgres.py` (delete APIs, события session_id), `griga/session/resources.py` (`reconcile`), `griga/tracing/service.py` (при необходимости session filter/обёртка, поведение purge сохранить), `griga/config.py` (удаление `working_ttl_turns`), `config.toml` (удаление `[memory] working_ttl_turns`), `griga/dialogue.py` (только если нужен явный `sweep_expired_answer_traces`; иначе не трогать), `scripts/demo_validation.py` (импорт).
**Тесты:** новые `tests/test_0_9_*.py`; правки импортов 14 тестов-кандидатов; миграция легаси-фикстур D-05 (только падающие; регрессия 25 — `system_context=True`); удаление неиспользуемых импортов 0.1-кандидатов; тесты не удалять/не скипать.
**Документы:** `docs/DEBT.md`; точечно `docs/ARCHITECTURE.md` (§2.4/§10), `docs/README.md`, `docs/adr/README.md` (только статусы/пометки отсутствующих ADR 0.2–0.8; без текста ADR). `bug-reports/phase0-09/`: `20-anton-report.md` (Антон), `21-dasha-scenarios.md`/`22-dasha-report.md` (Даша), `23/24` при фиксах, `99-final-report.md` (Стёпа). `00/01/10/11/12/13` не перезаписывать.
**Не трогать:** `main`, тег, `bug-reports/phase0-01/15-dead-code.*`, `13-debt-triage.*`, `14-regression-baseline.*`, `bug-reports/phase0-05/30-regression-realizer.json`, 17 удалённых `bug-reports/*.md`, личный txt в `docs/`, `.env`, `logs/`, `data/azbuka.json`, `griga/speech/constructions.json`, существующие ADR, README/CHANGELOG, код Phase 1/2, Telegram, LLM, `en/zh`; не менять pre-existing сессию `d9bc30c6…`; не запускать `migrate_0_8 --apply`, `delete_user --apply`, `sweep --apply` на рабочей БД; не коммитить.
