# Решения архитектора (Стёпа) перед стартом 0.2

- **Дата:** 29.12.2026
- **Ветка/база:** `foundation`, коммит `bc38729` (артефакты 0.1), тег `v0.10.1` → `518569c`; `main` = `origin/main` = `985463a` (не трогать).
- **Вход:** `00-user-request.md`, `01-brief-stepa.md`, `11-freeze.md`, `12-llm-traces.md`, `13-debt-triage.*`, `14-regression-baseline.*`, `15-dead-code.*`, `16-self-model-note.md`, `10-stepa-plan.md`, `99-final-report.md`; проверено по дереву `518569c` (git show/grep).
- **Статус:** решения окончательные. Антон исполняет точечными коммитами после приёмки Даши/лида; `main` не трогается; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не трогаются. `.env` не читался и не цитировался.

## 0. Сводка решений

| № | Вопрос | Решение |
|---|---|---|
| 1 | `__version__` vs CHANGELOG | Вариант А с **неизменным тегом**: тег `v0.10.1` остаётся на `518569c` (не перевешивать); отдельный коммит `fix(version): sync __version__ to 0.10.1` в `foundation` (только `griga/__init__.py`); baseline JSON не перегенерировать. |
| 2 | D-03 `Mention` | Отдельный багфикс-коммит до 0.2: импортировать `Mention` в `griga/speech/generator.py` + строгий unit-тест. Уточнение: в Python 3.10 локальная аннотация не вычисляется, поэтому `NameError` в рантайме сейчас не возникает; дефект — undefined name (pyflakes) и хрупкость. |
| 3 | `архив` vs `выкинуть` | Убрать `архив` как отдельное решение; закрытые ранее 72 пункта → `выкинуть` с пометкой «закрыто ранее (ссылка на ADR/коммит)». Допустимые `decision`: `Phase 0.2`…`Phase 0.9`, `Phase 1`, `выкинуть`. |
| 4 | Phase 1 (22) | Подтверждены 11: 001, 003, 005, 006, 007, 009, 011, 106, 113, 228, 328. Переведены в `выкинуть` 11 (дубли/поглощены/узкие P3): 229, 205, 253, 254, 255, 256, 258, 272, 273, 311, 312. |
| 5 | `needs_manual` (7) | Все 7 разрешены сейчас: `excluded_dynamic` (не мёртвые — протокол/фреймворк/публичный Enum). Ответственный — архитектор (решение принято 29.12.2026, срок «до конца Phase 0» закрыт); Антон переносит статусы. |
| 6 | `.env` | Явная формулировка «известное ограничение: `.env` не сканировался; проверить вручную перед 0.5» в `12-llm-traces.md` (через правку генератора) и `11-freeze.md`; перегенерировать `map_llm_traces.py` и прогнать `--check`. |
| 7 | `excluded_dynamic` (выборка) | 12 записей проверено: 6 подтверждено, 6 спорных → 4 в `candidate` (GraphPattern, azbuka_case_sensitive_words, for_owner, neighbors), 2 в `needs_manual` (working_ttl_turns, xpos). Выявлен системный дефект: `static_refs` считает упоминания в docs/vendor. |

---

## 1. Версия `__version__ = "0.10.0"` vs CHANGELOG `[0.10.1]`

### Решение

**Вариант А с неизменным тегом**: тег `v0.10.1` **не перевешивать** и не пересоздавать; `__version__` синхронизировать отдельным коммитом в `foundation` до старта 0.2.

Обоснование:
1. **Целостность заморозки.** Тег `v0.10.1` — аннотированный, уже в `origin` (объект `ee36c65e…`, указывает на `518569c`). Перевес требует `git push --force origin v0.10.1`, меняет объект тега и ломает воспроизводимость для всех, кто уже сделал fetch. Правило: опубликованные теги не переписываются.
2. **Воспроизводимость baseline.** `14-regression-baseline.json` фиксирует `commit=518569c`, `tag=v0.10.1`; `11-freeze.md` фиксирует тот же коммит и объект тега. Перевес тега сделал бы эти метаданные ложными либо потребовал бы нового снимка (новый `created_at`, новый sha) — а baseline по смыслу является снимком «как есть» на момент заморозки.
3. **Отсутствие ложных метаданных у 0.2.** На `foundation` HEAD (`bc38729`, от которого стартует 0.2) `griga.__version__` = `0.10.0`, а CHANGELOG уже содержит `[0.10.1]`. Отдельный коммит `fix(version)` делает версию пакета на старте 0.2 честной (`0.10.1`) и не затрагивает замороженный коммит/тег. Коммит версии — пост-заморозочный коммит на `foundation`, он **не входит** в тег `v0.10.1`; это явно фиксируется в `11-freeze.md`.
4. `main` не трогается; на `origin` пушится только `foundation` (после зелёной приёмки/лида), без `--tags` и без `--force`.

### Команды Антону

```powershell
git switch foundation
git status --porcelain
# отредактировать griga/__init__.py: строку 4 -> __version__ = "0.10.1"
git diff -- griga/__init__.py
git add griga/__init__.py
git -c core.quotepath=false diff --cached --name-status
git commit -m "fix(version): sync __version__ to 0.10.1"
git show --stat --oneline HEAD
```

Ожидаемо: в коммите только `M griga/__init__.py`; никаких других файлов, `main` не менялся.

Проверка, что тег и main не тронуты:

```powershell
git rev-parse v0.10.1^{}
git cat-file -t v0.10.1
git ls-remote --tags origin v0.10.1
git rev-parse main
git rev-parse origin/main
```

Ожидаемо: `518569cc948eecb2db712810f4904e64ea9c5aee`, `tag`, объект тега `ee36c65e…` на origin, `main` и `origin/main` = `985463a…`. Никаких `git tag -f`, `git push --force`, `git tag -d` не выполнять.

### Метаданные baseline и `11-freeze.md`

- `14-regression-baseline.json` **не менять и не перегенерировать**: поля `commit=518569c`, `tag=v0.10.1`, `totals`, `turns`, `criterion` остаются валидными — коммит `fix(version)` не меняет поведение регрессии. Запускать только `.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --check` (без флагов записи, чтобы не менять `created_at`); ожидается `CHECK OK`.
- `14-regression-baseline.md` не трогать (генерируется скриптом; факт пост-заморозочного коммита отражается в `11-freeze.md`).
- В `11-freeze.md` в разделе «Известные расхождения» заменить пункт про `__version__` на формулировку:

> **Расхождение `__version__`/CHANGELOG — закрыто решением архитектора (29.12.2026, `pre0.2/10-stepa-decisions.md` §1):** на замороженном коммите `518569c` (тег `v0.10.1`) `griga/__init__.py` содержал `__version__ = "0.10.0"` при `CHANGELOG.md` `## [0.10.1] — 2026-12-27`. Тег `v0.10.1` **оставлен без изменений на `518569c`** (целостность заморозки и baseline); синхронизация версии выполнена отдельным пост-заморозочным коммитом `fix(version): sync __version__ to 0.10.1` в ветке `foundation` (изменён только `griga/__init__.py`). Метаданные `14-regression-baseline.json` (`commit=518569c`, `tag=v0.10.1`) остаются в силе без перегенерации.

---

## 2. D-03: `Mention` undefined в `griga/speech/generator.py:1402`

### Проверка факта

- `griga/speech/generator.py:8` — `from __future__ import annotations`; строка 1402: `definition_term: Mention | None = next(...)` — это **локальная аннотация переменной** внутри метода `Generator._ignorance_candidates`.
- В Python 3.10 аннотация локальной переменной не вычисляется и не сохраняется (проверено на `.venv`: функция с `x: UndefinedName | None = None` выполняется без `NameError`, `f.__annotations__ == {}`). Поэтому **в рантайме `NameError` на строке 1402 сейчас не возникает**, в том числе когда ветка выполняется. Утверждение «реальный `NameError` в рантайме» из `00-user-request.md` неточно; это статический дефект (`pyflakes`: `undefined name 'Mention'`), который станет рантайм-ошибкой при снятии `from __future__ import annotations` или при инструментальном вычислении аннотаций.
- `Mention` определён в `griga/perception/models.py:69`; в списке импорта `griga.perception.models` в `generator.py:21–32` его нет. Других `undefined name` в `pyflakes griga scripts tests` нет; есть только `unused import`/unused variable (см. ниже).

### Решение

**Отдельный багфикс-коммит до старта 0.2** (голос пользователя; минимальная правка + тест). В 0.2 не переносить.

### Минимальная правка

В `griga/speech/generator.py` в блок `from griga.perception.models import (...)` (строки 21–32) добавить `Mention` (например, после `EventInfo,` перед `ParseError,`):

```python
from griga.perception.models import (
    DESTINATION_PREPOSITIONS,
    EVENT_LABEL,
    PATH_NOUNS,
    SELF_LEMMA,
    USER_LEMMA,
    USER_NAME_LABEL,
    EventInfo,
    Mention,
    ParseError,
    ParseResult,
    Statement,
)
```

Ничего больше в `griga/` в этом коммите не менять (неиспользуемые импорты `Edge`, `lru_cache`, `GraphPattern` — не входят в задачу, см. ниже).

### Строгий unit-тест (падает до фикса, проходит после)

Добавить в `tests/test_generator.py` (или новый `tests/test_d03_mention_import.py`):

```python
def test_generator_imports_mention_for_definition_term():
    """D-03: Mention должен быть импортирован в генератор (pyflakes undefined name)."""
    import griga.speech.generator as generator_module
    from griga.perception.models import Mention

    assert generator_module.Mention is Mention
```

До фикса тест падает с `AttributeError: module 'griga.speech.generator' has no attribute 'Mention'`; после — проходит. Дополнительно можно (необязательно) добавить поведенческий smoke-тест, вызывающий `Generator._ignorance_candidates` на `ParseResult` с `Mention(..., features={"definition_term": "true"})`, чтобы закрепить ветку; он пройдёт и до фикса (аннотация не вычисляется), поэтому строгим доказательством служит именно тест выше + `pyflakes`.

### Команды и формулировка коммита

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_generator.py -q
.\.venv\Scripts\python.exe -m pyflakes griga
.\.venv\Scripts\python.exe -m pytest tests/test_m45_dialog_regression.py -q
.\.venv\Scripts\python.exe -m pytest -q
git add griga/speech/generator.py tests/test_generator.py
git -c core.quotepath=false diff --cached --name-status
git commit -m "fix(speech): import Mention in generator (D-03, pyflakes undefined name)"
```

Ожидаемо: `pyflakes griga` — `Mention` исчез, остаются только три `imported but unused` (`forgetting.py:14 Edge`, `constructions.py:13 lru_cache`, `generator.py:38 GraphPattern`); `tests/test_m45_dialog_regression.py` — 9 passed; полный `pytest -q` — 1171 passed, 6 skipped (до добавления теста) → с новым тестом **1172 passed, 6 skipped** (если добавлен один тест; зафиксировать фактическое число). Остальные три unused import в этот коммит не включать — это чистка блока 0.9.

---

## 3. «Архив» vs «выкинуть»: определения и правило пересборки триажа

### Определения (однозначно)

- **`Phase 0.<n>`** (`Phase 0.2` … `Phase 0.9`, `phase` = `0.2` … `0.9`) — пункт делается в конкретном блоке Phase 0; `phase` обязателен и совпадает с `decision`.
- **`Phase 1`** (`phase` = `1`) — пункт сознательно запланирован на этап после Phase 0 (утверждённый список Phase 1); это не «висит», фаза указана.
- **`выкинуть`** (`phase` = `—`) — пункт **не входит в план работ** и закрывается в реестре; имеет два подвида, различаемых в `rationale`:
  1. **закрыто ранее** (`status_before=closed`): уже сделано/закрыто ADR или коммитом (ссылка в `evidence`), не переоткрывается;
  2. **не делаем** (`status_before=open/partial`): продуктовый/внешний скоуп вне Phase 0/1 либо объединено с другим пунктом (в `rationale` указано, с каким).
- **`архив`** как отдельное решение **упраздняется**: он дублировал `выкинуть` для закрытых пунктов и создавал четвёртую+ категорию, скрывающую, что закрытый пункт не будет переоткрыт. «Отложено без фазы» запрещено.

### Правило пересборки `13-debt-triage.csv` / `.md` и `tools/triage_debt.py`

Разрешённые значения `decision`: `Phase 0.2`, `Phase 0.3`, …, `Phase 0.9`, `Phase 1`, `выкинуть`. Для `Phase …` — `phase` совпадает с номером; для `выкинуть` — `phase = "—"`. Значение `архив` недопустимо (валидатор должен падать).

Изменения в `tools/triage_debt.py`:
1. В `build_rows`: для `status == "closed"` ставить `decision="выкинуть"`, `phase="—"`, `rationale="закрыто ранее (status closed в docs/DEBT.md): не переоткрывается и не входит в план Phase 0/1."`, `evidence` — как раньше (`where` из DEBT.md).
2. В `validate`:
   - `decision` ∈ {`Phase 0.2`…`Phase 0.9`, `Phase 1`, `выкинуть`};
   - `status_before == "closed"` ⇒ `decision == "выкинуть"`; `decision == "архив"` — ошибка для любого статуса;
   - для `Phase …` заполнена и совпадает `phase`; для `выкинуть` `phase == "—"`; «позже» без фазы — ошибка;
   - `rationale`/`evidence` непустые.
3. В `md_bytes`:
   - в методологии заменить пункт 4: «`выкинуть` — закрытые ранее (status `closed`) и решённые не делать; `архив` не используется»;
   - в сводке добавить разбивку `выкинуть`: `закрыто ранее (closed) = 72`, `не делаем/объединено (open/partial) = 21`;
   - в разделе «Публичные проверки»/шейп не менять.
4. В `DECISIONS` обновить 11 записей из §4 (новые `decision=выкинуть`, `phase="—"`, rationale/evidence — см. таблицу §4).

Пересборка и проверка:

```powershell
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\triage_debt.py
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\triage_debt.py --check
```

Ожидаемо после пересборки (с учётом §4): `unique_ids=130 total_debt_rows=149 duplicates=19`;
`by_decision={'Phase 0.2': 3, 'Phase 0.3': 6, 'Phase 0.4': 5, 'Phase 0.5': 3, 'Phase 0.8': 2, 'Phase 0.9': 7, 'Phase 1': 11, 'выкинуть': 93}`;
`by_phase={'0.2': 3, '0.3': 6, '0.4': 5, '0.5': 3, '0.8': 2, '0.9': 7, '1': 11, '—': 93}`;
`by_status={'closed': 72, 'open': 51, 'partial': 7}`; `выкинуть_share=71.5%`; `CHECK OK`. Новый `sha256` CSV печатается скриптом и попадает в шапку `13-debt-triage.md`.

---

## 4. Просмотр Phase 1 (22 пункта)

| ID | Было | Решение | Обоснование |
|---|---|---|---|
| DEBT-001 | Phase 1 | **подтверждено** Phase 1 | Лицензия (MIT/Apache-2.0/GPL) — продуктово-юридическое решение до публичного релиза, не входит в Phase 0. |
| DEBT-003 | Phase 1 | **подтверждено** Phase 1 | Причинность/заземление (`вызывает`/`предшествует`/`необходимо_для`, циклы, критерии вывода) — семантический фундамент этапа 1; сюда же поглощаются 254 и 258. |
| DEBT-005 | Phase 1 | **подтверждено** Phase 1 | Калибровка порога реификации N=3 и лимита 100 узлов/такт требует реальной статистики после стабилизации фундамента. |
| DEBT-006 | Phase 1 | **подтверждено** Phase 1 | Канонизация синонимов и векторный порог близости — развитие семантики/эмбеддингов после Phase 0. |
| DEBT-007 | Phase 1 | **подтверждено** Phase 1 | Точные критерии `это`/`часть`/`свойство` требуют размеченного корпуса — вне Phase 0. |
| DEBT-009 | Phase 1 | **подтверждено** Phase 1 | Связь конструкций с намерениями в графе (`used_for`) — развитие модели графа. |
| DEBT-011 | Phase 1 | **подтверждено** Phase 1 | Критерий «навык готов» для eval-гейта — процессно-продуктовое решение, не блокирует фундамент. |
| DEBT-106 | Phase 1 | **подтверждено** Phase 1 | Поставка UDPipe-модели и полноценная анафора/кореференция — развитие восприятия; сюда поглощён DEBT-272. |
| DEBT-113 | Phase 1 | **подтверждено** Phase 1 | Полная модель времени событий (длительность, интервалы, повторные события) — развитие материализации. |
| DEBT-228 | Phase 1 | **подтверждено** Phase 1 | Отдельный лексикон определений/толкований для метаязыковых объяснений — развитие восприятия. |
| DEBT-328 | Phase 1 | **подтверждено** Phase 1 | Единый пункт мультиязычности: русскоязычные UDPipe/символический генератор/конструкции/азбука; сюда поглощён DEBT-205. |
| DEBT-229 | Phase 1 | **изменено → `выкинуть`** | P3-краевой разбор «типа/как бы/в смысле»; текущая честная граница приемлема, в Phase 0/1 не планируется, заводится заново при регрессии. |
| DEBT-205 | Phase 1 | **изменено → `выкинуть`** | Остаток полностью описан в самом DEBT-205 как DEBT-328 (русские UDPipe/шаблоны); дубль, поглощено DEBT-328. |
| DEBT-253 | Phase 1 | **изменено → `выкинуть`** | P3: несколько причин в одном предложении; узкий случай, текущий разбор одной причины достаточен; не в план Phase 1. |
| DEBT-254 | Phase 1 | **изменено → `выкинуть`** | В тексте DEBT.md прямо указано «часть DEBT-003»; объединено с DEBT-003. |
| DEBT-255 | Phase 1 | **изменено → `выкинуть`** | P3: полный набор фактов причины для отрицаний/третьего лица; хранение `metadata.phrase` приемлемо, не в план Phase 1. |
| DEBT-256 | Phase 1 | **изменено → `выкинуть`** | P3: эвристический краевой случай «Почему?» о негативном событии (syntax-режим работает); не в план Phase 1. |
| DEBT-258 | Phase 1 | **изменено → `выкинуть`** | Ветвление цепочки причин и сильнейшая связь — часть причинного вывода; объединено с DEBT-003. |
| DEBT-272 | Phase 1 | **изменено → `выкинуть`** | Кореференция «это» дословно входит в DEBT-106 («кореференция „это“ реализована упрощённо, полноценной анафоры нет»); дубль, поглощено DEBT-106. |
| DEBT-273 | Phase 1 | **изменено → `выкинуть`** | P3: редкие имена вне словаря pymorphy2 и длиннее 12 символов; низкая ценность, не в план Phase 1. |
| DEBT-311 | Phase 1 | **изменено → `выкинуть`** | P3: «Ты понял?» по всей истории с подтверждения — узкий нюанс; текущее поведение приемлемо, не в план Phase 1. |
| DEBT-312 | Phase 1 | **изменено → `выкинуть`** | P3: оценочные прилагательные и эллипсис — краевой случай парсера; честное поведение сохраняется, не в план Phase 1. |

Итого Phase 1: **11 пунктов** (001, 003, 005, 006, 007, 009, 011, 106, 113, 228, 328); переведено в `выкинуть` 11; закрытых ранее 72 → всего `выкинуть` 93 из 130 (71.5%). Ни один пункт не удаляется из `docs/DEBT.md` в 0.2 — правка реестра будет в 0.9 по утверждённому триажу.

Записи для `DECISIONS` в `triage_debt.py` (кратко; evidence сохранить по смыслу):
- 229 → `("выкинуть", "—", "P3: разговорные маркеры «типа/как бы/в смысле» — краевой случай; текущая честная граница приемлема, в план Phase 0/1 не входит.", "griga/perception/parser.py")`
- 205 → `("выкинуть", "—", "Остаток по тексту DEBT-205 совпадает с DEBT-328 (русские UDPipe/шаблоны); поглощено DEBT-328.", "docs/DEBT.md; ADR-041")`
- 253 → `("выкинуть", "—", "P3: несколько причин в одном предложении — узкий случай; текущего извлечения достаточно, не в план Phase 1.", "griga/perception/parser.py")`
- 254 → `("выкинуть", "—", "Часть DEBT-003 (указано в DEBT.md); объединено с DEBT-003.", "griga/thinking; ADR-013")`
- 255 → `("выкинуть", "—", "P3: полный набор фактов причины для отрицаний/третьего лица; metadata.phrase приемлемо, не в план Phase 1.", "griga/perception/materialize.py")`
- 256 → `("выкинуть", "—", "P3: эвристический краевой случай «Почему?» о негативном событии; syntax-режим работает, не в план Phase 1.", "griga/speech/intents.py")`
- 258 → `("выкинуть", "—", "Ветвление причин и сильнейшая связь — часть причинного вывода; объединено с DEBT-003.", "griga/speech/intents.py")`
- 272 → `("выкинуть", "—", "Дубль/часть DEBT-106 (кореференция «это» и анафора); поглощено DEBT-106.", "griga/dialogue.py; griga/perception/")`
- 273 → `("выкинуть", "—", "P3: редкие имена вне словаря pymorphy2 — низкая ценность, не в план Phase 1.", "griga/perception/morphology.py")`
- 311 → `("выкинуть", "—", "P3: «Ты понял?» по всей истории — узкий нюанс; текущее поведение приемлемо, не в план Phase 1.", "griga/dialogue.py; griga/speech/generator.py")`
- 312 → `("выкинуть", "—", "P3: оценочные прилагательные и эллипсис — краевой случай парсера; не в план Phase 1.", "griga/perception/parser.py")`

---

## 5. `needs_manual` (7 пунктов)

Все 7 разрешены архитектором **сейчас** (29.12.2026, до конца Phase 0), отдельных исполнителей/сроков не требуется — Антон переносит вердикты в `15-dead-code.json`/`.md`.

| Символ | Файл:строка | Вердикт | Обоснование | Ответственный / срок |
|---|---|---|---|---|
| `CONSTRUCTION` | `griga/graph/node.py:17` | `excluded_dynamic` (не мёртвый) | Член публичного `NodeType(str, Enum)`; зарезервирован под будущие конструкции, входит в схему типов; удаление не планируется. | Архитектор, решено 29.12.2026 |
| `exc_type` | `griga/storage/postgres.py:276` | `excluded_dynamic` (не мёртвый) | Параметр протокола `__exit__(self, exc_type, exc, tb)` менеджера контекста; требуется сигнатурой `with`. | Архитектор, решено 29.12.2026 |
| `daemon_threads` | `griga/visualization/server.py:258` | `excluded_dynamic` (не мёртвый) | Атрибут класса `ThreadingHTTPServer`; читается `socketserver`/`http.server`, не из кода проекта. | Архитектор, решено 29.12.2026 |
| `allow_reuse_address` | `griga/visualization/server.py:259` | `excluded_dynamic` (не мёртвый) | Атрибут класса `HTTPServer`, читается стандартной библиотекой при bind. | Архитектор, решено 29.12.2026 |
| `log_message` | `griga/visualization/server.py:274` | `excluded_dynamic` (не мёртвый) | Переопределение callback `BaseHTTPRequestHandler.log_message`; вызывается фреймворком (пустая реализация глушит лог). | Архитектор, решено 29.12.2026 |
| `do_GET` | `griga/visualization/server.py:280` | `excluded_dynamic` (не мёртвый) | Callback `BaseHTTPRequestHandler.handle_one_request` → вызывается фреймворком. | Архитектор, решено 29.12.2026 |
| `do_POST` | `griga/visualization/server.py:332` | `excluded_dynamic` (не мёртвый) | Callback `BaseHTTPRequestHandler.handle_one_request` → вызывается фреймворком. | Архитектор, решено 29.12.2026 |

Итог по 7: `needs_manual` = 0. С учётом §7 итоговые счётчики `15-dead-code.*`: `candidate=27`, `excluded_dynamic=61`, `needs_manual=2` (working_ttl_turns, xpos).

---

## 6. `.env`: формулировка «известное ограничение» и что перегенерировать

### Текст для `12-llm-traces.md` (пункт 3 методологии)

Заменить пункт 3 методологии на:

> 3. **Известное ограничение — `.env`:** локальный `.env` не сканировался по соображениям безопасности (файл содержит секреты, не отслеживается и указан в `.gitignore`); его содержимое не читалось и не цитировалось. Поэтому карта LLM-следов не гарантирует отсутствие LLM-переменных в локальном `.env`. **Перед блоком Phase 0 — 0.5 (LLM/стилист) требуется ручная проверка `.env` владельцем** на `OLLAMA_HOST`, `GRIGA_OLLAMA_*` и иные LLM-переменные — без вывода значений в артефакты. Шаблон `.env.example` просканирован полностью; LLM-паттернов в нём нет. Ограничение не блокирует 0.1/0.2.

Вставка делается в генераторе `bug-reports/phase0-01/tools/map_llm_traces.py` (строка ~248, `out.append("3. **\`.env\`:** ...")`), затем:

```powershell
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\map_llm_traces.py
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\map_llm_traces.py --check
```

Ожидаемо: `sha256 CSV` не меняется (`713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba`), `CHECK OK: csv_rows=1661 md_rows=1661 ...`; изменился только `12-llm-traces.md` (методология). Проверить: в CSV/MD нет строк с `.env` (кроме `.env.example`).

### Текст для `11-freeze.md`

В разделе «Политика `.env`» дополнить существующий абзац:

> **Известное ограничение:** `.env` не сканировался по соображениям безопасности (содержит секреты, не отслеживается); его содержимое не читалось и не цитировалось. Карта LLM-следов по нему неполна — проверить вручную владельцем на `OLLAMA_HOST`, `GRIGA_OLLAMA_*` и иные LLM-переменные **перед блоком 0.5**; `.env.example` просканирован полностью. Не блокер.

`11-freeze.md` — ручной MD-артефакт (генератора нет), перегенерировать ничего не нужно; после правки сверить, что дата/коммит/тег в шапке не изменились.

---

## 7. Выборочная проверка `excluded_dynamic` (12 записей из 60)

Проверено по дереву `518569c`: `git grep -n -w "<symbol>" 518569c -- griga scripts tests` и по всему дереву (docs/JS). Вывод: методика `static_refs` считает любые совпадения слова в дереве (включая `docs/`, `CHANGELOG.md`, vendor `d3.min.js` и продолжения многострочного импорта), поэтому часть `excluded_dynamic` — ложные исключения.

| Символ | Файл:строка | Почему исключён | Подтверждено/спорно | Что делать |
|---|---|---|---|---|
| `working_ttl_turns` | `griga/config.py:58` | `static_refs=2`: определение поля + конструктор `MemoryConfig(...)`; `config.toml:43` задаёт ключ, но **ни одного чтения поля в коде/тестах нет** | **спорно** (настройка не используется) | → `needs_manual`: проверить в 0.9 — подключить к WorkingMemory TTL или удалить поле и ключ; не мёртвый код в смысле «есть ссылки» |
| `GraphPattern` | `griga/speech/generator.py:38` (импорт) | pyflakes: unused import; «ref» — строка 40 того же многострочного `from ... import (...)` | **спорно** (ложное исключение) | → `candidate`: неиспользуемый импорт именно в `generator.py` (символ используется в других файлах); удалить импорт в 0.9 |
| `azbuka_case_sensitive_words` | `griga/graph/azbuka.py:395` | `static_refs=1` — только упоминание в `docs/adr/0048-azbuka.md:77`; в коде/тестах вызовов нет | **спорно** (docs ≠ код) | → `candidate`: кандидат в мёртвый код (либо осознанный публичный API — решить в 0.9) |
| `for_owner` | `griga/graph/graph.py:86` | `static_refs=1` — только `docs/ARCHITECTURE.md:85`; вызовов в коде/тестах нет | **спорно** | → `candidate`: проверить/удалить в 0.9 после ручного ревью |
| `neighbors` | `griga/graph/graph.py:317` | `static_refs=1` — совпадение в vendor `griga/visualization/static/vendor/d3.min.js`; вызовов нет | **спорно** (vendor ≠ код) | → `candidate`: кандидат в мёртвый код |
| `tb` | `griga/storage/postgres.py:276` | `static_refs=4` — посторонние совпадения; в коде только параметр `__exit__(self, exc_type, exc, tb)` | **подтверждено** (не мёртвый) | оставить `excluded_dynamic`, исправить обоснование: «параметр протокола `__exit__`, требуется сигнатурой» |
| `format` | `griga/visualization/server.py:274` | параметр `log_message(self, format, *args)` — override callback `BaseHTTPRequestHandler` | **подтверждено** (не мёртвый) | оставить `excluded_dynamic`, обоснование «параметр callback фреймворка `log_message`» |
| `first_failure` | `griga/evaluation/multi_turn.py:149` | `static_refs=2`: `scripts/run_multi_turn.py:91`, `tests/test_multi_turn.py:134` | **подтверждено** | оставить `excluded_dynamic` |
| `accepted` | `griga/validation/validator.py:42` | поле dataclass, 98 ссылок, используется в валидаторе и `tests/test_validation.py` | **подтверждено** | оставить `excluded_dynamic` |
| `last_llm_text` | `griga/dialogue.py:453` | пишется в `dialogue.py`, читается 6 тестами (`test_m30_llm_stylist.py`, `test_bug_012_speed.py`, `test_m48_dialog_regression.py`) | **подтверждено** | оставить `excluded_dynamic` |
| `truncate_all` | `griga/storage/postgres.py:262` | вызывается в `tests/test_graph_postgres.py:28,32,183` (и `memory.py:148` в тестах) | **подтверждено** | оставить `excluded_dynamic` |
| `xpos` | `griga/perception/syntax.py:33` | `static_refs=1` — присваивание в конструкторе `xpos=fields[4]`; чтений в коде/тестах нет | **спорно** (поле-данные UDPipe) | → `needs_manual`: решить в 0.9, оставлять ли поле как часть публичной структуры токена |

### Что сделать Антону по `15-dead-code.*`

1. В `tools/collect_dead_code.py` добавить явные `OVERRIDES` (ключ `(file, line, symbol)`) для 7 записей: 4 → `candidate` (GraphPattern, azbuka_case_sensitive_words, for_owner, neighbors), 2 → `needs_manual` (working_ttl_turns, xpos), плюс исправить обоснование у `tb` и `format` (остаются `excluded_dynamic`); все 7 `needs_manual` из §5 → `excluded_dynamic` с причиной «протокол/фреймворк/публичный Enum».
2. В методологию `15-dead-code.md` добавить пункт: «`static_refs` считается по всему дереву; упоминания в `docs/`, `CHANGELOG.md`, vendor JS и продолжения многострочных импортов не доказывают использование — при 0.9 пересчитать ссылки по `griga/`, `scripts/`, `tests/`». Не перепроводить все 60 сейчас (выборочная проверка выявила дефект; полный пересчёт — задача 0.9).
3. Пересобрать и проверить:

```powershell
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\collect_dead_code.py
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\collect_dead_code.py --check
```

Ожидаемо: `items=90 candidates=27 excluded_dynamic=61 needs_manual=2`; `CHECK OK`; новый `json_sha256` зафиксировать в шапке `15-dead-code.md` (генерируется скриптом). Ничего не удалять — удаление в 0.9.

---

## 8. Единый список задач Антону и проверки

1. **Коммит 1 (версия):** `fix(version): sync __version__ to 0.10.1` — только `griga/__init__.py`; тег `v0.10.1` не трогать; `main` не трогать.
2. **Коммит 2 (D-03):** `fix(speech): import Mention in generator (D-03, pyflakes undefined name)` — `griga/speech/generator.py` + тест; без трех unused import.
3. **Артефакты/скрипты (один или несколько точечных коммитов, явные пути):**
   - `11-freeze.md`: заменить пункт про `__version__` (текст §1), дополнить политику `.env` (текст §6).
   - `tools/map_llm_traces.py` + перегенерировать `12-llm-traces.md` (CSV sha не должен измениться); `--check`.
   - `tools/triage_debt.py` + перегенерировать `13-debt-triage.csv/.md` (новые 11 решений, `архив`→`выкинуть`, ожидаемые счётчики §3); `--check`.
   - `tools/collect_dead_code.py` + перегенерировать `15-dead-code.json/.md` (оверрайды §5/§7, счётчики 27/61/2); `--check`.
   - `bug-reports/phase0-01/pre0.2/10-stepa-decisions.md` — этот файл (коммит делает лид после приёмки; Антон не редактирует).
   - При необходимости кратко обновить `17-anton-report.md` разделом «решения pre0.2 исполнены» с фактическими хешами/выводом.
4. **Проверки после правок:**
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_m45_dialog_regression.py -q
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pyflakes griga
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\map_llm_traces.py --check
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\triage_debt.py --check
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\collect_dead_code.py --check
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --check
```
Ожидаемо: регрессия 25 реплик — 9 passed; полный pytest — 1171+1 passed, 6 skipped (зафиксировать фактические числа; baseline не менялся); `pyflakes griga` без `Mention`; все `--check` — OK; `capture_regression_baseline.py --check` — CHECK OK (baseline не перегенерирован).
5. **Границы:** не использовать `git add -A/.`, `git restore/stash/clean`; не трогать 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/`; не править `scripts/` и `docs/` (кроме разрешённых артефактов `bug-reports/phase0-01/**` и `griga/__init__.py`, `griga/speech/generator.py`, теста); `.env` не открывать и не цитировать; коммиты — только с явными путями; пуш — после зелёной приёмки Даши/лида, только `origin foundation` (без `--tags`/`--force`), `main`/`origin/main` = `985463a`.
6. **Публикация:** после приёмки Даши и фикса замечаний лид коммитит `pre0.2/10-stepa-decisions.md` (и при необходимости доп. файлы `pre0.2/`) и пушит `foundation`; тег `v0.10.1` остаётся на `518569c`.
