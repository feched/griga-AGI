# 10-stepa-plan.md — Архитектурный план блока 0.5 «Генератор без LLM» (Стёпа)

- **Дата:** 31.12.2026
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `8aceef9` (`origin/foundation` = `8aceef9`); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Вход:** `00-source-plan-0.5.md`, `01-brief-stepa.md`, артефакты 0.1–0.4, `bug-reports/phase0-01/12-llm-traces.{md,csv}`, `13-debt-triage.md`, `14-regression-baseline.{json,md}`, код на HEAD `8aceef9`.
- **Статус:** план обязателен до 0.6 (`answer_trace` опирается на план ответа realizer'а); реализацию ведёт Антон по `11-0-5-contract.md`, приёмку — Даша по `13-dasha-requirements.md`; текст ADR пишет пользователь (вход — `12-adr-input.md`).
- **Границы:** только `foundation`; код/тесты/конфиги в этом блоке архитектор **не меняет**; `.env` **не читается**; `main`, тег `v0.10.1`, 17 удалённых `bug-reports/*.md`, личный txt в `docs/` не трогаются.

---

## 0. Сводка ключевых решений (коротко)

| № | Вопрос | Решение |
|---|---|---|
| 1 | Артефакты 0.5 | Только `bug-reports/phase0-05/`: `10` (план), `11` (контракт), `12` (ADR-вход), `13` (ТС Даши), отчёты исполнителей `20/21/22`, финальный `99`; машинные артефакты (JSON) — отчёт regression realizer'а `30-regression-realizer.json` (не перезаписывает baseline 0.1) |
| 2 | Что уже есть | `NodeType.CONSTRUCTION` есть в enum (`griga/graph/node.py:17`), но **ни одного узла/кода** не создано; банк конструкций — `griga/speech/constructions.json` (175 конструкций, 36 интентов — факт; см. `23-stepa-def-05-01-decision.md`) + `constructions.py`; `Generator` — существующий символический генератор; `Verifier` есть; `LLMStylist` есть; отдельного класса `model_router` **нет** — роутер внутри `LLMStylist.choose_model`/`REASONING_INTENTS`/`[llm].router` |
| 3 | Feature-flag | `config.toml`: `[generator] backend = "llm" \| "realizer"`; в P1–P3 дефолт `"llm"` (легаси не ломается), после P4 — только `"realizer"`; `Dialogue(..., generator_backend=None)` — явный override для тестов/скриптов; CLI `--generator` — только переходный (P3), в P4 удаляется вместе с `--llm-stylist` |
| 4 | Realizer v0 | Новые `griga/speech/plan.py` (`EpistemicStatus`, `PlanClaim`, `ResponsePlan`) и `griga/speech/realizer.py` (`Realizer`); конструкции — `construction`-узлы **отдельного системного in-memory графа** (`griga/speech/construction_nodes.py`, `NodeType.CONSTRUCTION`, `scope=global`, `origin=system`, из `constructions.json`), в пользовательский граф/БД **не пишутся**; поверхностная реализация — существующий `Generator` с банком из `construction`-узлов (тексты регрессии 25 совпадают с baseline байт-в-байт); слоты — из `WorkingMemory`/активных узлов/утверждений реплики |
| 5 | Fallback | Из данных графа: (1) активное ребро тематического узла → `construction`-узел подходящего отношения/направления → `Generator.render_slots`; (2) нет ребра → `construction`-узел интента `признать_незнание` (со слотом темы или без); (3) банк пуст/невалиден → `ValueError` на старте (fail-fast), хардкод-строк в realizer нет |
| 6 | Verifier + realizer | `Verifier.verify(plan.text, allowed_facts=plan.allowed_statements(), intent=..., focus=..., mode=None)` — строгий режим; проверяет safety, язык (`ru`), claim'ы S-R-O, числа, stale/retracted; `partial_drop` **остаётся** (вырезает предложения с hard-нарушениями; realizer помечает вырезанные claim'ы и берёт `verification.text`; пусто → fallback «не знаю») |
| 7 | Epistemic status | `know` / `suppose` / `unknown` на каждый `PlanClaim`; правило по `status`/`origin`/`confidence` рёбер и `source` (не константа): `confirmed`/`system`/`promoted` или `asserted` c `confidence >= know_threshold` → `know`; `inferred`, `source="llm"`, ниже порога → `suppose`; нет активного ребра/незнание/уточнение → `unknown`; пороги в `[epistemic]` (`know_threshold=0.7`, `suppose_threshold=0.3`); в плане — явно, в текст — через существующие hedge/ignorance-конструкции |
| 8 | Удаление LLM | Отдельный шаг **после** доказанной регрессии 25: удаляются `griga/speech/stylist.py`, `[llm]`, `LLMConfig`, `--llm-stylist`, LLM-ветки `Dialogue`/`logger`/`cli`/`agent`, `requests`; остаются исторически: `source="llm"` как метка perception-источника (parser/verifier, ADR-046), `CHANGELOG`/ADR/bug-reports/старые `logs/*`; `origin="llm"` в схеме 0.2 **отсутствует** (CHECK допускает только `system/legacy/user/promoted/inferred`) |
| 9 | grep-критерий | `git grep -n -I -i -E "llm\|stylist\|ollama\|saiga\|qwen\|model_router\|сайга\|ллм\|стилист\|модельный роутер\|языковая модель" -- griga scripts interfaces tests config.toml requirements.txt pyproject.toml` → **0** совпадений, кроме белого списка: только строки `source="llm"`/`source == "llm"` (parser/verifier и тест perception-метки); проверка — тестом `tests/test_0_5_no_llm.py` + ручной командой в P4 |
| 10 | D-05 (ACL-legacy) | **Переносится в 0.9**, не входит в 0.5: в легаси-контексте `owner_id=None` работает регрессия 25 и ~1172 старых теста; включение ACL сломает baseline и DoD 0.5; фиксация — §12, `docs/DEBT.md`/ADR-вход |
| 11 | `en`/`zh` | Только русский MVP: новых `en`/`zh` конструкций/шаблонов нет; удаляются `en`-ветки `format_moment` в `relative_time.py` и `zh`-ветка промпта (уходит со `stylist.py`); коды языков в `language.py` — параметр сессии 0.4, не заглушка контента (не удалять) |
| 12 | `.env` | Не читается. Ручной шаг **пользователя** до P4: проверить `.env` на `OLLAMA_HOST`, `GRIGA_OLLAMA_MODEL`, `GRIGA_OLLAMA_REASONING_MODEL`, `GRIGA_OLLAMA_URL` и иные LLM-переменные (без вывода значений в артефакты); `.env.example` содержит только `GRIGA_DATABASE_URL`/`GRIGA_TEST_DATABASE_URL` |
| 13 | Порядок | **P1 realizer core → P2 fallback/verifier/epistemic → P3 flag + регрессия 25 → гейт «realizer доказал» → P4 удаление LLM**; менять местами запрещено |
| 14 | DEBT Phase 0.5 | `DEBT-326`, `DEBT-327`, `DEBT-329` — закрываются в P4 с обоснованием (см. §8.5); `DEBT-101/014/015` и пр. не трогаются |
| 15 | Срок | 5–6 рабочих дней: P0 0.5 д (`.env` — пользователь, D-05 зафиксирован), P1 1.5 д, P2 1.5 д, P3 1 д, P4 1–1.5 д; при затягивании режем полноту конструкций/полировку fallback/доп. эпистемику, DoD не режем |

---

## 1. Ответы на 18 вопросов архитектору (раздел 8 `00-source-plan-0.5.md`)

### Вопрос 1. Формат и место артефактов 0.5
**Решение.** Все артефакты — в `bug-reports/phase0-05/`, только Markdown + один машинный JSON отчёта регрессии:
- `00-source-plan-0.5.md`, `01-brief-stepa.md` — вход (не перезаписываются);
- `10-stepa-plan.md` — этот план (18 ответов, задачи, риски, DoD);
- `11-0-5-contract.md` — канонический контракт (сигнатуры, правила, удаляемый список, grep, тесты, карта файлов);
- `12-adr-input.md` — вход/проект ADR (текст ADR пишет пользователь);
- `13-dasha-requirements.md` — ТС-01…ТС-12 для Даши;
- `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md` — отчёты исполнителей (пишутся ими по ходу);
- `99-final-report.md` — финальный отчёт (по решению пользователя пишет архитектор);
- `30-regression-realizer.json` (и `.md` при желании) — результат прогона 25 реплик с `backend="realizer"`: `allowed=25`, `failed=0`, `response_sha256` против baseline; **baseline 0.1 `bug-reports/phase0-01/14-regression-baseline.*` не перезаписывается**.
- Машинные артефакты 0.1 (`12-llm-traces.csv`, `13-debt-triage.csv`, `14-regression-baseline.json`) не перегенерируются: их `--check` остаётся OK (карта 0.1 — исторический снимок v0.10.1; новый grep-критерий проверяется отдельным тестом/скриптом P4).

### Вопрос 2. Что уже есть в коде (факты инвентаризации на HEAD `8aceef9`)
**Факты:**
1. **`construction`-узлы:** `NodeType.CONSTRUCTION = "construction"` есть в `griga/graph/node.py:17`, но `NodeType.CONSTRUCTION` не используется ни в одном модуле/тесте (grep по `griga/` — 0). Узлов конструкций в графе (Postgres/`MemoryStorage`) нет.
2. **Банк конструкций:** `griga/speech/constructions.json` — 175 конструкций, 36 интентов (факт; см. `23-stepa-def-05-01-decision.md`) (`ответить_прямо` 30, `запомнить_факт` 19, `answer_belief` 12, `уточнить` 10, `answer_personal_fact` 8, `ответить_с_оговоркой` 8, `summarize_context` 7, `answer_why` 6, `запомнить_событие` 6, `объяснить_непонимание` 5, `признать_незнание` 5, `ack_story` 5 и др.); загрузчик/валидатор — `griga/speech/constructions.py` (`Construction`, `GraphPattern`, `SlotSpec`, `load_constructions` — строки 40–82, 196–206). В `constructions.py:14` — известный pyflakes `lru_cache` unused (не трогаем в 0.5, 0.9).
3. **Генератор:** `griga/speech/generator.py` — `Generator` (строка 176), `generate()` (195), `_candidates` (286), `render()` (2549), `_monitor` (2668), `_FALLBACK_TEXT = "Я запутался, давай переформулируем."` (71); `GeneratedResponse` (132–139: `text`, `intent`, `construction_id`, `attempts`, `confidence`, `used_node_ids`); `TurnContext` (118); `SlotValue` (143). `Generator` уже: выбирает интент (`choose_intent`), берёт конструкции из банка, заполняет слоты активными узлами/утверждениями, рендерит и мониторит; жёстко зашитых шаблонов ответов в коде почти нет (один `_FALLBACK_TEXT` и служебные множества).
4. **LLM-стилист:** `griga/speech/stylist.py` — `LLMStylist` (63), `DEFAULT_MODEL` = `ilyagusev/saiga_llama3:latest` (24), `DEFAULT_REASONING_MODEL` = `qwen2.5:7b` (25), `DEFAULT_URL` (26), env `GRIGA_OLLAMA_MODEL`/`GRIGA_OLLAMA_REASONING_MODEL`/`GRIGA_OLLAMA_URL` (80–94), `choose_model` (99), `REASONING_INTENTS = {"answer_why"}` (42, это и есть «роутер»), `build_rich_prompt` (111), `generate` (215), `_request` (281, `requests.post`, строка 15 `import requests`).
5. **Отдельного `model_router`-класса нет** (grep `model_router` в `griga/` — 0); «роутер» = `LLMStylist.choose_model` + `REASONING_INTENTS` + `[llm].router`/`reasoning_model`.
6. **Верификатор:** `griga/speech/verifier.py` — `Verifier` (434), `verify` (1956: safety → language → facts), `verify_facts` (1689), `VerificationResult` (386), `ClaimVerdict` (376), `_finalize_verification` (1517, `partial_drop` — 1553), `SOFT_MODES` (97); парсит кандидата `self.parser.parse(text, source="llm")` (1750).
7. **Диалог:** `griga/dialogue.py` — `Dialogue` (378), `turn()` (846) → `_turn_body` (853) → `parser.parse` → `apply_parse` → `Spreader.step/working_memory` → `Generator.generate` (1020) → `_stylize` (1499, если `use_llm_stylist`) → эпизод/рефлексия; LLM-внутренности: `SYMBOLIC_FIRST` (165), `_LLM_SKIP_INTENTS` (181), `_LLM_CONTEXT_MAX_FACTS` (186), `ZERO_COVERAGE_LLM_INTENTS` (192), `WEAK_ACK_PROPERTY_CONSTRUCTIONS` (203), `_WHY_*` (284–323), `_choose_response` (1720), `_stale_facts` (1846), `_stale_fallback` (1894), `_llm_context` (1926), `_fact_line` (2250), `fact_coverage` (245), `_emotion_markers` (268, используется и в `_is_learning_text` — 1172, **не удалять**).
8. **Рабочая память:** `Spreader.step` (238) возвращает активацию; `working_memory` (508) — `WorkingMemory` (53) из `ActivatedNode` (37: `node`, `activation`); `step` фильтрует по scope/self/azbuka (чьи-то `INCLUDES` проходят) — это источник активных узлов для слотов и плана.
9. **Граф:** `KnowledgeGraph` (`griga/graph/graph.py`) — `add_node` (406), `add_edge` (444), `find_visible_node` (293), `_is_user_context` (382–386: `owner_id is not None` — D-05), `_check_acl_write` (388–403); `NodeType` (`node.py:12–22`), `RelationType` (`relations.py:12–51`, 12 значений), статусы/слои `edge.py` (`scope`: global/user/session/shared/self/quarantine; `origin`: system/legacy/user/promoted/inferred — **значения `llm` нет**), `ACTIVE_STATUSES = {asserted, confirmed}`.
10. **Конфиг:** `griga/config.py` — `GenerationConfig` (`max_attempts=3`, 44–46), `LLMConfig` (69–85), `Config` (163–177), `load_config` (201), валидация LLM (380–389); `config.toml`: `[generation]` (30–32), `[llm]` (51–65), `[logging]` (104–108).
11. **Логи:** `griga/logger.py` — `TraceLogger` (36), `StructuredLogger` (354, schema v1), `SessionLogger` (445), `_sanitize_data` (134) с ветками `LLM_PROMPT` (233), `LLM_MODEL` (250), `VERIFIER_RESULT` (262), `LLM_RETRY` (283), `LLM_REJECTED` (293), `VERIFIER_DROP` (301), `ARBITER` (312).
12. **Интерфейсы:** `cli.py` — `--llm-stylist` (87), `_parse_llm_flag` (17), передача `use_llm_stylist` (546, 1121); `agent.py` — `--llm-stylist` (244), `use_llm` (383–400), передача (289, 539); `interfaces/` (ps1) — `create-shortcuts.ps1` (ярлык «Griga Chat (LLM)»), `start-cli.ps1` (`--llm-stylist=on`).

**Что вводим, что переиспользуем:** вводим `plan.py`, `construction_nodes.py`, `realizer.py`, `[generator]`/`[epistemic]`; переиспользуем `constructions.json`/`constructions.py` (валидатор), `Generator` (рендер), `Verifier`, `Spreader`, `Dialogue.turn`, логи schema v1; **ничего не сносим до P4**.

### Вопрос 3. Feature-flag
**Решение.**
- В `config.toml` — новая секция:
  ```toml
  [generator]
  # Блок 0.5: backend ответа.
  # "llm" — конвейер до 0.5 (Generator + опциональный LLM-стилист по [llm]). Переходный дефолт P1–P3.
  # "realizer" — новый realizer v0 (план ответа + epistemic status + graph fallback), LLM не вызывается.
  # После P4 (удаление LLM) допустимо только "realizer".
  backend = "llm"
  ```
- `griga/config.py`: `@dataclass(frozen=True) class GeneratorConfig: backend: str = "llm"` (после P4 дефолт и допустимое значение — `"realizer"`); валидация в `_validate`: `backend in {"llm", "realizer"}` (после P4 — только `{"realizer"}`); неизвестное значение → `ValueError`.
- `Dialogue.__init__(..., generator_backend: str | None = None, ...)` — **аддитивный** параметр; приоритет: явный `generator_backend` → `config.generator.backend`; нормализация `.strip().lower()`; недопустимое значение → `ValueError`. `Dialogue.turn(self, text: str) -> TurnResult` — **без изменения сигнатуры и контракта**.
- Семантика:
  - `backend == "llm"` — **в точности текущее поведение**: `Generator` + `_stylize` (LLM вызывается только если `use_llm_stylist=True`/`--llm-stylist=on`, при этом обязателен `Verifier`; арбитр/ретраи как сейчас). Все 1347 текущих тестов проходят без правок.
  - `backend == "realizer"` — `Realizer` (план ответа + epistemic + fallback) → `Verifier`; `LLMStylist` не создаётся и не вызывается; `stylist`/`use_llm_stylist=True` игнорируются с `logging.WARNING` (в P3), в P4 эти параметры удаляются.
- CLI: в P3 (переходный период) добавить `--generator {llm,realizer}` в `chat` и `agent` (override конфига; дефолт — из `config.toml`); в P4 флаг и `--llm-stylist` удаляются, остаётся только `[generator] backend = "realizer"` в конфиге.
- Легаси не ломается: `Dialogue(graph, cfg)` без новых аргументов при `backend="llm"` — байт-в-байт прежний путь; легаси-режим `--text`, `Dialogue` без `session_meta`, `test_m45_dialog_regression.py` без стилиста — зелёные.
- Переключение после P4: не требуется (только realizer); значение `"llm"` в старом конфиге → понятная `ValueError` с подсказкой «LLM удалён в 0.5, используйте realizer».

### Вопрос 4. Realizer v0
**Решение.**
- **Модули:** `griga/speech/plan.py` (контракт данных плана ответа), `griga/speech/construction_nodes.py` (загрузка банка в `NodeType.CONSTRUCTION`-узлы отдельного системного графа и обратно в `Construction`), `griga/speech/realizer.py` (`Realizer`).
- **Construction-узлы (решение по вопросу 2/4):** банк конструкций становится данными графа:
  - `load_construction_graph(path=None) -> KnowledgeGraph`: создаёт **отдельный in-memory** `KnowledgeGraph(MemoryStorage())` и загружает каждую конструкцию узлом `Node(name=construction.id, node_type=NodeType.CONSTRUCTION, owner_id=None, scope="global", origin="system", metadata={"intent","template","graph_pattern","slots","weight","emotion","yes_no","label","user_only","greeting","bank_version","source":"constructions.json"})`.
  - `load_constructions_from_graph(graph) -> tuple[Construction, ...]` — обратное чтение/валидация (тот же набор проверок, что `constructions._load_cached`: id уникален, intent известен, шаблон не пуст, плейсхолдеры = слоты ∪ `{VERB_PRES, PREP, EMOTION_ADV}`, слоты корректны).
  - **Изоляция (критично):** construction-узлы **не пишутся** в пользовательский `KnowledgeGraph`/PostgreSQL (`Dialogue` их не добавляет): 175 глобальных узлов изменили бы «пользователь 200/258» и проверки 0.4, а также счётчики узлов в ~1172 легаси-тестах. «Граф» для конструкций — системный граф конструкций в памяти; опциональная выгрузка в отдельную БД/схему — вне 0.5 (отдельное решение, «доуточнить»). В графе пользователя construction-узлы не появляются; `NodeType.CONSTRUCTION` используется в системном графе и доступен для будущей синхронизации.
  - `sync_construction_nodes(graph, path=None) -> ConstructionSyncReport` — идемпотентная загрузка в **любой** переданный граф (для тестов/будущего админ-скрипта), по умолчанию нигде не вызывается на пользовательской БД.
- **Realizer:**
  ```python
  class Realizer:
      def __init__(self, graph, config, *, generator=None,
                   construction_graph=None, constructions=None) -> None: ...
      def realize(self, result, memory, context=None, *,
                  owner_id=None, turn_index=0) -> ResponsePlan: ...
      def fallback(self, result, memory, generated, *,
                   owner_id=None, topic_node_id=None, reason="generator_fallback") -> ResponsePlan: ...
      def build_claims(self, result, memory, text, *, owner_id=None,
                       topic_node_id=None, intent=None) -> tuple[PlanClaim, ...]: ...
  ```
  `Realizer.__init__` получает банк из `load_constructions_from_graph(construction_graph or default_construction_graph())` и создаёт/переиспользует `Generator(graph, config, constructions=банк)` — **поверхностная реализация = существующий проверенный рендер** (`Generator.generate`/`render` + слоты), поэтому тексты на регрессии 25 и старых тестах сохраняются. Никаких шаблонов ответов/конструкций в `realizer.py` в коде нет — только выбор из construction-узлов.
- **Структура плана ответа** (полностью — `11-0-5-contract.md` §1):
  - `ResponsePlan(schema="griga.response_plan.v1", turn_index, intent, construction_id, backend="realizer", text, claims: tuple[PlanClaim,...], tone: str|None, effort: int, fallback: str|None, ...)`.
  - `PlanClaim(subject, relation, object, label, status, origin, scope, epistemic: EpistemicStatus, confidence, source_edge_id, source_node_ids, in_text, dropped_by_verifier)`, метод `to_statement()`.
  - `tone` — резерв 0.6/Phase 2: `parse.markers.emotion` (строка) или `None`; `effort` — `attempts`/число шагов построения (int ≥ 1). В 0.5 не влияют на текст, только пишутся в план (0.6 сможет использовать).
- **Как realizer получает активированные узлы:** из `WorkingMemory` (`memory.items`, `ActivatedNode.node`/`activation`), переданной из `Dialogue._turn_body` (`spreader.working_memory(...)`, `config.memory.top_k`), плюс `parse` (statements/mentions текущей реплики), `GeneratedResponse.used_node_ids` (узлы, реально подставленные в слоты) и `topic_node_id` (аддитивное поле `GeneratedResponse`, заполняется в `Generator.generate` из `decision.topic`). Слоты уже заполняет `Generator` из активных узлов/утверждений — realizer не меняет выбор слотов, а фиксирует использованные узлы/рёбра в claims.
- **Claims:** собираются из: (а) фактов текущей реплики (`result.statements`, активные через `statement_is_active`, не weak/retracted); (б) активных видимых рёбер между узлами `memory.node_ids()` (как в `_llm_context`: `edge.is_active`, исключить weak/retracted/strange, `edge.effective_scope` не quarantine/self вне self-сессии); (в) рёбер/фактов, чьи узлы в `generated.used_node_ids`; (г) для интентов незнания/уточнения/fallback — один claim с `epistemic=unknown` (тема/термин, `relation="—"`, `label="незнание"`). В claims попадают только утверждения, реально поддержанные графом/текущей репликой; `in_text` = леммы субъекта и объекта (или текст claim'а) встречаются в `plan.text` (та же нормализация, что `fact_coverage`, но без арбитра — функция переиспользуется/переносится в `plan.py`).
- **Минимальный набор конструкций для регрессии 25:** все 11 интентов baseline + fallback-интенты: `поздороваться` (1), `ack_story` (1), `check_understanding` (1), `признать_незнание` (2), `small_talk` (3), `dialogue_meta` (4), `confirm_creator` (4), `запомнить_факт` (6), `объяснить_непонимание` (1), `ответить_о_себе` (1), `answer_identity` (1); плюс `уточнить` (10) и `ответить_с_оговоркой` (8) для fallback/hedge. Покрывается существующим банком 175 конструкций (добавлять конструкции в P1 не нужно; если P2-fallback потребует — только данные `constructions.json`, не код). Тест `test_0_5_realizer_min_constructions.py` фиксирует: на каждую реплику baseline есть construction-узел и `construction_id != "fallback"`.
- **Осознанная просадка fluency** — относительно LLM-режима; относительно baseline 0.1 (символический `Generator`) realizer тексты **не ухудшает**: baseline снят без LLM (`tests/test_m45_dialog_regression.py` без стилиста), и `capture_regression_baseline.py --check` должен остаться `CHECK OK` без перезаписи baseline.

### Вопрос 5. Fallback
**Решение (цепочка, только данные графа/банка, без хардкода в `realizer.py`):**
1. Триггер: `Generator.generate` вернул `construction_id="fallback"` (`_FALLBACK_TEXT`) или Verifier отклонил текст realizer'а (`allowed=False`) или `partial_drop` оставил пустой текст.
2. **Шаблон из узла:** берём тематический узел (`generated.topic_node_id` → `decision.topic`, иначе последний активный узел `memory`, упомянутый в `result`, иначе `used_node_ids[0]`). Ищем активное видимое ребро инцидентное узлу (исходящее → `direction="forward"`, входящее → `"reverse"`; исключаем weak/retracted/strange/quarantine/self; azbuka-рёбра — только если нет других) → ищем среди construction-узлов конструкцию с `graph_pattern.relation == edge.relation_type` и тем же `direction`, чьи слоты покрываются `{X: source_node, Y: target_node}` (`SlotValue` из узла) → рендерим через `Generator.render_slots(construction, {...})` (новый публичный метод-обёртка над `_Candidate`/`render`). `plan.fallback="node_template"`, claim с epistemic по ребру.
3. **«Не знаю»:** если ребра/конструкции нет → construction-узел интента `признать_незнание`: при наличии темы — `unknown_topic` («Я пока не знаю, что такое {X}. Расскажешь?»), иначе slotless `unknown_generic` («Я пока не понял, о чём ты. Расскажешь подробнее?»); выбор — по банку (weight/наличие слота), не константа в коде. `plan.fallback="unknown"`, claim `epistemic=unknown`.
4. Если банк пуст/невалиден — `Realizer.__init__`/`load_construction_graph` падает `ValueError` (fail-fast); в рантайме `unknown_generic` есть всегда (банк валидируется непустым).
5. В `Dialogue._turn_body` fallback включается через `_realize`: Verifier проверяет и fallback-текст; если и он отклонён (не должен) — используется `unknown_generic`-текст из плана, не константа. `plan.fallback` пишется в лог `REALIZER_FALLBACK` (счётчики, без имён по умолчанию).

### Вопрос 6. Verifier + realizer
**Решение.**
- `Verifier` остаётся и **проверяет realizer** (и fallback-realizer'а), а не LLM. API `verify(text, allowed_facts, *, intent, focus, mode, stale_facts)` не меняется (в P4 механически переименовать параметр `llm_text` → `candidate_text` для чистоты grep; сигнатура позиционная, `доуточнить`: проверить keyword-вызовы в тестах и обновить).
- **Что проверяется для realizer'а:**
  1. `Safety` — запрещённые паттерны (`data/safety_rules.json`) — без изменений;
  2. `Language` — `detect_language(text)` == язык сессии (`ru` для MVP; `unknown` допускается); для русского MVP ответы только на русском;
  3. `Facts` — claim'ы S-R-O, извлечённые парсером из `plan.text`, сверяются с белым списком `plan.allowed_statements()` (claims плана, кроме `unknown`; только активные статусы `asserted/confirmed`; canonical/синонимы/self-правила/числа/`stale_facts` — существующие проверки `verify_facts` без изменений);
  4. `mode` — для realizer'а `None` (строгий режим); `_soft_mode`/`SOFT_MODES` в потоке `Dialogue` для realizer'а не используются (остаются в `Verifier` только как совместимый прямой API для существующих verifier-тестов; см. DEBT-329).
- **`partial_drop` остаётся.** Механика `_finalize_verification` (1517–1578) не меняется: hard-нарушения → вырезаются предложения с ними; если текст остался → `allowed=True, partial=True, reason="partial_drop", text=remaining, dropped_sentences=...`; если пусто → `allowed=False`. Поведение realizer'а при `partial_drop`: `plan.text = verification.text`; claim'ы, чей субъект/объект/предложение вырезаны, получают `dropped_by_verifier=True` (сопоставление по `dropped_sentences`/`in_text`); в лог — `VERIFIER_DROP` (счётчики). При `allowed=False` → realizer fallback «не знаю» (см. вопрос 5), лог `VERIFIER_RESULT`/`REALIZER_FALLBACK`.
- **Как разбирает:** `Verifier` уже парсит текст парсером (`self.parser.parse(text, source="llm")` → после P4 label остаётся исторической меткой perception-источника; см. вопрос 8/17) — для realizer'а это тот же разбор; отличие только в источнике белого списка: `plan.allowed_statements()` вместо `_llm_context()`.
- **`_stylize`/`_choose_response`/арбитр/`fact_coverage`/`_is_weak_property_ack`** — только для `backend="llm"` до P4; в P4 удаляются (`DEBT-327` закрывается).

### Вопрос 7. Epistemic status
**Решение.** Статус — явное поле `PlanClaim.epistemic: EpistemicStatus` (`know` / `suppose` / `unknown`) **в плане ответа**; в текст — только через существующие конструкции (`ответить_с_оговоркой` для `suppose`-ответов; `признать_незнание`/`уточнить` для `unknown`); никаких маркеров в квадратных скобках в ответ не добавляем (не ломаем fluency/baseline).

**Правило (не константа в коде; пороги в `[epistemic]`):**
Пусть claim опирается на активное видимое ребро `e` (или на факт реплики без ребра — `e=None`), `confidence = e.weight` (или `statement.confidence`, если `e=None`), `status = e.status` (`asserted`/`confirmed`), `origin = e.origin` (`system`/`legacy`/`user`/`promoted`/`inferred`), `source = e.metadata.get("source")`.
1. **`unknown`** — если активного опорного ребра нет (честное незнание/уточнение/fallback) **или** `confidence < suppose_threshold`.
2. **`know`** — если `status == "confirmed"` **или** `origin in {"system", "promoted"}` **или** (`status == "asserted"` и `origin in {"user", "legacy"}` и `confidence >= know_threshold` и `source != "llm"`).
3. **`suppose`** — все остальные активные опорные claim'ы: `origin == "inferred"` (рефлексия/вывод), `source == "llm"` (историческое происхождение, никогда не `know`), либо `confidence` в `[suppose_threshold, know_threshold)`; `trust`-политика 0.2 (`promoted`) даёт `know`; низкий `origin=legacy` — по порогу.
4. Конфиг:
   ```toml
   [epistemic]
   know_threshold = 0.7
   suppose_threshold = 0.3
   ```
   `EpistemicConfig` в `config.py`; валидация `0.0 <= suppose_threshold <= know_threshold <= 1.0`; старые конфиги без секции — дефолты (как `[logging]`/`[visualization]` в 0.4).
- **Где:** `plan.claims[i].epistemic`; агрегат `plan.epistemic_counts`; в лог `RESPONSE_PLAN` (по умолчанию — только счётчики); в `TurnResult.plan`; для 0.6 — прямой источник `answer_trace` («какие рёбра → какие claims → какой epistemic status»).
- Закрывает «понимание (б)»: на каждое утверждение ответа — явный статус в плане; `unknown`-claims не попадают в белый список Verifier'а.

### Вопрос 8. Удаление LLM — что именно удаляется/остаётся, grep
**Удаляется в P4 (отдельный шаг после гейта P3):**
- **Файлы целиком:** `griga/speech/stylist.py`; `requests>=2.31.0` из `requirements.txt` (grep: `import requests` только в `stylist.py`); LLM-тесты по перечню §8.2 (удалить/переписать).
- **`griga/dialogue.py`:** импорт `LLMStylist` (98); константы `SYMBOLIC_FIRST` (165), `_LLM_SKIP_INTENTS` (181), `_LLM_CONTEXT_MAX_FACTS` (186), `ZERO_COVERAGE_LLM_INTENTS` (192), `WEAK_ACK_PROPERTY_CONSTRUCTIONS` (203), `_WHY_HONEST_RE`/`_WHY_CAUSE_RE`/`_WHY_EMOTION_RE`/`_WHY_NEGATION_BEFORE_RE`/`_why_claims_cause_or_emotion` (284–323); `fact_coverage` (245), `_coverage_words` (214), `_lemma_in_text` (233); (оставить `_emotion_markers`/`_coverage_morphology` — используются `_is_learning_text`); параметры `__init__` `use_llm_stylist`, `stylist`; поля `use_llm_stylist`, `stylist`, `last_llm_text`, `last_llm_verification`, `_arbiter_allowed_facts`; блок инициализации LLM/verifier-для-LLM (475–511) — Verifier создаётся всегда для realizer; `_turn_body` сброс `last_llm_*` (854–855) и вызов `_stylize` (1040); методы `_intent_hint` (1395), `_soft_mode` (1400, если не используется тестами — проверить), `_unknown_words_for_prompt` (1455), `_stylize` (1499–1718), `_choose_response` (1720–1825), `_is_weak_property_ack` (1827–1844), `_stale_facts` (1846–1892), `_stale_fallback` (1894–1924), `_llm_context` (1926–2116), `_fact_line` (2250–2272); импорты `language_name`, `describe_markers` и пр., ставшие неиспользуемыми.
- **`griga/config.py` / `config.toml`:** `LLMConfig` (69–85), поле `Config.llm` (172), парсинг `[llm]` (214, 286–295), валидация LLM (380–389); секция `[llm]` (51–65); `[generation]`/`GenerationConfig` остаётся (`max_attempts`).
- **`griga/speech/__init__.py`:** экспорт `DEFAULT_MODEL`, `LLMStylist`, `REASONING_INTENTS`, `normalize_intent`.
- **`griga/logger.py`:** ветки `LLM_PROMPT` (233–249), `LLM_MODEL` (250–261), `LLM_RETRY` (283–292), `LLM_REJECTED` (293–300), `ARBITER` (312–329), `LLM_RAW_OUTPUT`/`LLM_RETRY_OUTPUT` из множества digest (226–232); докстринг модуля («что ушло в Ollama»); **добавить** `RESPONSE_PLAN`, `REALIZER_FALLBACK`.
- **`griga/interfaces/cli.py`:** `_parse_llm_flag` (17), `--llm-stylist` (87–97), параметр `use_llm_stylist` (422, 546, 1121), упоминание в баннере (31), комментарий (776); переходный `--generator` (P3) тоже удаляется в P4.
- **`griga/interfaces/agent.py`:** `--llm-stylist` (244), параметры/прокидывание `use_llm_stylist` (264, 289, 383–400, 539); `--generator` (P3) удаляется.
- **`griga/speech/verifier.py`:** механическое переименование `llm_text` → `candidate_text` (22 вхождения) и чистка комментариев/докстрингов про LLM (смысл/логика не меняются); `source="llm"` в `parse` остаётся осознанно (см. ниже).
- **`griga/perception/parser.py` (чистка без смены логики):** комментарии/докстринги про LLM переписать («сгенерированный текст»); внутренние имена `_LLM_META_ACTIONS` → `_GENERATED_META_ACTIONS`, `_filter_llm_statements` → `_filter_generated_statements`, `_is_llm_meta_action` → `_is_generated_meta_action` (если тесты ссылаются — обновить); **оставить** значение `source="llm"` (метка perception-источника ADR-046: `user|llm|ingest`).
- **`griga/perception/{models,deep_parser}.py`, `griga/learning/{episode,reflection}.py`, `griga/speech/{generator,intents,language,preprocessor}.py`, `griga/__init__.py`, `scripts/cleanup_graph_junk.py`:** только комментарии/докстринги (2–6 вхождений каждый) — переписать.
- **`interfaces/`:** `create-shortcuts.ps1` (ярлык/описание «Griga Chat (LLM)»), `start-cli.ps1` (`--llm-stylist=on`), `interfaces/README.md` упоминания LLM — обновить.
- **Документация/CHANGELOG:** см. вопрос 16.

**Остаётся исторически:**
- `source="llm"` — метка perception-источника в `parser.py`/вызове `Verifier` (не `origin`; записей графа с `origin="llm"` не существует — CHECK 0.2 такое значение запрещает). Новые записи графа с LLM не создаются (LLM больше нет); исторические данные не мигрируем и не удаляем.
- `CHANGELOG.md` (77 совпадений), `docs/adr/0042-model-router.md`, `0047-…`, `0041-…`, `0044-…`, `bug-reports/bug-*.md` и `bug-reports/README.md` — история, не трогаем.
- Старые файлы `logs/session_*.{txt,jsonl}` (вне git, `.gitignore`) — не переписываем; события `LLM_*` в них исторические; новый логгер их не эмитит (неизвестные события при чтении старого файла идут через общий санитайзер — код не хранит LLM-веток).
- `docs/DEBT.md` — записи `DEBT-326/327/329` обновляются статусом (см. вопрос 18), текст истории сохраняется.

**grep-критерий (P4, обязательный):**
```powershell
git grep -n -I -i -E "llm|stylist|ollama|saiga|qwen|model_router|сайга|ллм|стилист|модельный роутер|языковая модель" -- griga scripts interfaces tests config.toml requirements.txt pyproject.toml
```
Ожидается **0** строк, кроме белого списка (допустимые исторические метки):
- `griga/perception/parser.py`: строки с `source == "llm"` / `source="llm"` (значение метки perception-источника) и `"llm"` в списке допустимых source-значений, если есть;
- `griga/speech/verifier.py`: одна строка `self.parser.parse(text, source="llm")`;
- тест perception-метки (переписанный `tests/test_0_5_generated_source.py` или `test_m46_source_llm.py`, если оставлен) — строки с `source="llm"`;
- `griga/speech/constructions.py` — 0 (не должно быть).
Проверка машинная: `tests/test_0_5_no_llm.py` сканирует `griga/ scripts/ interfaces/ tests/ config.toml requirements.txt pyproject.toml` тем же регэкспом, белый список — точные regex-строки в тесте (не более 6); ручная команда выше — в отчёт `20-anton-report.md` (вставить вывод). Отдельно (информационно, не гейт): `git grep -n -I -i -E "llm|stylist|ollama|saiga|qwen|стилист|ллм" -- "*.md" docs README.md CHANGELOG.md bug-reports` — для перечня исторических/живых доков; живыми доками в 0.5 не правим (вопрос 16).

### Вопрос 9. Тесты без LLM
**Решение.** В P4 все тесты должны проходить **без Ollama/сети**. Категории (полный перечень — `11-0-5-contract.md` §9, аудит по `12-llm-traces.csv` + свежему grep):
- **Удалить (проверяют только LLM-инфраструктуру):** `tests/test_m30_llm_stylist.py` (9), `test_m30_3_rich_context.py` (16), `test_m42_model_choice.py` (14), `test_bug_010_qwen_cjk.py` (13), `test_bug_011_honest_why_llm.py` (14), `test_m47_5_arbiter.py` (20), `test_bug_008_weak_ack_arbiter.py` (8) — ~94 теста.
- **Переписать (ядро остаётся, LLM-часть убирается/заменяется realizer'ом):** `test_bug_004_za_chto_rad.py` (6), `test_bug_005_prichyom_ya.py` (2), `test_bug_012_speed.py` (8: убрать `_llm_context`/таймаут LLM, оставить parser/narrative_start), `test_m41_language.py` (13: убрать prompt/retry стилиста, оставить detect/verifier/dialogue-language), `test_m49_language_profile.py` (15: убрать arbiter-тесты), `test_m46_source_llm.py` (11: оставить как тест perception-метки source без LLM), `test_m47_2_stale_reference.py` (8: verifier stale facts без стилиста), `test_m47_2_identity.py` (16), `test_m47_preprocessor.py` (6), `test_m46_dialog_regression.py` (2), `test_m47_2_dialog_regression.py` (4), `test_m48_dialog_regression.py` (8), `test_m50_dialog_regression.py` (7), `test_m46_retrieval.py` (4), `test_m50_history.py` (10), `tests/integration/test_p0_session.py` (5), `test_0_4_logs.py` (9: `_FakeStylist`→realizer; `LLM_PROMPT`→`RESPONSE_PLAN`), `test_m30_2_trace_logger.py` (8: `test_dialogue_traces_all_steps` ждёт `LLM_PROMPT`/`LLM_RAW_OUTPUT` — заменить на `RESPONSE_PLAN`/`VERIFIER_RESULT`), `test_bug_015_identity_negation.py` (`_llm_context` — переписать на claims realizer'а или verifier напрямую), `test_agent_cli.py`/`test_cli.py` (убрать `--llm-stylist`-тесты, добавить `--generator` в P3 и убрать в P4).
- **Оставить без изменения логики (только чистка комментариев/имён):** файлы с совпадениями «llm» в комментариях/именах переменных, не требующие LLM (аудит: `test_m39_penguins.py`, `test_m33_possession.py`, `test_m44_count.py`, `test_m44_intents.py`, `test_m46_routing.py`, `test_m46_ingest.py`, `test_m47_3_session.py`, `test_m48_type_check.py`, `test_m48_v062_fixes.py`, `test_m47_2_coreference.py`, `test_m40_verifier_v2.py`, `test_m31_deep_parser.py`, `test_m50_1_turn_router.py`, `test_m50_activation.py`, `test_m50_context_edges.py`, `test_m50_personal_subgraph.py`, `test_m50_shared_scope.py`, `test_0_2_self_path.py`, `test_bug_014_related_to.py`, `test_bug_020_default_creator.py`, `learning/test_reflection.py`, `integration/test_reflection_flow.py` — проверить, что не требуют `stylist`; если требуют — переписать).
- **Новые тесты 0.5:** `test_0_5_{construction_nodes,plan_epistemic,realizer,verifier_realizer,feature_flag,logs_plan,realizer_regression,no_llm,russian_only}.py` (полный перечень проверок — `11-0-5-contract.md` §9).
- **Как проверить отсутствие LLM-зависимостей:** (1) `git grep -i -E "ollama|saiga|qwen|LLMStylist|stylist|requests"` по `griga/ tests/ scripts/ config.toml requirements.txt` → пусто/белый список; (2) `tests/test_0_5_no_llm.py`: импорт `griga.speech.stylist` → `ModuleNotFoundError`; `requests` не импортируется в `griga/`; `config.toml` без `[llm]`; `Dialogue` не имеет атрибутов `stylist`/`use_llm_stylist`/`last_llm_*`; `--llm-stylist` отсутствует в `--help` CLI/agent; (3) полный `pytest -q -o addopts=` проходит без Ollama (в окружении без Ollama/сети; сеть в тестах не используется); (4) `import griga.speech` не тянет `requests`/сеть. Учёт числа тестов: на входе (0.4) — **1347 passed / 6 skipped** (6 skip — LLM log-replay в `test_m46_dialog_regression.py` (2), `test_m47_2_dialog_regression.py` (3), `test_m48_dialog_regression.py` (1); файлы входят в перечень переписываемых §9); после P4 эти файлы переписаны без локальных логов, не-LLM skip нет, поэтому итог P4 — **`1285 passed, 0 failed, 0 skipped`** (арифметика `1353 − 125 − 46 + 21 + 83 − 1 = 1285`, `20` §5.1 / `22` §4; решение `DEF-05-01` — `23-stepa-def-05-01-decision.md`); **0 failed, 0 skipped** — жёсткий критерий.

### Вопрос 10. Только русский
**Решение.**
- Проверено на HEAD: в коде/данных нет `en`/`zh`-банков конструкций/шаблонов; найдены только:
  1. `griga/session/relative_time.py:341,358` — `if lang == "en"` + `_MONTHS_EN` (`format_moment`/`_format_moment_parts`) — **удалить `en`-ветки** (функция форматирует только по-русски; параметр `language` оставить для совместимости сигнатуры, значение, отличное от `ru`/пустого, приводить к `ru` или `ValueError` — рабочее решение: молча `ru`, как сейчас для не-`en`; тесты `test_0_4_relative_time.py` `en` не используют);
  2. `griga/speech/language.py:16–38,70,74` — `SUPPORTED_LANGUAGES=("ru","en","zh")`, алиасы, `_LANGUAGE_NAMES`, детектор `en/zh` — **оставить**: это параметр языка сессии 0.4 (M41/M49) и детектор для Verifier, а не заглушка контента; удаление сломает `test_m41_language.py`/`test_m49_language_profile.py` и контракт `UserDirectory`; в 0.5 не добавляем en/zh-конструкций/ответов;
  3. `griga/speech/stylist.py:146–153,257` — `zh`-ветка промпта/CJK-retry — уходит вместе со `stylist.py` в P4; `griga/speech/language.py:has_cjk` остаётся для детектора (используется `detect_language`).
- Правило для 0.5: **весь банк конструкций — русский** (`constructions.json` — проверить тестом: нет шаблонов с латиницей/иероглифами, кроме допустимых имён/латинских названий в слотах); новых `en`/`zh`-шаблонов/заглушек не создаём; `realizer`/`construction_nodes` не содержат языковых веток. Phase 2 (обучение синонимов/мультиязычность) не трогаем.
- Тест `tests/test_0_5_russian_only.py`: сканирует `griga/speech/constructions.json` (шаблоны только кириллица/цифры/пунктуация/пробелы — исключения для латинских названий не в шаблонах), `griga/speech/realizer.py`/`construction_nodes.py` на отсутствие `"en"`/`"zh"`-веток; проверяет, что `relative_time.format_moment` не содержит `_MONTHS_EN`/`if lang == "en"`; проверяет, что в `griga/` нет новых словарей `en`/`zh`-ответов.

### Вопрос 11. `.env`
**Решение.** `.env` **не читается** никем из команды и архитектора (секреты; `01-brief-stepa.md`; `phase0-01/12-llm-traces.md:12`). До P4 (до удаления LLM) — **ручной шаг пользователя**:
1. Пользователь открывает `.env` локально и проверяет наличие переменных: `OLLAMA_HOST`, `GRIGA_OLLAMA_MODEL`, `GRIGA_OLLAMA_REASONING_MODEL`, `GRIGA_OLLAMA_URL`, `GRIGA_LLM_*` и любых иных LLM-переменных (значения в чат/артефакты не выводятся).
2. Если найдены LLM-переменные — пользователь удаляет/переименовывает их у себя (после P4 код их не читает; они безвредны, но должны быть вычищены для гигиены) и сообщает в чат **факт** «проверено: LLM-переменных нет / были, удалены» без значений.
3. Если `.env` отсутствует или LLM-переменных нет — пользователь сообщает «проверено, чисто».
4. Фиксация: пункт `[ ] .env проверен вручную пользователем до P4` в DoD; в `20-anton-report.md` — отметка «ожидание подтверждения пользователя» до P4; без подтверждения P4 **не стартует** (единственный внешний блокер блока, кроме D-05, который решён переносом).
В коде LLM-настройки: `GRIGA_OLLAMA_MODEL`, `GRIGA_OLLAMA_REASONING_MODEL`, `GRIGA_OLLAMA_URL` — `griga/speech/stylist.py:80–94` (удаляются в P4); `.env.example` — только `GRIGA_DATABASE_URL`, `GRIGA_TEST_DATABASE_URL` (проверено, LLM-паттернов нет).

### Вопрос 12. D-05 (ACL-legacy) — в 0.5 или 0.9?
**Решение: переносится в 0.9, в 0.5 не входит.** Обоснование (подробно — §12):
1. D-05 (`phase0-02/14-known-limitations.md:23–31`): `KnowledgeGraph._is_user_context()` (`graph.py:382–386`) возвращает `True` только при `owner_id is not None`; легаси-граф без владельца пишет в general в обход ACL-03; `materialize.apply_parse` передаёт `EdgeService` только при `owner_id is not None` (`dialogue.py:912–916`).
2. Регрессия 25 и baseline `09b0c2a9…` (`tests/test_m45_dialog_regression.py:57–75`, `capture_regression_baseline.py:171–180`) выполняются на `KnowledgeGraph(MemoryStorage())` **без `owner_id`** — включение ACL по умолчанию изменит/сломает их, а также ~1172 старых легаси-теста (что прямо зафиксировано в D-05).
3. Цель 0.5 — realizer + удаление LLM; DoD требует на входе «1347 passed / 6 skipped не сломать» (после P4 — `0 failed, 0 skipped`, `23-stepa-def-05-01-decision.md`) и `baseline --check OK`. Смена ACL-поведения в легаси-контексте — отдельный риск-блок, несовместимый с этими гейтами.
4. 0.5 **не создаёт** новых легаси-точек записи в граф: realizer только читает граф; construction-узлы — в отдельном системном графе; логи — не в граф; `Dialogue`/`materialize` не меняются в части записи. Риск D-05 не усугубляется.
5. В 0.5 делаем: фиксацию решения в плане/ADR-входе/`docs/DEBT.md` (статус D-05 «перенесено в 0.9, обоснование»); тест-инвариант не ослабляем; в 0.9 — перевод легаси-фикстур на `owner_id`/`MemoryStorage`-контракт, включение ACL по умолчанию, тест запрета записи в general без `owner_id`. `DEBT-101/014/015/016` также не входят в 0.5.

### Вопрос 13. Срок и урезание
**Решение.** Базовая оценка **5–6 рабочих дней** (один исполнитель — Антон; приёмка Даши — 0.5–1 день параллельно/в конце):
- P0 (0.5 д): инвентаризация (этот план), фиксация D-05=0.9, запрос пользователю на ручную проверку `.env` (не блокирует P1–P3, блокирует P4), согласование списка тестов P4.
- P1 Realizer core (1.5 д): `plan.py`, `construction_nodes.py`, `realizer.py`, `Generator`-аддитивка, unit-тесты; выход — realizer строит план/текст на `MemoryStorage` без LLM.
- P2 Fallback/epistemic/Verifier (1.5 д): правила `know/suppose/unknown`, `[epistemic]`, fallback из графа, `Dialogue._realize`, Verifier на плане + `partial_drop`, логи `RESPONSE_PLAN`/`REALIZER_FALLBACK`, тесты.
- P3 Feature-flag + регрессия (1 д): `[generator]`, `Dialogue(generator_backend=)`, CLI `--generator`, `tests/test_0_5_realizer_regression.py` (25/25 allowed, 0 failed, sha совпадают), `16-regression`/`30-regression-realizer.json`, baseline `--check OK` (файлы 0.1 не перезаписаны), полный pytest (legacy), проверка 18/6, 200/258; **гейт**: realizer доказал работоспособность → разрешён P4.
- P4 Удаление LLM + чистка/тесты (1–1.5 д): подтверждение пользователя по `.env`; удаление `stylist.py`, LLM-кода/конфига/флагов/`requests`, чистка имён/комментариев, переписывание/удаление LLM-тестов, новые тесты `no_llm`/`russian_only`, `[pg]` (7 passed, skip нет), grep-критерий, CHANGELOG/DEBT, полный pytest, `capture_regression_baseline.py --check` (уже на realizer по умолчанию!), `migrate_0_2.py --check`, pyflakes, SQL-сверка Даша 18/6, «пользователь» 200/258, три профиля, git-гигиена.
**При затягивании урезаем (не DoD):** итеративное расширение покрытия конструкций сверх регрессии 25 (банк 175 уже покрывает 25 — новых не добавляем), полировку текстов fallback/hedge, дополнительные поля плана (`tone`/`effort` — оставить минимальными), дополнительные epistemic-кейсы сверх таблицы, `--generator` CLI (можно оставить только конфиг+`Dialogue`-параметр), объём комментариев в докстрингах. **Не урезаем:** порядок «realizer → регрессия → удаление», 25/25 allowed & baseline `--check`, Verifier на realizer, epistemic в плане, feature-flag, удаление LLM + grep, только русский, тесты, `.env`-шаг, D-05-фиксацию, 18/6 и 200/258, baseline не перезаписывать.

### Вопрос 14. Синхронизация с 0.6
**Решение.** До 0.6 должно быть готово: `ResponsePlan` с `claims[]` (субъект/отношение/объект/лейбл, `epistemic`, `status/origin/scope/confidence`, `source_edge_id`, `source_node_ids`, `in_text`, `dropped_by_verifier`), `TurnResult.plan`, `TurnSnapshot.plan`, лог-событие `RESPONSE_PLAN` (JSONL schema v1, `schema="griga.response_plan.v1"`), стабильные `intent`/`construction_id`/`backend`/`fallback`. `answer_trace` в 0.6 сможет пройти «ребро графа → claim плана → epistemic → текст» без изменения контракта `Dialogue.turn` и без LLM. В 0.5 **не делаем** `answer_trace`, рефлексию/гештальты (0.7), trust (0.8), хвосты (0.9), мышление/воображение, агентность — только фундамент.
JSONL schema v1 **не ломаем**: поле `event` остаётся строкой верхнего регистра, новые события аддитивны (`RESPONSE_PLAN`, `REALIZER_FALLBACK`), существующие `data`-структуры не меняются; `RESPONSE_PLAN` при `include_text=false` — только счётчики (приватность 0.4 соблюдается).

### Вопрос 15. Синхронизация с 0.4: JSONL schema v1, `LLM_PROMPT`/`LLM_RAW_OUTPUT`
**Решение.** Схема JSONL v1 (`griga.trace.v1`, поля `schema/seq/ts/session_id/channel/turn/event/dt_ms/data`; `logger.py:29,416–426`) **не расширяется по обязательным полям** — добавляются только новые значения `event` и ветки `_sanitize_data`:
- `RESPONSE_PLAN` — `data` при `include_text=false`: `{schema:"griga.response_plan.v1", intent, construction_id, backend, fallback, claims_count, epistemic_counts:{know,suppose,unknown}, in_text_count, dropped_count}` (без имён/лемм); при `include_text=true` — полный план (claims с леммами). Санитайзер — новая ветка `_sanitize_data` (обязательно, иначе имена утекут через общий `_sanitize`);
- `REALIZER_FALLBACK` — `{reason, has_topic: bool, construction_id, epistemic_counts}`;
- `VERIFIER_RESULT`/`VERIFIER_DROP` — существующие ветки, переиспользуются (добавить `epistemic` не нужно; `dropped_count` уже есть).
- `LLM_PROMPT`/`LLM_MODEL`/`LLM_RAW_OUTPUT`/`LLM_RETRY`/`LLM_RETRY_OUTPUT`/`LLM_REJECTED`/`ARBITER`: после P4 **не эмитятся**; ветки санитайзера удаляются в P4; в старых файлах `logs/*.jsonl` события остаются историческими (файлы не в git). `Dialogue(trace=True)` → `SessionLogger` (0.4) не меняется; `Dialogue(turn=...)` контракт не меняется. `SessionMeta`/`TimeProvider` — как в 0.4 (новых прямых часов/глобальных переменных нет; `test_0_3_no_direct.py` зелёный).
- `TurnResult`/`TurnSnapshot` — аддитивное поле `plan: ResponsePlan | None = None`; `TurnSnapshot.symbolic_response`/`final_response` семантика сохраняется: для realizer'а `symbolic_response = realizer text`, `final_response = plan.text` (после Verifier/fallback).

### Вопрос 16. Документация/CHANGELOG (143/10 и 447/30)
**Решение (уточнение «доки тебя не касаются»):**
- **В 0.5 входят только:** (а) запись в `CHANGELOG.md` о 0.5 (история; в P4 — отдельная запись «LLM удалён, realizer v0»); (б) обновление статусов `DEBT-326/327/329` (и отметка D-05→0.9) в `docs/DEBT.md`; (в) `12-adr-input.md`/ADR (текст ADR пишет пользователь; Антон не пишет ADR).
- **Живые доки** (`README.md` 21, `docs/ARCHITECTURE.md` 30, `docs/USAGE.md` 37, `docs/GLOSSARY.md` 8, `docs/Home.md` 7, `docs/VISION.md` 6, `docs/ROADMAP.md` 24, `docs/DIALOG_REGRESSION.md` 5, `docs/reports/*` 15, `interfaces/README.md` 14) **в 0.5 не правим** — это зона пользователя/архитектора (как и ADR 0.2/0.3/0.4); после P4 они содержат устаревшие LLM-описания — фиксируем как известное ограничение и кандидат в `DEBT` на 0.9 (документационная чистка) либо отдельное решение пользователя. В отчёт `20` Антон включает перечень живых доков/строк с LLM-упоминаниями (из `12-llm-traces.csv`, категория «документация»), чтобы пользователь мог обновить их отдельно. Скрипт `bug-reports/phase0-01/tools/map_llm_traces.py --check` остаётся OK: карта 0.1 — снимок v0.10.1, её не перегенерируем.
- **История** (`CHANGELOG.md`, `docs/adr/0041–0051 с LLM`, `bug-reports/bug-*`, `bug-reports/README.md`) — не трогаем.
- `docs/DEBT.md` — ТЗ-строка 3 пунктов Phase 0.5 (триаж `13-debt-triage.md`:95–97): закрываем в P4 с обоснованием (см. §8.5).

### Вопрос 17. `source`/`origin = llm`
**Решение.**
- `origin="llm"` **не существует** в схеме 0.2: CHECK допускает `system/legacy/user/promoted/inferred` (`griga/storage/schema.sql`, `griga/graph/edge.py:37–41`). Если в пользовательской БД исторически встречается `metadata.source="llm"` — это не мигрируем и не удаляем (данные пользователя не трогаем); новых записей с LLM нет.
- `source="llm"` — метка perception-источника (`parser.parse(text, source="llm")`, ADR-046; значения `user|llm|ingest`; используется `Verifier.verify_facts:1750` при разборе проверяемого текста). **Оставляем** как историческую доменную метку (parsing-контекст, не LLM-инфраструктура); запись в граф из неё не создаётся (M46: ответ LLM не становится фактами; теперь ответ realizer'а тоже проверяется и не пишется в граф как «речь пользователя»). В grep — белый список (вопрос 8).
- Новые `source`/`origin` для realizer не вводятся: realizer ничего не пишет в граф (только читает); `source`-поле `parser.parse` для верификации остаётся `"llm"` исторически (либо допускается алиас — не в 0.5).

### Вопрос 18. DEBT про LLM (3 пункта Phase 0.5)
**Решение (по `bug-reports/phase0-01/13-debt-triage.md:95–97`, `docs/DEBT.md`):**
1. **`DEBT-326`** (M47.4: гранулярность Верификатора — уровень предложения; claim внутри предложения не вырезать; fallback-разбиение регуляркой) — **закрыть в P4**: realizer v0 строит claim'ы по предложениям (1 claim = 1 предложение текста; `plan.claims` и `Verifier` работают на одной сегментации), LLM-ответов с произвольной разбивкой больше нет; `partial_drop` на уровне предложений достаточен.
2. **`DEBT-327`** (M47.5: `fact_coverage` и tie-break арбитра symbolic vs LLM; эмоции по русскому лексикону) — **закрыть в P4**: арбитр, `fact_coverage`, `_choose_response`, `ZERO_COVERAGE_LLM_INTENTS`, `SYMBOLIC_FIRST` удаляются вместе с LLM; конфликт «symbolic vs LLM» не существует.
3. **`DEBT-329`** (M47.4: в `SOFT_MODES` claim'ы `unsupported` остаются в ответе; граница вымысла) — **закрыть в P4**: в потоке `Dialogue` для realizer'а `mode=None` (строгий режим), soft-режимы не применяются; `SOFT_MODES` остаются только как совместимый прямой API `Verifier` для существующих unit-тестов и в продовом потоке не используются; unsupported-claims в ответ realizer'а не попадают (claims только из активного графа).
- Формат обновления `docs/DEBT.md`: в строках этих пунктов — статус `closed` и короткая причина «закрыто в 0.5 (realizer v0, LLM удалён)»; полный текст истории сохраняется. D-05 — запись в `14-known-limitations.md` не переписываем (история 0.2), фиксируем решение в ADR-входе и в `docs/DEBT.md` (или отдельной строке «D-05 перенесено в 0.9» — на усмотрение пользователя; «доуточнить»: если в `DEBT.md` нет строки D-05, не добавлять новую, а зафиксировать в ADR-входе).

---

## 2. Архитектура realizer v0 (сводно)

```
Dialogue.turn(text)                       # контракт НЕ меняется
  └─ _turn_body:
       parser.parse → apply_parse → Spreader.step/working_memory
       └─ Generator.generate(...)          # как сейчас: интент → construction-узел → слоты → render → monitor
       └─ if backend == "realizer":
            Realizer.realize(parse, memory, context, owner_id, turn_index)
              ├─ generated = Generator.generate(...)        (текст = baseline, без LLM)
              ├─ claims = build_claims(...) + epistemic_for(...)  (know/suppose/unknown, пороги [epistemic])
              ├─ if construction_id == "fallback": fallback()  (граф-ребро → конструкция отношения; иначе «не знаю» из банка)
              └─ ResponsePlan(schema="griga.response_plan.v1", text, claims, intent, construction_id, tone, effort, fallback)
            Verifier.verify(plan.text, allowed_facts=plan.allowed_statements(),
                            intent=plan.intent, focus=..., mode=None)   # safety → язык ru → claims/числа/stale
            ├─ allowed: plan.text = verification.text; при partial — пометить dropped_by_verifier
            └─ not allowed / пусто: Realizer.fallback(..., reason="verifier_reject") → fallback-план → Verifier (повторно)
       └─ if backend == "llm": _stylize(...)   # прежний путь до P4
       └─ TurnResult(..., plan=plan)           # аддитивное поле; TurnSnapshot.plan
```

**Компоненты и файлы:**
- `griga/speech/plan.py` — `EpistemicStatus`, `PlanClaim`, `ResponsePlan` (+ `to_statement()`, `allowed_statements()`, `epistemic_counts`, `to_log_payload(include_text)`).
- `griga/speech/construction_nodes.py` — `load_construction_graph()`, `load_constructions_from_graph()`, `construction_from_node()`, `sync_construction_nodes()`; константы `CONSTRUCTION_BANK_VERSION="constructions.v1"`, `CONSTRUCTION_SOURCE="constructions.json"`.
- `griga/speech/realizer.py` — `Realizer` (`realize`, `fallback`, `build_claims`), `epistemic_for(...)`; без хардкода шаблонов/строк ответов.
- `griga/speech/generator.py` — аддитивно: `GeneratedResponse.topic_node_id: uuid.UUID | None = None`, `GeneratedResponse.construction_node_id?` (не обязательно), публичный `Generator.render_slots(construction, values, *, verb_lemma=None, preposition=None, emotion_adv=None) -> str` (обёртка над `_Candidate`+`render`), без изменения существующего поведения/текстов.
- `griga/speech/verifier.py` — без изменения логики; P4: `llm_text`→`candidate_text`, чистка комментариев.
- `griga/dialogue.py` — `generator_backend`, `self.realizer`, `_realize`, `TurnResult.plan`, `TurnSnapshot.plan`, лог `RESPONSE_PLAN`/`REALIZER_FALLBACK`; Verifier создаётся и для realizer; P4 — удаление LLM-кода.
- `griga/config.py`/`config.toml` — `GeneratorConfig`, `EpistemicConfig`; P4 — удаление `LLMConfig`/`[llm]`.
- `griga/logger.py` — ветки `RESPONSE_PLAN`, `REALIZER_FALLBACK` (P2/P3); P4 — удаление LLM-веток.
- `griga/interfaces/{cli,agent}.py` — P3 `--generator`; P4 — удаление `--llm-stylist`/`--generator`.
- `tests/test_0_5_*.py` — см. контракт §9.

### 2.1. Таблица epistemic status (канон)

| Условие (в порядке приоритета) | Epistemic |
|---|---|
| нет активного опорного ребра / незнание / уточнение / fallback | `unknown` |
| `status == "confirmed"` | `know` |
| `origin in {system, promoted}` | `know` |
| `status == "asserted"`, `origin in {user, legacy}`, `source != "llm"`, `confidence >= know_threshold` | `know` |
| `origin == "inferred"` | `suppose` |
| `metadata.source == "llm"` | `suppose` |
| `confidence in [suppose_threshold, know_threshold)` | `suppose` |
| `confidence < suppose_threshold` | `unknown` (claim не попадает в белый список) |

Пороги: `[epistemic] know_threshold=0.7`, `suppose_threshold=0.3`; `confidence = edge.weight` (или `statement.confidence` без ребра). `trust` 0.2 (`promoted`) — `know`; `origin=legacy` — по `confidence`.

### 2.2. Fallback (канон)
1. `Generator` → `construction_id == "fallback"` ИЛИ Verifier `allowed=False` ИЛИ `partial_drop` → пустой текст.
2. Тема: `generated.topic_node_id` → последний активный узел `memory`, упомянутый в `result` → `generated.used_node_ids[0]`.
3. Активное видимое ребро темы (out → `forward`, in → `reverse`; не weak/retracted/strange/quarantine/self; azbuka — только если других нет) → construction-узел с тем же `relation`/`direction` и слотами под `{X,Y}` → `Generator.render_slots` → `fallback="node_template"`.
4. Нет ребра/конструкции → construction-узел `признать_незнание`: `unknown_topic` (если тема есть) / `unknown_generic` (slotless) → `fallback="unknown"`, claim `epistemic=unknown`.
5. Банк пуст/невалиден → `ValueError` на старте; в рантайме `unknown_generic` гарантирован валидатором банка. Хардкод-строк в `realizer.py` нет.

### 2.3. Verifier и `partial_drop` (канон)
- `verify(text, allowed_facts=plan.allowed_statements(), intent=plan.intent, focus=<topic lemma>, mode=None, stale_facts=())`.
- Проверки: safety → language (`ru`) → facts (claims S-R-O по белому списку, числа, stale/retracted, self-правила).
- `partial_drop`: hard-нарушения вырезаются на уровне предложений; `allowed=True, partial=True, reason="partial_drop", text=remaining, dropped_sentences`; realizer помечает claim'ы `dropped_by_verifier=True`, берёт `verification.text`; пусто → fallback п.2.2; `allowed=False` → fallback п.2.2; `VERIFIER_RESULT`/`VERIFIER_DROP` в лог (счётчики).

---

## 3. Задачи Антону P0–P4 (зависимости, критерии приёмки)

### P0. Подготовка (0.5 дня; код не меняется)
- [ ] Прочитать `10/11/12/13`, `12-llm-traces.csv`, `14-regression-baseline.json`.
- [ ] Зафиксировать D-05=0.9 (в отчёте `20`), список LLM-тестов к удалению/переписыванию (сверить с §8.2 контракта).
- [ ] Запросить у пользователя ручную проверку `.env` (P4-блокер); **не читать `.env`**.
- [ ] Убедиться: HEAD `8aceef9`, `git status` — только ожидаемые untracked/удалённые; baseline 0.1 не трогать; зафиксировать `14-regression-baseline.json` sha256.
- **Выход:** согласованный список работ; P1 можно начинать без `.env` и без P4.

### P1. Realizer core (1.5 дня; зависит от P0)
- [ ] `griga/speech/plan.py`: `EpistemicStatus`, `PlanClaim`, `ResponsePlan` (полный контракт §1).
- [ ] `griga/speech/construction_nodes.py`: системный in-memory граф конструкций из `constructions.json` (175 узлов `NodeType.CONSTRUCTION`, `scope=global`, `origin=system`, `owner_id=None`), `load_constructions_from_graph`, `sync_construction_nodes` (идемпотентно), валидация как в `constructions.py`; в пользовательский граф/БД не пишет.
- [ ] `griga/speech/realizer.py`: `Realizer.realize` — `Generator` с банком из construction-узлов, `build_claims` (факты реплики + активные рёбра между активными узлами + использованные узлы), заглушка эпистемики по таблице §2.1 (или P2 — но поля плана уже есть).
- [ ] `generator.py`: аддитивно `GeneratedResponse.topic_node_id`, `Generator.render_slots(...)`; тексты/поведение не меняются.
- [ ] Тесты: `test_0_5_construction_nodes.py`, `test_0_5_plan_epistemic.py` (структура/сериализация/правило), `test_0_5_realizer.py` (план + construction-узлы + слоты, без LLM, `realizer.py` без шаблонных строк).
- **Приёмка P1:** `pytest tests/test_0_5_construction_nodes.py tests/test_0_5_plan_epistemic.py tests/test_0_5_realizer.py -q -o addopts=` зелёные; `load_constructions_from_graph(load_construction_graph()) == load_constructions()`; полный pytest не сломан (на входе 1347 passed / 6 skipped, до P4; после P4 — 0 skipped, см. `23-stepa-def-05-01-decision.md`); графы пользователя не изменены (18/6, 200/258 — проверка на `MemoryStorage` и, если доступна, SQL-сверка).

### P2. Fallback / Epistemic / Verifier (1.5 дня; зависит от P1)
- [ ] `config.py` + `config.toml`: `[epistemic] know_threshold=0.7, suppose_threshold=0.3` (`EpistemicConfig`, валидация, старые конфиги → дефолты).
- [ ] `realizer.py`: полное правило `epistemic_for` (таблица §2.1; `source="llm"` → `suppose`; `inferred` → `suppose`; `confirmed`/`system`/`promoted` → `know`; порог); fallback §2.2 (ребро → конструкция отношения → `render_slots`; иначе `признать_незнание` из банка; `fallback`-поле; `unknown`-claim).
- [ ] `dialogue.py`: `generator_backend`/`self.realizer`, `_realize` (realizer → Verifier strict → partial_drop → fallback), `TurnResult.plan`, `TurnSnapshot.plan`, `VERIFIER_RESULT`/`VERIFIER_DROP` без изменений, новые события `RESPONSE_PLAN`/`REALIZER_FALLBACK`.
- [ ] `logger.py`: ветки `_sanitize_data` для `RESPONSE_PLAN` (по умолчанию только счётчики, без имён) и `REALIZER_FALLBACK`.
- [ ] Тесты: `test_0_5_verifier_realizer.py` (safety/язык/claims/числа/stale/partial_drop/fallback), `test_0_5_logs_plan.py`, дополнить `test_0_5_realizer.py` (fallback edge/unknown, эпистемика know/suppose/unknown на искусственных рёбрах).
- **Приёмка P2:** тесты P2 + P1 зелёные; `Verifier` не изменён по контракту (кроме аддитивных тестов); на 25 репликах с `backend="realizer"` Verifier `allowed=True` на всех (до формального P3-гейта — через unit-скрипт); `RESPONSE_PLAN` в JSONL без сырых имён при `include_text=false`; `partial_drop` покрыт тестом (вырезанное предложение → claim dropped, текст = remaining; пусто → fallback).

### P3. Feature-flag + регрессия 25 (1 день; зависит от P2; ГЕЙТ перед P4)
- [ ] `config.py` + `config.toml`: `[generator] backend = "llm" | "realizer"` (дефолт P3 — `"llm"`), `GeneratorConfig`, валидация.
- [ ] `dialogue.py`: `Dialogue(..., generator_backend: str | None = None)`; `backend=="realizer"` → `Realizer`, LLM не создаётся/не вызывается (warning при `use_llm_stylist=True`); `backend=="llm"` — прежний путь без изменений.
- [ ] `cli.py`/`agent.py`: переходный `--generator {llm,realizer}` (override конфига).
- [ ] Регрессия: `bug-reports/phase0-05/30-regression-realizer.json` + `tests/test_0_5_realizer_regression.py` (25 реплик `tests/test_m45_dialog_regression.py::TEXTS` с `Config(memory=MemoryConfig(top_k=8), generator=GeneratorConfig(backend="realizer"))`, `learning=False`, `MemoryStorage`): `allowed=25`, `failed=0`, контрольные утверждения baseline (из `capture_regression_baseline.py::check_assertions`) — PASS, `response_sha256` совпадают с `14-regression-baseline.json` 25/25; baseline-файлы 0.1 не изменены (sha256/json_sha256 до/после).
- [ ] `capture_regression_baseline.py --check` → `CHECK OK` (в P3 ещё на дефолтном `backend="llm"`; baseline не перезаписывается).
- [ ] Тест `test_0_5_feature_flag.py`: переключение, `Dialogue.turn` сигнатура, легаси `Dialogue(graph, cfg)`, realizer не вызывает LLM (monkeypatch/absence `stylist`), `--generator` в CLI/agent.
- [ ] Полный `pytest -q -o addopts=` (дефолт `llm`) → 1347+new passed, 6 skipped на P3 (после P4 skip-тесты переписаны — `0 skipped`, см. `23-stepa-def-05-01-decision.md`), 0 failed; прогон с `backend="realizer"` (временная правка `config.toml` или скрипт с `GeneratorConfig(backend="realizer")` для ключевых тестов/регрессии; полный прогон — по возможности, зафиксировать результат в `20`).
- [ ] Проверка Даши/пользователя: SQL-сверка 18/6, 200/258, NULL 0/0, три профиля; construction-узлы не попали в Postgres.
- **ГЕЙТ P3→P4 (без него P4 не начинается):** регрессия 25 с realizer'ом: `allowed=25`, `failed=0`, контрольные утверждения PASS, sha 25/25 = baseline; `baseline --check OK`; легаси-режим и 1347 тестов зелёные; 18/6, 200/258 не изменились. Зафиксировано в `20-anton-report.md` и `13-dasha` ТС-07/ТС-08.

### P4. Удаление LLM + чистка/тесты (1–1.5 дня; зависит от гейта P3 и подтверждения `.env`)
- [ ] Условие входа: пользователь подтвердил проверку `.env` (LLM-переменных нет или удалены); D-05 зафиксирован как 0.9; гейт P3 пройден.
- [ ] Удалить: `griga/speech/stylist.py`; LLM-код/символы `dialogue.py` (список §8.1 контракта); `LLMConfig`/`[llm]`/валидацию; экспорты `speech/__init__.py`; LLM-флаги `cli.py`/`agent.py` (включая переходный `--generator`); `requests` из `requirements.txt`; LLM-ветки `logger.py`.
- [ ] `config.toml`: `[generator] backend = "realizer"` — единственное допустимое значение; `GeneratorConfig.backend` дефолт `"realizer"`; валидация `{"realizer"}`; `Dialogue` по умолчанию realizer; параметры `use_llm_stylist`/`stylist` и поля `last_llm_*` удалены.
- [ ] Чистка имён/комментариев: `verifier.py` `llm_text`→`candidate_text` (22), `parser.py` внутренние `_LLM_*` → `_GENERATED_*` + комментарии; комментарии в `models/deep_parser/episode/reflection/generator/intents/language/preprocessor/__init__/cleanup_graph_junk`; `source="llm"` — оставить (белый список grep).
- [ ] `relative_time.py`: удалить `en`-ветки (`_MONTHS_EN`, `if lang == "en"`); проверить `test_0_4_relative_time.py` зелёный.
- [ ] Тесты: удалить LLM-только файлы; переписать остальные (§8.2 контракта); обновить `test_0_4_logs.py`/`test_m30_2_trace_logger.py`; новые `test_0_5_no_llm.py`, `test_0_5_russian_only.py`; `[pg]` — `pytest -q -o addopts= -m pg` → 7 passed, skip нет (если БД доступна; иначе явный skip, не PASS); при недоступной БД — зафиксировать.
- [ ] `interfaces/create-shortcuts.ps1`, `start-cli.ps1`, `interfaces/README.md` — убрать LLM-упоминания (ярлык «Гриша», без «--llm-stylist=on»).
- [ ] `CHANGELOG.md` — запись 0.5; `docs/DEBT.md` — закрыть `DEBT-326/327/329`; живые доки — не править (перечень для пользователя в `20`).
- [ ] Проверки P4: grep-критерий (вывод в `20`); `pytest -q -o addopts=` → `0 failed`, `0 skipped` (6 прежних skip-тестов были LLM log-replay в m46/m47_2/m48 и сняты переписыванием; не-LLM skip нет; `23-stepa-def-05-01-decision.md`/DEF-05-01); арифметика removed/added; `capture_regression_baseline.py --check` → `CHECK OK` (уже realizer по умолчанию, baseline не перезаписан); `migrate_0_2.py --check` → OK, dasha 18/6; `pyflakes griga scripts` — без новых ошибок (известные 4 — не считать новыми; при удалении stylist/кода 2 могут исчезнуть); все `--check` 0.1 OK; SQL-сверка Даша 18/6, «пользователь» 200/258, NULL 0/0, три профиля, temp users 0; git-гигиена (`main` не тронут, 17 удалённых/личный txt не в индексе, коммитов нет).
- **Приёмка P4:** всё выше + `tests/test_0_5_no_llm.py` и `test_0_5_russian_only.py` зелёные; `import griga.speech.stylist` → `ModuleNotFoundError`; `requests` не импортируется в `griga/`.

---

## 4. Риски и подводные камни (сводно)

1. **Порядок «realizer → регрессия → удаление LLM» — критичен.** Нарушение = регресс fluency без замены; P4 запрещён до гейта P3.
2. **Baseline 0.1:** `response_sha256` должны совпасть (realizer использует тот же `Generator`/банк), иначе `capture_regression_baseline.py --check` упадёт (он сравнивает нормализованный JSON и считает любое расхождение хеша провалом `--check`, хотя критерий 0.1 называет расхождение WARN). Не перезаписывать baseline; при расхождении — остановить и вернуть рендер к общему `Generator`.
3. **Графы Даши/пользователя:** construction-узлы **не** пишутся в Postgres/пользовательский граф; иначе 200/258 и 18/6 сломаются. Проверка — SQL-сверкой и тестом (в `MemoryStorage` construction-граф отдельный).
4. **Старые тесты:** ~236 тестов в 25 файлах затронуты LLM; P4-переписывание — аккуратно, не ослаблять проверки ядра; после P4 — `0 failed`, `0 skipped` (LLM skip-тесты переписаны; не-LLM skip нет; `23-stepa-def-05-01-decision.md`); `test_0_3_no_direct` и allowlist не расширять.
5. **`partial_drop`:** не удалять; для realizer'а строгий режим; `VERIFIER_DROP`/`_sanitize_data` не теряют приватность; `dropped` claim'ы не попадают в ответ.
6. **Epistemic:** пороги — конфиг, не константы; `unknown` не в белом списке Verifier'а; `source="llm"` никогда не `know`.
7. **`en`/`zh`:** не удалять коды языков в `language.py` (сломает M41/M49); убрать только `en`-ветки `relative_time.py` и `zh`-промпт (со стилистом); не добавлять новых заглушек.
8. **`.env`:** не читать; без подтверждения пользователя P4 не стартовать.
9. **D-05:** не пытаться чинить в 0.5; фиксация переноса в 0.9; риск легаси-пути остаётся известным.
10. **Документация:** живые доки устареют после P4 — известное ограничение (0.9/пользователь), не блокер 0.5; в `20` — перечень.
11. **Логи:** `RESPONSE_PLAN` по умолчанию без имён/лемм; старые `logs/*` не в git и не переписываются; `LLM_*`-ветки удаляются только в P4.
12. **`requests`:** единственное использование — `stylist.py:15`; после удаления убрать из `requirements.txt` (проверить grep по всему `griga/ scripts/`; тесты не импортируют `requests` напрямую, кроме моков в удаляемых/fake-тестах — проверить при P4).

---

## 5. DoD 0.5 (чек-лист приёмки; не урезать)

- [ ] **Realizer v0:** `construction`-узлы (`NodeType.CONSTRUCTION`) → поверхностная реализация; слоты из активных узлов (`WorkingMemory`/утверждений); синтаксический каркас + лексика из графа/банка; без LLM и без хардкода конструкций/шаблонов в коде.
- [ ] **Fallback:** нет конструкции/ребра → шаблон из графа/банка (`node_template`/`unknown`); «не знаю» — из construction-узла; хардкод-строк в `realizer.py` нет.
- [ ] **Регрессия 25 с realizer'ом:** `allowed=25`, `failed=0`, контрольные утверждения PASS, `response_sha256` 25/25 = baseline (`09b0c2a9…`); `30-regression-realizer.json`; baseline 0.1 не перезаписан; `capture_regression_baseline.py --check` → `CHECK OK` (после P4 — уже на realizer'е по умолчанию).
- [ ] **Feature-flag:** `[generator] backend` (`llm`/`realizer` в P3, только `realizer` после P4); `Dialogue(generator_backend=)`; легаси-режим не сломан; `Dialogue.turn` контракт не изменён.
- [ ] **Удаление LLM:** `stylist.py`, `[llm]`, `LLMConfig`, `--llm-stylist`, LLM-ветки `Dialogue`/`logger`/`cli`/`agent`, `requests` удалены; `grep`-критерий — 0 вне белого списка (`source="llm"` parser/verifier + тест метки); исторические `CHANGELOG`/ADR/bug-reports/старые `logs` не тронуты.
- [ ] **Verifier проверяет realizer:** safety → язык → claims/числа/stale; `partial_drop` сохранён и обработан; `allowed=False`/пусто → fallback; `VERIFIER_RESULT`/`VERIFIER_DROP` в логах.
- [ ] **Epistemic status:** `know/suppose/unknown` на каждом claim в `ResponsePlan`; правило по `status/origin/confidence/source`; `[epistemic]` пороги в конфиге; 0.6-фундамент (`plan` в `TurnResult`/`TurnSnapshot`, `RESPONSE_PLAN`).
- [ ] **Только русский:** нет `en`/`zh`-заглушек/шаблонов; `en`-ветки `relative_time.py` удалены; `language.py` коды сохранены (параметр сессии); Phase 2 не тронут.
- [ ] **Тесты:** realizer, fallback, Verifier+realizer, epistemic, feature-flag, логи плана, регрессия 25, no-LLM, russian-only, `Dialogue` без LLM — новые файлы `tests/test_0_5_*.py`; `pytest -q -o addopts=` → `0 failed`, `0 skipped` (6 прежних LLM log-replay skip-тестов сняты переписыванием; не-LLM skip нет; `23-stepa-def-05-01-decision.md`/DEF-05-01), арифметика удалённых/новых тестов в `20` (§5.1; факт P4 — `1285 passed`); `[pg]` → 7 passed (или явный skip-фиксация, не PASS).
- [ ] **Документы:** `10/11/12/13/20/21/22/99` на месте; ADR-вход готов; текст ADR — пользователь; CHANGELOG 0.5; `DEBT-326/327/329` закрыты; D-05 зафиксирован в 0.9.
- [ ] **Гигиена:** `main`/`origin/main` = `985463a`; тег `v0.10.1` не тронут; 17 удалённых `bug-reports/*.md` и личный txt в `docs/` не в индексе; `.env` не читался; коммитов/пуша исполнителями нет; `migrate_0_2.py --check` OK; `pyflakes griga scripts` без новых; SQL-сверка: Даша 18/6 (5 user/1 session, 4 legacy+2 user origin), «пользователь» 200/258, NULL 0/0, три профиля, temp users 0.
- [ ] **D-05:** явное решение «перенесено в 0.9» с обоснованием (этот план §12, `12-adr-input.md`, `docs/DEBT.md`/ADR-вход).
- [ ] **`.env`:** ручной шаг пользователя выполнен до P4 и подтверждён в чате (без значений).

---

## 6. Открытые вопросы («доуточнить», с рабочим решением по умолчанию)

1. **Номер/формат ADR 0.5** — `docs/adr/` последний `0051`; файла `0052` нет (вход 0.4 рекомендовал 052, но ADR 0.4 пользователем не создан). Рабочее решение: пользователь берёт `0052` (или следующий свободный) на один ADR «Realizer v0 без LLM: план ответа, epistemic status, feature-flag, удаление LLM».
2. **Живые доки** (`README/USAGE/ARCHITECTURE/GLOSSARY/Home/VISION/ROADMAP`) — в 0.5 не правим (зона пользователя/архитектора), фиксируем перечень в `20`; если пользователь захочет — отдельная задача после 0.5/0.9.
3. **`Spoken`** в постановке («изменения `Dialogue`/`Verifier`/`Spoken`/логов») в коде отсутствует — трактую как «слой порождения текста» = `Generator` + новый `ResponsePlan`/`Realizer`; если имелся в виду другой модуль — уточнить.
4. **`--generator` CLI** — рабочее решение: переходный флаг только в P3, в P4 удаляется (остаётся конфиг). Если пользователь хочет оставить `--generator realizer` — оставить без значения `llm` (не влияет на DoD).
5. **Исторические записи в БД с `metadata.source="llm"`** — не проверялись (БД не читаем в этом блоке); рабочее решение: не мигрировать/не удалять; при желании пользователь может выполнить read-only `SELECT count(*) ...` отдельно.
6. **Синхронизация construction-узлов в Postgres** — в 0.5 не делаем (риск для 18/6/200/258); если понадобится в 0.6+ — отдельная таблица/схема/решение.
7. **`_soft_mode` в `Dialogue`** — после P4 не используется; проверить, ссылаются ли на него тесты (`tests/test_m45_verifier.py`, `test_m47_2_stale_reference.py`, `test_m47_4_claim_verifier.py`, `test_m48_type_check.py`, `test_m41_language.py`, `test_m30_3_rich_context.py` — да, ссылки есть); рабочее решение: метод `_soft_mode` удалить из `Dialogue` в P4, тесты перевести на прямой `Verifier.verify(..., mode=...)`.
8. **Точный итог числа тестов после удаления LLM-тестов** — зафиксирован в `20` §5.1 / `22` §4: `1285 passed, 0 failed, 0 skipped` (база 1353 = 1347+6; арифметика `1353 − 125 − 46 + 21 + 83 − 1 = 1285`); гейт — `0 failed`, `0 skipped` (`23-stepa-def-05-01-decision.md`/DEF-05-01).

---

## 7. D-05 — решение и обоснование (перенос в 0.9)

**Решение:** D-05 (ACL-запрет не активен в легаси-контексте `owner_id=None`) **не входит в 0.5**, переносится в **0.9**.

**Почему не 0.5:**
- `KnowledgeGraph._is_user_context()` (`griga/graph/graph.py:382–386`) возвращает `True` только при `owner_id is not None`; `enforce_acl`/`_check_acl_write` (388–403) в легаси-контексте не срабатывают; `materialize.apply_parse` передаёт `EdgeService` только при `owner_id is not None` (`dialogue.py:912–916`). Это осознанная риск-митигация 0.2, зафиксированная в `bug-reports/phase0-02/14-known-limitations.md:23–31`.
- Регрессия 25 и baseline сняты на `KnowledgeGraph(MemoryStorage())` **без `owner_id`** (`tests/test_m45_dialog_regression.py:57–75`, `capture_regression_baseline.py:171–180`); включение ACL по умолчанию изменит запись фактов в general/карантин и сломает baseline (sha/структуру) и ~1172 старых теста — прямое противоречие DoD 0.5 («1347 passed / 6 skipped» на входе 0.4, после P4 — 0 skipped; «baseline --check OK»; `23-stepa-def-05-01-decision.md`).
- 0.5 не добавляет новых легаси-точек записи: realizer читает граф, construction-узлы — в отдельном системном графе, логи — не в граф; риск D-05 не растёт.
- 0.5 — про realizer/LLM; смешивать с ACL-миграцией = два крупных риска в одном блоке (нарушение принципа «один блок = один ADR + тесты + критерий выхода»).

**Что делаем в 0.5:** фиксируем решение (этот §7, `12-adr-input.md` §2/§5, отметка в `docs/DEBT.md`/`20-anton-report.md`), не ослабляем тесты 0.2, не меняем ACL/`materialize`/`graph.py`. **В 0.9:** перевод легаси-фикстур/тестов на `owner_id`/`MemoryStorage`-контракт, включение ACL-проверки по умолчанию, тест «запись в general без `owner_id` запрещена», удаление мёртвого легаси-кода; `DEBT-101/014/015/016` — также вне 0.5.

---

## 8. Что именно удаляем/меняем в P4 — сводная карта

### 8.1 Код/конфиг
| Файл | Удалить (P4) | Оставить |
|---|---|---|
| `griga/speech/stylist.py` | файл целиком | — |
| `griga/dialogue.py` | импорт `LLMStylist`, LLM-константы/методы/поля/параметры (`use_llm_stylist`, `stylist`, `last_llm_*`, `SYMBOLIC_FIRST`, `_LLM_SKIP_INTENTS`, `_LLM_CONTEXT_MAX_FACTS`, `ZERO_COVERAGE_LLM_INTENTS`, `WEAK_ACK_PROPERTY_CONSTRUCTIONS`, `_WHY_*`, `fact_coverage`, `_coverage_words`, `_lemma_in_text`, `_intent_hint`, `_soft_mode`, `_unknown_words_for_prompt`, `_stylize`, `_choose_response`, `_is_weak_property_ack`, `_stale_facts`, `_stale_fallback`, `_llm_context`, `_fact_line`) | `_emotion_markers`/`_coverage_morphology` (нужны `_is_learning_text`), `Verifier`, `Generator`, `_realize`, `ResponsePlan` |
| `griga/config.py`, `config.toml` | `LLMConfig`, `Config.llm`, парсинг/валидация `[llm]`, секция `[llm]`, значения `backend="llm"` | `[generator] backend="realizer"`, `[epistemic]`, `[generation] max_attempts` |
| `griga/speech/__init__.py` | экспорт `LLMStylist`, `DEFAULT_MODEL`, `REASONING_INTENTS`, `normalize_intent` | `Construction`, `Generator`, `Verifier`, `Realizer`, `ResponsePlan`, `EpistemicStatus` (новые) |
| `griga/logger.py` | ветки `LLM_PROMPT/LLM_MODEL/LLM_RETRY/LLM_REJECTED/ARBITER`, `LLM_*` в digest-множестве | `RESPONSE_PLAN`, `REALIZER_FALLBACK`, `VERIFIER_RESULT`, `VERIFIER_DROP`, общий санитайзер |
| `griga/speech/verifier.py` | — (логика без изменений) | переименовать `llm_text`→`candidate_text`, чистка комментариев; `source="llm"` оставить |
| `griga/perception/parser.py` | имена `_LLM_*` → `_GENERATED_*`, комментарии про LLM | `source="llm"` (метка источника) |
| `griga/interfaces/{cli,agent}.py` | `--llm-stylist`, `_parse_llm_flag`, `use_llm_stylist`, переходный `--generator` | `chat`/`agent` без LLM; config `[generator]` |
| `requirements.txt` | `requests>=2.31.0` | остальные |
| `interfaces/create-shortcuts.ps1`, `start-cli.ps1`, `interfaces/README.md` | LLM-ярлык/`--llm-stylist=on`/упоминания | обычный запуск |
| комментарии в `models/deep_parser/episode/reflection/generator/intents/language/preprocessor/__init__/scripts/cleanup_graph_junk.py` | «LLM»-упоминания (2–6 вхождений) | логика |

### 8.2 Тесты
- **Удалить:** `test_m30_llm_stylist.py`, `test_m30_3_rich_context.py`, `test_m42_model_choice.py`, `test_bug_010_qwen_cjk.py`, `test_bug_011_honest_why_llm.py`, `test_m47_5_arbiter.py`, `test_bug_008_weak_ack_arbiter.py` (~94 теста).
- **Переписать:** `test_bug_004_za_chto_rad.py`, `test_bug_005_prichyom_ya.py`, `test_bug_012_speed.py`, `test_m41_language.py`, `test_m49_language_profile.py`, `test_m46_source_llm.py` (в тест perception-метки), `test_m47_2_stale_reference.py`, `test_m47_2_identity.py`, `test_m47_preprocessor.py`, `test_m46_dialog_regression.py`, `test_m47_2_dialog_regression.py`, `test_m48_dialog_regression.py`, `test_m50_dialog_regression.py`, `test_m46_retrieval.py`, `test_m50_history.py`, `tests/integration/test_p0_session.py`, `test_0_4_logs.py`, `test_m30_2_trace_logger.py`, `test_bug_015_identity_negation.py`, `test_agent_cli.py`, `test_cli.py`.
- **Проверить/почистить (без LLM-зависимости):** `test_m39_penguins.py`, `test_m33_possession.py`, `test_m44_count.py`, `test_m44_intents.py`, `test_m46_routing.py`, `test_m46_ingest.py`, `test_m47_3_session.py`, `test_m48_type_check.py`, `test_m48_v062_fixes.py`, `test_m47_2_coreference.py`, `test_m40_verifier_v2.py`, `test_m31_deep_parser.py`, `test_m50_1_turn_router.py`, `test_m50_activation.py`, `test_m50_context_edges.py`, `test_m50_personal_subgraph.py`, `test_m50_shared_scope.py`, `test_0_2_self_path.py`, `test_bug_014_related_to.py`, `test_bug_020_default_creator.py`, `learning/test_reflection.py`, `integration/test_reflection_flow.py`, `test_m45_verifier.py`, `test_m47_4_claim_verifier.py` (проверить `_soft_mode`/`llm_text`-вызовы и обновить при переименовании).
- **Добавить:** `tests/test_0_5_{construction_nodes,plan_epistemic,realizer,verifier_realizer,feature_flag,logs_plan,realizer_regression,no_llm,russian_only}.py` (см. контракт §9).

### 8.3 Конфиг (итоговый, после P4)
```toml
[explicit section removed: [llm] — удалена в P4]

[generator]
backend = "realizer"

[epistemic]
know_threshold = 0.7
suppose_threshold = 0.3
```
(в P1–P3 в `[generator]` допустимы `"llm"`/`"realizer"`; дефолт P3 — `"llm"`).

### 8.4 Историческое (не трогаем)
`CHANGELOG.md`, `docs/adr/*` (включая 0041/0042/0044/0047), `bug-reports/bug-*.md`, `bug-reports/README.md`, старые `logs/session_*` (не в git), `bug-reports/phase0-01/12-llm-traces.*` (снимок v0.10.1), `14-regression-baseline.*` (baseline 0.1), `source="llm"` в parser/verifier (белый список grep).

### 8.5 DEBT Phase 0.5
- `DEBT-326` — closed (realizer: claim = предложение; гранулярность достаточна).
- `DEBT-327` — closed (арбитр/`fact_coverage` удалены вместе с LLM).
- `DEBT-329` — closed (realizer верифицируется строго; soft modes в потоке не используются).
- D-05 — перенесено в 0.9 (отметка).

---

## 9. Итог

0.5 — переход от «LLM переформулирует» к «символический realizer строит ответ из графа»: `construction`-узлы системного графа конструкций (без записи в пользовательский граф), `ResponsePlan` с claims и epistemic status `know/suppose/unknown`, graph-fallback, Verifier проверяет realizer, feature-flag `[generator] backend`, регрессия 25 без ухудшения baseline, затем — отдельным шагом — удаление LLM с чистым grep-критерием. Порядок P1 → P2 → P3 (гейт: регрессия 25) → P4 (удаление LLM) не нарушать. D-05 — в 0.9; `.env` — ручной шаг пользователя до P4. Фундамент для 0.6 (`answer_trace`) готов: план ответа, эпистемика, логи `RESPONSE_PLAN`, неизменный контракт `Dialogue.turn`.
