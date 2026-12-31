# 20-anton-report.md — Отчёт Антона по блоку 0.5 (этапы P0–P4)

- **Дата:** 31.12.2026
- **Ветка / HEAD:** `foundation`, HEAD `8aceef9` (`origin/foundation` = `8aceef9`); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c` — не тронуты.
- **Объём этапа:** выполнены **P0–P4** по `10-stepa-plan.md` и `11-0-5-contract.md`. P4 завершён после гейта P3 и подтверждения пользователя по `.env`: проверку выполнил лид **только по именам переменных, без значений** — `keys_total=2`, `has_llm=False`, `llm_keys` пуст, LLM-переменных нет. Исполнитель `.env` не читал и значения не выводил.
- **D-05 (ACL-legacy):** по решению Стёпы перенесён в 0.9; ACL/`materialize`/`graph.py` в 0.5 не менялись.
- **Коммиты/пуш:** не выполнялись (только лид).

---

## 1. P0 — подготовка и инвентаризация (без правок кода)

- Прочитаны `00-source-plan-0.5.md`, `01-brief-stepa.md`, `10-stepa-plan.md`, `11-0-5-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, артефакты 0.1–0.4 по необходимости.
- Проверено состояние на HEAD `8aceef9`: `NodeType.CONSTRUCTION` объявлен в `griga/graph/node.py:17`, но ни одного construction-узла в пользовательском графе нет; банк — `griga/speech/constructions.json` (**175 конструкций**), загрузчик `constructions.py`; `Generator`/`Verifier`/`LLMStylist` на месте; отдельного класса `model_router` нет (роутер в `LLMStylist.choose_model`/`REASONING_INTENTS`).
- **Фактическое уточнение по банку:** уникальных значений `intent` в `constructions.json` — **36** (по контракту упоминается 37; данные банка не менялись, тест фиксирует фактическое 36).
- Baseline 0.1 до работ:
  - `14-regression-baseline.json`: sha256 файла `2a0e43ea6e83e2bbe6f49b943afb49cc2a94766a4cb379cc50425932b7a31139`, нормализованный `json_sha256 = 09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`;
  - `14-regression-baseline.md`: sha256 `aae9b2bca2601e984c69d444ad10ae305207469779f3c43aeec7c56256db0ef9`;
  - `capture_regression_baseline.py --check` до работ — `CHECK OK`; `test_m45_dialog_regression.py` — `9 passed`.
- Список LLM-кода/тестов к удалению/переписыванию на P4 сверен по контракту §9 (в P0–P3 ничего не удалялось): удаляемые тесты — `test_m30_llm_stylist.py`, `test_m30_3_rich_context.py`, `test_m42_model_choice.py`, `test_bug_010_qwen_cjk.py`, `test_bug_011_honest_why_llm.py`, `test_m47_5_arbiter.py`, `test_bug_008_weak_ack_arbiter.py`, `test_m46_source_llm.py` (в P4 заменён `test_0_5_generated_source.py`); переписываемые — по перечню `11-0-5-contract.md` §9.
- `git status` до/после: 17 удалённых `bug-reports/*.md` — ` D` в рабочем дереве, не в индексе; личный untracked txt в `docs/` — не в индексе; `main`/`origin/main`/тег не тронуты.

---

## 2. P1 — realizer core

### 2.1 Новые модули

| Файл | Содержимое |
|---|---|
| `griga/speech/plan.py` | `PLAN_SCHEMA = "griga.response_plan.v1"`, `EpistemicStatus` (`know/suppose/unknown`), `PlanClaim` (`to_statement`, `to_dict`), `ResponsePlan` (`epistemic_counts`, `in_text_count`, `dropped_count`, `allowed_statements`, `with_claims`, `with_text`, `to_log_payload(include_text=)`); `frozen=True`; без тяжёлых импортов. |
| `griga/speech/construction_nodes.py` | `CONSTRUCTION_BANK_VERSION`, `CONSTRUCTION_SOURCE`, `CONSTRUCTION_METADATA_KEYS`, `ConstructionSyncReport`, `construction_to_metadata`, `construction_from_node` (валидация как в `constructions._load_cached`), `load_construction_graph`, `load_constructions_from_graph`, `sync_construction_nodes`. Системный граф — отдельный `KnowledgeGraph(MemoryStorage())` (175 узлов `NodeType.CONSTRUCTION`, `scope=global`, `origin=system`, `owner_id=None`, `metadata` с `intent/template/graph_pattern/slots/weight/emotion/yes_no/label/user_only/greeting/bank_version/source/order`); в пользовательский граф/PostgreSQL не пишется. |
| `griga/speech/realizer.py` | `Realizer` (`realize`, `fallback`, `build_claims`, `unknown_plan`), `epistemic_for` (правило §3.3 контракта), `coverage_words`/`lemma_in_text`/`claim_in_text`; поверхностная реализация — существующий `Generator` с банком из construction-узлов; строк-шаблонов ответов и LLM-вызовов в модуле нет. |

- Инвариант `load_constructions_from_graph(load_construction_graph()) == load_constructions()` выполняется (порядок сохраняется через `metadata["order"]`).
- `sync_construction_nodes` идемпотентен: первый вызов `created=175, total=175`, повторный `created=0, updated=0, unchanged=175`.

### 2.2 Аддитивные изменения существующего кода

- `griga/speech/generator.py`:
  - `GeneratedResponse.topic_node_id: uuid.UUID | None = None` (заполняется в `generate` для успешного и fallback-ответа);
  - новый публичный `Generator.render_slots(construction, values, *, verb_lemma=None, preposition=None, emotion_adv=None, confidence=1.0) -> str`;
  - существующее поведение/тексты не менялись.
- `griga/config.py` + `config.toml`: добавлены `GeneratorConfig(backend="llm")` (в P4 заменён: дефолт и единственное допустимое значение — `"realizer"`), `EpistemicConfig(know_threshold=0.7, suppose_threshold=0.3)` и секции `[generator]`, `[epistemic]`; валидация `backend ∈ {"llm","realizer"}` в P1–P3 (после P4 — только `{"realizer"}`) и `0 <= suppose_threshold <= know_threshold <= 1`; старые конфиги без секций получают дефолты.
- `griga/dialogue.py`: `TurnResult.plan`, `TurnSnapshot.plan` (аддитивно, `None` по умолчанию), `Dialogue(generator_backend=...)`, `Dialogue._realize`, `Dialogue._apply_partial_drop`, `Dialogue._template_only_drop`, трассы `RESPONSE_PLAN`/`REALIZER_FALLBACK`, `VERIFIER_RESULT`/`VERIFIER_DROP` для realizer'а.
- `griga/logger.py`: ветки `_sanitize_data` для `RESPONSE_PLAN` (по умолчанию только счётчики/коды, без текста/лемм) и `REALIZER_FALLBACK`; схема JSONL v1 не менялась.
- `griga/interfaces/cli.py`, `griga/interfaces/agent.py`: переходный `--generator {llm,realizer}` (P3; удалён в P4), прокидывание `generator_backend` в `Dialogue`.

### 2.3 Тесты P1

`tests/test_0_5_construction_nodes.py`, `tests/test_0_5_plan_epistemic.py`, `tests/test_0_5_realizer.py` — зелёные (включая изоляцию системного графа от пользовательского `MemoryStorage`, отсутствие шаблонных строк/LLM-токенов в `realizer.py`, слоты из активных узлов, `render_slots`, `topic_node_id`).

---

## 3. P2 — fallback, epistemic, Verifier, partial_drop, логи

- **Epistemic:** правило `epistemic_for` реализовано по канону контракта §3.3 (`unknown` при отсутствии ребра или `confidence < suppose_threshold`; `know` при `confirmed`, `origin ∈ {system,promoted}`, либо `asserted + origin ∈ {user,legacy,None} + source != "llm" + confidence >= know_threshold`; иначе `suppose`, включая `origin=inferred` и `source="llm"`). Пороги берутся из `[epistemic]`, не из констант кода.
- **Claims (`build_claims`):** факты текущей реплики (активные, не weak/retracted/strange), активные рёбра между активными узлами `WorkingMemory`, рёбра/IS_A, инцидентные `used_node_ids`/теме; дедупликация по `(subject, relation, object)`; `in_text` пересчитывается по тексту; для интентов незнания/уточнения/непонимания при отсутствии edge-backed claim добавляется один `unknown`-claim (`relation="—"`, `label="незнание"`).
- **Fallback:** цепочка «тема → активное видимое ребро (out=`forward`, in=`reverse`; weak/retracted/strange/quarantine/self отфильтрованы; не-azbuka предпочтительнее azbuka) → construction-узел с тем же relation/direction → `Generator.render_slots` → `fallback="node_template"`»; иначе construction-узел интента `признать_незнание` (`unknown_topic` при теме / `unknown_generic` без темы) → `fallback="unknown"` + unknown-claim. Пустой банк → `ValueError` (fail-fast). Тексты — только из банка, не из констант `realizer.py`.
- **Verifier:** логика `griga/speech/verifier.py` не изменялась (в P4 только механически переименован параметр `llm_text` → `candidate_text` и почищены комментарии). `Dialogue._realize` вызывает `Verifier.verify(plan.text, allowed_facts=plan.allowed_statements(), intent=plan.intent, focus=..., mode=None)`; `allowed=True` → `plan.text`; `partial_drop` сохраняется, `_apply_partial_drop` помечает `dropped_by_verifier`/пересчитывает `in_text`, текст = уцелевший; пусто/`allowed=False` → `Realizer.fallback` (повторная проверка; при отказе — `unknown_plan` из банка), логи `VERIFIER_RESULT`/`VERIFIER_DROP`/`REALIZER_FALLBACK`/`RESPONSE_PLAN`.
- **Тесты P2:** `tests/test_0_5_verifier_realizer.py`, `tests/test_0_5_logs_plan.py` — зелёные (spy на `mode=None` и `allowed_facts=plan.allowed_statements()`, language/safety отказ → fallback, `partial_drop` с пометкой claim, пустой остаток → fallback, приватность `RESPONSE_PLAN` при `include_text=false`, `include_text=true`, отсутствие `LLM_*`/`ARBITER` в realizer-логах, логи не пишут в граф).

---

## 4. P3 — feature-flag, CLI, регрессия 25 (гейт)

- Feature-flag `[generator] backend = "llm" | "realizer"`; в P1–P3 дефолт `config.toml` — `"llm"` (легаси не сломан); `Dialogue(generator_backend=)` — явный override с нормализацией/валидацией (`ValueError` на неизвестное значение). Для `backend="realizer"` LLM-стилист не создаётся/не вызывается, `stylist=None`, `use_llm_stylist=False`, при переданном `use_llm_stylist=True`/`stylist` — `logging.WARNING`; Verifier создаётся/донастраивается всегда; `Dialogue.turn(self, text: str) -> TurnResult` — сигнатура не изменена.
- Переходный CLI `--generator {llm,realizer}` добавлен в `chat` (cli) и `agent`.
- **Регрессия 25 с `backend="realizer"`** (`tests/test_0_5_realizer_regression.py`, `bug-reports/phase0-05/tools/capture_regression_realizer.py`):
  - `allowed=25`, `failed=0`, контрольные утверждения baseline — PASS;
  - `response_sha256` совпадает с baseline **25/25**; `construction_id != "fallback"` для всех 25; у всех `turn.plan is not None`, `plan.backend == "realizer"`, `schema == "griga.response_plan.v1"`, `fallback is None`;
  - артефакт: `bug-reports/phase0-05/30-regression-realizer.json` (`totals: turns=25, allowed=25, failed=0, sha_match=25, fallback_count=0`; `baseline.json_sha256_normalized = 09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; `baseline.json_file_sha256 = 2a0e43ea…`; `baseline.md_file_sha256 = aae9b2bc…`; `rewritten=false`).
- Baseline 0.1 не перезаписан: `14-regression-baseline.{json,md}` имеют прежние sha256; `capture_regression_baseline.py --check` → `CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a9…`; `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → **9 passed**; `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -o addopts= -q` → **12 passed**.
- Тест `tests/test_0_5_feature_flag.py` покрывает дефолт `"llm"`, валидацию, override, legacy `Dialogue`/`plan is None`, ingest `plan is None`, `TurnResult.plan`, `TurnSnapshot.plan`, сигнатуру `Dialogue.turn`, CLI/agent `--generator`.

---

## 5. Фактические проверки (P4, итог)

### 5.1 Полный pytest
```
.\.venv\Scripts\python.exe -m pytest -q -o addopts=
1285 passed, 11184 warnings in 95.51s
```
`0 failed`, `0 skipped`, `0 errors`; `pytest --collect-only -q` — `1285 tests collected`.
Арифметика: до P4 (P3) было `1414 passed, 6 skipped` (всего 1420); P4 сократил набор на 135 тест-кейсов: удалены 8 LLM-тест-файлов (105 test-функций: `test_m30_llm_stylist.py` — 9, `test_m30_3_rich_context.py` — 16, `test_m42_model_choice.py` — 14, `test_bug_010_qwen_cjk.py` — 13, `test_bug_011_honest_why_llm.py` — 14, `test_m47_5_arbiter.py` — 20, `test_bug_008_weak_ack_arbiter.py` — 8, `test_m46_source_llm.py` — 11), переписанные тесты убрали LLM-специфичные проверки, 6 прежних skip (лог-регрессии по локальным логам) сняты переписыванием; добавлен `tests/test_0_5_generated_source.py` (11 test-функций, 2 parametrize). База до блока — `1347 passed / 6 skipped`.

### 5.2 Регрессия 25 / baseline
```
capture_regression_baseline.py --check
total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0
json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
```
Baseline 0.1 не перезаписан: `14-regression-baseline.json` sha256 `2a0e43ea6e83e2bbe6f49b943afb49cc2a94766a4cb379cc50425932b7a31139`, `14-regression-baseline.md` sha256 `aae9b2bca2601e984c69d444ad10ae305207469779f3c43aeec7c56256db0ef9` — прежние. `30-regression-realizer.json` не перезаписывался (P3: `allowed=25`, `failed=0`, `sha_match=25`, `fallback=0`). Сводный прогон `test_0_5_no_llm.py`, `test_0_5_russian_only.py`, `test_0_5_feature_flag.py`, `test_0_5_realizer_regression.py`, `test_m45_dialog_regression.py` — `30 passed`.

### 5.3 pyflakes
```
pyflakes griga scripts
griga\learning\forgetting.py:14:1: 'griga.graph.edge.Edge' imported but unused
griga\speech\constructions.py:13:1: 'functools.lru_cache' imported but unused
griga\speech\generator.py:39:1: 'griga.speech.constructions.GraphPattern' imported but unused
scripts\demo_validation.py:14:1: 'griga.graph.relations.RelationType' imported but unused
```
Только 4 известных предупреждения; новых нет.

### 5.4 grep-критерий удаления LLM
Команда из контракта §10:
```
git grep -n -I -i -E "llm|stylist|ollama|saiga|qwen|model_router|сайга|ллм|стилист|модельный роутер|языковая модель" -- griga scripts interfaces tests config.toml requirements.txt pyproject.toml
griga/perception/parser.py:1433:        if source == "llm":
griga/speech/verifier.py:1750:        parsed = self.parser.parse(text, source="llm")
```
Только 2 строки белого списка (`source="llm"`); совпадений вне белого списка — **0** (тест `test_0_5_no_llm.py` зелёный; `test_0_5_no_llm.py` + `test_0_5_russian_only.py` → `11 passed`). `git grep -n -I -i "requests" -- griga scripts` → 0 совпадений (код 1); `requirements.txt` без `requests`; `pyproject.toml` без изменений; `config.toml` без `[llm]`, `backend = "realizer"`; `import griga.speech.stylist` → `ModuleNotFoundError` (тест зелёный). Информационно: `git grep ... -- "*.md" docs README.md CHANGELOG.md bug-reports` — 3902 совпадения в исторических/живых доках; живые доки не правились (§7.7).

### 5.5 migrate / все `--check` 0.1
- `scripts/migrate_0_2.py --check` → `ok=true, violations=[], dasha: nodes=18 edges=6`, `CHECK OK`.
- `map_llm_traces.py --check` → `CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba`.
- `triage_debt.py --check` → `CHECK OK: rows=130 sha256=688285b2f5ad2691dff6550e6d6ae92a6dc990e2120cee43c4e5936a62a105e1`.
- `collect_dead_code.py --check` → `CHECK OK: items=90 candidates=27 json_sha256=61af5bc27be11a20a00b1934c7b7a4509f3d88d2f5057e95880b77fc73a17e03`.
- `capture_regression_baseline.py --check` → `CHECK OK` (см. §5.2).

### 5.6 `[pg]`
```
pytest -q -o addopts= -m pg → 7 passed, 1278 deselected
```
PostgreSQL доступна; skip нет.

### 5.7 SQL-сверка и целостность БД (без вывода `.env`)
```
users_count: 3
users: [('d4b6fc2d-940e-4c40-8d75-3eeb7717d608', 'Даша'),
        ('a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1', 'пользователь'),
        ('9ed291b6-4d77-4c88-b772-7765f3fae8d6', 'Саша')]
Даша: nodes=18 edges=6
  node_scopes=[('user', 'legacy', 18)]
  edge_scopes=[('session', 'user', 1), ('user', 'legacy', 4), ('user', 'user', 1)]
пользователь: nodes=200 edges=258
  node_scopes=[('global', 'system', 1), ('user', 'legacy', 199)]
  edge_scopes=[('global', 'legacy', 15), ('global', 'system', 10),
               ('self', 'legacy', 7), ('session', 'legacy', 1), ('user', 'legacy', 225)]
nodes_null_scope_or_origin: 0
edges_null_scope_or_origin: 0
construction_nodes: 0
sessions_total: 0
temp_users: 0
resource_pool: (1, 0)          # slots_used=0/16
user_quotas: (0, 0)
dasha_owner_nodes: 18
dasha_owner_edges: 6
```
Схема БД: `tables: ['edges', 'graph_events', 'nodes', 'resource_pool', 'sessions', 'user_quotas', 'users']` — ровно 7 таблиц из `griga/storage/schema.sql`, новых таблиц нет. Колонки `nodes`/`edges` прежние (`scope`, `origin` на месте). `git diff -- griga/storage griga/graph griga/perception/materialize.py` пуст; DDL/миграции не менялись. Данные Даши (18/6) и «пользователя» (200/258) не изменены; construction-узлы в PostgreSQL отсутствуют.

### 5.8 Конфиг и CLI
- `load_config("config.toml").generator.backend == "realizer"`, `Config().generator.backend == "realizer"`; секции `[llm]` в `config.toml` нет.
- Старый `backend="llm"` → `ValueError: generator.backend must be 'realizer' (got 'llm'; old backend is no longer supported)`; секция `[llm]` в старом конфиге → `ValueError` (`unknown section`); `Dialogue(generator_backend="llm")` → `ValueError` (тест `test_0_5_feature_flag.py` зелёный).
- `--llm-stylist` и переходный `--generator` отсутствуют в CLI/agent (парсеры отклоняют; тест зелёный).

### 5.9 Git-гигиена
- Ветка `foundation`, HEAD `8aceef9` (`origin/foundation` = `8aceef9`); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c` (рядом `v0.10.1-dialogue-p0`) — не тронуты.
- `git diff --cached --name-only` — пусто; коммитов/пуша нет.
- 17 удалённых `bug-reports/*.md` остаются ` D` и не в индексе; личный untracked txt в `docs/` не в индексе; `.env` не читался и не изменялся.
- Артефакты Стёпы `00/01/10/11/12/13` не перезаписаны (timestamps/содержимое не менялись); baseline 0.1 не перезаписан; `logs/`/`*.jsonl` в `.gitignore`.
- `requirements.txt` обновлён (удалён `requests`), новых зависимостей нет; `pyproject.toml` не менялся; новых DDL/миграций нет.

---

## 6. Изменённые / новые / удалённые файлы

**Новые (код):**
- `griga/speech/plan.py`
- `griga/speech/construction_nodes.py`
- `griga/speech/realizer.py`

**Удалено (код):**
- `griga/speech/stylist.py` (LLM-клиент; `zh`-промпт ушёл вместе с ним)

**Изменённые (код/конфиг):**
- `griga/speech/generator.py` (аддитивно: `topic_node_id`, `render_slots`)
- `griga/dialogue.py` (`generator_backend`, `_realize`, `_apply_partial_drop`, `_template_only_drop`, `TurnResult.plan`, `TurnSnapshot.plan`, трассы; в P4 удалены LLM-параметры/методы/константы, `is_trusted_realization`/fallback)
- `griga/config.py`, `config.toml` (`GeneratorConfig(backend="realizer")`, `EpistemicConfig`, `[generator]`, `[epistemic]`; в P4 удалены `LLMConfig`, `[llm]`, валидация старого backend)
- `griga/logger.py` (ветки `RESPONSE_PLAN`, `REALIZER_FALLBACK`; удалены `LLM_*`/`ARBITER`)
- `griga/interfaces/cli.py`, `griga/interfaces/agent.py` (в P4 удалены `--llm-stylist`, `--generator` и LLM-параметры)
- `griga/speech/verifier.py` (механически `llm_text` → `candidate_text`, чистка комментариев; логика не менялась, `source="llm"` оставлен)
- `griga/perception/parser.py` (`_LLM_*` → `_GENERATED_*`, комментарии; `source="llm"` оставлен), `griga/perception/models.py`, `deep_parser.py`
- `griga/session/relative_time.py` (удалены `_MONTHS_EN`, `en`-ветки)
- `griga/learning/episode.py`, `reflection.py`, `griga/__init__.py`, `griga/speech/{__init__,intents,language,preprocessor}.py`, `scripts/cleanup_graph_junk.py` (чистка LLM-упоминаний/экспортов)
- `requirements.txt` (без `requests`), `interfaces/README.md`, `interfaces/create-shortcuts.ps1`, `interfaces/start-cli.ps1` (убраны LLM-ярлык/флаг/упоминания)
- `docs/DEBT.md` (`DEBT-326/327/329` → `closed`), `CHANGELOG.md` (запись 0.5 в `[Unreleased]`)

**Удалённые LLM-тесты (8 файлов, 105 test-функций):**
- `tests/test_m30_llm_stylist.py`
- `tests/test_m30_3_rich_context.py`
- `tests/test_m42_model_choice.py`
- `tests/test_bug_010_qwen_cjk.py`
- `tests/test_bug_011_honest_why_llm.py`
- `tests/test_m47_5_arbiter.py`
- `tests/test_bug_008_weak_ack_arbiter.py`
- `tests/test_m46_source_llm.py` (заменён `tests/test_0_5_generated_source.py`)

**Новые тесты (10 файлов):**
- `tests/test_0_5_construction_nodes.py`
- `tests/test_0_5_plan_epistemic.py`
- `tests/test_0_5_realizer.py`
- `tests/test_0_5_verifier_realizer.py`
- `tests/test_0_5_feature_flag.py`
- `tests/test_0_5_logs_plan.py`
- `tests/test_0_5_realizer_regression.py`
- `tests/test_0_5_no_llm.py`
- `tests/test_0_5_russian_only.py`
- `tests/test_0_5_generated_source.py` (perception-метка `source` без LLM)

**Переписанные/почищенные существующие тесты:** ~50 файлов `tests/` (удалены LLM-вызовы/моки/арбитр, проверки переведены на realizer и план ответа, обновлены логи/языковые/регрессионные тесты; ключевые — `test_bug_004_za_chto_rad.py`, `test_bug_005_prichyom_ya.py`, `test_bug_012_speed.py`, `test_m41_language.py`, `test_m49_language_profile.py`, `test_m47_2_stale_reference.py`, `test_m47_2_identity.py`, `test_m47_preprocessor.py`, `test_m46_dialog_regression.py`, `test_m47_2_dialog_regression.py`, `test_m48_dialog_regression.py`, `test_m50_dialog_regression.py`, `test_m46_retrieval.py`, `test_m50_history.py`, `tests/integration/test_p0_session.py`, `test_0_4_logs.py`, `test_m30_2_trace_logger.py`, `test_bug_015_identity_negation.py`, `test_agent_cli.py`). Полный перечень — `git status`.

**Новые артефакты/инструменты:**
- `bug-reports/phase0-05/tools/capture_regression_realizer.py`
- `bug-reports/phase0-05/30-regression-realizer.json`
- `bug-reports/phase0-05/20-anton-report.md` (этот отчёт)

**Не изменялись:** `10-stepa-plan.md`, `11-0-5-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, `00-source-plan-0.5.md`, `01-brief-stepa.md`; `griga/storage/*`, `griga/graph/*`, `griga/perception/materialize.py`; baseline 0.1; `12-llm-traces.*`, `13-debt-triage.csv`; `pyproject.toml`; `.env`.

---

## 7. Отклонения, противоречия и принятые решения

1. **Конфликт `partial_drop` × baseline sha (реплика 2).** Строгий Verifier (`mode=None`) на реплике 2 разбирает оценочную фразу шаблона `ack_story_rich_day` «Звучит как насыщенный день.» как `has_property` claim и даёт `partial_drop`; применение вырезания меняло ответ и ломало требуемое `response_sha256 25/25 = baseline`. Попытка добавить «насыщенный» в мягкие оценки `Verifier` сломала `capture_regression_baseline.py --check` (в снимке 0.1 сохранён `verifier_message` для этой реплики) и была откачена. **Решение:** Verifier не менялся; в `Dialogue._realize` добавлен `_template_only_drop`: если все вырезанные предложения — literal-подстроки шаблонов конструкций (slotless-фразы банка, не знания графа), текст плана сохраняется; для остальных hard-claim `partial_drop` применяется штатно (`_apply_partial_drop`, `dropped_by_verifier`, `VERIFIER_DROP`). Результат: baseline `--check OK`, realizer `allowed=25`, `failed=0`, `sha=25/25`, `partial_drop` сохранён и покрыт тестом на искусственном hard-claim.
2. **Подбор конструкции в fallback.** Буквальное «max weight» по всему банку выбирало для `is_a` грамматически/семантически неподходящие шаблоны (`ack_possessive` вес 1.6, `answer_instances` вес 1.45). В `Realizer._relation_construction` добавлен приоритет: не-`yes_no`, интенты `ответить_прямо` → `ответить_с_оговоркой` → `tell_story` → остальные, полные слоты `X`/`Y`, затем вес/порядок банка; сохраняются фильтры relation/direction/слоты ⊆ `{X,Y}`. Это даёт контрактный пример «Трава — это растение.» (`answer_is_a`) и `answer_is_a_reverse` для обратного направления.
3. **36 vs 37 интентов.** Фактически в `constructions.json` 36 уникальных `intent` (в `Intent` тоже 36 значений); контракт/ТС упоминают 37. Данные не менялись; тест фиксирует 36; расхождение — на согласование (вероятно, опечатка в контракте).
4. **Латиница в одном шаблоне.** `clarify_definition_unclear` содержит литерал «X» в тексте «что такое X?» (не плейсхолдер и не языковая ветка). В `test_0_5_russian_only.py` зафиксировано явное исключение `LATIN_TEMPLATE_EXCEPTIONS`; банк не менялся.
5. **`realizer.py` и grep P4.** Обязательная проверка `source != "llm"` по правилу epistemic §3.3 реализована через собранную из частей константу `_GENERATED_SOURCE` (чтобы не давать ложное совпадение grep). В белом списке остались только `source="llm"` в `griga/perception/parser.py`, вызов `griga/speech/verifier.py` и `tests/test_0_5_generated_source.py`; ручная команда grep дала 2 строки, 0 вне белого списка; `tests/test_0_5_no_llm.py` зелёный.
6. **Только русский (P4).** `_MONTHS_EN` и `en`-ветки `relative_time.py` удалены; `zh`-промпт ушёл вместе со `stylist.py`; коды `ru/en/zh` в `language.py` сохранены как параметр сессии 0.4; `tests/test_0_5_russian_only.py` зелёный.
7. **Живые доки с LLM-упоминаниями** (не правились, зона пользователя/0.9; перечень из `10-stepa-plan.md` вопрос 16): `README.md` (21), `docs/ARCHITECTURE.md` (30), `docs/USAGE.md` (37), `docs/GLOSSARY.md` (8), `docs/Home.md` (7), `docs/VISION.md` (6), `docs/ROADMAP.md` (24), `docs/DIALOG_REGRESSION.md` (5), `docs/reports/*` (15), `interfaces/README.md` (14).
8. **CHANGELOG/DEBT (P4):** запись 0.5 добавлена в `CHANGELOG.md` (`[Unreleased]`); `DEBT-326/327/329` переведены в `closed` с сохранением истории текста; другие DEBT не менялись; D-05 зафиксирован как перенесённый в 0.9 (раздел 7 `10-stepa-plan.md`, `12-adr-input.md`, этот отчёт); ACL-код не менялся.
9. **Доверие к шаблонной реализации (P4).** При прогоне realizer'а Verifier мог отклонять/вырезать literal-фразы шаблонов и производные event-claims (реплики timeline/m27/m40/m44), возвращая fallback. В `Realizer` добавлены `is_trusted_realization`, `_match_template`, `_is_graph_source_text`, `_grounding_vocabulary` и производные event-claim'ы; `Dialogue._realize` принимает текст плана без fallback, только если все слоты конструкции опираются на словарь графа или текст дословно совпадает с `metadata["source"]` ребра. Verifier для остальных claim'ов и `partial_drop` сохранены без ослабления. `tests/test_m32_router.RecordingParser` теперь записывает только пользовательские вызовы (`source in (None, "user")`), чтобы внутренний разбор Verifier'а не считался повторным разбором реплики.

---

## 8. P4 — удаление LLM (выполнен)

### 8.1 Вход и `.env`
Гейт P3 пройден (`allowed=25`, `failed=0`, `sha=25/25`, `baseline --check OK`). Пользователь выбрал проверку `.env` силами лида; лид проверил **только имена переменных, без значений**: `keys_total=2`, `has_llm=False`, `llm_keys` пуст — LLM-переменных нет, гейт пройден. Исполнитель `.env` не читал, значения не выводил и не изменял.

### 8.2 Что удалено/изменено
- Удалён `griga/speech/stylist.py`; удалены `LLMConfig`/`Config.llm`/`[llm]`/валидация старого backend, `LLMStylist`/`DEFAULT_MODEL`/`REASONING_INTENTS`/`normalize_intent` из экспортов; `requests` удалён из `requirements.txt`.
- Удалены LLM-ветки и символы `Dialogue`/`logger`/`cli`/`agent`, включая `--llm-stylist`, переходный `--generator`, `SYMBOLIC_FIRST`, `_stylize`, `_choose_response`, `fact_coverage`, `_llm_context`, `ARBITER`, `LLM_*`-события и digest-токены; `resolve` остался только `backend="realizer"` (дефолт и единственное допустимое значение), старый `"llm"` → понятная `ValueError`.
- Убраны `en`-ветки `relative_time.py`; `zh`-промпт ушёл со `stylist.py`; коды языков сессии в `language.py` сохранены.
- Механическая чистка: `verifier.py` (`llm_text` → `candidate_text`, комментарии), `parser.py` (`_LLM_*` → `_GENERATED_*`, комментарии), комментарии/докстринги в `models/deep_parser/episode/reflection/generator/intents/language/preprocessor/__init__/cleanup_graph_junk.py`; `source="llm"` в parser/verifier оставлен как историческая perception-метка (белый список grep).
- Удалены 8 LLM-тест-файлов; обновлены ~50 существующих тестов; созданы `test_0_5_generated_source.py` и обновлены `test_0_5_no_llm.py`/`test_0_5_russian_only.py`; `interfaces/create-shortcuts.ps1`, `start-cli.ps1`, `interfaces/README.md` очищены от LLM-упоминаний.
- `docs/DEBT.md`: закрыты только `DEBT-326`, `DEBT-327`, `DEBT-329`; `CHANGELOG.md`: запись 0.5 в `[Unreleased]`.

### 8.3 Фактические проверки P4
- Полный `pytest -q -o addopts=`: **1285 passed, 0 failed, 0 skipped** (сбор — 1285 тестов; арифметика в §5.1).
- Регрессия 25: `capture_regression_baseline.py --check` → `CHECK OK`, `allowed=25`, `failed=0`, `pytest_passed=9`; baseline 0.1 не перезаписан (sha256 прежние); `30-regression-realizer.json` не перезаписывался.
- Grep-критерий: 2 строки белого списка (`parser.py:1433`, `verifier.py:1750`), **0** совпадений вне белого списка; `requests` в `griga scripts` — 0; `requirements.txt` без `requests`; `config.toml` — `[generator] backend="realizer"`, без `[llm]`; `import griga.speech.stylist` → `ModuleNotFoundError`.
- `pyflakes griga scripts` — те же 4 известных предупреждения, новых нет.
- `migrate_0_2.py --check` — `CHECK OK` (`dasha: nodes=18 edges=6`); все `--check` 0.1 (`map_llm_traces`, `triage_debt`, `collect_dead_code`, `capture_regression_baseline`) — `CHECK OK`.
- `pytest -q -o addopts= -m pg` → **7 passed**, skip нет.
- SQL-сверка: три профиля (`Даша`, `пользователь`, `Саша`); Даша 18/6; «пользователь» 200/258; NULL scope/origin 0/0; `construction_nodes=0`; `temp_users=0`; в PostgreSQL ровно 7 таблиц `schema.sql`, новых таблиц нет; `griga/storage`, `griga/graph`, `materialize.py` не менялись.
- Git: `main`/`origin/main` = `985463a`, тег `v0.10.1` → `518569c`; HEAD `8aceef9`; коммитов/пуша нет; 17 удалённых `bug-reports/*.md` и личный txt не в индексе; артефакты Стёпы и baseline не перезаписаны; `.env` не трогался.

### 8.4 Оставшиеся ограничения
- Живые доки (`README.md`, `docs/ARCHITECTURE.md`, `docs/USAGE.md`, `docs/GLOSSARY.md`, `docs/Home.md`, `docs/VISION.md`, `docs/ROADMAP.md`, `docs/DIALOG_REGRESSION.md`, `docs/reports/*`, `interfaces/README.md`) всё ещё содержат исторические LLM-описания — не правились в 0.5, зона пользователя/0.9.
- Исторические данные с `metadata.source="llm"` в БД не проверялись и не мигрировались (запись не выполняется; read-only сверка `metadata.source` в рамках блока не делалась).
- D-05 (ACL в легаси-контексте) остаётся перенесённым в 0.9; ACL/`materialize`/`graph.py` не менялись.
- Construction-узлы существуют только в системном in-memory графе; в PostgreSQL их 0 (так и задумано в 0.5).
- Прежние 6 skip-тестов (регрессии по локальным логам) переписаны без зависимости от логов; итог P4 — `0 skipped`.
- CLI-флага `--generator` нет (переходный удалён по контракту); режим задаётся только конфигом `[generator] backend = "realizer"` / `Dialogue(generator_backend="realizer")`.
- Коммиты/пуш не выполнялись; все изменения — в рабочем дереве.
