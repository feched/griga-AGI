# Reflection v0 — отчёт о реализации

**Ветка:** `feature/reflection-v0`
**Тег:** `v0.10.0-reflection-v0`
**Решение:** [ADR-051](../adr/0051-reflection-v0.md)
**Дата:** 25.12.2026

## 1. Что сделано

Реализована **Reflection v0** — пост-сессионный пересмотр весов и
статусов существующих рёбер графа по журналу эпизода, **без LLM** и
**без хардкода тем/слов**.

- `griga/learning/episode.py` — `TurnRecord`, `SessionEpisode`,
  `EpisodeJournal`, маркеры конца сессии, сохранение/загрузка эпизода
  как узла `NodeType.EVENT` (`kind="session_episode"`).
- `griga/learning/reflection.py` — `Reflection` (5 операций),
  `ReflectionReport`, `ReflectionEdgeChange`, запись аудит-события
  (`NodeType.EVENT`, `kind="reflection"`), идемпотентность,
  `latest_reflection_event`, `reflection_edge_ids`,
  `reflection_seed_nodes`.
- `griga/graph/edge.py` — статус `STATUS_STALE = "stale"`
  (неактивный статус, `is_negated == True`, вес `MIN_WEIGHT = 0.05`).
- `griga/graph/graph.py` — публичная обёртка
  `KnowledgeGraph.is_user_identity_edge(edge)` над
  `_is_user_identity_edge`.
- `griga/dialogue.py` — журнал эпизода в `Dialogue`, фиксация
  `created_edge_ids`/`updated_edges`, закрытие сессии
  (`close_session`), поле `TurnResult.reflection`, автоматическое
  закрытие по «пока»/«спать»/команде, подъём сидов рефлексии на первом
  ходе следующей сессии, добавление активных рёбер события рефлексии в
  `_llm_context`.
- `griga/interfaces/cli.py` — команда `reflect --session <id>`,
  закрытие сессии в `chat`/`--text`, вывод `Сессия: <id>`.
- `griga/interfaces/agent.py` — `_finish_session` при EOF и
  `/quit`/`/exit`/`/user`: печатает итог рефлексии и команду
  `reflect --session <id>`.
- `griga/learning/__init__.py` — экспорт новых классов; `EdgeChange`
  остаётся hebb-версией, рефлексийное изменение —
  `ReflectionEdgeChange`.
- 13 тестов (10 unit + 3 integration), ADR-051, этот отчёт,
  обновления CHANGELOG/README/ROADMAP/Home/USAGE, версия `0.10.0`.

## 2. Операции рефлексии

| Операция | Что делает | Параметр |
| --- | --- | --- |
| `repeat` | Ребро, затронутое в ≥2 разных ходах эпизода, усиливается; `asserted → confirmed`. | `repeat_boost=1.10` |
| `conflict_triple` | Другое активное ребро того же слота с иным объектом: оба получают `validation="conflict"` и штрафуются. Аксиомы азбуки/самомодели исключены. | `conflict_penalty=0.95` |
| `conflict_slot` | Функциональный слот идентичности пользователя: старое значение → `stale`, новое → `asserted` (хронология по `(ход, позиция)`). | — |
| `reaction` | Если следующая реплика пользователя несёт негативный маркер парсера, активные рёбра предыдущего хода с источником `SELF` штрафуются. | `reaction_penalty=0.90` |
| `is_a_closure` | Двустороннее замыкание активных `is_a` вокруг новых рёбер эпизода; отсутствующая пара создаётся как `inferred` с весом `min` пути. | `max_is_a_depth=2` |

Слот = `relation_type`; для `RELATED_TO` учитывается
`metadata["label"]` (с синонимическим сравнением через
`label_matches`). Коэффициенты — только параметры конструктора
`Reflection`, не module-level константы.

Негативные маркеры реакции — только существующие данные парсера:
`_has_negation(text)` и слова `_EMOTION_LEXICON` с меткой из
`{"грусть","усталость","агрессия","тревога","обида"}`. Новых слов в
рефлексии нет.

## 3. Контракт

- `TurnRecord(turn_id, created_edge_ids, updated_edges, user_text,
  assistant_text, intent)`.
- `SessionEpisode(session_id, owner_id, started_at, ended_at, turns,
  episode_id)`; `ended_at` фиксируется при закрытии.
- `ReflectionEdgeChange(edge_id, before_weight, after_weight,
  before_status, after_status, operation)`, `operation ∈ {repeat,
  conflict_triple, conflict_slot, reaction, is_a_closure}`.
- `ReflectionReport(episode_id, modified, created, operations,
  event_id)`; `operations` всегда содержит все 5 ключей.
- Аудит-событие: узел `NodeType.EVENT` с `metadata["kind"] ==
  "reflection"` и полями `episode_id`, `session_id`, `operations`,
  `modified_edge_ids`, `created_edge_ids`, `timestamp`, `changes`.
- Идемпотентность: повторный `Reflection.run(episode)` возвращает
  восстановленный отчёт без повторных изменений графа; повторный
  `Dialogue.close_session()` возвращает тот же отчёт.
- `TurnResult` (frozen) расширен в конце полем
  `reflection: ReflectionReport | None = None`.

## 4. Проверка критериев приёмки (раздел 5)

| Критерий | Результат |
| --- | --- |
| 4 хода: работа в колледже; «я люблю кофе» ×2; новое место работы в том же слоте | `repeat=1` (кофе 0.55→0.605, `confirmed`), `conflict_slot=2` (колледж 0.55→0.05 `stale`, школа `asserted` 0.55). |
| «я живу в Москве» / «я живу в Питере» | `conflict_triple=2`: оба ребра `validation="conflict"`, вес 0.55→0.5225 (`<` базового). |
| Гриша + негативный маркер в следующей реплике | «ты меня обидел» + «мне грустно» → `reaction=1`, ребро `Гриша related_to обидел_…` 0.55→0.495. |
| `воробей is_a птица` + `птица is_a животное` | `is_a_closure=1`, создано `воробей is_a животное` с `inferred=True`, вес `0.55 = min(0.55, 0.55)`. |
| Нет LLM в рефлексии | `test_no_llm_in_reflection`: AST-импорты `reflection.py`/`episode.py` не содержат `ollama`/`requests`/`httpx`/`openai`/`aiohttp`/`litellm`/`urllib` и имён с `llm`. |
| Нет хардкода тем/слов | `test_no_hardcoded_topics`: в `reflection.py` нет подстрок «работа», «уволил», «москв», «питер», «кофе» (обыск без учёта регистра). |
| Только вес/статус существующих рёбер (+ `inferred` `is_a`) | Новые типы узлов не вводились; создаются только `inferred`-рёбра `is_a`. |
| Параметры, а не константы | `test_parameters_not_constants`: сигнатура конструктора и реальное влияние `repeat_boost`/`conflict_penalty`/`reaction_penalty`/`max_is_a_depth`. |
| Следующий ход видит изменения в `WorkingMemory` | После «пока» новый `Dialogue` на том же хранилище: «что я люблю?» → `кофе` в `memory` и в ответе. |

## 5. Тесты

10 unit в `tests/learning/test_reflection.py`:

1. `test_repeat_boosts_and_confirms_edge_touched_twice`
2. `test_conflict_triple_marks_and_penalizes_both_edges`
3. `test_conflict_slot_stales_old_value_and_asserts_new`
4. `test_reaction_penalizes_self_edge_after_negative_user_reply`
5. `test_is_a_closure_creates_inferred_edge`
6. `test_is_a_depth_limit`
7. `test_no_llm_in_reflection`
8. `test_no_hardcoded_topics`
9. `test_parameters_not_constants`
10. `test_empty_episode_reports_zero_operations_and_writes_event`

3 integration в `tests/integration/test_reflection_flow.py`:

1. `test_session_reflection_visible_in_next_turn_memory`
2. `test_reflection_event_and_episode_persisted`
3. `test_cli_reflect_command`

## 6. Регрессия и гейты

- `pytest -q`: **1040 passed, 6 skipped, 0 failed** (1046 тестов =
  1033 базовых + 13 новых M51; 6 локальных replay-тестов
  M46/M47.2/M48 пропущены через `skipif` из-за отсутствующих логов).
  В рабочей копии с незакоммиченными тестами пользователя
  BUG-008…011 (`tests/test_bug_008…011*.py`, 91 тест): **1131 passed,
  6 skipped**.
- `python -m scripts.run_eval`: **20/20 (100%)**.
- `python -m scripts.run_multi_turn`: **64/64 ходов, 5/5 сценариев**,
  инварианты графа **2/2**.

Изменения в существующих тестах не потребовались. Найденная при
прогоне регрессия M50 (`test_dialogue_old_nodes_leave_memory_after_
natural_window`, `test_old_nodes_do_not_surface_after_natural_window`)
исправлена в `Dialogue.close_session`: сиды рефлексии поднимает
следующая сессия, а не тот же `Dialogue` после закрытия, поэтому
остаточная активация прошлых ходов затухает как раньше.

## 7. Заметки и ограничения v0

- **`inferred`-рёбра** создаются только для активных `is_a`-цепочек
  длиной `2..max_is_a_depth` (по умолчанию 2). `derived_from` содержит
  id сид-ребра эпизода; при глубине >2 полный путь не раскладывается.
  В `is_a_closure` не участвуют `negated`/`retracted`/`stale` рёбра.
- **`stale`** — неактивный статус: `is_negated == True`, вес
  `MIN_WEIGHT`; старые значения слотов остаются в графе как история,
  но не всплывают в следующем ходе (`reflection_seed_nodes` берёт
  только активные рёбра).
- **`conflict_triple` и аксиомы:** bootstrap-рёбра азбуки (≈100) и
  самомодели (10) не штрафуются и не получают `validation="conflict"`,
  поэтому «ты глупый» не метит все черты Гриши.
- **Hebb при `learning=True`:** `updated_edges` включает hebb- и
  forgetting-касания существующих рёбер, поэтому `repeat` может
  срабатывать и на них. В тестах рефлексии используется
  `learning=False`; поведение с включённым обучением не запрещено и
  задокументировано.
- **`conflict_slot` фиксирует новое значение всегда** (в т. ч. если
  парсер уже поставил `asserted`), чтобы ребро гарантированно попало в
  сиды/контекст следующего хода.
- **CLI `reflect`** без `storage` создаёт `PostgresStorage`; с
  переданным `MemoryStorage` работает in-memory (используется в
  интеграционном тесте). `storage.close()` вызывается только для
  собственного хранилища.
- **Статус `stale` в API:** `STATUS_STALE` добавлен в
  `VALID_STATUSES`/`INACTIVE_STATUSES`; `KnowledgeGraph.set_status`
  переводит его в `MIN_WEIGHT`, как и прочие неактивные статусы.
- **Событие `session_episode`** пишется только при закрытии сессии
  (включая «пока»/«спать»/команду в `Dialogue.turn`, конец
  `chat --text`, выход из интерактивного CLI/agent). Сессии, не
  закрытые явно и не завершённые через CLI, эпизод в графе не
  оставляют — это осознанный выбор ради чистоты графа и совместимости
  с существующими тестами.
- **Не тронуты пользовательские изменения** в `griga/dialogue.py`
  (BUG-008/011), `griga/perception/*`, `griga/speech/*` и
  `bug-reports/`/`tests/test_bug_008…011*.py`: в коммиты ветки вошли
  только относящиеся к Reflection v0 хунки.
