# Формальные тест-кейсы приёмки — Даша. Блок Phase 0 — 0.1 «Инвентаризация и заморозка»

**Роль:** Даша, тестировщик. **Объект:** артефакты и git-состояние блока 0.1 (исполнитель — Антон).
**Репозиторий:** `H:\GRISHA\griga-v01`. **База:** план Стёпы `10-stepa-plan.md` (§1-В3, §3, §4, §6),
бриф Даши `03-brief-dasha.md`, отчёт Антона `17-anton-report.md`.
**Дата прогона:** 2026-12-29. **Инструменты:** `.\.venv\Scripts\python.exe` (Python 3.10.11), PowerShell 5.1, git.
**Ограничения выполнения:** коммит/пуш Ш7 ещё не выполнялись; Даша не правит `griga/`, `tests/`,
`scripts/`, `docs/`, не создаёт коммиты/теги/ветки, ничего не стейджит.

## Общие предусловия (для всех ТС)

- Рабочая папка `H:\GRISHA\griga-v01`; текущий HEAD — `518569cc948eecb2db712810f4904e64ea9c5aee`,
  ветка `foundation` (при ожидании пуша допускается отсутствие коммита Ш7).
- Все команды — из корня репозитория; вывод PowerShell — в UTF-8
  (`[Console]::OutputEncoding=[Text.Encoding]::UTF8`, `$env:PYTHONUTF8='1'`).
- Не открывать `.env` и личный untracked-файл в `docs/`; не трогать удалённые `bug-reports/*.md`.

---

## ТС-01. Заморозка v0.10.1 и ветка foundation

**Цель:** убедиться, что заморожено состояние «до работ» (`518569c`): аннотированный тег `v0.10.1`,
ветка `foundation`, существующий `v0.10.1-dialogue-p0`, `main`/`origin/main` не изменены, артефакт
`11-freeze.md` фиксирует расхождение `__version__`/CHANGELOG и «main не тронут».

**Предусловия:** доступен локальный репозиторий с тегами и ветками; известен remote
`https://github.com/feched/griga-AGI.git`. Пуш мог ещё не выполняться (тогда удалённая часть —
«ожидает пуша»).

**Шаги (команды):**
```powershell
git rev-parse HEAD
git branch --show-current
git cat-file -t v0.10.1
git rev-list -n1 v0.10.1
git tag -n2 v0.10.1
git rev-parse foundation
git rev-list -n1 v0.10.1-dialogue-p0
git tag -l "v0.10.1*"
git rev-parse main
git rev-parse origin/main
git remote -v
git show --name-status --format="" HEAD
git status --porcelain
# удалённая часть (после пуша Ш7):
git ls-remote --tags origin v0.10.1
git ls-remote --heads origin foundation
```
Плюс чтение `bug-reports/phase0-01/11-freeze.md`: наличие записи о `__version__ = "0.10.0"` vs
`CHANGELOG [0.10.1]`, о неизменности `main`, о политике `.env`, об отсутствии `.github/`.

**Ожидаемый результат:**
- `git cat-file -t v0.10.1` = `tag` (аннотированный);
- `git rev-list -n1 v0.10.1` = `518569cc948eecb2db712810f4904e64ea9c5aee`;
- `git rev-parse foundation` = `518569cc948eecb2db712810f4904e64ea9c5aee`; текущая ветка — `foundation`;
- `v0.10.1-dialogue-p0` на месте (указывает на `518569c`);
- `git rev-parse main` = `git rev-parse origin/main` (фактически `985463ae54930f37b4c214bc2c44ab7726e57c85`),
  изменений `main` в ходе 0.1 нет;
- `11-freeze.md` фиксирует расхождение версии/CHANGELOG и неизменность `main`;
- `git show --name-status HEAD`: до коммита Ш7 — исторический коммит `518569c`
  (`A docs/reports/DIALOGUE_P0_REPORT.md`); после коммита Ш7 — только пути `bug-reports/phase0-01/**`,
  без изменений/удалений `griga/`, `tests/`, `scripts/`, `docs/` и без удалённых `bug-reports/*.md` вне `phase0-01`;
- `git ls-remote --tags origin v0.10.1` и `git ls-remote --heads origin foundation` после пуша непустые
  и указывают на `518569c` (до пуша — «ожидает пуша», не FAIL).

**Способ фиксации:** вывод команд (хеши, типы объектов, имена тегов/веток) и цитаты/строки `11-freeze.md`
в таблице результатов `20-dasha-report.md` (раздел ТС-01).

---

## ТС-02. Карта LLM-следов

**Цель:** проверить полноту и детерминированность карты LLM-следов (`12-llm-traces.csv`/`.md`),
наличие всех 4 категорий, отсутствие `.env`, совпадение md-таблицы с CSV, контрольные файлы,
методологию по §1-В7.

**Предусловия:** созданы `12-llm-traces.csv`, `12-llm-traces.md`, `tools/map_llm_traces.py`.

**Шаги (команды):**
```powershell
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\map_llm_traces.py --check
```
Независимая перепроверка (Python, временный скрипт вне репозитория): прочитать CSV как UTF-8,
посчитать строки и sha256 файла, распределение по `category`, число файлов по категориям, отсутствие
строк с `file == ".env"`, наличие контрольных файлов (`griga/speech/stylist.py`,
`tests/test_m30_llm_stylist.py`, `README.md`, `docs/DEBT.md`, `CHANGELOG.md`), число строк
md-таблицы после заголовка, ключевые слова методологии (`.env.example`, `pyproject.toml`,
`requirements*.txt`, `.github`, кириллица, бинарники), отсутствие символа `U+FFFD`.

**Ожидаемый результат:**
- `--check` → `CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d7956...`; `tracked_n > 0`
  (фактически 271), `binary_n = 3`, `read_errors_n = 0`;
- sha256 CSV воспроизводится независимым расчётом и совпадает с отчётом;
- все 4 категории непустые (`код`, `конфиг`, `документация`, `история`), значения `category` только из
  допустимого множества; число строк md = числу строк CSV;
- строк с `.env` нет; контрольные файлы присутствуют; в методологии описаны `.env.example`,
  `pyproject.toml`, `requirements*.txt`, отсутствие `.github/`, бинарники, кириллица
  (`стилист`/`ллм`/`сайга` и др.); `U+FFFD` отсутствует.

**Способ фиксации:** вывод `--check` и сводка независимого скрипта в `20-dasha-report.md`.

---

## ТС-03. Триаж DEBT

**Цель:** проверить, что все ID `DEBT-*` из `docs/DEBT.md` (коммит `518569c`) покрыты ровно один раз
в `13-debt-triage.csv`; решения финальные, обоснованные; сводки md сходятся с CSV.

**Предусловия:** созданы `13-debt-triage.csv`, `13-debt-triage.md`, `tools/triage_debt.py`;
`docs/DEBT.md` в коммите `518569c` доступен через `git show`.

**Шаги (команды):**
```powershell
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\triage_debt.py --check
```
Независимая перепроверка (Python, временный скрипт): `git show 518569c:docs/DEBT.md`, извлечь ID
`DEBT-\d+` из строк таблиц; сравнить множество с CSV; проверить дубли, пустые `decision`/`rationale`,
допустимость `decision` (`Phase 0.x` / `Phase 1` / `выкинуть` / `архив`), заполненность `phase` для
`Phase*` и `—` для остальных, отсутствие «позже», `closed` → `архив`, отсутствие `needs_architect`/«висит»;
сверить счётчики сводки `13-debt-triage.md` с CSV, отсутствие `U+FFFD`.

**Ожидаемый результат:**
- в `docs/DEBT.md` 149 строк таблиц с ID, 130 уникальных ID; в CSV 130 строк, 130 уникальных, дублей 0;
- пропущенных и лишних ID нет; пустых `decision`/`rationale` нет; недопустимых значений нет;
- у всех `Phase*` заполнена конкретная `phase`; «позже» без фазы — 0; `needs_architect`/«висит» — 0;
- все `closed` → `архив`; все `архив` — только `closed`; статусы/приоритеты совпадают с `DEBT.md`;
- сводка md совпадает с CSV (счётчики по решениям/фазам/статусам), sha256 CSV воспроизводим.

**Способ фиксации:** вывод `--check`, сводка независимого скрипта и выборочные сверки строк в отчёте.

---

## ТС-04. Baseline регрессии 25 реплик

**Цель:** проверить снимок `regression_baseline_v0.10.1`: 25 реплик, хеши, применение критерия §1-В3,
детерминизм, соответствие `pytest`.

**Предусловия:** созданы `14-regression-baseline.json`/`.md`, `tools/capture_regression_baseline.py`;
`tests/test_m45_dialog_regression.py` не изменён.

**Шаги (команды):**
```powershell
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe -m pytest tests/test_m45_dialog_regression.py -o addopts= -q
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\capture_regression_baseline.py --check
```
Независимая перепроверка (Python): прочитать JSON, проверить схему/поля каждой реплики, `index` 1..25,
`allowed is True` у всех, `status`/`reason`; пересчитать `response_sha256` для всех реплик (особо
фиксировать №1–3, №10, №23) и `struct_sha256` по формуле §Ш4.2; применить все контрольные утверждения
§1-В3 к каждой реплике; сравнить `text` 25 реплик с `TEXTS` из теста (через `ast`); проверить
`criterion.control_assertions` в JSON и md на соответствие §1-В3; проверить `U+FFFD` и наличие
известных падений/причин в md.

**Ожидаемый результат:**
- pytest: `9 passed, 0 failed, 0 skipped`, exit 0; совпадает с `pytest`-полями JSON;
- `turns = 25`, `totals = {turns:25, allowed:25, pytest_pass:9, pytest_fail:0, known_failures:0}`;
- у всех 25 есть обязательные поля, `allowed = true`, `status = PASS`, `reason = null`;
- пересчёт `response_sha256` и `struct_sha256` совпадает для всех 25 (включая 3 первых + №10 и №23);
- контрольные утверждения не нарушены ни в одной реплике; `TEXTS` совпадает с тестом;
- критерий в JSON/md соответствует таблице §1-В3; `--check` → `CHECK OK` (детерминизм без `created_at`);
- `tests/test_m45_dialog_regression.py` и `griga/` не изменены (`git diff 518569c -- griga tests scripts docs` пуст).

**Способ фиксации:** выводы pytest/`--check`, результаты пересчёта хешей и таблица по репликам в отчёте.

---

## ТС-05. Список мёртвого кода

**Цель:** проверить инвентарь мёртвого кода (`15-dead-code.json`/`.md`): доказательства статики и
динамики, сырые артефакты, отсутствие удалений.

**Предусловия:** созданы `15-dead-code.json`/`.md`, `tools/collect_dead_code.py`, `tools/raw/*`.

**Шаги (команды):**
```powershell
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe bug-reports\phase0-01\tools\collect_dead_code.py --check
```
Независимая перепроверка (Python): сводка статусов; у всех `candidate` проверить `proof.static_refs=0`,
`proof.dynamic_hits=[]`, полный список из 9 `dynamic_patterns_checked`, наличие `evidence`; наличие и
размер raw-файлов; для 3+ записей — `git grep -n -w "<symbol>" 518569c` (для не-import символов —
единственное вхождение в строке определения; для import — область файла из `static_check_command`),
отсутствие символа в `tools/raw/dynamic_grep.txt`; проверить отсутствие удалений в `griga/`
(`git diff 518569c -- griga tests scripts docs` пуст) и фразу «ничего не удалялось» в `15-dead-code.md`.

**Ожидаемый результат:**
- `items = 90`: `candidate = 23`, `excluded_dynamic = 60`, `needs_manual = 7`; `--check` → `CHECK OK`;
- raw-файлы `vulture.txt`, `pyflakes.txt`, `dynamic_grep.txt`, `coverage.txt` (и `coverage_run.txt`)
  существуют и непусты (72/20/69/20447/6151 байт соответственно);
- у всех кандидатов `static_refs=0`, `dynamic_hits=[]`, 9 проверенных динамических паттернов, заполнен `evidence`;
- выборочный `git grep` подтверждает отсутствие статических ссылок (кроме определения/файла импорта),
  `dynamic_grep.txt` ссылок на символы не содержит;
- удалений нет; в md есть отметка про удаление в 0.9 и ограничения инструментов (vulture/pyflakes/coverage
  установлены: 2.16 / 4.0.3 / 7.16.2); `pyflakes`-находка `Mention` отражена как не мёртвый код.

**Способ фиксации:** вывод `--check`, таблица выборочных проверок 3–5 записей и ссылки на raw-файлы в отчёте.

---

## ТС-06. Self-model note

**Цель:** проверить фиксацию переноса тактики self-model в блок 0.2 без проектирования/решения в 0.1 и
без правок кода/ADR.

**Предусловия:** существует `16-self-model-note.md`.

**Шаги (команды):**
```powershell
Get-Content -Encoding utf8 bug-reports\phase0-01\16-self-model-note.md
git diff --name-status 518569c -- griga tests scripts docs
git ls-tree -r --name-only foundation -- docs/adr
```

**Ожидаемый результат:**
- файл содержит формулировку «Тактика ухода от статического seed self-model в динамику переносится
  в блок Phase 0 — 0.2; в 0.1 она не проектируется и не решается», ссылки на `DEBT-257`/`DEBT-259`/`DEBT-260`
  и решения триажа `Phase 0.2`, отметку о неизменности кода/тестов/ADR;
- дифф по `griga/`, `tests/`, `scripts/`, `docs/` пуст; новых ADR нет.

**Способ фиксации:** цитата ключевых строк `16-self-model-note.md` и вывод диффа в отчёте.

---

## ТС-07. Гигиена объёма и границ

**Цель:** проверить, что `main`/`origin/main` не тронуты, в индекс/коммиты не попали лишние файлы,
удалённые `bug-reports/*.md` не застейджены, личный untracked-файл вне индекса, `griga/` не изменён,
отчёт Антона корректен и соответствует §3.

**Предусловия:** рабочая копия с 17 ` D bug-reports/*.md` и untracked `bug-reports/phase0-01/`
и личным файлом в `docs/` (имя не приводится).

**Шаги (команды):**
```powershell
git -c core.quotepath=false status --porcelain
git diff --cached --name-only
git diff --name-status origin/main..foundation
git diff --name-status origin/main..HEAD
git diff --name-status main..foundation
git diff --name-status 518569c -- griga tests scripts docs
git ls-files .env
git ls-files docs/
git rev-parse main
git rev-parse origin/main
git ls-tree -r --name-only foundation
```
Плюс чтение `17-anton-report.md`: ограничения, открытые вопросы, подтверждения границ, имена артефактов
по §3.

**Ожидаемый результат:**
- `git status --porcelain`: 17 ` D bug-reports/*.md` (не в индексе) и untracked `bug-reports/phase0-01/`
  + 1 личный файл в `docs/` (имя не приводится); `git diff --cached --name-only` пуст (ничего не
  застейджено); прочих изменений/случайных файлов (`.coverage`, `.env` и т.п.) нет;
- `git diff --name-status origin/main..foundation` — до коммита Ш7 пуст (либо после Ш7 только `A` в
  `bug-reports/phase0-01/**`); нет `D`/`M` для 17 удалённых `bug-reports/*.md` и нет путей `docs/`;
- `main` = `origin/main` = `985463a` (не изменялись);
- `git diff 518569c -- griga tests scripts docs` пуст (логика не менялась);
- `.env` не отслеживается; tracked-файлы `docs/` не содержат личный `.txt`;
- `17-anton-report.md` содержит все обязательные разделы (сделано, ограничения, открытые вопросы,
  подтверждения «main не тронут», «17 удалённых не стейджились», «личный txt не индексировался»,
  расхождение версии/CHANGELOG, версии инструментов, пути артефактов).

**Способ фиксации:** вывод git-команд, сводка `git status` и ссылки на разделы `17-anton-report.md` в отчёте.
