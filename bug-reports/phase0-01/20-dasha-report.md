# Отчёт о приёмке блока Phase 0 — 0.1 — Даша (тестировщик)

**Дата прогона:** 2026-12-29. **Репозиторий:** `H:\GRISHA\griga-v01`.
**HEAD:** `518569cc948eecb2db712810f4904e64ea9c5aee`, ветка `foundation`. **Коммит/пуш Ш7:** не выполнялись
(по состояниию на момент проверки) — коммит и пуш ожидают приёмки; удалённые проверки отмечены как «ожидает пуша».
**Сценарии:** `21-dasha-scenarios.md` (ТС-01…ТС-07). **Python:** `.\.venv\Scripts\python.exe` (Python 3.10.11).

## Итоговая таблица

| ТС | PASS/FAIL | факт | доказательство |
|---|---|---|---|
| ТС-01 Заморозка | **PASS** (локально; удалённая часть — ожидает пуша) | `v0.10.1` — аннотированный тег на `518569c`; `foundation` на `518569c`; `v0.10.1-dialogue-p0` на месте; `main` = `origin/main` = `985463ae…` (не изменены); `11-freeze.md` фиксирует расхождение `__version__`/CHANGELOG и «main не тронут» | Вывод git (см. §ТС-01); `11-freeze.md` стр. 8–15, 25–35; `git ls-remote` — пусто (ожидает пуша) |
| ТС-02 Карта LLM-следов | **PASS** | `map_llm_traces.py --check` → `CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d7956…`; `tracked_n=271`, `binary_n=3`, `read_errors_n=0`; 4 категории непустые (код 1060/70, конфиг 11/1, документация 143/10, история 447/30); строк `.env` нет; контрольные файлы 10/10; md = CSV; методология по §1-В7 на месте | Вывод `--check`; независимый пересчёт CSV/md (см. §ТС-02); `12-llm-traces.csv`, `12-llm-traces.md` |
| ТС-03 Триаж DEBT | **PASS** | В `docs/DEBT.md@518569c`: 149 строк таблиц с ID, 130 уникальных ID; CSV: 130 строк / 130 уникальных, пропусков 0, лишних 0; недопустимых/пустых решений 0; `Phase*` с заполненной фазой 0 нарушений; `closed`→`архив` 100%; `needs_architect`/«висит»/«позже» — 0; сводка md = CSV | Вывод `triage_debt.py --check`; независимый разбор `docs/DEBT.md` из `git show` (см. §ТС-03); `13-debt-triage.csv/.md` |
| ТС-04 Baseline регрессии | **PASS** | `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → `9 passed, 36 warnings`; JSON: 25 turns, allowed 25/25, PASS 25, FAIL/WARN 0; пересчёт `response_sha256` и `struct_sha256` совпал для всех 25 (в т.ч. №1–3, №10, №23); контрольные утверждения §1-В3 — 0 нарушений; `TEXTS` = тест; `capture_regression_baseline.py --check` → `CHECK OK` (нормализованное сравнение без `created_at` совпало; md совпал) | Вывод pytest и `--check`; независимый пересчёт хешей/утверждений (см. §ТС-04); `14-regression-baseline.json/.md`; полный `pytest` → `1171 passed, 6 skipped` |
| ТС-05 Мёртвый код | **PASS** | `collect_dead_code.py --check` → `CHECK OK: items=90 candidates=23`; статусы: candidate 23, excluded_dynamic 60, needs_manual 7; у всех кандидатов `static_refs=0`, `dynamic_hits=[]`, 9 паттернов, есть `evidence`; raw-файлы существуют и непусты (vulture 72 стр., pyflakes 20, dynamic_grep 69, coverage 20 447 Б); выборочный `git grep` подтвердил отсутствие ссылок; удалений нет | Вывод `--check`; таблица выборки (см. §ТС-05); `15-dead-code.json/.md`, `tools/raw/*` |
| ТС-06 Self-model note | **PASS** | `16-self-model-note.md` содержит дословную фиксацию переноса в Phase 0 — 0.2, ссылки на `DEBT-257/259/260` и решения `Phase 0.2`, отметку «код, тесты, ADR не изменялись»; дифф по `griga/tests/scripts/docs` пуст; новых ADR нет | Цитата `16-self-model-note.md` стр. 4–12; `git diff --name-status 518569c -- griga tests scripts docs` пуст |
| ТС-07 Гигиена объёма и границ | **PASS** (до коммита/пуша Ш7; пустой дифф — ожидаемо) | `git status --porcelain`: 17 ` D bug-reports/*.md` (не в индексе) + `?? bug-reports/phase0-01/` + 1 личный untracked в `docs/` (имя не приводится); `git diff --cached --name-only` пуст; `git diff --name-status origin/main..foundation` пуст (коммита Ш7 ещё нет); `main`=`origin/main`=`985463a`; `.env` не отслеживается; `git diff 518569c -- griga tests scripts docs` пуст; `17-anton-report.md` содержит все обязательные разделы | Вывод git (см. §ТС-07); `17-anton-report.md`; `git ls-tree -r --name-only foundation` |

**Итог: 0.1 принят** (локальная приёмка: ТС-01…ТС-07 = PASS). Коммит/пуш Ш7 ещё не выполнялись —
удалённая часть ТС-01 (наличие `v0.10.1` и `foundation` на `origin` через `git ls-remote`) отмечена как
**«ожидает пуша»**; после пуша Даша (по запросу лида) повторяет только удалённые проверки и проверяет
состав коммита Ш7. Блокирующих дефектов не найдено.

---

## ТС-01. Заморозка — фактические результаты

Команды и вывод (2026-12-29):

```text
git rev-parse HEAD                 -> 518569cc948eecb2db712810f4904e64ea9c5aee
git branch --show-current          -> foundation
git cat-file -t v0.10.1            -> tag
git rev-list -n1 v0.10.1           -> 518569cc948eecb2db712810f4904e64ea9c5aee
git tag -n2 v0.10.1                -> v0.10.1  Phase 0.1 foundation snapshot: v0.10.1 (registry baseline, 25-reply regression)
git rev-parse foundation           -> 518569cc948eecb2db712810f4904e64ea9c5aee
git rev-list -n1 v0.10.1-dialogue-p0 -> 518569cc948eecb2db712810f4904e64ea9c5aee
git tag -l "v0.10.1*"              -> v0.10.1, v0.10.1-dialogue-p0
git rev-parse main                 -> 985463ae54930f37b4c214bc2c44ab7726e57c85
git rev-parse origin/main          -> 985463ae54930f37b4c214bc2c44ab7726e57c85
git remote -v                      -> origin https://github.com/feched/griga-AGI.git (fetch/push)
git show --name-status --format="" HEAD -> A    docs/reports/DIALOGUE_P0_REPORT.md
git ls-remote --tags origin v0.10.1    -> (пусто; ожидает пуша)
git ls-remote --heads origin foundation -> (пусто; ожидает пуша)
```

- Аннотированный тег `v0.10.1` на `518569c` — подтверждено (`tag`, сообщение содержит «v0.10.1»).
- Ветка `foundation` создана от `518569c`; текущая ветка — `foundation`. Существующий тег
  `v0.10.1-dialogue-p0` не тронут (на `518569c`).
- `main` и `origin/main` оба `985463ae54930f37b4c214bc2c44ab7726e57c85` — в ходе 0.1 не изменялись.
  Расхождение с текстом планирующего документа (там ожидался локальный `main` = `518569c`) честно
  зафиксировано Антоном в `11-freeze.md` (стр. 25–31) и `17-anton-report.md` (стр. 15–19): `main` —
  merge-коммит PR #2, дерево `main` идентично дереву `518569c` (`git diff --stat 518569c main` пуст).
  Это не дефект заморозки; вопрос подтверждения — в открытых вопросах Антона (№4).
- `git show --name-status HEAD` сейчас показывает исторический коммит `518569c` (`A docs/reports/DIALOGUE_P0_REPORT.md`),
  так как упаковочный коммит Ш7 ещё не создан. Это ожидаемо до коммита/пуша; удалённые проверки и
  проверка состава коммита Ш7 — после пуша.
- `11-freeze.md` фиксирует: дату/время, коммит `518569c`, аннотированный тег `v0.10.1`, ветку
  `foundation`, нетронутый `v0.10.1-dialogue-p0`, remote, статусы до/после, «main не тронут»,
  расхождение `__version__ = "0.10.0"` vs `CHANGELOG [0.10.1] — 2026-12-27` (не исправлялось),
  отсутствие `.github/`, политику `.env` (не сканируется).

**Вердикт по ТС-01:** PASS (локально); удалённая часть — ожидает пуша.

---

## ТС-02. Карта LLM-следов — фактические результаты

```text
map_llm_traces.py --check:
commit=518569c tracked_n=271 binary_n=3 read_errors_n=0 rows=1661
  код: rows=1060 files=70
  конфиг: rows=11 files=1
  документация: rows=143 files=10
  история: rows=447 files=30
csv_sha256=713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba
control_files_ok=10/10
has_github_dir=false
CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba
```

Независимая перепроверка (собственный скрипт в scratch-каталоге вне репозитория):
- sha256 `12-llm-traces.csv` = `713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba` — совпал;
- заголовок CSV: `file, line, match, excerpt, category, subsystem, binary` (по схеме §3.2);
- 1661 строка данных; категории: `код` 1060 (70 файлов), `конфиг` 11 (1 файл: `config.toml`),
  `документация` 143 (10 файлов), `история` 447 (30 файлов) — все 4 непустые, значений вне
  допустимого множества нет;
- строк с `file == ".env"` — 0 (`.env` в карту не попал);
- контрольные файлы присутствуют: `griga/speech/stylist.py`, `tests/test_m30_llm_stylist.py`,
  `README.md`, `docs/DEBT.md`, `CHANGELOG.md`;
- таблица md: 1661 строки (считано от заголовка `| file | …` до конца таблицы) = числу строк CSV;
- `12-llm-traces.md`: нет `U+FFFD`; методология упоминает `.env`/`.env.example`, `pyproject.toml`,
  `requirements*.txt`, `.github` (отсутствует), бинарники, кириллицу (`стилист`, `ллм`), сортировку,
  sha256; 10 контрольных файлов `control_files_ok=10/10`; `has_github_dir=false`.

Примечание (не дефект): в плане §Ш2.2 ожидались совпадения в `.env.example`, `pyproject.toml`,
`requirements.txt`; фактически они просканированы, но LLM-паттернов не содержат, категория `конфиг`
непустая за счёт `config.toml` (задокументировано в `17-anton-report.md`, ограничение №1).

**Вердикт по ТС-02:** PASS.

---

## ТС-03. Триаж DEBT — фактические результаты

```text
triage_debt.py --check:
unique_ids=130 total_debt_rows=149 duplicates=19
by_decision={'Phase 1': 22, 'выкинуть': 10, 'Phase 0.9': 7, 'архив': 72, 'Phase 0.8': 2,
             'Phase 0.4': 5, 'Phase 0.3': 6, 'Phase 0.5': 3, 'Phase 0.2': 3}
by_phase={'1': 22, '—': 82, '0.9': 7, '0.8': 2, '0.4': 5, '0.3': 6, '0.5': 3, '0.2': 3}
by_status={'open': 51, 'partial': 7, 'closed': 72}
выкинуть_share=7.7%
csv_sha256=5fb78232a43600cf5eda74a9e331c48f830aee3b741b379edc87f6b11951b6fc
CHECK OK: rows=130 sha256=5fb78232a43600cf5eda74a9e331c48f830aee3b741b379edc87f6b11951b6fc
```

Независимая перепроверка (разбор `docs/DEBT.md` из `git show 518569c:docs/DEBT.md`):
- в `docs/DEBT.md` 149 строк таблиц с `DEBT-*`, уникальных ID 130 (19 дублей — повторения в разделе
  «Закрытые долги»); CSV: 130 строк, 130 уникальных ID, дублей 0; пропущенных ID 0, лишних ID 0;
- пустых `decision`/`rationale` — 0; недопустимых значений `decision` — 0; значений вне
  `{Phase 0.x, Phase 1, выкинуть, архив}` нет;
- для всех `Phase*` `phase` заполнена и не `—`; для `выкинуть`/`архив` `phase` = `—` (нарушений 0);
- вхождений «позже» в `decision`/`rationale` — 0; `needs_architect`/«висит»/пустых решений — 0;
- `closed` (72) → `архив` (72); обратных несоответствий нет; статусы только `open/partial/closed`,
  приоритеты только `P0..P3/—`;
- sha256 CSV = `5fb78232a4…` — совпал; в `13-debt-triage.md` нет `U+FFFD`, сводка по решениям/фазам/
  статусам совпадает с CSV (130; архив 72; Phase 1 22; выкинуть 10 (7.7%); 0.9 — 7; 0.3 — 6; 0.4 — 5;
  0.5 — 3; 0.2 — 3; 0.8 — 2); раздел «Пункты, требующие решения архитектора» пуст (строка 55:
  «Нет: все 130 пунктов имеют финальное решение»).
- Выборочная сверка строк (ID/статус/приоритет/решение) подтверждена: DEBT-001 (A, open, P1,
  Phase 1/1), DEBT-002 (A, open, P2, выкинуть/—), DEBT-003 (A, partial, P1, Phase 1/1), DEBT-101
  (B, open, P1, Phase 0.3/0.3), DEBT-008 (A, closed, P2, архив/—).

**Вердикт по ТС-03:** PASS.

---

## ТС-04. Baseline регрессии 25 реплик — фактические результаты

```text
.\.venv\Scripts\python.exe -m pytest tests/test_m45_dialog_regression.py -o addopts= -q
-> 9 passed, 36 warnings in 4.31s (exit 0)
```
(Команда с `-o addopts=` использована, чтобы увидеть итоговую строку; документированная команда
`.venv\Scripts\python.exe -m pytest tests/test_m45_dialog_regression.py -q` из-за `addopts = "-q"` в
`pyproject.toml` печатает только точки — задокументировано в `17-anton-report.md`, ограничение №2;
тест не изменялся.)

```text
capture_regression_baseline.py --check:
total=25 allowed=25 failed=0 pytest_passed=9 pytest_failed=0 pytest_exit=0
json_sha256=566f4374d7267ec2e09442e4e5c4989db2950140cd562ad292db4e2c76455804
CHECK OK: total=25 allowed=25 failed=0 json_sha256=566f4374d7267ec2e09442e4e5c4989db2950140cd562ad292db4e2c76455804
```
(`CHECK OK` означает совпадение нормализованного JSON без `created_at` и md без строки «Создано»;
подробнее о печатаемом `json_sha256` — см. §Дефекты и наблюдения, наблюдение D-01.)

Независимая перепроверка `14-regression-baseline.json`:
- `schema=regression_baseline_v1`, `name=regression_baseline_v0.10.1`, `tag=v0.10.1`,
  `commit=518569cc948eecb2db712810f4904e64ea9c5aee`, команда и окружение (Python 3.10.11, pytest 9.1.1,
  UDPipe-модель присутствует, 45 859 472 байт);
- `pytest={passed:9, failed:0, skipped:0, exit_code:0}` — совпадает с фактическим прогоном;
- `totals={turns:25, allowed:25, pytest_pass:9, pytest_fail:0, known_failures:0}`;
- `turns`: 25 записей, индексы ровно 1..25, все обязательные поля (`index`, `text`, `intent`,
  `response`, `response_sha256`, `struct_sha256`, `allowed`, `verifier_message`, `facts`,
  `unknown_words`, `status`, `reason`) присутствуют; `status=PASS` у всех 25, `reason=null` у всех;
- пересчёт `response_sha256 = sha256(response.encode("utf-8"))` — совпал для **всех 25** реплик (в том
  числе первые 3: №1 `f38a76ba…`, №2 `e7194c4c…`, №3 `bbbc230c…`; контрольные №10 `dfbb2de6…` и
  №23 `c510b27f…` → ответ «Ты — Саша.»);
- пересчёт `struct_sha256` по формуле §Ш4.2 (facts из JSON) — совпал для всех 25;
- применение контрольных утверждений §1-В3 ко всем репликам: нарушений 0 (№3 `check_understanding` +
  «Не всё…не разобрал»; №6/18/24 `dialogue_meta`; №7 `small_talk` + «поговорим»; №10 факт `имя`→`саша`;
  №11 `запомнить_факт` + факт `создатель`; №12/21/22 `confirm_creator` + «создатель» и «говорил/сказал»;
  №15 факт `is_a` создатель→человек и нет «случай»; №16 «создатель» и «гриш»; №17
  `объяснить_непонимание`, нет «всё понятно», есть «биошок»; №23 `answer_identity`, ответ ровно
  «Ты — Саша.»; запрещённое «биоток» отсутствует; при непустом `unknown_words` нет «всё понятно»);
- `text` 25 реплик совпадает с `TEXTS` из `tests/test_m45_dialog_regression.py` (сверка через `ast`);
- `criterion.control_assertions` в JSON и md совпадает с таблицей §1-В3; известные падения: 0
  (`14-regression-baseline.md`: «FAIL (известные падения): 0», «Известные падения: нет»);
- полный `pytest -q -o addopts=`: **1171 passed, 6 skipped, 11832 warnings in 75.98s (exit 0)** —
  совпадает с данными `17-anton-report.md` (1171 passed, 6 skipped);
- `git diff --name-status 518569c -- griga tests scripts docs` пуст; `tests/test_m45_dialog_regression.py`
  не изменён.

**Вердикт по ТС-04:** PASS.

---

## ТС-05. Список мёртвого кода — фактические результаты

```text
collect_dead_code.py --check:
items=90 candidates=23 excluded_dynamic=60 needs_manual=7 cov_files=168
cov_files_missing_from_report=['scripts/demo_validation.py']
json_sha256=2bbb87e77116e940e52b7e28838fe75066401b4d3a32c5dbb3b63319ae764f46
CHECK OK: items=90 candidates=23
```

Независимая перепроверка `15-dead-code.json`:
- `schema=dead_code_inventory_v1`, `commit=518569c`, инструменты: vulture 2.16, pyflakes 4.0.3,
  coverage 7.16.2, Python 3.10.11; `items=90`: `candidate=23`, `excluded_dynamic=60`, `needs_manual=7`;
- у всех 23 `candidate` выполнено: `proof.static_refs=0`, `proof.dynamic_hits=[]`,
  `dynamic_patterns_checked` содержит все 9 паттернов (`__import__`, `importlib`, `getattr`, `globals`,
  `eval`, `exec`, `runpy`, `pkgutil`, `import_module`), `evidence` непустое;
- raw-файлы существуют и непусты: `tools/raw/vulture.txt` (6246 Б, 72 строки),
  `tools/raw/pyflakes.txt` (1687 Б, 20 строк), `tools/raw/dynamic_grep.txt` (6774 Б, 69 строк),
  `tools/raw/coverage.txt` (20447 Б), `tools/raw/coverage_run.txt` (6151 Б);
- выборочная проверка через `git grep -n -w "<symbol>" 518569c`:
  - `_data` (`griga/graph/azbuka.py:334`, function) — 1 вхождение (строка определения), динамика в
    `dynamic_grep.txt` отсутствует;
  - `SELF_NAME_LABEL` (`griga/perception/models.py:34`, constant) — 1 вхождение (определение), динамики нет;
  - `EVENT_TIME_LABEL` (`griga/perception/models.py:40`, constant) — 1 вхождение (определение), динамики нет;
  - дополнительно `_best_event_object` (`griga/perception/parser.py:2524`) и `adjectives_of`
    (`griga/perception/syntax.py:166`) — по 1 вхождению (определение), динамики нет;
  - импорт `Edge` (`griga/learning/forgetting.py:14`) — в области файла 1 вхождение (только импорт),
    не используется (pyflakes `unused import`); глобально имя `Edge` встречается в других файлах как
    класс/импорт — см. наблюдение D-02;
- `15-dead-code.md`: присутствуют методология, версии инструментов, таблицы кандидатов/исключённых/
  ручной проверки, фраза «ничего не удалялось; удаление — блок 0.9», отметка о `Mention` (pyflakes);
- удалений нет: `git diff --name-status 518569c -- griga tests scripts docs` пуст.

**Вердикт по ТС-05:** PASS.

---

## ТС-06. Self-model note — фактические результаты

- Файл `16-self-model-note.md` существует (12 строк), содержит:
  - «тактика ухода от статического seed self-model в динамику переносится в блок Phase 0 — 0.2
    „self-model / ACL / trust“; в блоке 0.1 она **не проектируется и не решается**» (стр. 4–5);
  - связанные долги `DEBT-257`, `DEBT-259`, `DEBT-260` (open, P3), решения триажа — `Phase 0.2`;
  - «код `griga/`, тесты `tests/`, скрипты `scripts/`, документация `docs/` и ADR не изменялись;
    новых ADR по ACL/self/trust в 0.1 не создавалось; удаления кода не было» (стр. 11–12).
- `git diff --name-status 518569c -- griga tests scripts docs` пуст; `foundation` совпадает с `518569c`
  (новых ADR/кода нет).

**Вердикт по ТС-06:** PASS.

---

## ТС-07. Гигиена объёма и границ — фактические результаты

```text
git status --porcelain (сокращённо):
 D bug-reports/README.md
 D bug-reports/bug-001-… … D bug-reports/bug-020-default-creator.md   (всего 17 строк « D»)
?? bug-reports/phase0-01/
?? <один личный untracked-файл в docs/ — имя не приводится>
git diff --cached --name-only      -> (пусто; ничего не застейджено)
git diff --name-status origin/main..foundation -> (пусто — коммита Ш7 ещё нет)
git diff --name-status origin/main..HEAD       -> (пусто)
git diff --name-status main..foundation        -> (пусто; деревья идентичны)
git diff --name-status 518569c -- griga tests scripts docs -> (пусто)
git ls-files .env                  -> (пусто; .env не отслеживается)
git ls-files docs/                 -> личного .txt нет (tracked .txt в docs/ отсутствуют)
git ls-tree -r --name-only foundation -> совпадает с 518569c (новых файлов в дереве ветки нет)
git rev-parse main                 -> 985463ae54930f37b4c214bc2c44ab7726e57c85
git rev-parse origin/main          -> 985463ae54930f37b4c214bc2c44ab7726e57c85
```

- 17 удалённых `bug-reports/*.md` — только ` D` в рабочей копии, в индексе их нет, в коммиты не попали;
  после моих проверок `git status --porcelain` не изменился.
- Untracked `bug-reports/phase0-01/` и 1 личный файл в `docs/` (не открывался, имя не приводится) —
  не в индексе и не в дереве ветки `foundation`.
- Случайных файлов (`.coverage`, `.env`, временных) в рабочей копии/индексе нет; `.env` не отслеживается.
- `main` и `origin/main` не изменялись (`985463a`); в коммитах 0.1 изменений `griga/`, `tests/`,
  `scripts/`, `docs/` нет.
- `17-anton-report.md`: перечислены ограничения (6 пунктов), открытые вопросы (5 пунктов),
  подтверждения границ («main не тронут», «17 удалённых bug-reports не стейджились», «личный untracked
  txt не индексировался»), расхождение `__version__`/CHANGELOG, версии инструментов, пути всех
  артефактов по §3; имена артефактов соответствуют спецификации.
- До коммита Ш7 `git diff --name-status origin/main..foundation` пуст — это ожидаемо и зафиксировано
  честно; после коммита Ш7 должно быть только `A` по путям `bug-reports/phase0-01/**`.

**Вердикт по ТС-07:** PASS (до коммита/пуша Ш7).

---

## Проверка пользователя «Даша» и изоляции графа при регрессии

```text
.\.venv\Scripts\python.exe -m griga users
a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1  пользователь  [ru]
9ed291b6-4d77-4c88-b772-7765f3fae8d6  Саша          [ru]
d4b6fc2d-940e-4c40-8d75-3eeb7717d608  Даша          [ru]
```

- «Даша» на месте, id `d4b6fc2d-940e-4c40-8d75-3eeb7717d608` совпадает с указанным в брифе.
- Регрессия диалога (`tests/test_m45_dialog_regression.py`, fixture `turns`) создаёт
  `Config(memory=MemoryConfig(top_k=8))`, `Dialogue(KnowledgeGraph(MemoryStorage()), config, learning=False)`
  и `Verifier(...)` — импортов `postgres`/`psycopg` в тесте нет; `MemoryStorage` — in-memory хранилище
  («данные живут только до конца процесса — PostgreSQL не нужен», `griga/storage/memory.py`).
  Прогон регрессии не открывает соединение с PostgreSQL и не изменяет граф в БД.
- Подграф пользователя «Даша» в PostgreSQL прогоном `pytest tests/test_m45_dialog_regression.py` не
  затрагивался; `git status` до и после проверок идентичен.

---

## Дефекты и наблюдения (передать Антону; Даша не исправляет)

Блокирующих дефектов нет. Ниже — несоответствия/наблюдения, не влияющие на приёмку:

### D-01. `capture_regression_baseline.py --check` печатает нестабильный `json_sha256` (P3, не блокирует)
- **Что:** в `bug-reports/phase0-01/tools/capture_regression_baseline.py` строка 409 печатает
  `hashlib.sha256(raw_json)` от свежего документа с полем `created_at = now`, поэтому напечатанный
  `json_sha256` меняется от запуска к запуску и не совпадает со значением `b0c0f41d…` в
  `17-anton-report.md` (у меня `566f4374…`). При этом сама проверка детерминизма выполняется корректно:
  строка 431 сравнивает `normalise(stored) != normalise(doc)` (без `created_at`), md-сравнение игнорирует
  строку «Создано» — проверка вернула `CHECK OK`.
- **Шаги воспроизведения:**
  ```powershell
  .\.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --check
  .\.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --check
  ```
  Два запуска с разницей в секунду дают разные `json_sha256` при обоих `CHECK OK`.
- **Рекомендация:** печатать sha256 нормализованного JSON (без `created_at`) либо явно пояснить в
  отчёте/выводе, что это хеш свежего JSON с `created_at`.

### D-02. Область проверки `static_refs=0` для импортов (уточнение методологии, P3, не блокирует)
- **Что:** для кандидата-импорта `Edge @ griga/learning/forgetting.py:14` в `15-dead-code.json`
  `proof.static_check_command = git grep -n -w "Edge" 518569c -- griga/learning/forgetting.py`
  (область файла). Глобальный `git grep -n -w "Edge" 518569c` даёт 286 совпадений в других файлах
  (класс `Edge` используется в других модулях), поэтому формулировку «static_refs=0» для импортов
  следует читать как «0 ссылок в области файла». Для не-import кандидатов глобальный grep действительно
  даёт ровно 1 вхождение (определение).
- **Шаги воспроизведения:**
  ```powershell
  git grep -n -w "Edge" 518569c
  git grep -n -w "Edge" 518569c -- griga/learning/forgetting.py
  ```
- **Рекомендация:** добавить в методологию `15-dead-code.md` примечание о границах поиска для импортов.

### D-03. Унаследованный баг вне объёма 0.1: `undefined name 'Mention'` (P2 к 0.2/0.9, не дефект 0.1)
- **Что:** `pyflakes` находит `griga/speech/generator.py:1402:26: undefined name 'Mention'`
  (зафиксировано в `15-dead-code.md` как не мёртвый код, в 0.1 не исправлялось).
- **Шаги воспроизведения:**
  ```powershell
  .\.venv\Scripts\python.exe -m pyflakes griga scripts tests
  ```
- **Примечание:** вне границ 0.1 (код не правится); передать Антону для 0.2/0.9.

### D-04. Документационное расхождение с текстом плана: локальный `main` = `985463a` (не дефект, уже зафиксировано)
- **Что:** в `10-stepa-plan.md`/брифе указано «локальный `main` = `518569c`»; фактически `main` =
  `origin/main` = `985463ae54930f37b4c214bc2c44ab7726e57c85` (merge-коммит PR #2, дерево идентично
  `518569c`). Зафиксировано в `11-freeze.md` и `17-anton-report.md`; `main` в ходе 0.1 не изменялся.
- **Шаги воспроизведения:**
  ```powershell
  git rev-parse main origin/main
  git diff --stat 518569c main   # пусто
  ```
- **Статус:** открытый вопрос №4 Антона (нужно подтверждение Стёпы/лида).

### D-05. Расхождение версии и CHANGELOG (не дефект, уже зафиксировано)
- **Что:** `griga/__init__.py` — `__version__ = "0.10.0"`, `CHANGELOG.md` содержит секцию
  `## [0.10.1] — 2026-12-27`; в 0.1 не исправлялось.
- **Шаги воспроизведения:**
  ```powershell
  git show 518569c:griga/__init__.py | Select-String "__version__"
  git show 518569c:CHANGELOG.md | Select-String "0.10.1"
  ```
- **Статус:** открытый вопрос №1 Антона (решение — в 0.2/отдельный коммит версии).

### Прочие зафиксированные ограничения (не дефекты)
- Прямой запуск `scripts\run_eval.py`/`scripts\run_multi_turn.py` падает с `ModuleNotFoundError: griga`;
  работает через `python -m` (задокументировано в `17-anton-report.md`, ограничение №3; вопрос №3).
- `.env` существует локально, не отслеживается и не сканировался; `.env.example` просканирован
  (политика в `11-freeze.md`, методология в `12-llm-traces.md`).
- `.github/` в дереве `518569c` отсутствует (`has_github_dir=false`).
- `scripts/demo_validation.py` отсутствует в coverage-отчёте (не импортировался в прогоне;
  `coverage=—` в `15-dead-code.json`; отмечено в отчёте Антона, ограничение №5).
- В плане §Ш2.2 ожидались LLM-совпадения в `.env.example`/`pyproject.toml`/`requirements.txt`; их нет
  (просканированы, совпадений нет; `конфиг` непуст за счёт `config.toml`) — уточнение контроля, не пропуск.

---

## Что проверено и какой командой (сводка)

- `git cat-file -t v0.10.1`, `git rev-list -n1 v0.10.1`, `git tag -n2 v0.10.1`, `git rev-parse foundation main origin/main`,
  `git rev-list -n1 v0.10.1-dialogue-p0`, `git tag -l "v0.10.1*"`, `git remote -v`,
  `git show --name-status --format="" HEAD`, `git status --porcelain`, `git diff --cached --name-only`,
  `git diff --name-status origin/main..foundation`, `git diff --name-status origin/main..HEAD`,
  `git diff --name-status main..foundation`, `git diff --name-status 518569c -- griga tests scripts docs`,
  `git ls-files .env`, `git ls-files docs/`, `git ls-tree -r --name-only foundation`, `git ls-remote`.
- `map_llm_traces.py --check`; `triage_debt.py --check`; `capture_regression_baseline.py --check`;
  `collect_dead_code.py --check`.
- Независимые скрипты (в scratch-каталоге вне репозитория): пересчёт CSV/md LLM-карты, разбор
  `docs/DEBT.md@518569c`, пересчёт всех `response_sha256`/`struct_sha256`, применение контрольных
  утверждений §1-В3, сверка `TEXTS`, выборочный `git grep` по мёртвому коду.
- `.\.venv\Scripts\python.exe -m pytest tests/test_m45_dialog_regression.py -o addopts= -q` → 9 passed;
  `.\.venv\Scripts\python.exe -m pytest -q -o addopts=` → 1171 passed, 6 skipped.
- `.\.venv\Scripts\python.exe -m griga users` → «Даша» (id `d4b6fc2d-…`).

## После пуша (Ш7) Даше остаётся перепроверить
1. `git ls-remote --tags origin v0.10.1` и `git ls-remote --heads origin foundation` — непустые,
   указывают на `518569c` (и тег аннотированный).
2. `git diff --name-status origin/main..foundation` — только `A` в `bug-reports/phase0-01/**`, без
   `D`/`M` для 17 удалённых `bug-reports/*.md` вне `phase0-01` и без путей `docs/`.
3. `git rev-parse main origin/main` — по-прежнему `985463a`; `git status --porcelain` — без новых стейджей.
