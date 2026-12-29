# Инвентаризация мёртвого кода — Griga AGI v0.10.1 (блок Phase 0 — 0.1)

- **Коммит:** `518569c` (v0.10.1); анализ по дереву коммита (`git grep ... 518569c`, `git show`), не по рабочей копии.
- **Команда:** `.venv\Scripts\python.exe bug-reports\phase0-01\tools\collect_dead_code.py`; проверка: `--check`
- **Версии инструментов:** vulture 2.16, pyflakes 4.0.3, coverage 7.16.2, Python 3.10.11
- **Вердикт по удалению:** ничего не удалялось; удаление — строго блок Phase 0 — 0.9.

## Методология

1. **Статика:** `python -m vulture griga --min-confidence 60 --sort-by-size` → `tools/raw/vulture.txt`; `python -m pyflakes griga scripts tests` → `tools/raw/pyflakes.txt` (неиспользуемые импорты; прочие находки pyflakes — в примечании ниже).
2. **Динамика:** `git grep -n -E "__import__|importlib|getattr|setattr|globals\(|eval\(|exec\(|runpy|pkgutil|import_module" 518569c -- "*.py"` → `tools/raw/dynamic_grep.txt`. Проверяемые паттерны: `__import__`, `importlib`, `getattr`, `globals`, `eval`, `exec`, `runpy`, `pkgutil`, `import_module`.
3. **Покрытие (вспомогательно):** `python -m coverage run --branch -m pytest -q` (полный прогон, exit 0) → `tools/raw/coverage_run.txt`; `python -m coverage report -m` → `tools/raw/coverage.txt`. Покрытие в отчёте — процент по файлу, а не по символу; в приговор не входит.
4. **Доказательство по кандидату:** `static_refs=0` (число совпадений `git grep -n -w "<symbol>" 518569c` в дереве коммита за вычетом строки определения), `dynamic_hits=[]` (символ не встречается в строках скана динамики), плюс AST-контекст (enum-члены, callback-и HTTP-обработчика, атрибуты и локальные переменные не считаются автоматическими кандидатами).
   - **Границы поиска для импортов (`kind=import`):** для них `static_refs=0` означает «0 ссылок в области файла» — поиск идёт командой `git grep -n -w "<symbol>" 518569c -- <file>`. Глобально то же имя может встречаться в других файлах как класс или импорт (пример: `Edge` в `griga/learning/forgetting.py:14`). Для не-import кандидатов поиск идёт по всему дереву коммита.
5. **Правила статусов:** `candidate` — мёртвый кандидат (статических и динамических ссылок нет); `excluded_dynamic` — «не мёртвый» (есть статические или динамические ссылки); `needs_manual` — требует ручной проверки (framework-callback, Enum, атрибут/поле класса, локальная переменная).
6. **Ограничения:** vulture/pyflakes/coverage установлены в локальное `.venv` (не в `requirements.txt`); полный `/` выбора покрытия не используется как приговор; модули, подключаемые только по имени файла/CLI, могут не учитываться статикой — помечено `needs_manual`.
7. **`static_refs`:** считается по всему дереву; упоминания в `docs/`, `CHANGELOG.md`, vendor JS и продолжения многострочных импортов не доказывают использование — при 0.9 пересчитать ссылки по `griga/`, `scripts/`, `tests/`. Вердикты архитектора по спорным записям (29.12.2026, `pre0.2/10-stepa-decisions.md` §5/§7) применены явными `OVERRIDES` в генераторе.

## Сводка

| Показатель | Значение |
|---|---:|
| Всего записей | 90 |
| `candidate` (кандидаты в мёртвый код) | 27 |
| `excluded_dynamic` (не мёртвый: есть ссылки) | 61 |
| `needs_manual` (требует ручной проверки) | 2 |

## Кандидаты в мёртвый код (`status=candidate`)

| символ | файл:строка | вид | доказательство (static_refs=0, dynamic=0, vulture, coverage) | вывод |
|---|---|---|---|---|
| `_data` | `griga/graph/azbuka.py:334` | function | static_refs=0, dynamic_hits=0, vulture=60%, coverage=88% | кандидат; удалять в 0.9 после ручного ревью |
| `azbuka_case_sensitive_words` | `griga/graph/azbuka.py:395` | function | static_refs=1, dynamic_hits=0, vulture=60%, coverage=88% | кандидат; удалять в 0.9 после ручного ревью |
| `for_owner` | `griga/graph/graph.py:86` | method | static_refs=1, dynamic_hits=0, vulture=60%, coverage=84% | кандидат; удалять в 0.9 после ручного ревью |
| `neighbors` | `griga/graph/graph.py:317` | method | static_refs=1, dynamic_hits=0, vulture=60%, coverage=84% | кандидат; удалять в 0.9 после ручного ревью |
| `Edge` | `griga/learning/forgetting.py:14` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=94% | кандидат; удалять в 0.9 после ручного ревью |
| `SELF_NAME_LABEL` | `griga/perception/models.py:34` | constant | static_refs=0, dynamic_hits=0, vulture=60%, coverage=97% | кандидат; удалять в 0.9 после ручного ревью |
| `EVENT_TIME_LABEL` | `griga/perception/models.py:40` | constant | static_refs=0, dynamic_hits=0, vulture=60%, coverage=97% | кандидат; удалять в 0.9 после ручного ревью |
| `_best_event_object` | `griga/perception/parser.py:2524` | method | static_refs=0, dynamic_hits=0, vulture=60%, coverage=91% | кандидат; удалять в 0.9 после ручного ревью |
| `adjectives_of` | `griga/perception/syntax.py:166` | method | static_refs=0, dynamic_hits=0, vulture=60%, coverage=89% | кандидат; удалять в 0.9 после ручного ревью |
| `lru_cache` | `griga/speech/constructions.py:13` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=85% | кандидат; удалять в 0.9 после ручного ревью |
| `GraphPattern` | `griga/speech/generator.py:38` | import | static_refs=1, dynamic_hits=0, vulture=—, coverage=85% | кандидат; удалять в 0.9 после ручного ревью |
| `_numeric_claims` | `griga/speech/verifier.py:803` | method | static_refs=0, dynamic_hits=0, vulture=60%, coverage=83% | кандидат; удалять в 0.9 после ручного ревью |
| `RelationType` | `scripts/demo_validation.py:14` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=— | кандидат; удалять в 0.9 после ручного ревью |
| `RelationType` | `tests/integration/test_reflection_flow.py:12` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=98% | кандидат; удалять в 0.9 после ручного ревью |
| `uuid` | `tests/test_m13_events.py:7` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=100% | кандидат; удалять в 0.9 после ручного ревью |
| `Statement` | `tests/test_m45_verifier.py:8` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=100% | кандидат; удалять в 0.9 после ручного ревью |
| `Edge` | `tests/test_m47_2_coreference.py:6` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=98% | кандидат; удалять в 0.9 после ручного ревью |
| `STATUS_ASSERTED` | `tests/test_m47_2_coreference.py:6` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=98% | кандидат; удалять в 0.9 после ручного ревью |
| `Node` | `tests/test_m47_2_coreference.py:8` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=98% | кандидат; удалять в 0.9 после ручного ревью |
| `NodeType` | `tests/test_m47_2_coreference.py:8` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=98% | кандидат; удалять в 0.9 после ручного ревью |
| `RelationType` | `tests/test_m47_2_coreference.py:9` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=98% | кандидат; удалять в 0.9 после ручного ревью |
| `apply_parse` | `tests/test_m47_2_identity.py:16` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=97% | кандидат; удалять в 0.9 после ручного ревью |
| `Verifier` | `tests/test_m47_5_arbiter.py:21` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=99% | кандидат; удалять в 0.9 после ручного ревью |
| `json` | `tests/test_m48_dialog_regression.py:5` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=51% | кандидат; удалять в 0.9 после ручного ревью |
| `User` | `tests/test_m49_language_profile.py:24` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=95% | кандидат; удалять в 0.9 после ручного ревью |
| `NodeType` | `tests/test_m50_shared_scope.py:22` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=100% | кандидат; удалять в 0.9 после ручного ревью |
| `Polarity` | `tests/test_validation.py:6` | import | static_refs=0, dynamic_hits=0, vulture=—, coverage=100% | кандидат; удалять в 0.9 после ручного ревью |

## Исключено динамикой / не мёртвый (`status=excluded_dynamic`)

| символ | файл:строка | вид | доказательство | причина |
|---|---|---|---|---|
| `last_llm_text` | `griga/dialogue.py:453` | constant | static_refs=8, dynamic_hits=0, vulture=60%, coverage=91% | не мёртвый: есть статические ссылки (8) |
| `last_llm_verification` | `griga/dialogue.py:454` | constant | static_refs=26, dynamic_hits=0, vulture=60%, coverage=91% | не мёртвый: есть статические ссылки (26) |
| `last_llm_text` | `griga/dialogue.py:736` | constant | static_refs=8, dynamic_hits=0, vulture=60%, coverage=91% | не мёртвый: есть статические ссылки (8) |
| `last_llm_verification` | `griga/dialogue.py:737` | constant | static_refs=26, dynamic_hits=0, vulture=60%, coverage=91% | не мёртвый: есть статические ссылки (26) |
| `last_activation` | `griga/dialogue.py:841` | constant | static_refs=6, dynamic_hits=0, vulture=60%, coverage=91% | не мёртвый: есть статические ссылки (6) |
| `last_memory` | `griga/dialogue.py:842` | constant | static_refs=7, dynamic_hits=0, vulture=60%, coverage=91% | не мёртвый: есть статические ссылки (7) |
| `last_llm_verification` | `griga/dialogue.py:1477` | constant | static_refs=26, dynamic_hits=0, vulture=60%, coverage=91% | не мёртвый: есть статические ссылки (26) |
| `last_llm_verification` | `griga/dialogue.py:1521` | constant | static_refs=26, dynamic_hits=0, vulture=60%, coverage=91% | не мёртвый: есть статические ссылки (26) |
| `last_llm_text` | `griga/dialogue.py:1589` | constant | static_refs=8, dynamic_hits=0, vulture=60%, coverage=91% | не мёртвый: есть статические ссылки (8) |
| `first_failure` | `griga/evaluation/multi_turn.py:149` | method | static_refs=2, dynamic_hits=0, vulture=60%, coverage=77% | не мёртвый: есть статические ссылки (2) |
| `facts_total` | `griga/graph/azbuka.py:37` | constant | static_refs=6, dynamic_hits=0, vulture=60%, coverage=88% | не мёртвый: есть статические ссылки (6) |
| `created_at` | `griga/graph/edge.py:51` | constant | static_refs=19, dynamic_hits=0, vulture=60%, coverage=81% | не мёртвый: есть статические ссылки (19) |
| `updated_at` | `griga/graph/edge.py:52` | constant | static_refs=9, dynamic_hits=0, vulture=60%, coverage=81% | не мёртвый: есть статические ссылки (9) |
| `get_status` | `griga/graph/graph.py:809` | method | static_refs=7, dynamic_hits=0, vulture=60%, coverage=84% | не мёртвый: есть статические ссылки (7) |
| `iter_nodes` | `griga/graph/graph.py:886` | method | static_refs=2, dynamic_hits=0, vulture=60%, coverage=84% | не мёртвый: есть статические ссылки (2) |
| `RELATION` | `griga/graph/node.py:14` | constant | static_refs=5, dynamic_hits=0, vulture=60%, coverage=81% | не мёртвый: есть статические ссылки (5) |
| `INTENT` | `griga/graph/node.py:16` | constant | static_refs=16, dynamic_hits=0, vulture=60%, coverage=81% | не мёртвый: есть статические ссылки (16) |
| `CONSTRUCTION` | `griga/graph/node.py:17` | constant | static_refs=0, dynamic_hits=0, vulture=60%, coverage=81% | не мёртвый: член публичного `NodeType(str, Enum)`, зарезервирован под будущие конструкции (решение архитектора 29.12.2026) |
| `created_at` | `griga/graph/node.py:33` | constant | static_refs=19, dynamic_hits=0, vulture=60%, coverage=81% | не мёртвый: есть статические ссылки (19) |
| `updated_at` | `griga/graph/node.py:34` | constant | static_refs=9, dynamic_hits=0, vulture=60%, coverage=81% | не мёртвый: есть статические ссылки (9) |
| `BASE_RELATION_TYPES` | `griga/graph/relations.py:53` | constant | static_refs=3, dynamic_hits=0, vulture=60%, coverage=88% | не мёртвый: есть статические ссылки (3) |
| `is_closed` | `griga/learning/episode.py:82` | method | static_refs=1, dynamic_hits=0, vulture=60%, coverage=80% | не мёртвый: есть статические ссылки (1) |
| `load_latest_episode` | `griga/learning/episode.py:275` | function | static_refs=2, dynamic_hits=0, vulture=60%, coverage=80% | не мёртвый: есть статические ссылки (2) |
| `last_report` | `griga/learning/reflection.py:124` | constant | static_refs=2, dynamic_hits=0, vulture=60%, coverage=85% | не мёртвый: есть статические ссылки (2) |
| `last_report` | `griga/learning/reflection.py:132` | constant | static_refs=2, dynamic_hits=0, vulture=60%, coverage=85% | не мёртвый: есть статические ссылки (2) |
| `last_report` | `griga/learning/reflection.py:169` | constant | static_refs=2, dynamic_hits=0, vulture=60%, coverage=85% | не мёртвый: есть статические ссылки (2) |
| `confirm` | `griga/learning/supervised.py:29` | method | static_refs=26, dynamic_hits=0, vulture=60%, coverage=100% | не мёртвый: есть статические ссылки (26) |
| `deny` | `griga/learning/supervised.py:37` | method | static_refs=12, dynamic_hits=0, vulture=60%, coverage=100% | не мёртвый: есть статические ссылки (12) |
| `graph_for` | `griga/memory/users.py:269` | method | static_refs=17, dynamic_hits=0, vulture=60%, coverage=86% | не мёртвый: есть статические ссылки (17) |
| `WEAK_RELATION_WEIGHT` | `griga/perception/models.py:30` | constant | static_refs=1, dynamic_hits=0, vulture=60%, coverage=97% | не мёртвый: есть статические ссылки (1) |
| `is_weak` | `griga/perception/models.py:123` | method | static_refs=7, dynamic_hits=0, vulture=60%, coverage=97% | не мёртвый: есть статические ссылки (7) |
| `relation_kind` | `griga/perception/models.py:128` | method | static_refs=2, dynamic_hits=0, vulture=60%, coverage=97% | не мёртвый: есть статические ссылки (2) |
| `is_emotional` | `griga/perception/models.py:226` | method | static_refs=1, dynamic_hits=0, vulture=60%, coverage=97% | не мёртвый: есть статические ссылки (1) |
| `node_names` | `griga/perception/models.py:278` | method | static_refs=1, dynamic_hits=0, vulture=60%, coverage=97% | не мёртвый: есть статические ссылки (1) |
| `concept_names` | `griga/perception/models.py:281` | method | static_refs=4, dynamic_hits=0, vulture=60%, coverage=97% | не мёртвый: есть статические ссылки (4) |
| `find_statement` | `griga/perception/models.py:287` | method | static_refs=63, dynamic_hits=0, vulture=60%, coverage=97% | не мёртвый: есть статические ссылки (63) |
| `is_punctuation` | `griga/perception/syntax.py:59` | method | static_refs=1, dynamic_hits=0, vulture=60%, coverage=89% | не мёртвый: есть статические ссылки (1) |
| `available` | `griga/perception/syntax.py:220` | method | static_refs=1, dynamic_hits=0, vulture=60%, coverage=89% | не мёртвый: есть статические ссылки (1) |
| `has_edge` | `griga/speech/constructions.py:52` | method | static_refs=1, dynamic_hits=0, vulture=60%, coverage=85% | не мёртвый: есть статические ссылки (1) |
| `anchor` | `griga/speech/intents.py:601` | constant | static_refs=2, dynamic_hits=0, vulture=60%, coverage=89% | не мёртвый: есть статические ссылки (2) |
| `strip_fillers` | `griga/speech/preprocessor.py:219` | function | static_refs=22, dynamic_hits=0, vulture=60%, coverage=92% | не мёртвый: есть статические ссылки (22) |
| `check_safety` | `griga/speech/verifier.py:488` | method | static_refs=5, dynamic_hits=0, vulture=60%, coverage=83% | не мёртвый: есть статические ссылки (5) |
| `_violation_result` | `griga/speech/verifier.py:1162` | method | static_refs=1, dynamic_hits=0, vulture=60%, coverage=83% | не мёртвый: есть статические ссылки (1) |
| `generate_and_verify` | `griga/speech/verifier.py:1968` | method | static_refs=3, dynamic_hits=0, vulture=60%, coverage=83% | не мёртвый: есть статические ссылки (3) |
| `truncate_all` | `griga/storage/memory.py:148` | method | static_refs=4, dynamic_hits=0, vulture=60%, coverage=89% | не мёртвый: есть статические ссылки (4) |
| `autocommit` | `griga/storage/postgres.py:44` | constant | static_refs=2, dynamic_hits=0, vulture=60%, coverage=86% | не мёртвый: есть статические ссылки (2) |
| `truncate_all` | `griga/storage/postgres.py:262` | method | static_refs=4, dynamic_hits=0, vulture=60%, coverage=86% | не мёртвый: есть статические ссылки (4) |
| `exc_type` | `griga/storage/postgres.py:276` | constant | static_refs=0, dynamic_hits=0, vulture=100%, coverage=86% | не мёртвый: параметр протокола `__exit__(self, exc_type, exc, tb)` менеджера контекста, требуется сигнатурой `with` (решение архитектора 29.12.2026) |
| `tb` | `griga/storage/postgres.py:276` | constant | static_refs=4, dynamic_hits=0, vulture=100%, coverage=86% | не мёртвый: параметр протокола `__exit__`, требуется сигнатурой менеджера контекста |
| `is_empty` | `griga/thinking/spreader.py:79` | method | static_refs=1, dynamic_hits=0, vulture=60%, coverage=91% | не мёртвый: есть статические ссылки (1) |
| `last_activation` | `griga/thinking/spreader.py:111` | constant | static_refs=6, dynamic_hits=0, vulture=60%, coverage=91% | не мёртвый: есть статические ссылки (6) |
| `last_memory` | `griga/thinking/spreader.py:112` | constant | static_refs=7, dynamic_hits=0, vulture=60%, coverage=91% | не мёртвый: есть статические ссылки (7) |
| `last_activation` | `griga/thinking/spreader.py:369` | constant | static_refs=6, dynamic_hits=0, vulture=60%, coverage=91% | не мёртвый: есть статические ссылки (6) |
| `last_memory` | `griga/thinking/spreader.py:371` | constant | static_refs=7, dynamic_hits=0, vulture=60%, coverage=91% | не мёртвый: есть статические ссылки (7) |
| `accepted` | `griga/validation/validator.py:42` | constant | static_refs=98, dynamic_hits=0, vulture=60%, coverage=97% | не мёртвый: есть статические ссылки (98) |
| `daemon_threads` | `griga/visualization/server.py:258` | constant | static_refs=0, dynamic_hits=0, vulture=60%, coverage=83% | не мёртвый: атрибут класса `ThreadingHTTPServer`, читается `socketserver`/`http.server` (решение архитектора 29.12.2026) |
| `allow_reuse_address` | `griga/visualization/server.py:259` | constant | static_refs=0, dynamic_hits=0, vulture=60%, coverage=83% | не мёртвый: атрибут класса `HTTPServer`, читается стандартной библиотекой при bind (решение архитектора 29.12.2026) |
| `format` | `griga/visualization/server.py:274` | constant | static_refs=1, dynamic_hits=0, vulture=100%, coverage=83% | не мёртвый: параметр callback фреймворка `log_message` |
| `log_message` | `griga/visualization/server.py:274` | method | static_refs=0, dynamic_hits=0, vulture=60%, coverage=83% | не мёртвый: переопределение callback `BaseHTTPRequestHandler.log_message`, вызывается фреймворком (решение архитектора 29.12.2026) |
| `do_GET` | `griga/visualization/server.py:280` | method | static_refs=0, dynamic_hits=0, vulture=60%, coverage=83% | не мёртвый: callback `BaseHTTPRequestHandler.handle_one_request`, вызывается фреймворком (решение архитектора 29.12.2026) |
| `do_POST` | `griga/visualization/server.py:332` | method | static_refs=0, dynamic_hits=0, vulture=60%, coverage=83% | не мёртвый: callback `BaseHTTPRequestHandler.handle_one_request`, вызывается фреймворком (решение архитектора 29.12.2026) |

## Требует ручной проверки (`status=needs_manual`)

| символ | файл:строка | вид | доказательство | причина |
|---|---|---|---|---|
| `working_ttl_turns` | `griga/config.py:58` | constant | static_refs=2, dynamic_hits=0, vulture=60%, coverage=83% | проверить в 0.9 — подключить к WorkingMemory TTL или удалить поле и ключ |
| `xpos` | `griga/perception/syntax.py:33` | constant | static_refs=1, dynamic_hits=0, vulture=60%, coverage=89% | решить в 0.9, оставлять ли как часть публичной структуры токена |

## Прочие находки pyflakes (не мёртвый код, в 0.1 не чинятся)

- `griga/speech/generator.py:1402` — `undefined name 'Mention'` (потенциальный баг, зафиксирован без исправления).

## Сырые артефакты

- `tools/raw/vulture.txt`
- `tools/raw/pyflakes.txt`
- `tools/raw/dynamic_grep.txt`
- `tools/raw/coverage.txt`
- `tools/raw/coverage_run.txt` (лог запуска coverage)

## Границы

**Ничего не удалялось; удаление — блок 0.9.** Файлы `griga/`, `tests/`, `scripts/` в 0.1 не изменялись.
