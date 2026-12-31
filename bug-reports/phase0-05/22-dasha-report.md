# 22-dasha-report.md — Отчёт Даши о приёмке блока 0.5 «Генератор без LLM»

- **Дата:** 31.12.2026.
- **Ветка:** `foundation`, HEAD `8aceef91380c59c4a4925eaa5723b82755712cde`; `main`/`origin/main` = `985463ae54930f37b4c214bc2c44ab7726e57c85`; тег `v0.10.1` (аннотированный объект `ee36c65e02c1c9b4f4dd9105f2dc4621468389c6`) → коммит `518569cc948eecb2db712810f4904e64ea9c5aee` — не тронуты.
- **Среда:** Windows, PowerShell `-Encoding utf8`, `.\.venv\Scripts\python.exe`, запуск из корня `H:\GRISHA\griga-v01`.
- **Область:** ТС-01…ТС-12 (`13-dasha-requirements.md`); формальные сценарии — `21-dasha-scenarios.md`.
- **Ограничения соблюдены:** `griga/`, `tests/`, `scripts/`, `docs/`, `config.toml`, `requirements.txt` не правились; коммитов/тегов/веток нет; ничего не застейджено; 17 удалённых `bug-reports/*.md` остаются ` D` в рабочем дереве (не в индексе); личный untracked txt в `docs/` не индексирован; `.env` не открывался и не цитировался (загружался только штатный `load_dotenv` внутри кода/скриптов для DSN); сырые личные тексты из `logs/` в отчёт не копировались (только пути, схема, счётчики/хэши).
- **Живая консоль Даши:** на момент проверки запущенной консоли/процесса `python -m griga chat` не обнаружено (`Get-CimInstance Win32_Process` по `python` — пусто; среди окон приложений консоли Гриши нет). Зафиксировано и выполнено через безопасный запуск `chat --user "Даша"` с подачей `/status`, `/history`, `/exit` (ходов 0; см. §2). Созданные им строка сессии `cli/closed` и строка `user_quotas` удалены; граф Даши не изменился (18/6).
- **Запись/сессии:** все проверки записи — на `MemoryStorage` (pytest/скрипты) и временном пользователе Postgres `tmp05_dasha_5ae57e26` (`id=b0c85f24-90ae-46ce-a5e9-cc1840ff690c`) с полной очисткой (пользователь, его узлы/квоты, его сессии удалены). В профиле Даши — только `/status`/`/history`/`/exit` без ходов.

## 1. Итоговая таблица

| ТС | PASS/FAIL | Факт | Доказательство (команда/вывод/файл/строка) |
|---|---|---|---|
| ТС-01 construction-узлы и изоляция | **PASS** (оговорка: фактически 36 интентов, не 37 — расхождение ТС/банка, `20` §7.3) | `load_construction_graph()`: **175** узлов `NodeType.CONSTRUCTION`, 175 уникальных имён, `owner_id=None`, `scope=global`, `origin=system`, все ключи metadata; уникальных `intent` — **36** (в банке/`Intent` 36; ТС/контракт упоминают 37, данные не менялись); `load_constructions_from_graph(load_construction_graph()) == load_constructions()` → True; `sync_construction_nodes`: `created=175,total=175` → `created=0,updated=0,unchanged=175`; битые узлы/JSON → `ValueError`; изоляция: после `Dialogue.turn("привет")` в пользовательском `MemoryStorage`-графе construction-узлов **0**; в PostgreSQL `construction_nodes=0`; Даша/пользователь не изменились | `pytest tests/test_0_5_construction_nodes.py -q -o addopts=` → `7 passed`; фрагмент metadata `greet_hello`; SQL `construction_nodes_all/dasha/user = 0`; `griga/graph/node.py:17` — `CONSTRUCTION = "construction"` (§3.1) |
| ТС-02 Realizer v0 / план / слоты / без LLM | **PASS** | `PLAN_SCHEMA="griga.response_plan.v1"`, `EpistemicStatus` (`know/suppose/unknown`), `PlanClaim`/`ResponsePlan` (поля/свойства/frozen/`allowed_statements()` без unknown/—/dropped/`to_log_payload(include_text=False)`); `Realizer.realize` на `MemoryStorage`: `backend="realizer"`, `intent`/`construction_id` совпадают с `Generator`, текст **равен** legacy `Generator`; claim «трава is_a растение» с `source_edge_id` (ребро есть в графе), `source_node_ids` ⊆ графа, `epistemic` по ребру, `in_text=True`; `effort=1`; `realizer.py` без LLM/`requests`/шаблонов из банка/«Я запутался» | `pytest tests/test_0_5_plan_epistemic.py tests/test_0_5_realizer.py -q -o addopts=` → `28 passed`; фрагмент `ResponsePlan` (§3.2); `legacy Generator text equal: True`; сканер в `test_realizer_source_has_no_template_strings` зелёный |
| ТС-03 Fallback | **PASS** | forward `трава is_a растение` → `fallback="node_template"`, `construction_id="answer_is_a"`, текст «Трава — это растение.», claim `know`/`source_edge_id`; reverse → `answer_is_a_reverse`; нет ребра → `unknown_topic` («Я пока не знаю, что такое bioshock. Расскажешь?») / `unknown_generic` («Я пока не понял, о чём ты. Расскажешь подробнее?»), `fallback="unknown"`, claim `unknown`/`relation="—"`/`label="незнание"`; weak/retracted/self отфильтрованы, не-azbuka предпочтительнее azbuka; пустой банк → `ValueError`; хардкод-строк в `realizer.py` нет | `pytest tests/test_0_5_realizer.py -k fallback -q -o addopts=` → `5 passed, 6 deselected`; фрагменты планов (§3.3); `test_empty_bank_raises_value_error`, `test_realizer_source_has_no_template_strings` зелёные |
| ТС-04 Epistemic status / пороги / приватность | **PASS** | Таблица `epistemic_for` 9/9: `confirmed→know`, `system→know`, `promoted→know`, `asserted+user+0.8→know`, `0.5→suppose`, `0.2→unknown`, `inferred→suppose`, `source="llm"→suppose`, нет ребра→`unknown`; `[epistemic]` 0.7/0.3, старый конфиг → дефолты, `suppose>know`/вне [0,1] → `ValueError`, `EpistemicConfig(0.9,0.4)` меняет статус (0.8→suppose, 0.35→unknown); `turn.plan.claims`/`epistemic_counts` согласованы; `unknown`/`—`/dropped не в `allowed_statements()`; `RESPONSE_PLAN(include_text=false)` — только счётчики/коды, сырых имён/лемм/текста нет; `include_text=true` — полный план; логи не пишут в граф | `pytest tests/test_0_5_plan_epistemic.py tests/test_0_5_logs_plan.py -q -o addopts=` → `22 passed`; вывод таблицы/порогов/фрагмента `RESPONSE_PLAN` (§3.4); `raw names in jsonl: False False` |
| ТС-05 Verifier проверяет realizer; `partial_drop` | **PASS** | Spy: `verify(plan.text, allowed_facts=plan.allowed_statements(), intent=plan.intent, mode=None)`; `allowed=True`, `plan.text == verification.text == turn.response`; language-отказ → `allowed=False reason="language"`, safety-отказ → `reason="safety"` → fallback из банка (`unknown_generic`), `REALIZER_FALLBACK reason="verifier_reject"`; `partial_drop`: `allowed=True, partial=True, reason="partial_drop"`, текст «Трава — это растение.», `dropped_sentences=["Луна — это сыр."]`, claim вырезанного `dropped_by_verifier=True/in_text=False`, уцелевший `in_text=True`, `VERIFIER_DROP` в логе; пусто после drop → fallback; `VerificationResult` поля не изменились; `SOFT_MODES` — только прямой API, в потоке `mode=None`; старые verifier-тесты зелёные | `pytest tests/test_0_5_verifier_realizer.py tests/test_m45_verifier.py tests/test_m47_4_claim_verifier.py tests/test_m40_verifier_v2.py tests/test_m44_count.py -q -o addopts=` → `44 passed`; фрагменты `Verifier.verify`/`VerificationResult`/`partial_drop` (§3.5) |
| ТС-06 Feature-flag / `Dialogue.turn` / легаси / CLI | **PASS** | P4-финал: `load_config("config.toml").generator.backend == "realizer"`, `Config().generator.backend == "realizer"`; старый конфиг → `realizer`; `"llm"` → `ValueError("generator.backend must be 'realizer' (got 'llm'; old backend is no longer supported)")`; `[llm]` → `ValueError("config: unknown section [llm]")`; `Dialogue(generator_backend="llm")` → `ValueError`; `Dialogue.turn` сигнатура `(self, text: 'str') -> 'TurnResult'`; поля `TurnResult` + `plan` дефолт `None`; ingest `plan is None`; легаси `Dialogue(graph, cfg)` → `Channel.TEST`, `SessionBudget(0,0,0.0,0.0)`, `last_activity_at=None`; `realizer/verifier` созданы, удалённых LLM-атрибутов нет; живой CLI на временном пользователе: `--text "привет"` → `rc=0`, «Гриша: Привет! Я Гриша. Что расскажешь?», строки состояния `[ход` нет (печатаются пути логов); интерактив `/status`/`/history`/`/exit` → `rc=0`, `ходов в сессии: 0`, слоты `1/4` → после выхода `0`; `--resume` без открытой → `rc=2`; `--session` с неизвестным id → `rc=2`; `--llm-stylist`/`--generator` отклоняются парсерами | `pytest tests/test_0_5_feature_flag.py tests/test_0_4_cli_dialog.py tests/test_cli.py tests/test_agent_cli.py -q -o addopts=` → `41 passed`; фрагменты сигнатуры/легаси/ValueError (§3.6); живой CLI (§3.6) |
| ТС-07 Регрессия 25 / baseline / гейт P3 | **PASS** | `test_0_5_realizer_regression.py` + `test_m45_dialog_regression.py` → `12 passed`; 25/25 `allowed=True`, `failed=0`, `response_sha256` 25/25 = baseline, `construction_id != "fallback"`, `turn.plan` realizer/schema/claims/epistemic; `30-regression-realizer.json`: `turns=25, allowed=25, failed=0, sha_match=25, fallback_count=0`, `baseline.rewritten=false`; baseline 0.1 не перезаписан: sha256 `14-regression-baseline.json` = `2a0e43ea…`, `.md` = `aae9b2bc…` до/после; `capture_regression_baseline.py --check` → `CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; гейт P3 зафиксирован в `20` §4/§5.2 и здесь (ТС-07 PASS) | `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=` → `12 passed`; вывод `--check` (§3.7); sha256 baseline до/после; фрагмент `30-regression-realizer.json` |
| ТС-08 Удаление LLM | **PASS** | `griga/speech/stylist.py` отсутствует (Test-Path False); `import griga.speech.stylist` → `ModuleNotFoundError`; в `speech/__init__.py` нет `LLMStylist/DEFAULT_MODEL/REASONING_INTENTS/normalize_intent` (экспортируются `Realizer/ResponsePlan/EpistemicStatus` и др.); `dialogue.py` — 0 вхождений всех перечисленных имён; `config.py`/`config.toml` — нет `LLMConfig`/`[llm]`, `backend="realizer"`; `requirements.txt` — `requests` удалён; `git grep "requests" -- griga scripts` → 0 (exit 1); `cli.py`/`agent.py`/`--help` без `--llm-stylist`/`--generator`/LLM; `interfaces/**` — 0 LLM-упоминаний; `logger.py` — 0 вхождений `LLM_*`/`ARBITER`, есть `RESPONSE_PLAN/REALIZER_FALLBACK/VERIFIER_RESULT/VERIFIER_DROP`; новый JSONL-прогон на `MemoryStorage`: события `USER_INPUT…FINAL_RESPONSE, VERIFIER_RESULT, RESPONSE_PLAN`, `has LLM_/ARBITER: False`, schema v1; grep-критерий — 2 строки белого списка (`parser.py:1433`, `verifier.py:1750`), 0 вне; `test_0_5_no_llm.py` зелёный; `docs/DEBT.md` — только 3 строки `DEBT-326/327/329` → `closed` с причинами; `CHANGELOG.md` — запись 0.5 в `[Unreleased]`; `docs/adr/*`, `12-llm-traces.*`, живые доки — без изменений; `docs/adr/0052*` отсутствует; `.env`-отметка лида в `20` (`keys_total=2`, `has_llm=False`, `llm_keys` пуст) | Grep-вывод (§3.8); `pytest tests/test_0_5_no_llm.py` (в составе 24 passed); счётчики имён/логов (§3.8); `git diff -- docs/DEBT.md` (3 строки); `git diff --stat` исторических/живых доков пуст |
| ТС-09 Только русский MVP | **PASS** | `relative_time.py`: `_MONTHS_EN` — False, `lang == "en"` — False; `format_moment` → «26 декабря, суббота, 21:00» (в т.ч. с `language="en"` — тот же русский); `resolve_relative("вчера")` → `2026-12-26`; банк: 175 шаблонов, CJK — 0, латинский шаблон — только `clarify_definition_unclear` (литерал `X`, зафиксировано в `test_0_5_russian_only.py`/`20` §7.4); `realizer.py`/`construction_nodes.py` без `"en"`/`"zh"`-веток; `SUPPORTED_LANGUAGES == ("ru","en","zh")` сохранён; `m41_language`/`m49_language_profile` зелёные; `data/`/Phase 2 не изменены (`git diff --stat -- data` пуст); тесты 0.5 russian_only/relative_time зелёные | `pytest tests/test_0_5_russian_only.py tests/test_0_4_relative_time.py` (в составе общего прогона `24 passed`: no_llm 6 + russian_only 5 + relative_time 13); `pytest tests/test_m41_language.py tests/test_m49_language_profile.py tests/test_0_3_no_direct.py` → `43 passed`; фрагменты (§3.9) |
| ТС-10 Тесты / полный pytest / `[pg]` / pyflakes / migrate / арифметика | **FAIL** (частично: п.3 — `0 skipped` вместо требуемых `6 skipped`; остальные пункты PASS; дефект DEF-05-01) | Новые 10 файлов `test_0_5_*` существуют и зелёные (9 обязательных + `test_0_5_generated_source.py`); 8 LLM-файлов удалены (105 test-функций / 125 собранных кейсов), переписанные тесты без LLM-ожиданий, ядро не ослаблено; **полный pytest:** `1285 passed, 11184 warnings in 100.75s`, `0 failed`, **`0 skipped`** (в 13/12/10/DoD ожидается `6 skipped`; в 20 §5.1 тоже `0 skipped`); арифметика проверена (§4): `1353 − 125 − 46 + 21 + 83 − 1 = 1285`; `[pg]`: `7 passed, 1278 deselected in 1.05s` (skip нет); `pyflakes griga scripts` — только 4 известных предупреждения; `migrate_0_2.py --check` → `{"ok": true, "violations": [], "info": {… "dasha": {"nodes": 18, "edges": 6}}}` + `CHECK OK`; все `--check` 0.1 → `CHECK OK`; `test_0_3_no_direct.py` зелёный | Полный pytest (§3.10); `pytest -m pg` (§3.10); pyflakes (§3.10); migrate/`--check` (§3.10); анализ арифметики и 6 skip (§4) |
| ТС-11 Документы / ADR-вход / D-05 / `.env` / DEBT / CHANGELOG | **PASS** (оговорка: `99-final-report.md` отсутствует — создаётся архитектором после `21`/`22`, `10` §1) | В `bug-reports/phase0-05/`: `00/01/02/03/10/11/12/13/20/21/22` + `30-regression-realizer.json` + `tools/`; `99-final-report.md` ещё нет (зона архитектора); `00/01/10/11/12/13` не перезаписаны (timestamps/содержимое неизменны); `12-adr-input.md` — контекст, решения 1–10, таблица, альтернативы, последствия, каркас, рекомендация «ADR пишет пользователь»; `docs/adr/0052*` нет; D-05→0.9 — `10` §7, `12` §2/§5, `20`; `docs/DEBT.md` без строки D-05 (по `10` §18: если строки нет — не добавлять, фиксировать в ADR-входе); ACL/`materialize`/`graph.py` без изменений; `.env`-отметка лида в `20` §5/§8.1 (только имена, `keys_total=2`, `has_llm=False`, `llm_keys` пуст); `.env.example` не изменён; CHANGELOG 0.5; DEBT-326/327/329 closed; живые доки не изменены | Листинг `bug-reports/phase0-05/`; фрагменты `12`/`20` (§3.11); `git diff --stat` ACL/`materialize`/`graph.py`/живых доков/истории — пусто; `docs/adr` последний — `0051-reflection-v0.md` |
| ТС-12 Git-гигиена и неизменность графов | **PASS** | SQL до/после идентична: Даша **18/6** (`node_layers [('user','legacy',18)]`; `edge_layers [('session','user',1),('user','legacy',4),('user','user',1)]` — 5 user/1 session, 4 legacy/2 user), «пользователь» **200/258** (`node_layers [('global','system',1),('user','legacy',199)]`; `edge_layers [('global','legacy',15),('global','system',10),('self','legacy',7),('session','legacy',1),('user','legacy',225)]`), NULL `scope`/`origin` 0/0, `users=3` (`пользователь`, `Саша`, `Даша`), `sessions_total=0`, `temp_users=0`, пул `slots_used=0/16`, `construction_nodes=0`, `owner_id=Даша` узлы 18/рёбра 6; baseline sha256 до/после совпадают, `git diff` baseline пуст; git: ветка `foundation`, HEAD `8aceef9`, `main`/`origin/main` `985463a`, тег `v0.10.1` → `518569c`, `--cached` пуст, 17 удалённых `bug-reports/*.md` — ` D` не в индексе, личный txt не в индексе, `.env` не в индексе/не читался, `logs/` и `*.jsonl` в `.gitignore` (`git status -- logs` пуст), `requirements.txt` — только удаление `requests`, `pyproject.toml` без изменений; временный пользователь/его сессии и сессия/квота Даши удалены | SQL-вывод до/после (§3.12); sha256 baseline до/после; git-вывод (§3.12) |

**Итог:** PASS — ТС-01…ТС-09, ТС-11, ТС-12 (11 из 12); **FAIL — ТС-10** (частично: несоответствие `0 skipped` ожиданию `6 skipped` в п.3; см. §4 и дефект DEF-05-01). Дефектов кода, ломающих функциональность 0.5, не выявлено; DEF-05-01 — расхождение требований/ожиданий по skip-тестам, требует решения архитектора/лида (Даша не исправляла).

## 2. Живая консоль Даши и ограничения

1. **Запущенной консоли Даши нет.** `Get-CimInstance Win32_Process | Where Name -match 'python'` — пусто; среди окон приложений (`Get-Process` с непустым `MainWindowTitle`) консоли Гриши нет (браузер, MultiTool, PyCharm, RustDesk, Steam, Word). Консоль считается недоступной/не запущенной; это зафиксировано.
2. **Безопасный прогон в профиле Даши.** Выполнен `"/status\n/history\n/exit" | python -m griga chat --user "Даша"` (ходов 0): `rc=0`; баннер «Пользователь: Даша», `Язык: ru`, `Сессия: 02cb6c5237994000929c4a27576ca7b8`, `Слоты: 1/4`; `/status` — `канал: cli`, `статус: open`, `ходов в сессии: 0`, `бюджет: слоты лимит 4, использовано 1, свободно 3`, `последнее намерение: —`, `активные: —`, `фон: выкл (Phase 1/3)`; `/history` → «История диалога пуста.»; `/exit` → «Гриша: До встречи.». Логи прогона — `logs/session_2026-12-31_19-34-48.txt`/`.jsonl` (gitignore; содержимое не копировалось).
3. **Очистка.** После прогона удалены созданные им строка сессии (`cli/closed`) и строка `user_quotas` Даши; `sessions_total=0`, `user_quotas` пуст, пул `0/16`, граф Даши `18/6`.
4. **Временный пользователь.** `tmp05_dasha_5ae57e26` создан для живых CLI-проверок (`--text`, интерактив, `--resume`, `--session`), затем удалён; его 2 сессии (`cli/closed`) и квота удалены; `temp_users=0`, `sessions_total=0`, пул `0/16`.
5. **Служебное замечание по моему прогону:** первый запуск трёх CLI-проверок на временном пользователе был параллельным и дал наложение слотов (`Слоты: 2/4`) и подхват чужой открытой сессии в `--resume`. Сессии/квоты временного пользователя сброшены, проверки повторены последовательно (чистые результаты в §3.6). К коду 0.5 отношения не имеет.
6. **След в `graph_events`:** `graph_events_total` 2944 → 2950 (+6) — audit-события тестового хода «привет» временного пользователя (его узлы удалены каскадом, `nodes_total=999`/`edges_total=1093` до/после совпадают). Графы Даши/«пользователь» не затронуты.
7. **`--text` и строки логов:** при файловом логировании `chat --text` печатает две строки путей (`Трассировка: …`, `JSONL: …`) перед `Гриша: …`; строки состояния `[ход …]` нет. Тест `test_run_chat_text_has_no_state_line` (MemoryStorage) проверяет `Гриша: …` и отсутствие `[ход`; контракт «`--text` без строки состояния» выполнен.

## 3. Фактические доказательства

### 3.1 ТС-01 — construction-узлы и изоляция

```
pytest tests/test_0_5_construction_nodes.py -q -o addopts=
7 passed, 36 warnings in 3.59s

nodes: 175 unique_names: 175 intents: 36
all construction/global/system/owner_none: True
metadata(greet_hello): {"bank_version": "constructions.v1", "emotion": null,
  "graph_pattern": {"direction": "forward", "relation": null}, "greeting": false,
  "intent": "поздороваться", "label": null, "order": 0, "slots": {},
  "source": "constructions.json", "template": "Привет! Я Гриша. Что расскажешь?",
  "user_only": false, "weight": 1.0, "yes_no": false}
graph == load_constructions(): True
sync1: ConstructionSyncReport(created=175, updated=0, unchanged=0, total=175)
sync2: ConstructionSyncReport(created=0, updated=0, unchanged=175, total=175)
user MemoryStorage construction nodes after turn: 0

SQL: construction_nodes_all: 0 | construction_nodes_dasha: 0 | construction_nodes_user: 0
griga/graph/node.py:17: CONSTRUCTION = "construction"
```

**Расхождение 36 vs 37:** `constructions.json` содержит 175 конструкций и **36** уникальных значений `intent` (в `Intent` также 36); ТС/контракт упоминают 37. Данные банка не менялись; тест `test_load_construction_graph_has_175_nodes` фиксирует фактическое 36; Антон зафиксировал в `20` §1/§7.3 как вероятную опечатку контракта. Все фактические интенты загружены в construction-узлы.

### 3.2 ТС-02 — Realizer v0 / план / слоты

```
pytest tests/test_0_5_plan_epistemic.py tests/test_0_5_realizer.py -q -o addopts=
28 passed, 180 warnings in 3.93s

plan: griga.response_plan.v1 ответить_прямо answer_is_a realizer fallback= None effort= 1 tone= None
plan.text == turn.response: True
legacy Generator text equal: True | intent equal: True | cid equal: True
claims: [('трава', 'is_a', 'растение', 'suppose', 'asserted', 'user', 'global',
          0.55, True, True, True, False)]
epistemic_counts: {'know': 0, 'suppose': 1, 'unknown': 0} in_text_count: 1 dropped_count: 0
allowed_statements: 1
```

Сканер `test_realizer_source_has_no_template_strings`: «Я запутался» и шаблоны из `constructions.json` в исходнике `realizer.py` отсутствуют; `test_0_5_no_llm.py::test_bank_meta_still_uses_realizer_pipeline` проверяет отсутствие LLM-токенов и `requests` в `realizer.py`.

### 3.3 ТС-03 — fallback

```
pytest tests/test_0_5_realizer.py -k fallback -q -o addopts=
5 passed, 6 deselected, 60 warnings in 0.53s

forward: node_template answer_is_a 'Трава — это растение.'
  [('трава', 'is_a', 'растение', 'know', True, True)]
reverse: node_template answer_is_a_reverse 'К категории «растение» относится трава.'
unknown_topic: unknown unknown_topic 'Я пока не знаю, что такое bioshock. Расскажешь?'
  [('bioshock', '—', '', 'unknown', 'незнание')]
unknown_generic: unknown unknown_generic 'Я пока не понял, о чём ты. Расскажешь подробнее?'
  [('', '—', '', 'unknown', 'незнание')]
```

### 3.4 ТС-04 — эпистемика, пороги, приватность

```
pytest tests/test_0_5_plan_epistemic.py tests/test_0_5_logs_plan.py -q -o addopts=
22 passed, 132 warnings in 3.72s

epistemic table:
  status=confirmed origin=user conf=0.5 source=None has_edge=True -> know
  status=asserted origin=system conf=0.5 source=None has_edge=True -> know
  status=asserted origin=promoted conf=0.5 source=None has_edge=True -> know
  status=asserted origin=user conf=0.8 source=None has_edge=True -> know
  status=asserted origin=user conf=0.5 source=None has_edge=True -> suppose
  status=asserted origin=user conf=0.2 source=None has_edge=True -> unknown
  status=asserted origin=inferred conf=0.9 source=None has_edge=True -> suppose
  status=asserted origin=user conf=0.9 source=llm has_edge=True -> suppose
  status=asserted origin=user conf=0.9 source=None has_edge=False -> unknown
custom(0.9/0.4) conf=0.8 -> suppose | conf=0.35 -> unknown
bad thresholds ValueError: epistemic thresholds must satisfy 0 <= suppose_threshold <= know_threshold <= 1
RESPONSE_PLAN(include_text=false): {"schema": "griga.response_plan.v1",
  "intent": {"len": 14, "sha256": "555c8a69…"}, "construction_id": "ack_is_a",
  "backend": "realizer", "fallback": null, "claims_count": 1,
  "epistemic_counts": {"know": 0, "suppose": 1, "unknown": 0},
  "in_text_count": 1, "dropped_count": 0, "tone": null, "effort": 1}
raw names in jsonl: False False
```

### 3.5 ТС-05 — Verifier и `partial_drop`

```
pytest tests/test_0_5_verifier_realizer.py tests/test_m45_verifier.py \
  tests/test_m47_4_claim_verifier.py tests/test_m40_verifier_v2.py tests/test_m44_count.py -q -o addopts=
44 passed, 444 warnings in 7.20s

verify call: mode= None intent= запомнить_факт allowed_n= 1 text==plan.text: True
partial_drop response: 'Трава — это растение.'
plan text: 'Трава — это растение.' dropped_count: 1
claims dropped/in_text: [('трава', False, True), ('луна', True, False)]
VERIFIER_DROP keys: ['claims', 'dropped_sentences', 'text']
  dropped_sentences: ['Луна — это сыр.'] text: Трава — это растение.
language reject: allowed=False reason=language fallback_reason=verifier_reject
  plan_fallback=unknown resp_in_bank='Я пока не понял, о чём ты. Рас…'
safety reject: allowed=False reason=safety fallback_reason=verifier_reject
  plan_fallback=unknown resp_in_bank='Я пока не понял, о чём ты. Рас…'
Verifier.verify signature: (self, candidate_text: 'str',
  allowed_facts: 'Iterable[Statement] | None' = None, *, intent: 'str | None' = None,
  focus: 'str | None' = None, mode: 'str | None' = None,
  stale_facts: 'Iterable[Statement]' = ()) -> 'VerificationResult'
VerificationResult fields: ['allowed', 'reason', 'message', 'violations',
  'claims', 'text', 'dropped_sentences', 'partial']
```

### 3.6 ТС-06 — feature-flag, легаси, живой CLI

```
pytest tests/test_0_5_feature_flag.py tests/test_0_4_cli_dialog.py \
  tests/test_cli.py tests/test_agent_cli.py -q -o addopts=
41 passed, 300 warnings in 5.00s

Dialogue.turn signature: (self, text: 'str') -> 'TurnResult'
TurnResult plan default: None | has fields: True
legacy session_meta: Channel.TEST SessionBudget(slots_limit=0, slots_used=0,
  disk_limit_mb=0.0, disk_used_mb=0.0) None
backend=llm ValueError: generator.backend must be 'realizer' (got 'llm'; old backend is no longer supported)
[llm] ValueError: config: unknown section [llm]
Dialogue(generator_backend='llm') ValueError: generator backend must be 'realizer' (got 'llm')
realizer attrs: realizer!=None True verifier!=None True backend: realizer
```

Живой CLI на временном пользователе `tmp05_dasha_5ae57e26` (последовательно):

```
chat --user tmp --text "привет"
Трассировка: …\logs\session_2026-12-31_19-34-24.txt
JSONL: …\logs\session_2026-12-31_19-34-24.jsonl
Гриша: Привет! Я Гриша. Что расскажешь?
rc_text=0

chat --user tmp  (/status, /history, /exit)
Пользователь: tmp05_dasha_5ae57e26 | Язык: ru | Слоты: 1/4
… канал: cli | статус: open | ходов в сессии: 0 |
  бюджет: слоты лимит 4, использовано 1, свободно 3; диск MB лимит 512.0…
/status: «История диалога пуста.» → rc_interactive=0

chat --user tmp --resume   (открытой сессии нет) → «Нет открытой CLI-сессии для возобновления.» rc=2
chat --user tmp --session 00000000-0000-0000-0000-000000000000
  → «Сессия не найдена или не открыта: …» rc=2
```

Состояние временного пользователя до удаления: `tmp_sessions: [(2, 'cli/closed,cli/closed')]`, `tmp_quota: [(0, 4)]`, пул `0/16`; после удаления пользователя и его сессий: `tmp_users_total: 0`, `sessions_total: 0`, пул `0/16`.

### 3.7 ТС-07 — регрессия 25 и baseline

```
pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=
12 passed, 84 warnings in 5.70s

capture_regression_baseline.py --check
total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0
json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f
exit=0

sha256 до/после (совпали):
2a0e43ea6e83e2bbe6f49b943afb49cc2a94766a4cb379cc50425932b7a31139  14-regression-baseline.json
aae9b2bca2601e984c69d444ad10ae305207469779f3c43aeec7c56256db0ef9  14-regression-baseline.md
ab63e05901437ba714ea7e53c6aa558b9c6e9c1c1340088427fc4a103f735d39  30-regression-realizer.json

30-regression-realizer.json: totals={turns:25, allowed:25, failed:0, sha_match:25,
  fallback_count:0}; baseline.rewritten=false; json_sha256_normalized=09b0c2a9…
```

Гейт P3→P4 зафиксирован в `20-anton-report.md` §4/§5.2 (`allowed=25`, `failed=0`, `sha=25/25`, baseline `--check OK`) и в настоящем отчёте: ТС-07 PASS.

### 3.8 ТС-08 — удаление LLM

```
grep-критерий (git grep -n -I -i -E "llm|stylist|ollama|saiga|qwen|model_router|сайга|ллм|стилист|модельный роутер|языковая модель" -- griga scripts interfaces tests config.toml requirements.txt pyproject.toml):
griga/perception/parser.py:1433:        if source == "llm":
griga/speech/verifier.py:1750:        parsed = self.parser.parse(text, source="llm")
→ 2 строки белого списка, 0 строк вне белого списка

stylist exists: False
requests grep (git grep -n -I -i "requests" -- griga scripts): exit=1 (0 строк)
requirements.txt: diff — удалена строка requests>=2.31.0
python -c "import griga.speech.stylist" → ModuleNotFoundError: No module named 'griga.speech.stylist'

dialogue.py counts: LLMStylist 0 | use_llm_stylist 0 | stylist 0 | last_llm_text 0 |
  last_llm_verification 0 | SYMBOLIC_FIRST 0 | _LLM_SKIP_INTENTS 0 |
  _LLM_CONTEXT_MAX_FACTS 0 | ZERO_COVERAGE_LLM_INTENTS 0 |
  WEAK_ACK_PROPERTY_CONSTRUCTIONS 0 | _choose_response 0 | _stylize 0 |
  _llm_context 0 | fact_coverage 0 | _stale_fact 0 | _stale_fallback 0 |
  _WHY_ 0 | _arbiter_allowed_facts 0
logger.py counts: LLM_PROMPT 0 | LLM_MODEL 0 | LLM_RAW_OUTPUT 0 | LLM_RETRY 0 |
  LLM_RETRY_OUTPUT 0 | LLM_REJECTED 0 | ARBITER 0 | RESPONSE_PLAN 1 |
  REALIZER_FALLBACK 1 | VERIFIER_RESULT 1 | VERIFIER_DROP 1
config: LLMConfig False | [llm] in config.toml False
CLI/agent --help: совпадений llm/stylist/generator/ollama нет; chat --help содержит --text/--session/--resume
interfaces/*.ps1, README.md: LLM-упоминаний 0

новый JSONL-прогон Dialogue (MemoryStorage, SessionLogger, include_text=false):
events: {'USER_INPUT':1,'TURN_MODE':1,'PARSER_NODES':1,'PARSER_STATEMENTS':1,
  'PARSER_MARKERS':1,'GRAPH_APPLIED':1,'ACTIVATION':1,'INTENT':1,
  'SYMBOLIC_RESPONSE':1,'VERIFIER_RESULT':1,'RESPONSE_PLAN':1,'FINAL_RESPONSE':1}
has LLM_/ARBITER: False | schema v1 all: True

docs/DEBT.md: diff 3 insertions/3 deletions — только DEBT-326/327/329 → closed с причинами
CHANGELOG.md: [Unreleased] «Блок 0.5 — realizer v0 без LLM» (realizer/конструкции/флаг/эпистемика/
  regression 25; удалено: stylist.py, LLMConfig/[llm], --llm-stylist, --generator, LLM-ветки,
  requests, en-ветки relative_time, LLM-тесты; DEBT-326/327/329)
docs/adr/*, 12-llm-traces.*, живые доки: git diff пуст; docs/adr/0052* отсутствует
.env: в 20-anton-report.md отмечено «проверку выполнил лид только по именам переменных, без значений —
  keys_total=2, has_llm=False, llm_keys пуст, LLM-переменных нет»; .env не открывался/не цитировался
```

### 3.9 ТС-09 — только русский

```
pytest tests/test_0_5_no_llm.py tests/test_0_5_russian_only.py tests/test_0_4_relative_time.py -q -o addopts=
24 passed, 60 warnings in 3.63s   (no_llm 6 + russian_only 5 + relative_time 13)

pytest tests/test_m41_language.py tests/test_m49_language_profile.py tests/test_0_3_no_direct.py -q -o addopts=
43 passed, 168 warnings in 3.76s

bank templates: 175 | latin template ids: ['clarify_definition_unclear'] | cjk template ids: []
SUPPORTED_LANGUAGES: ('ru', 'en', 'zh')
_MONTHS_EN in relative_time.py: False | lang==en: False
format_moment: 26 декабря, суббота, 21:00
(на входе format_moment(…, language="en") — тот же русский результат, test_0_5_russian_only)
git diff --stat -- data: пусто
```

### 3.10 ТС-10 — тесты, полный pytest, `[pg]`, pyflakes, migrate, `--check`

```
Полный pytest:
.\.venv\Scripts\python.exe -m pytest -q -o addopts=
1285 passed, 11184 warnings in 100.75s (0:01:40)
(0 failed, 0 skipped, 0 errors; собрано 1285)

[pg]:
.\.venv\Scripts\python.exe -m pytest -q -o addopts= -m pg
7 passed, 1278 deselected in 1.05s   (skip нет)

pyflakes griga scripts (exit=1 — только известные 4):
griga\learning\forgetting.py:14:1: 'griga.graph.edge.Edge' imported but unused
griga\speech\constructions.py:13:1: 'functools.lru_cache' imported but unused
griga\speech\generator.py:39:1: 'griga.speech.constructions.GraphPattern' imported but unused
scripts\demo_validation.py:14:1: 'griga.graph.relations.RelationType' imported but unused

scripts/migrate_0_2.py --check:
{"ok": true, "violations": [], "info": {"events_without_owner": 2407,
 "events_without_scope": 2876, "dasha": {"nodes": 18, "edges": 6}}}
CHECK OK

--check 0.1:
map_llm_traces.py --check      → CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba
triage_debt.py --check         → CHECK OK: rows=130 sha256=688285b2f5ad2691dff6550e6d6ae92a6dc990e2120cee43c4e5936a62a105e1
collect_dead_code.py --check   → CHECK OK: items=90 candidates=27 json_sha256=61af5bc27be11a20a00b1934c7b7a4509f3d88d2f5057e95880b77fc73a17e03
capture_regression_baseline.py --check → CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a9…
```

Точечные прогоны 0.5: `test_0_5_construction_nodes.py` 7 passed; `test_0_5_plan_epistemic.py` + `test_0_5_realizer.py` 28 passed; `test_0_5_realizer.py -k fallback` 5 passed/6 deselected; `test_0_5_plan_epistemic.py` + `test_0_5_logs_plan.py` 22 passed; `test_0_5_verifier_realizer.py` + verifier-тесты 44 passed; `test_0_5_feature_flag.py` + CLI-тесты 41 passed; `test_0_5_realizer_regression.py` + `test_m45_dialog_regression.py` 12 passed; `test_0_5_no_llm.py` + russian/relative_time 24 passed.

**Новые тесты (10 файлов, 71 test-функция / 83 собранных кейса):** `test_0_5_construction_nodes.py` (7), `test_0_5_plan_epistemic.py` (9/17), `test_0_5_realizer.py` (11), `test_0_5_verifier_realizer.py` (7), `test_0_5_feature_flag.py` (7), `test_0_5_logs_plan.py` (5), `test_0_5_realizer_regression.py` (3), `test_0_5_no_llm.py` (6), `test_0_5_russian_only.py` (5), `test_0_5_generated_source.py` (11/15).

**Удалённые LLM-тесты (8 файлов, 105 test-функций / 125 собранных кейсов):** `test_m30_llm_stylist.py` (9), `test_m30_3_rich_context.py` (16), `test_m42_model_choice.py` (14), `test_bug_010_qwen_cjk.py` (13), `test_bug_011_honest_why_llm.py` (14 функций / 30 кейсов), `test_m47_5_arbiter.py` (20), `test_bug_008_weak_ack_arbiter.py` (8), `test_m46_source_llm.py` (11 функций / 15 кейсов; заменён `test_0_5_generated_source.py`).

**Переписанные тесты:** ~50 файлов; удалены/заменены только LLM-специфичные проверки (стилист/промпты/арбитр/LLM-контекст/лог-реплеи), ядро-проверки сохранены (например, переименования `test_llm_context…` → `test_plan_context…`, `test_fact_line_uses…` → `test_plan_claims_use…`, `test_symbolic_fallback…` → `test_realizer…`, `test_restore…skips_stylist` → `…without_realize`; `test_m46_dialog_regression`: 2 старых лог/LLM-теста → 2 новых про plan/weak-retracted; `test_m47_2_dialog_regression`: 4 старых (3 skip) → 2 новых; `test_m48_dialog_regression`: 8 → 5 (удалены log-replay, stylist-prompt, meta-source LLM); `test_m49_language_profile`: 3 arbiter-теста → 1 realizer-план; `test_bug_012_speed`: 8 LLM-тестов → 3 новых про backend/narrative/сеть).

### 3.11 ТС-11 — документы, ADR-вход, D-05, `.env`, DEBT, CHANGELOG

- Листинг `bug-reports/phase0-05/`: `00-source-plan-0.5.md`, `01-brief-stepa.md`, `02-brief-anton.md`, `03-brief-dasha.md`, `10-stepa-plan.md`, `11-0-5-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`, `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`, `30-regression-realizer.json`, `tools/`. `99-final-report.md` на момент проверки отсутствует (создаётся архитектором после отчётов исполнителей, `10` §1).
- `00`/`01`/`10`/`11`/`12`/`13` не перезаписаны (timestamps: 00/01 — 14:50, 10 — 15:02, 11 — 15:04, 12 — 15:05, 13 — 15:07; до начала реализации/приёмки; содержимое не правилось).
- `12-adr-input.md`: контекст (§1), решения 1–10 (§2: realizer, construction-узлы, fallback, epistemic, Verifier+partial_drop, feature-flag, удаление LLM/grep, только русский, D-05→0.9, `.env`), таблица «кто заполняет/читает/при отсутствии» (§3), альтернативы (§4), последствия (§5), каркас (§6); рекомендация «ADR пишет пользователь» зафиксирована; `docs/adr/0052*` от исполнителей не создан (последний ADR в `docs/adr/` — `0051-reflection-v0.md`).
- D-05: «перенесено в 0.9» — `10-stepa-plan.md` §7, `12-adr-input.md` §2/§5, `20-anton-report.md` (шапка, §7.8, §8.4); `docs/DEBT.md` строки D-05 не содержит (по `10` §18: если строки D-05 в `DEBT.md` нет — не добавлять, фиксировать в ADR-входе); `git diff --stat -- griga/storage griga/graph griga/perception/materialize.py` пуст; `bug-reports/phase0-02/14-known-limitations.md` не изменён.
- `.env`: в `20-anton-report.md` §5/§8.1 — «проверку выполнил лид только по именам переменных, без значений: `keys_total=2`, `has_llm=False`, `llm_keys` пуст — LLM-переменных нет»; `.env` не открывался и не цитировался; `.env.example` не изменён (`git diff --stat -- .env.example` пуст).
- `docs/DEBT.md`: diff 3 insertions/3 deletions — только `DEBT-326`, `DEBT-327`, `DEBT-329` → `closed` с причинами; остальные строки не тронуты.
- `CHANGELOG.md`: запись «Блок 0.5 — realizer v0 без LLM» в `[Unreleased]` (realizer/конструкции/флаг/эпистемика/регрессия 25; удаление stylist/LLMConfig/флагов/веток/requests/en-веток/LLM-тестов; закрытие DEBT-326/327/329).
- Живые доки (`README.md`, `docs/ARCHITECTURE.md`, `docs/USAGE.md`, `docs/GLOSSARY.md`, `docs/Home.md`, `docs/VISION.md`, `docs/ROADMAP.md`, `docs/DIALOG_REGRESSION.md`) — `git diff --stat` пуст; перечень LLM-упоминаний зафиксирован в `20` §7.7 как зона пользователя/0.9.
- `20-anton-report.md` содержит: изменённые/новые/удалённые файлы (§6), фактические проверки P1–P4 (§5), отклонения/решения (§7), арифметику тестов (§5.1), grep-вывод (§5.4), список живых доков с LLM-упоминаниями (§7.7), подтверждение `.env`-шага (§8.1), открытые вопросы/ограничения (§8.4).

### 3.12 ТС-12 — SQL-сверка до/после, baseline, git

**SQL до и после всех прогонов (идентично):**

```
TABLES: ['edges', 'graph_events', 'nodes', 'resource_pool', 'sessions', 'user_quotas', 'users']
users_count: 3
users: [('d4b6fc2d-940e-4c40-8d75-3eeb7717d608', 'Даша', 'ru'),
        ('a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1', 'пользователь', None),
        ('9ed291b6-4d77-4c88-b772-7765f3fae8d6', 'Саша', None)]
Даша: owner_nodes=18 owner_edges=6
пользователь: owner_nodes=200 owner_edges=258
Саша: owner_nodes=5 owner_edges=4
Даша node_layers: [('user', 'legacy', 18)]
Даша edge_layers: [('session', 'user', 1), ('user', 'legacy', 4), ('user', 'user', 1)]
пользователь node_layers: [('global', 'system', 1), ('user', 'legacy', 199)]
пользователь edge_layers: [('global', 'legacy', 15), ('global', 'system', 10),
  ('self', 'legacy', 7), ('session', 'legacy', 1), ('user', 'legacy', 225)]
nodes_null_scope_or_origin: 0
edges_null_scope_or_origin: 0
construction_nodes_all: 0 | construction_nodes_dasha: 0 | construction_nodes_user: 0
sessions_total: 0
temp_users: 0
resource_pool: [('global', 0, 16, 0.0, 4096.0)]
user_quotas_sum: [(0, 0)]
user_quotas_dasha: []
nodes_total: 999 | edges_total: 1093
graph_events_total: 2944 (до) → 2950 (после; +6 audit-событий тестового хода временного
  пользователя, его узлы/сессии удалены; графы Даши/пользователя не затронуты)
```

`python -m griga users` → три профиля:
```
a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1  пользователь  [ru]
9ed291b6-4d77-4c88-b772-7765f3fae8d6  Саша  [ru]
d4b6fc2d-940e-4c40-8d75-3eeb7717d608  Даша  [ru]
```

**Baseline 0.1 (sha256 до/после совпадают, `git diff` пуст):**
```
2a0e43ea6e83e2bbe6f49b943afb49cc2a94766a4cb379cc50425932b7a31139  bug-reports/phase0-01/14-regression-baseline.json
aae9b2bca2601e984c69d444ad10ae305207469779f3c43aeec7c56256db0ef9  bug-reports/phase0-01/14-regression-baseline.md
ab63e05901437ba714ea7e53c6aa558b9c6e9c1c1340088427fc4a103f735d39  bug-reports/phase0-05/30-regression-realizer.json
```

**Git:**
```
git branch --show-current → foundation
git rev-parse HEAD main origin/main →
  8aceef91380c59c4a4925eaa5723b82755712cde / 985463ae54930f37b4c214bc2c44ab7726e57c85 / 985463ae54930f37b4c214bc2c44ab7726e57c85
git show-ref --tags v0.10.1 → ee36c65e02c1c9b4f4dd9105f2dc4621468389c6 refs/tags/v0.10.1
git rev-parse v0.10.1^{commit} → 518569cc948eecb2db712810f4904e64ea9c5aee
git diff --cached --name-only → пусто
git status --short: 17 удалённых bug-reports/*.md — ' D' (не в индексе); личный untracked txt в docs/ — '??' (не в индексе);
  изменения 0.5 в рабочем дереве; bug-reports/phase0-05/ (untracked, включает 21/22); logs/ отсутствует
git status --short -- logs → пусто
git check-ignore -v logs/ → .gitignore:42:logs/
git check-ignore -v logs/session_2026-12-31_19-34-48.jsonl → .gitignore:42:logs/
git diff -- requirements.txt → удалена только строка requests>=2.31.0
git diff --stat -- pyproject.toml → пусто
git diff --stat -- griga/storage griga/graph griga/perception/materialize.py → пусто
```

## 4. Расхождение `13`/`20` по `6 skipped` и арифметика тестов (ТС-10)

**Ожидание по требованиям.** `13-dasha-requirements.md` ТС-10 п.3: полный `pytest` → `0 failed, 6 skipped (исторические m46/m47_2/m48 без локальных логов 14–17.12 — не новые)`, `passed = 1347 − удалённые + новые`; `10-stepa-plan.md` DoD и `11-0-5-contract.md` §9 также говорят `6 skipped`; `12-adr-input.md` §5 — `0 failed, 6 skipped`; `20-anton-report.md` §5.1 — `1285 passed, 0 failed, 0 skipped`.

**Факт (воспроизведено):**
```
.\.venv\Scripts\python.exe -m pytest -q -o addopts=
1285 passed, 11184 warnings in 100.75s
```
`0 failed`, **`0 skipped`**, `0 errors`; собрано 1285.

**Какие тесты были skipped в HEAD (6):**
- `tests/test_m46_dialog_regression.py` — модульный `pytestmark = pytest.mark.skipif(not LOG.exists(), …)` на лог `logs/session_2026-12-14_19-55-41.txt` → 2 теста (`test_log_has_no_blocked_turns_and_keeps_llm_text`, `test_turn9_context_contains_definitions`);
- `tests/test_m47_2_dialog_regression.py` — `_MISSING_LOG_1216` (лог `session_2026-12-16_21-08-32.txt`) на 2 теста и `_MISSING_LOG_1214` на 1 тест → 3 теста (`test_replay_2026_12_16_with_persisted_facts_has_zero_blocks`, `test_fresh_replay_2026_12_16_never_says_professor`, `test_replay_2026_12_14_14_turns_zero_blocks_and_raw_kept`);
- `tests/test_m48_dialog_regression.py` — `@pytest.mark.skipif(not LOG_1217.exists(), …)` (лог `session_2026-12-17_15-07-50.txt`) на 1 тест (`test_replay_2026_12_17_first_17_turns_zero_blocks`).
Итого ровно **6** — все шесть были log-replay тестами с LLM-проверками (`_choose_response`/`last_llm_verification`).

**Что с ними стало в P4 (переписаны/удалены по `11` §9):** все три файла входят в перечень переписываемых `11-0-5-contract.md` §9.
- `test_m46_dialog_regression.py`: 2 старых (оба skip) → 2 новых без логов и без skip (`test_dialogue_returns_plan_and_keeps_relation_answer`, `test_weak_and_retracted_facts_are_not_in_plan_claims`);
- `test_m47_2_dialog_regression.py`: 4 старых (3 skip) → 2 новых без логов и без skip (`test_identity_name_and_retraction_in_plan`, `test_dialogue_does_not_repeat_answer_and_has_plan`);
- `test_m48_dialog_regression.py`: 8 старых (1 skip) → 5 (удалены skipped replay, `test_stylist_prompt_does_not_demand_greeting_every_answer`, `test_meta_source_question_answer_is_allowed` — все LLM/log).
**Не-LLM skip-тестов не было и они не исчезли:** остальные `pytest.skip` в `tests/` — только guard'ы доступности PostgreSQL (`test_0_3_resource_manager.py`, `test_0_3_session_registry.py`, `test_0_4_pg_acl.py`, `test_0_4_scope_origin.py`, `test_graph_postgres.py`), они не срабатывают (БД доступна; `[pg]` — `7 passed`, skip нет) и не менялись.

**Фактическая арифметика (проверена независимо):**
- База HEAD: `1347 passed + 6 skipped = 1353` собранных кейсов.
- Удалены 8 LLM-файлов: **105 test-функций**, но **125 собранных кейсов** за счёт parametrize (`test_bug_011_honest_why_llm.py`: 14 функций → 30 кейсов; `test_m46_source_llm.py`: 11 → 15; остальные 6 файлов — по числу функций).
- Новые 10 файлов `test_0_5_*`: **71 test-функция**, **83 собранных кейса** (`test_0_5_plan_epistemic.py`: 9 → 17; `test_0_5_generated_source.py`: 11 → 15; остальные — по числу функций).
- Переписанные тесты: удалено 46 test-функций/кейсов, добавлено 21; плюс в `test_m41_language.py::test_detect_language` удалён параметр `("LLM", "en")` → −1 кейс.
- Итог: `1353 − 125 − 46 + 21 + 83 − 1 = 1285`. Совпадает с фактическим `1285 passed`.
- Сверка с `20` §5.1: P3-итог `1414 passed + 6 skipped = 1420`; P4-дельта `−135 = −125 (удалённые собранные) − 25 (нетто переписанных) + 15 (test_0_5_generated_source)`; `1420 − 135 = 1285`. В `20` §5.1 «105 test-функций» — это число функций, а не собранных параметризованных кейсов (125); фактическая арифметика сходится.

**Классификация по требованиям.** По букве `13` ТС-10 п.3 / `12` §5 / `10` DoD ожидается `6 skipped`; фактически `0 skipped`. Это **не соответствует** требованию → **ТС-10 FAIL (частично)**, дефект **DEF-05-01** (расхождение требований/ожиданий, не поломка кода 0.5). Внутреннее противоречие: `11-0-5-contract.md` §9 требует переписать `test_m46_dialog_regression.py`, `test_m47_2_dialog_regression.py`, `test_m48_dialog_regression.py` — именно те три файла, где и были все 6 skip-тестов; после переписывания без зависимости от локальных логов skip исчезает. Не-LLM skip-тесты не потеряны; покрытие сохранено новыми тестами без логов. Требуется решение архитектора/лида: либо зафиксировать ожидание `0 skipped` (фактическое состояние чище и не требует Ollama/сеть), либо вернуть/переоформить skip-ожидание в требованиях. Даша ничего не исправляла.

## 5. Дефекты (Антону / на решение лида)

### DEF-05-01 — ТС-10 п.3: полный pytest даёт `0 skipped` вместо требуемых `6 skipped` (расхождение требований/ожиданий)

- **Серьёзность:** приёмочное расхождение (не поломка кода; функциональные проверки 0.5 зелёные).
- **Ожидаемый результат (по `13` ТС-10 п.3, `12` §5, `10` DoD, `11` §9):** `pytest -q -o addopts=` → `0 failed`, `6 skipped` (исторические `m46/m47_2/m48` без локальных логов 14–17.12), `passed = 1347 − удалённые + новые`.
- **Фактический результат:** `1285 passed, 11184 warnings in 100.75s`, `0 failed`, **`0 skipped`**.
- **Шаги воспроизведения:**
  1. `cd H:\GRISHA\griga-v01`
  2. `.\.venv\Scripts\python.exe -m pytest -q -o addopts=`
  3. Сравнить итоговую строку с `13-dasha-requirements.md` ТС-10 п.3 / `12-adr-input.md` §5 / `10-stepa-plan.md` §5 и с `20-anton-report.md` §5.1 (`0 skipped`).
- **Причина:** все 6 skip-тестов HEAD находились в `test_m46_dialog_regression.py` (2, модульный `pytestmark` на лог `session_2026-12-14_19-55-41.txt`), `test_m47_2_dialog_regression.py` (3, декораторы `_MISSING_LOG_1216`/`_MISSING_LOG_1214`) и `test_m48_dialog_regression.py` (1, `skipif` на лог `session_2026-12-17_15-07-50.txt`) — это log-replay тесты с LLM-проверками. По `11-0-5-contract.md` §9 эти три файла входят в перечень переписываемых; в P4 они переписаны без зависимости от локальных логов (m46: 2 skip → 2 новых non-skip; m47_2: 4 старых, 3 skip → 2 новых non-skip; m48: 8 старых, 1 skip → 5, skip-реплей удалён). Других (не-LLM) skip-тестов не было и они не исчезли: оставшиеся `pytest.skip` — только guard'ы доступности PostgreSQL, не срабатывают (`[pg] 7 passed`). Арифметика сходится: `1353 − 125 − 46 + 21 + 83 − 1 = 1285`.
- **Что не сделано (ограничение):** Даша не исправляла; решение — за архитектором/лидом (обновить формулировку `6 skipped` → `0 skipped` в `13`/`12`/`10` либо вернуть skip-ожидания; возврат лог-реплеев без логов/LLM невозможен).

## 6. Наблюдения и ограничения (не дефекты кода 0.5)

1. **36 vs 37 интентов (ТС-01).** В `constructions.json` 175 конструкций и 36 уникальных `intent`; ТС/контракт упоминают 37. Данные не менялись, загружены все 36; зафиксировано в `20` §1/§7.3 и здесь. Не дефект реализации 0.5 (вероятная опечатка контракта).
2. **Латинский литерал в шаблоне (ТС-09).** `clarify_definition_unclear` содержит литерал `X` («что такое X?»); это не placeholder и не языковая ветка, зафиксировано исключение `LATIN_TEMPLATE_EXCEPTIONS` в `test_0_5_russian_only.py` и в `20` §7.4; банк не менялся.
3. **`99-final-report.md` отсутствует** — по `10-stepa-plan.md` §1 его пишет архитектор после отчётов исполнителей; `21`/`22` созданы Дашей.
4. **D-05 в `docs/DEBT.md`.** Строки D-05 в `DEBT.md` нет; по рабочему решению `10` §18 («если в DEBT.md нет строки D-05 — не добавлять новую, зафиксировать в ADR-входе») D-05 зафиксирован в `10` §7, `12` §2/§5, `20`; ACL/`materialize`/`graph.py` не менялись.
5. **Живая консоль Даши не запущена** — зафиксировано; безопасный прогон `/status`/`/history`/`/exit` без ходов выполнен через `chat --user "Даша"`; созданные сессия/квота удалены, граф 18/6 не изменён.
6. **`--text` печатает пути логов** (`Трассировка:`/`JSONL:`) перед ответом при файловом логировании; строки состояния `[ход …]` нет — контракт «`--text` без строки состояния» выполнен.
7. **`graph_events` +6** от тестового хода временного пользователя (audit-след; узлы/сессии удалены, `nodes_total=999`/`edges_total=1093` неизменны, графы Даши/пользователя не затронуты).
8. **`SOFT_MODES`** остаётся в `Verifier` как прямой API (совместимость существующих verifier-тестов); в потоке `Dialogue` для realizer'а используется `mode=None` (ТС-05 подтверждён).
9. **Живые доки** (`README/USAGE/ARCHITECTURE/GLOSSARY/Home/VISION/ROADMAP`, `docs/reports/*`, `interfaces/README.md`) не правились в 0.5; перечень LLM-упоминаний — в `20` §7.7 (зона пользователя/0.9).

## 7. Итоговое подтверждение

- **Графы (SQL до/после идентично):** Даша — **18 узлов / 6 рёбер** (5 `scope=user` + 1 `scope=session`; `origin`: 4 `legacy` + 2 `user`); «пользователь» — **200 / 258**; NULL `scope`/`origin` — **0/0**; **три профиля** (`пользователь`, `Саша`, `Даша`); `construction`-узлов в БД — **0**; `sessions_total=0`; `temp_users=0`; пул `slots_used=0/16`; временный пользователь `tmp05_dasha_5ae57e26` и его сессии удалены; сессия/квота Даши от безопасного прогона удалены.
- **Baseline 0.1:** sha256 `14-regression-baseline.{json,md}` до/после совпадают (`2a0e43ea…` / `aae9b2bc…`), `json_sha256=09b0c2a9…`, `--check OK`; `30-regression-realizer.json` не перезаписан (`ab63e059…`).
- **Полный pytest:** `1285 passed, 0 failed, 0 skipped`; `[pg]`: `7 passed`, skip нет; pyflakes — 4 известных; migrate/все `--check` 0.1 — `CHECK OK`.
- **Git:** ветка `foundation`; HEAD `8aceef9`; `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`; `--cached` пуст; 17 удалённых `bug-reports/*.md` и личный txt не в индексе; `.env` не читался/не цитировался; коммитов/тегов/веток Даша не создавала.
- **Артефакты:** `21-dasha-scenarios.md` и `22-dasha-report.md` созданы; `99-final-report.md` — за архитектором.
