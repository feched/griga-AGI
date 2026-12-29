# План архитектора — Стёпа. Блок Phase 0 — 0.1 «Инвентаризация и заморозка»

**Статус:** рабочий документ-задание для Антона (исполнение) и Даши (приёмка).
**База:** `00-source-plan-0.1.md`, `01-brief-stepa.md`; факты по репозиторию проверены 29.12.2026 (HEAD `518569c`, ветка `feature/dialogue-p0`).
**Границы 0.1:** только фиксация «как есть». Не правим `griga/`, `tests/`, `scripts/`, `docs/`; не удаляем мёртвый код и LLM; не трогаем `main`; не решаем тактику self-model; кода в продукт не добавляем (вспомогательные генераторы — только в `bug-reports/phase0-01/tools/`).

---

## 1. Решения по 8 вопросам

### В1. Формат и место артефактов
Все артефакты — в `bug-reports/phase0-01/`. Машинные — JSON/CSV, читаемые — Markdown; для карты LLM и триажа DEBT дублируем md (для чтения) + CSV (для проверки и повторного использования). Точные имена — в §3.

### В2. Детерминированность baseline
`tests/test_m45_dialog_regression.py` полностью детерминирован: `MemoryStorage`, `Dialogue(..., learning=False)`, `Verifier` без LLM, фиксированный список из 25 реплик, порядок ходов задан списком. Поэтому фиксируем **и то, и другое**:
- **frozen-снимок (для v0.10.1):** для каждой реплики — текст ответа, `response_sha256`, `intent`, `verification.allowed`, `verification.message`, `parse.facts()` (тройки S/R/O + `label` + `status`) и `last_unknown_words`, если доступны.
- **структурная подпись** `struct_sha256` = sha256 от стабильного JSON `{intent, allowed, facts[tripes: subject.lemma, relation.value, object.lemma, label, status]}`.
- **Что сравниваем после 0.5 (realizer вместо символического текста):**
  1. *Обязательный гейт (структура):* `pytest tests/test_m45_dialog_regression.py -q` зелёный; `allowed == True` на всех 25; `intent` совпадает с эталоном; `facts` не содержат новых речевых актов и не теряют факты `имя`/`создатель`; запрещённые леммы (`биоток`, ложное «всё понятно» при непустом unknown) отсутствуют. Сравнение `struct_sha256` — жёсткое для контрольных реплик; для остальных — покомпонентное (intent/allowed/facts), т.к. после 0.5 LLM может добавить промежуточные claims.
  2. *Информационное (текст):* `diff` ответов baseline ↔ после 0.5 прикладывается к отчёту 0.5 и ревьюится архитектором; равенство `response_sha256` не требуется, но каждое изменение текста должно иметь объяснение (промпт/стилист).
Не фиксируем seed/температуру: LLM в этом прогоне не участвует.

### В3. Формальный критерий «прошло» и кто определяет
Критерий определяет **архитектор (Стёпа)** — он зафиксирован здесь и в `14-regression-baseline.json.criterion`; Антон его применяет, Даша проверяет, менять критерий «по факту» нельзя (изменение — только новой ревизией плана).
- **Уровень блока (гейт 0.1):** `pytest tests/test_m45_dialog_regression.py -q` → 9 passed, 0 failed, 0 skipped; все 25 реплик `allowed is True`.
- **Уровень реплики (PASS):** `allowed is True` И выполнено контрольное утверждение для этой реплики (таблица ниже) И `response_sha256` совпадает с baseline-снимком v0.10.1 (для снимка «как есть»). Любое расхождение хеша при `allowed=True` — `WARN` (отражено в отчёте), `allowed=False` или провал контрольного утверждения — `FAIL` с причиной.
- **Контрольные утверждения по номерам реплик (1-based):**

| № | Ожидание |
|---|---|
| все 1–25 | `allowed == True`; нет `биоток`; если unknown непуст — нет «всё понятно» |
| 3 | `intent == check_understanding`; «не всё» или «не разобрал» |
| 6, 18, 24 | `intent == dialogue_meta` |
| 7 | `intent == small_talk`; «поговорим» в ответе |
| 10 | факт `имя` с объектом `саша` |
| 11 | `intent == запомнить_факт`; факт с `label == создатель` |
| 12, 21, 22 | `intent == confirm_creator`; «создатель» и («говорил» или «сказал») |
| 15 | факт `is_a` (`создатель` → `человек`); нет «случай» |
| 16 | в ответе есть «создатель» и «гриш» |
| 17 | `intent == объяснить_непонимание`; нет «всё понятно»; есть «биошок» |
| 23 | `intent == answer_identity`; ответ ровно «Ты — Саша.» |

Всё остальное (вне списка) проходит по `allowed` + хеш.

### В4. Команда запуска регрессии
Команда **уже есть** и задокументирована в `docs/DIALOG_REGRESSION.md`:
```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_m45_dialog_regression.py -q
```
Отдельного CLI «regression25» нет и в 0.1 **не заводим** (это был бы код в `scripts/`/`griga/` — запрещено). Тонкий PowerShell-обёртку для снимка кладём как вспомогательный инструмент в `bug-reports/phase0-01/tools/run_regression.ps1` (3 команды: pytest-селектор, `run_eval`, `run_multi_turn`); на 0.9 хвоста не остаётся.

Сопутствующие команды для справки (не обязательный гейт 0.1, но фиксируем результат в приложении baseline):
```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\run_eval.py
.\.venv\Scripts\python.exe scripts\run_multi_turn.py
```

### В5. Инструменты мёртвого кода
Достаточно: `vulture` + `pyflakes` + `grep`/`git grep` + скан динамики (`__import__`, `importlib`, `getattr`, `globals`, `eval`, `exec`, `runpy`, `pkgutil`, `import_module`). **Дополнительно** — `coverage` (ветки, `--branch`) как вспомогательное доказательство: модуль/ветка с 0% выполнения помечается, но приговор только при отсутствии статических и динамических ссылок. Если инструменты не установлены — `python -m pip show vulture pyflakes coverage`; при отсутствии Антон ставит их в локальное `.venv` (не в `requirements.txt`) или, если сети нет, фиксирует ограничение и заменяет vulture/pyflakes на AST-сканер в `tools/dead_code_scan.py` (разрешён как вспомогательный). Удаление — строго в 0.9.

### В6. Триаж DEBT: кто решает и как фиксирует обоснование
- Решение по каждому пункту принимает **архитектор (Стёпа)**; итоговый реестр утверждает **lead/пользователь**. Антон заполняет и проверяет таблицу, решения не меняет; спорные пункты помечает `needs_architect` и выносит в сообщение, не оставляя «висит».
- Формат: отдельный артефакт `13-debt-triage.md` + `13-debt-triage.csv` (сам `docs/DEBT.md` в 0.1 не редактируем — это документация продукта; правка DEBT.md произойдёт на 0.9 по утверждённому триажу).
- Колонки: `id`, `section`, `summary`, `status_before`, `priority`, `decision`, `phase`, `rationale`, `evidence`.
- Допустимые значения `decision`: `Phase 0.<n>` (конкретный блок 0.1–0.9), `выкинуть`, `архив` (только для уже `closed`). «Позже» без конкретной фазы запрещено: если фаза не ясна — `выкинуть` с обоснованием либо `Phase 0.9`/конкретный блок. Для `phase` при `decision=выкинуть/архив` — `—`.
- Правила маршрутизации по умолчанию: LLM/стилист/промпты/роутер → `Phase 0.5`; мёртвый код/чистка → `Phase 0.9`; ACL/self/trust ADR → `Phase 0.2`/`Phase 0.8`; Postgres/транзакции/миграции/безопасность данных → `Phase 0.3–0.4` (или конкретный блок из плана фазы, указать явно); продукт/интерфейсы/внешние каналы → `Phase 0.9` только если это удаление, иначе `выкинуть` или конкретная фаза `Phase 1`; дубли/устаревшие документы → `Phase 0.9` или `выкинуть`. Каждое обоснование — 1–2 предложения с ссылкой на файл/тест/коммит в `evidence` (или `—`, если чисто продуктовое).
- Статус `closed` — решение `архив`, обоснование «закрыто (ссылка на ADR/коммит из DEBT.md)». Ни одного пустого `decision`/`rationale`.

### В7. Полнота grep: скрытые файлы, зависимости, бинарники, кириллица
Гарантии метода (описаны в методологии `12-llm-traces.md`):
1. **Источник истины — дерево коммита `518569c`:** `git ls-files -z` + чтение через `git show 518569c:<path>` (или `git grep` по коммиту). Это автоматически включает все отслеживаемые файлы, в т.ч. dotfiles (`.env.example`, `.gitignore`) и папки с точкой (`.github/`, если появится; проверено — `.github` в репозитории сейчас отсутствует, зафиксировать это), `pyproject.toml`, `requirements.txt`, `data/*.json`, `bug-reports/*.md`.
2. **Удалённые в рабочей копии файлы** читаются из коммита (не из диска) — карта не зависит от состояния рабочей копии.
3. **`.env`:** содержимое не читаем и не цитируем (секреты). Фиксируем отдельной строкой методологии: `.env` существует, не отслеживается (`.gitignore`), инвентаризация по содержанию не проводится; шаблон `.env.example` сканируется полностью.
4. **Untracked файлы вне git** (включая личный txt в `docs/` и нашу папку `phase0-01/`) в карту не входят; их имена не перечисляем — только правило исключения «сканируется дерево коммита v0.10.1».
5. **Бинарники:** для каждого файла проверка на `\x00` в первых 8 КБ; бинарник сканируется как latin1/bytes на ASCII-паттерны, результат помечается `binary=true`; если совпадений нет — фиксируется в методологии список расширений/файлов, признанных бинарными. `data/*` бинарные (если есть) не парсим как текст.
6. **Кириллица и регистр:** скан на Python (не PowerShell `Select-String`) с чтением UTF-8 (`errors="replace"`), fallback cp1251 при ошибке декодирования; паттерны регистронезависимые с `casefold`, включая кириллические варианты: `ollama`, `saiga`, `сайга`, `qwen`, `llm`, `ллм`, `stylist`, `стилист`, `model_router`, `модельный роутер`, `языковая модель`. Отдельно — поиск по именам файлов.
7. **Контроль полноты:** скрипт печатает счётчики: сколько файлов просмотрено (`tracked_n`), сколько бинарных, сколько с ошибкой чтения; сумма строк CSV = сумма строк в md-таблице; повторный запуск даёт тот же sha256 CSV (детерминированная сортировка `path, line`). Плюс контрольный пример: заведомо найденные файлы `griga/speech/stylist.py`, `tests/test_m30_llm_stylist.py`, `README.md`, `docs/adr/042-*` (если существует) должны присутствовать.

### В8. Срок 1–2 дня
Нереалистичен для «все 6 артефактов + приёмка Даши + пуш» без спешки: один только baseline-снимок со схемой, скриптом и перепроверкой детерминированности — ~0,5 дня. **Реалистичный срок — 3 рабочих дня:**
- Д1: заморозка (тег/ветка) + карта LLM-следов + черновик триажа DEBT.
- Д2: baseline 25 реплик + список мёртвого кода + note self-model + сборка `17-anton-report.md`.
- Д3: замечания Даши/Стёпы, точечные исправления артефактов (не кода), пуш тега и ветки, финальный отчёт.

**Если жёсткий дедлайн 2 дня — урезаем (приоритет DoD сохраняется):** (1) откладываем справочные прогоны полного `pytest`/`run_eval`/`run_multi_turn` (не входят в DoD); (2) DEBT — только md-таблица без CSV; (3) мёртвый код — без `coverage`, только vulture+pyflakes+grep+динамика; (4) baseline — JSON+md без отдельного `tools/run_regression.ps1`. Нельзя урезать: тег/ветку, полноту LLM-карты, решение по каждому DEBT, baseline-снимок с критерием, список мёртвого кода, self-model note, проверку «main не тронут».

---

## 2. Пошаговые задачи Антону

> Перед началом: не делать `git add -A`, `git add .`, `git restore`, `git checkout -- .`, `git stash -u`, `git clean`. Любые действия с git — только по явным путям. В рабочей копии уже есть 17 показанных как удалённые файлов `bug-reports/*.md` (в HEAD они есть; в брифе указано 18 — сверить фактическим `git status`, трогать/восстанавливать/стейджить их нельзя) и untracked личный txt в `docs/` — не открывать, не индексировать, не пушить, имя в артефактах не приводить.

### Ш0. Подготовка и инвентаризация рабочей копии (10 мин)
```powershell
git status --porcelain
git rev-parse HEAD
git branch --show-current
git remote -v
```
Ожидаемо: HEAD `518569c`, ветка `feature/dialogue-p0`, origin `https://github.com/feched/griga-AGI.git`, 17 строк ` D bug-reports/...`, untracked `bug-reports/phase0-01/` и личный txt в `docs/`. Зафиксировать вывод (без содержимого `.env` и без имён личных файлов) в `17-anton-report.md`.

Создать рабочую папку артефактов и инструментов (она уже untracked, создавать файлы можно):
```powershell
New-Item -ItemType Directory -Force bug-reports\phase0-01\tools | Out-Null
```

### Ш1. Заморозка: тег `v0.10.1` + ветка `foundation` (15 мин)
```powershell
git log -1 --format="%H %s" 518569c
git tag -l "v0.10.1*"
git tag -a v0.10.1 518569c -m "Phase 0.1 foundation snapshot: v0.10.1 (registry baseline, 25-reply regression)"
git tag -n2 v0.10.1
git rev-list -n1 v0.10.1
git cat-file -t v0.10.1
```
Ожидаемо: `v0.10.1` — аннотированный тег (`tag`), указывает на `518569c...`, в сообщении тега есть «v0.10.1»; существующий `v0.10.1-dialogue-p0` не трогать. Если тег `v0.10.1` уже создан с ошибкой — не перезаписывать вслепую, доложить lead; если указывает не на `518569c` — остановиться.

Ветка (текущая ветка на том же коммите, переключение безопасно и удалённые в рабочей копии файлы остаются unstaged):
```powershell
git switch -c foundation 518569c
git branch --show-current
git rev-parse foundation
git status --porcelain
```
Ожидаемо: `foundation`, `518569c`, в `git status` по-прежнему только ` D bug-reports/*.md` и untracked. Пушить пока не нужно (после зелёной приёмки, см. Ш7).

Записать `11-freeze.md` (по шаблону §3.1): коммит, тег, ветка, remote, `git status` до/после, факт расхождения `__version__="0.10.0"` (`griga/__init__.py`) и секции CHANGELOG `[0.10.1] — 2026-12-27` — **не исправлять**, зафиксировать как известное расхождение и вынести решение в 0.2/отдельный шаг.

### Ш2. Карта LLM-следов (0,5 дня)
1. Написать `bug-reports/phase0-01/tools/map_llm_traces.py`: читает дерево коммита `518569c` (`git ls-files -z`, `git show 518569c:<path>`), классифицирует по §3.2, пишет `12-llm-traces.csv` и `12-llm-traces.md` (md генерировать тем же скриптом или собрать из CSV), печатает сводку по категориям и sha256 CSV.
2. Запуск:
```powershell
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\map_llm_traces.py
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\map_llm_traces.py --check
```
`--check` — повторный прогон, сверяет sha256 CSV и печатает контрольные файлы (`griga/speech/stylist.py` и др.). Ожидаемо: ненулевое число строк; в категории `код` есть `griga/speech/stylist.py`; `конфиг` — `.env.example`, `pyproject.toml`, `requirements.txt`; `документация` — `README.md`, `docs/ARCHITECTURE.md`; `история` — `CHANGELOG.md`, `docs/adr/**`, `bug-reports/**`. Проверить: нет строк с содержимым `.env`; число строк CSV = строкам таблицы md; `git status --porcelain` не изменился (файлы только в untracked `phase0-01/`).
3. Если скрипт по какой-то причине недоступен — fallback `git -c core.quotepath=false grep -n -I -E ... 518569c` с `--encoding` и ручной классификацией, но результат всё равно в CSV/md (CSV генерировать через Python из вывода).

### Ш3. Триаж `docs/DEBT.md` (0,5 дня)
1. Написать `bug-reports/phase0-01/tools/triage_debt.py`: парсит таблицы `docs/DEBT.md` (из коммита `518569c`, не из рабочей копии), извлекает строки с ID `DEBT-*`, заполняет каркас решений из словаря решений (Стёпа даёт решения в `13-debt-triage.md`; Антон переносит их в CSV либо скрипт читает встроенный словарь — допустимо), пишет `13-debt-triage.csv` и `13-debt-triage.md` (сводки: всего, по решениям, по фазам, доля `выкинуть`).
2. Решения по умолчанию — по правилам §1-В6; для спорных пунктов, где нельзя однозначно выбрать фазу, — `needs_architect: <id, вопрос>` в отчёт и сообщение Стёпе; в CSV — временно `decision=needs_architect` **недопустим в финале**: до приёмки все строки должны иметь финальное решение, поэтому такие пункты решаются через сообщение архитектору.
3. Проверка:
```powershell
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\triage_debt.py --check
```
Ожидаемо: число строк = числу ID в DEBT.md; ни одной пустой `decision`/`rationale`; для `decision` со значением `Phase 0.x` заполнена `phase`; нет строки со словом «позже» без фазы; для `closed` — `архив`; для остальных — конкретное решение. Проверить выборочно 5 строк против DEBT.md (ID, приоритет, статус совпадают).

### Ш4. Baseline регрессии 25 реплик (0,5 дня)
1. Убедиться, что окружение работает:
```powershell
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pytest --version
.\.venv\Scripts\python.exe -m pytest tests/test_m45_dialog_regression.py -q
```
Ожидаемо: `9 passed` (или зафиксировать фактический результат; если красный — это известное падение, записать в baseline с причиной, не чинить в 0.1).
2. Написать `bug-reports/phase0-01/tools/capture_regression_baseline.py`: воспроизводит fixture из `tests/test_m45_dialog_regression.py` (тот же `Config(memory=MemoryConfig(top_k=8))`, `Dialogue(KnowledgeGraph(MemoryStorage()), config, learning=False)`, `Verifier(parser=dialogue.parser, graph=dialogue.graph, language="ru")`, те же 25 `TEXTS` — импортировать `TEXTS` из теста или продублировать с указанием источника; **импорт из теста предпочтителен**, файл теста не менять), для каждой реплики пишет поля §3.4 в `14-regression-baseline.json` и генерирует `14-regression-baseline.md` (таблица 25 строк + сводка + критерий + известные падения).
   - `response_sha256 = sha256(response.encode("utf-8")).hexdigest()` по точному тексту без нормализации.
   - `struct_sha256 = sha256(json.dumps({"intent":..., "allowed":..., "facts":[{"s":..,"r":..,"o":..,"label":..,"status":..}]}, ensure_ascii=False, sort_keys=True, separators=(",",":")).encode("utf-8")).hexdigest()`.
   - `facts` получать из `turn.parse.facts()` (если атрибута нет — пустой список с пометкой `facts_available=false`).
   - `unknown_words` — из `dialogue.last_unknown_words` после хода (или `getattr`), если доступно.
   - `meta`: commit, tag, command, python version, pytest version, platform, факт наличия UDPipe-модели (проверить файлы `griga/perception/`/`data/` на модель, не скачивать).
3. Запустить дважды и сравнить sha256 JSON без поля `created_at` (проверка детерминированности):
```powershell
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --out bug-reports\phase0-01\14-regression-baseline.json --md bug-reports\phase0-01\14-regression-baseline.md
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --check
```
Ожидаемо: 25 записей; `--check` подтверждает совпадение детерминированного содержимого и печатает `total=25 allowed=N failed=K`; для каждой реплики применён критерий §1-В3, у непрошедших заполнена `reason`; в `criterion` записана таблица контрольных утверждений. Приложение (по желанию, если время): хвост полного `pytest -q`, вывод `scripts/run_eval.py`, `scripts/run_multi_turn.py` — отдельным разделом md, не в JSON-гейте.
4. Не редактировать `tests/test_m45_dialog_regression.py` и не менять `griga/`.

### Ш5. Список мёртвого кода (0,5 дня)
1. Проверить инструменты:
```powershell
.\.venv\Scripts\python.exe -m pip show vulture pyflakes coverage
```
Если чего-то нет — установить в локальное `.venv` (`python -m pip install vulture pyflakes coverage`) и записать версии в отчёт; при отсутствии сети — fallback `tools/dead_code_scan.py` (AST: определения модулей/функций/классов/констант без ссылок в дереве `griga/` + скан динамики), ограничение отметить.
2. Прогоны (сохранить сырые выводы в `bug-reports/phase0-01/tools/raw/`: `vulture.txt`, `pyflakes.txt`, `dynamic_grep.txt`, `coverage.txt`):
```powershell
.\.venv\Scripts\python.exe -m vulture griga --min-confidence 60 --sort-by-size | Out-File -Encoding utf8 bug-reports\phase0-01\tools\raw\vulture.txt
.\.venv\Scripts\python.exe -m pyflakes griga scripts tests | Out-File -Encoding utf8 bug-reports\phase0-01\tools\raw\pyflakes.txt
git -c core.quotepath=false grep -n -E "__import__|importlib|getattr|setattr|globals\(|eval\(|exec\(|runpy|pkgutil|import_module" 518569c -- "*.py" | Out-File -Encoding utf8 bug-reports\phase0-01\tools\raw\dynamic_grep.txt
.\.venv\Scripts\python.exe -m coverage run --branch -m pytest -q -x --co -q 2>$null; .\.venv\Scripts\python.exe -m coverage run --branch -m pytest -q | Out-File -Encoding utf8 bug-reports\phase0-01\tools\raw\coverage_run.txt
.\.venv\Scripts\python.exe -m coverage report -m | Out-File -Encoding utf8 bug-reports\phase0-01\tools\raw\coverage.txt
```
(Если полный прогон долгий — ограничиться `coverage run --branch -m pytest tests/test_m45_dialog_regression.py` и пометить в отчёте; coverage вспомогательный. Не оставлять `.coverage` в git — он в `bug-reports/phase0-01/tools/raw/` или удалить после отчёта; сам файл `.coverage` не индексировать.)
3. Кандидатов собирать только с инженерным доказательством: (а) нет статических обращений в коммите `518569c` (проверка `git grep -n -w "<symbol>" 518569c` + поиск в строках/JSON/конфигах), (б) нет динамических ссылок по `dynamic_grep`-паттернам, (в) опционально — нулевое покрытие. Кандидаты, у которых есть динамическая ссылка — в раздел «не мёртвый, причина»; сомнительные — в «требует ручной проверки» с указанием, что not deleted.
4. Написать `tools/collect_dead_code.py` (агрегирует vulture/pyflakes/coverage в JSON) или собрать `15-dead-code.json`/`15-dead-code.md` вручную по схеме §3.5. Проверка: каждая запись имеет `proof.static_refs=0`, список `proof.dynamic_patterns_checked`, `proof.dynamic_hits` (пусто/адреса), `evidence` (команда/файл/строка vulture/coverage). **Ничего не удалять.**

### Ш6. Self-model note и отчёт Антона (15 мин)
- `16-self-model-note.md`: короткая фиксация — «тактика ухода от статического seed self-model в динамику переносится в блок 0.2; в 0.1 не решается; код/ADR не менялись». Ссылка на `docs/DEBT.md` DEBT-257/DEBT-259/DEBT-260 (open/partial, решения по ним — в `13-debt-triage.*`).
- `17-anton-report.md`: что сделано, команды и фактические результаты, что не сделано/ограничения, список открытых вопросов Стёпе/lead, подтверждение «main не тронут», «17 удалённых bug-reports не стейджились», «личный untracked txt не индексировался», расхождение `__version__`/CHANGELOG, версии инструментов, пути артефактов.
- Проверить, что в `bug-reports/phase0-01/` нет случайных файлов (`.coverage`, временные), а `git status --porcelain` показывает только ожидаемые untracked артефакты и прежние ` D`.

### Ш7. Упаковка в git (после приёмки Даши/Стёпы)
Только явные пути; помнить про ` D` файлы:
```powershell
git switch foundation
git status --porcelain
git add bug-reports/phase0-01/00-source-plan-0.1.md bug-reports/phase0-01/01-brief-stepa.md bug-reports/phase0-01/02-brief-anton.md bug-reports/phase0-01/03-brief-dasha.md bug-reports/phase0-01/10-stepa-plan.md bug-reports/phase0-01/11-freeze.md bug-reports/phase0-01/12-llm-traces.md bug-reports/phase0-01/12-llm-traces.csv bug-reports/phase0-01/13-debt-triage.md bug-reports/phase0-01/13-debt-triage.csv bug-reports/phase0-01/14-regression-baseline.json bug-reports/phase0-01/14-regression-baseline.md bug-reports/phase0-01/15-dead-code.md bug-reports/phase0-01/15-dead-code.json bug-reports/phase0-01/16-self-model-note.md bug-reports/phase0-01/17-anton-report.md bug-reports/phase0-01/20-dasha-report.md bug-reports/phase0-01/21-dasha-scenarios.md bug-reports/phase0-01/tools
```
(Если какие-то файлы ещё не готовы — добавлять их по мере готовности; Dasha-файлы может добавить Даша или Антон после приёмки, по договорённости; **не** использовать `git add bug-reports/` целиком — там удалённые файлы.)
Проверка индекса ПЕРЕД коммитом:
```powershell
git -c core.quotepath=false diff --cached --name-status
```
Ожидаемо: только `A` (или `M` для файлов внутри `bug-reports/phase0-01/`, если они уже отслеживались) пути `bug-reports/phase0-01/**`; **ни одной строки `D`/`M` для `bug-reports/*.md` вне `phase0-01`, ни одного пути `docs/`**. Если появилось лишнее — `git restore --staged <лишний путь>` (только индекс, рабочую копию не восстанавливать) и повторить проверку.
```powershell
git commit -m "docs(phase0.1): inventory artifacts and v0.10.1 foundation baseline"
git log -1 --stat
```
Пуш (после зелёной приёмки; не `--tags`, не `main`):
```powershell
git push origin v0.10.1
git push -u origin foundation
git ls-remote --tags origin v0.10.1
git ls-remote --heads origin foundation
git rev-parse origin/main
git rev-parse main
```
Ожидаемо: на origin есть аннотированный `v0.10.1` (указывает на `518569c`) и `refs/heads/foundation`; `origin/main` по-прежнему `985463a`, локальный `main` — `518569c`. При отказе сети/авторизации: не форсировать и не менять remote; сообщить blocker в `17-anton-report.md`/lead, локальные тег и ветка сохранены.

---

## 3. Спецификация артефактов

Все пути — относительно `H:\GRISHA\griga-v01\bug-reports\phase0-01\`. Кодировка всех текстовых файлов — UTF-8 без BOM; PowerShell-выводы писать `-Encoding utf8`. CSV — RFC 4180, разделитель `,`, первая строка — заголовки, поле с `,`/`"` в кавычках, сортировка детерминированная.

### 3.1 `11-freeze.md`
Разделы: дата/время; коммит `518569c...`; ветка `foundation` (создана от `518569c`); аннотированный тег `v0.10.1` (тип, объект, сообщение); существующий `v0.10.1-dialogue-p0`; до/после `git status --porcelain` (сводка по статусам, без имён личных файлов); remote; «main не тронут» (локальный `518569c`, `origin/main` `985463a`); известные расхождения: `griga/__init__.py` `__version__="0.10.0"` vs `CHANGELOG.md` `[0.10.1] — 2026-12-27` (не исправлялось); отсутствие `.github/`; политика: `.env` не сканируется.

### 3.2 `12-llm-traces.csv` + `12-llm-traces.md`
CSV-колонки (порядок фиксирован):
`file,line,match,excerpt,category,subsystem,binary`
- `file` — путь от корня репозитория (`/`), как в `git ls-files`;
- `line` — 1-based номер строки (для совпадений в имени файла — `0`);
- `match` — какой из паттернов сработал (`ollama`, `saiga`, `qwen`, `llm`, `stylist`, `model_router`, кириллические варианты, `filename`);
- `excerpt` — обрезанный контекст ≤160 символов, без переносов строк;
- `category` — строго одно из: `код`, `конфиг`, `документация`, `история`;
- `subsystem` — `griga`, `tests`, `scripts`, `data`, `docs`, `root`, `bug-reports` и т.п.;
- `binary` — `true`/`false`.

Правила категоризации:
- **код** — `griga/**/*.py`, `scripts/**/*.py`, `tests/**/*.py` (тесты — код; отличаются в `subsystem`), вспомогательные `.py` в корне, если есть.
- **конфиг** — `.env.example`, `pyproject.toml`, `requirements*.txt`, `*.ini`, `*.cfg`, `*.toml`, `*.yaml`/`*.yml`, `data/**/*.json`, иные `*.json` вне `tests/` и `docs/`.
- **документация** — `README.md`, `docs/ARCHITECTURE.md`, `docs/USAGE.md`, `docs/GLOSSARY.md`, `docs/DIALOG_REGRESSION.md`, `docs/VISION.md`, `docs/Home.md`, `docs/README.md`, прочие `.md` в корне и docs, не попавшие в «историю».
- **история** — `CHANGELOG.md`, `docs/adr/**`, `docs/DEBT.md`, `docs/ROADMAP.md`, `bug-reports/**` (включая `bug-reports/phase0-01/**`? — артефакты 0.1 исключить из скана, чтобы не было самореференции: сканируется дерево `518569c`, где их нет).

`12-llm-traces.md`: шапка (коммит, дата, команда, скрипт), методология и фильтры (§1-В7), сводная таблица по категориям (`категория | строк-совпадений | файлов`), таблица всех совпадений (те же колонки), список просмотренных бинарников/ошибок чтения, отметка о бинарном контроле детерминированности (sha256 CSV).

### 3.3 `13-debt-triage.csv` + `13-debt-triage.md`
CSV-колонки:
`id,section,summary,status_before,priority,decision,phase,rationale,evidence`
- `section` — буква/название раздела DEBT.md (`A`, `B`, `C`, `C2`…`C8`, `D`, `Закрытые долги`);
- `summary` — краткое название вопроса (≤120 символов, без переноса);
- `decision` — `Phase 0.x` | `выкинуть` | `архив`; `phase` — конкретная (`0.2`, `0.5`, `0.8`, `0.9`, `1`, …) для `Phase 0.x`/`Phase 1`, иначе `—`;
- `rationale` — 1–2 предложения, без «позже» без фазы;
- `evidence` — файл:строка / тест / коммит / ADR или `—`.
`13-debt-triage.md`: методология, сводка по `decision`/`phase`, полная таблица, раздел «пункты, требующие решения архитектора» (если остались — в финале должен быть пуст).

### 3.4 `14-regression-baseline.json` + `14-regression-baseline.md`
JSON-схема:
```json
{
  "schema": "regression_baseline_v1",
  "name": "regression_baseline_v0.10.1",
  "created_at": "ISO-8601",
  "tag": "v0.10.1",
  "commit": "518569cc948eecb2db712810f4904e64ea9c5aee",
  "command": ".venv\\Scripts\\python.exe -m pytest tests/test_m45_dialog_regression.py -q",
  "environment": {"python": "…", "pytest": "…", "platform": "…"},
  "pytest": {"nodeid": "tests/test_m45_dialog_regression.py", "passed": 9, "failed": 0, "skipped": 0, "exit_code": 0},
  "criterion": {
    "version": "criterion_v1",
    "author": "архитектор Стёпа",
    "text": "…",
    "control_assertions": {"3": "check_understanding …", "…": "…"},
    "forbidden_response_substrings": ["биоток"],
    "forbidden_when_unknown_nonempty": ["всё понятно"]
  },
  "totals": {"turns": 25, "allowed": 25, "pytest_pass": 9, "pytest_fail": 0, "known_failures": 0},
  "turns": [
    {
      "index": 1,
      "text": "…",
      "intent": "…",
      "response": "…",
      "response_sha256": "…",
      "struct_sha256": "…",
      "allowed": true,
      "verifier_message": "",
      "facts": [{"subject": "…", "relation": "…", "object": "…", "label": "…", "status": "…"}],
      "unknown_words": [],
      "status": "PASS",
      "reason": null
    }
  ]
}
```
- `status` ∈ `PASS` | `WARN` | `FAIL`; `WARN` — только расхождение хеша при `allowed=True` без провала контрольного утверждения (для v0.10.1 baseline ожидается отсутствие WARN, если `--check` стабилен); `FAIL` — `allowed=False` или провал контрольного утверждения, `reason` обязателен.
- `pytest`-поля брать из фактического прогона (если 9/9 зелёные — зафиксировать; если нет — записать фактические числа и известные падения в md, статус блока блокирующий).
- `14-regression-baseline.md`: шапка (коммит/тег/команда/окружение/время), критерий «прошло» (§1-В3, таблица контрольных утверждений), сводка «25 реплик: allowed N, FAIL K, известные падения (список с причиной)», таблица 25 строк: `№ | реплика (сокр.) | intent | allowed | ответ/хеш | статус | причина`, приложение с результатами `pytest`/`run_eval`/`run_multi_turn` (если запускались), инструкция воспроизведения.

### 3.5 `15-dead-code.md` + `15-dead-code.json`
JSON-схема:
```json
{
  "schema": "dead_code_inventory_v1",
  "commit": "518569c",
  "tools": {"vulture": "…", "pyflakes": "…", "coverage": "…", "python": "…"},
  "summary": {"candidates": 0, "excluded_dynamic": 0, "needs_manual": 0},
  "raw_artifacts": ["tools/raw/vulture.txt", "tools/raw/pyflakes.txt", "tools/raw/dynamic_grep.txt", "tools/raw/coverage.txt"],
  "items": [
    {
      "symbol": "имя",
      "kind": "function|class|module|method|constant|file",
      "file": "griga/…py",
      "line": 123,
      "category": "module|function|class|import|constant",
      "status": "candidate|excluded_dynamic|needs_manual",
      "proof": {
        "static_refs": 0,
        "static_check_command": "git grep -n -w … 518569c",
        "dynamic_patterns_checked": ["__import__", "importlib", "getattr", "globals", "eval", "exec", "runpy", "pkgutil", "import_module"],
        "dynamic_hits": [],
        "vulture_confidence": 80,
        "coverage_percent": 0
      },
      "evidence": "vulture.txt:…; coverage.txt:…"
    }
  ]
}
```
`15-dead-code.md`: методология (команды, версии, ограничения при отсутствии инструментов), сводка, таблица кандидатов (`символ | файл:строка | вид | доказательство: static_refs=0, dynamic=0, vulture=…, coverage=… | вывод`), таблица «исключено динамикой», таблица «требует ручной проверки», явная строка «ничего не удалялось; удаление — блок 0.9».

### 3.6 `16-self-model-note.md`
5–10 строк: дата, коммит, формулировка «Тактика ухода от статического seed self-model в динамику переносится в блок Phase 0 — 0.2; в 0.1 не проектируется и не решается», ссылки на DEBT-257/259/260 и на решения триажа по ним, отметка «код, тесты, ADR не изменялись».

### 3.7 `17-anton-report.md`
Список выполненных шагов Ш0–Ш7, фактические выводы ключевых команд, ссылки на артефакты, отклонения/ограничения, открытые вопросы (в т.ч. `__version__`), подтверждение чистоты git-границ, статус пуша (если ещё не пушили — явно «ожидает приёмки Даши/Стёпы»).

### 3.8 `20-dasha-report.md`, `21-dasha-scenarios.md`, `tools/*`
См. §4.

---

## 4. Требования к Даше (приёмка 0.1)

Даша пишет формальные сценарии в `bug-reports/phase0-01/21-dasha-scenarios.md` (для каждого ТС: цель, предусловия, шаги с командами, ожидаемый результат, способ фиксации) и отчёт о прогоне в `bug-reports/phase0-01/20-dasha-report.md` (таблица `ТС | PASS/FAIL | факт | доказательство (вывод/файл/строка)`). Даша проверяет только артефакты и git-состояние, **код не правит**, тесты продукта не меняет; найденные дефекты артефактов возвращает Антону/Стёпе списком, не исправляя сама.

### ТС-01. Заморозка
- Проверить: `git cat-file -t v0.10.1` = `tag`; `git rev-list -n1 v0.10.1` = `518569cc948eecb2db712810f4904e64ea9c5aee`; `git rev-parse foundation` = тот же коммит; на origin после пуша `git ls-remote --tags origin v0.10.1` и `git ls-remote --heads origin foundation` непустые и указывают на `518569c`; `git rev-parse origin/main` = `985463a`; `git rev-parse main` = `518569c`; `v0.10.1-dialogue-p0` на месте.
- Проверить: в коммите `foundation` (`git show --name-status --format= HEAD`) только пути `bug-reports/phase0-01/**` (плюс допустимые новые файлы), нет изменений/удалений `griga/`, `tests/`, `scripts/`, `docs/`, `main` и нет удалённых `bug-reports/*.md` вне `phase0-01`; `git show --name-only HEAD` не содержит личных файлов из `docs/` (проверять по факту, не перечисляя их).
- Проверить: `11-freeze.md` фиксирует расхождение `__version__`/CHANGELOG и что `main` не тронут.

### ТС-02. Карта LLM-следов
- Запустить `tools/map_llm_traces.py --check` (или повторный прогон) — sha256 CSV совпадает, счётчики просмотренных файлов >0, есть контрольные файлы (`griga/speech/stylist.py`, `tests/test_m30_llm_stylist.py`, `README.md`, `docs/DEBT.md`/`docs/adr` в истории).
- Проверить: все 4 категории непустые; `category` только из допустимого множества; нет строк с содержимым `.env`/секретами; суммы md = CSV; в методологии описаны `.env.example`, `pyproject.toml`, `requirements.txt`, `.github` (отсутствует), бинарники, кириллица; поиск по кириллице подтверждён (например, паттерн `стилист`/`ллм` даёт совпадения в документации/коде, если они есть; отсутствие — обосновано счётчиком).

### ТС-03. Триаж DEBT
- Проверить соответствие `13-debt-triage.csv` ↔ `docs/DEBT.md` на коммите `518569c`: все ID `DEBT-*` покрыты ровно один раз; `status_before`/`priority` совпадают; у каждой строки непустые `decision` и `rationale`; `decision` ∈ {`Phase 0.x`, `выкинуть`, `архив`}; для `Phase 0.x` заполнена `phase`; нет формулировок «позже» без фазы; `closed` → `архив`; сводки в md сходятся с CSV.

### ТС-04. Baseline регрессии
- Выполнить команду `pytest tests/test_m45_dialog_regression.py -q` на коммите `fundation`/`518569c` — зафиксировать результат (ожидается 9 passed); сравнить с `14-regression-baseline.json.pytest`.
- Проверить JSON: схема, 25 `turns`, у каждого `index`, `text`, `intent`, `response`, `response_sha256`, `struct_sha256`, `allowed`, `facts`, `status`, `reason` для FAIL; пересчитать sha256 первых 3 реплик и 2 контрольных (напр. #10, #23) — совпадает; повторный запуск capture-скрипта `--check` даёт те же хеши (детерминированность).
- Проверить критерий в JSON/md: таблица контрольных утверждений совпадает с §1-В3; все 9 утверждений соответствуют `tests/test_m45_dialog_regression.py`; известные падения перечислены с причиной; итоговое `allowed` = 25/25 (или явно зафиксирован FAIL с причиной и это блокирует DoD).
- Проверить: тест `tests/test_m45_dialog_regression.py` и `griga/` не изменены (`git diff origin/main..foundation -- tests griga scripts docs` пуст).

### ТС-05. Мёртвый код
- Выборочно (3 записи из `15-dead-code.json`) перепроверить: `git grep -n -w "<symbol>" 518569c` пуст (кроме определения), `dynamic_grep.txt` не содержит ссылки на символ, raw-файлы существуют и непусты; список `dynamic_patterns_checked` полон; `status=candidate` имеет `static_refs=0` и пустой `dynamic_hits`; ничего не удалено (diff не содержит удалений в `griga/`).
- Зафиксировать ограничение, если vulture/pyflakes/coverage не установлены и использован AST-fallback.

### ТС-06. Self-model note
- Проверить наличие `16-self-model-note.md`, дословную фиксацию переноса в 0.2, отсутствие решения тактики и отсутствие новых ADR/правок кода (дифф).

### ТС-07. Гигиена объёма и границ
- `git diff --name-status origin/main..foundation` (или `origin/main..HEAD`) — только `A` в `bug-reports/phase0-01/**`; нет `D`/`M` для 17 удалённых `bug-reports/*.md`; нет случайных файлов (`.coverage`, `raw` допустим в `tools/raw`, `.env` отсутствует); `git status --porcelain` в рабочей копии не показывает новых стейджев; `origin/main` и `main` не изменились; личный untracked txt не в индексе/истории.
- Проверить `17-anton-report.md`: перечислены ограничения, открытые вопросы, подтверждения границ; все имена артефактов соответствуют §3.

Итог Даши: `20-dasha-report.md` с итогом «0.1 принят / не принят», перечнем FAIL и точными ссылками на доказательства. Пуш в `feched/griga-AGI` выполняется только после «принят».

---

## 5. Риски и запасные ходы

| Риск | Проявление | Запасной ход |
|---|---|---|
| Удалённые в рабочей копии `bug-reports/*.md` попали в индекс/коммит | `git add -A`/`git commit -a`; в `diff --cached` строки `D bug-reports/...` | Никогда не использовать `-A`/`.`/`-a`; перед коммитом `git diff --cached --name-status`; если лишнее в индексе — `git restore --staged <путь>` (только индекс; рабочую копию не восстанавливать) и поправить коммит новым коммитом (не amend после пуша). Файлы из HEAD читать `git show 518569c:<path>`, а не с диска |
| Untracked личный txt в `docs/` попал в коммит/пуш | `git status` после коммита показывает его в истории | Не добавлять `docs/`; проверять `git show --name-only HEAD` и `git ls-tree -r --name-only foundation`; имя не приводить в артефактах; если попал до пуша — пересобрать коммит без него (amend до пуша), после пуша — не переписывать историю, доложить lead |
| Расхождение `__version__="0.10.0"` vs CHANGELOG `[0.10.1]` | тег `v0.10.1` не соответствует `__version__` | Зафиксировать в `11-freeze.md`/`17-anton-report.md`; не менять в 0.1; вынести решение в 0.2 (либо отдельный коммит версии до Phase 0-релиза); в приёмке Даша проверяет только фиксацию, не исправление |
| `.env` содержит секреты/LLM-ключи; скан может их засветить | вывод в артефактах | `.env` не читать/не цитировать; сканировать только `.env.example`; в методологии явно указать исключение; заглушки вида `***` запрещены |
| Кириллица ломается в консоли/файлах (PS5.1 читает UTF-8 как cp1251) | кракозябры в md/CSV, ложные пропуски grep | Python-скрипты с `encoding="utf-8"`, PowerShell `-Encoding utf8`, `[Console]::OutputEncoding=[Text.Encoding]::UTF8`; в паттернах и латиница, и кириллица; `git -c core.quotepath=false`; контрольный поиск по заведомо кириллическому слову («стилист»/«ллм») с фиксацией результата |
| Скрытые файлы пропущены (`dotfiles`, `.github/`, `pyproject.toml`, `requirements.txt`) | карта неполная | Скан только по `git ls-files` коммита `518569c` (включает все отслеживаемые dotfiles), отдельный вывод «просмотрено N файлов, M бинарных»; зафиксировать отсутствие `.github/`; контрольные файлы в `--check` |
| Бинарники/не-UTF-8 ломают скан | падение скрипта или пропуск | Определение бинарности по `\x00` в первых 8 КБ, чтение `bytes` с latin1-поиском ASCII-паттернов и пометкой `binary=true`; вывод списка нечитаемых файлов, а не молчаливый пропуск |
| Регрессия недетерминирована (изменение зависимостей, UDPipe-модель, дата) | хеши плавают между прогонами | `--check` дважды до фиксации; фиксировать версии Python/pytest/модели в `environment`; если различия — найти источник (например, дата в событиях), зафиксировать как известное ограничение baseline, не подгонять хеши; критерий PASS по контрольным утверждениям остаётся, хеш помечается `WARN` |
| В тесте красные при текущем HEAD | `pytest` не 9/9 | Это известное падение: записать фактический результат и причину в `14-regression-baseline.md`; не чинить в 0.1; доложить Стёпе/lead — блокирующий вопрос для приёмки |
| Инструменты (vulture/pyflakes/coverage) недоступны/нет сети | нет отчётов | Fallback AST-сканер `tools/dead_code_scan.py` + `git grep`/dynamic grep; ограничение явно записать; coverage помечается «недоступно», DoD не блокируется (coverage вспомогательный) |
| Тег `v0.10.1` уже существует/указывает не туда | ошибка заморозки | Проверить до создания; не перезаписывать; доложить lead, остановить пуш; запасной вариант — создать заново только с явного согласия после проверки, что тег не запушен |
| Нет доступа к push (сеть/авторизация) | `git push` failed | Локальные тег/ветка/коммит сохранить; в отчёте — blocker и точные команды для повтора; приёмку Даши провести по локальному `foundation`; не менять remote/не использовать токены в логах |
| Срок 1–2 дня соблюсти нельзя | спешка, пропуск проверок | Перейти на план 3 дней; если дедлайн жёсткий — урезать по §1-В8 (только вспомогательное, DoD не урезать) |
| Спорный пункт DEBT без явной фазы | «висит»/`needs_architect` в финале | Сразу вопрос Стёпе через `team_message`; до ответа строка не считается финальной; fallback-решение: `Phase 0.9` для чистки/дублей, `выкинуть` с обоснованием для продуктовых вне Phase 0 |
| Правка кода под видом артефакта (`scripts/`/`tests/`) | нарушение границ 0.1 | Все генераторы — только в `bug-reports/phase0-01/tools/`; Даша проверяет `git diff ... -- griga tests scripts docs` = пусто |

---

## 6. Definition of Done 0.1 — проверяемый чек-лист

| # | Критерий DoD | Как проверить (команда/артефакт) | Статус |
|---|---|---|---|
| 1 | Аннотированный тег `v0.10.1` и ветка `foundation` существуют на удалённом репозитории | `git cat-file -t v0.10.1` = `tag`; `git rev-list -n1 v0.10.1` = `518569c`; `git ls-remote --tags origin v0.10.1`; `git ls-remote --heads origin foundation`; ТС-01/ТС-07 | ☐ |
| 2 | Карта LLM-следов полная: файл, строка, категория | `12-llm-traces.csv`/`.md`; `tools/map_llm_traces.py --check` (детерминированный sha256, контрольные файлы, 4 категории, методология по В7); ТС-02 | ☐ |
| 3 | `DEBT.md` с решением у каждого пункта; ни одного «висит»; «позже» — с фазой | `13-debt-triage.csv`/`.md`; `tools/triage_debt.py --check`; сверка всех ID; ТС-03 | ☐ |
| 4 | `regression_baseline_v0.10.1`: снимок, формальный критерий «прошло», известные падения отмечены | `14-regression-baseline.json`/`.md`; `pytest tests/test_m45_dialog_regression.py -q`; `tools/capture_regression_baseline.py --check`; 25 turns, `criterion` = §1-В3; ТС-04 | ☐ |
| 5 | Список мёртвого кода с инженерным доказательством (статика + динамика) | `15-dead-code.json`/`.md` + `tools/raw/*`; выборочная проверка 3 записей; ТС-05 | ☐ |
| 6 | Тактика self-model зафиксирована как «уходит в 0.2» | `16-self-model-note.md`; ТС-06 | ☐ |
| 7 | Основная ветка не тронута | `git rev-parse main` = `518569c`; `git rev-parse origin/main` = `985463a`; ТС-01/ТС-07 | ☐ |
| 8 | Границы объёма соблюдены: в коммите `foundation` только `bug-reports/phase0-01/**`; нет изменений `griga/`, `tests/`, `scripts/`, `docs/`; удалённые `bug-reports/*.md` не в индексе; личные untracked-файлы не в индексе/истории | `git diff --name-status origin/main..foundation`; `git show --name-status HEAD`; `git status --porcelain`; ТС-07 | ☐ |
| 9 | Артефакты и отчёты на месте, приёмка Даши зелёная | `17-anton-report.md`, `20-dasha-report.md`, `21-dasha-scenarios.md`; все ТС-01…ТС-07 = PASS | ☐ |
| 10 | Фактические ограничения и расхождения зафиксированы (версия/CHANGELOG, `.env` не сканировался, отсутствие `.github`, ограничения инструментов) | `11-freeze.md`, `12-llm-traces.md` (методология), `17-anton-report.md` | ☐ |
