# Отчёт Антона — блок Phase 0 — 0.1 «Инвентаризация и заморозка»

**Дата:** 2026-12-29. **Роль:** Антон, разработчик. **Базовый коммит:** `518569cc948eecb2db712810f4904e64ea9c5aee`
(тег `v0.10.1`, ветка `foundation`). **Статус git-упаковки:** коммит и пуш **не выполнялись** —
ожидает приёмки Даши/Стёпы (Ш7 плана `10-stepa-plan.md`). Артефакты лежат в
`bug-reports/phase0-01/` (untracked).

## Ш0. Инвентаризация рабочей копии

- `git rev-parse HEAD` = `518569cc948eecb2db712810f4904e64ea9c5aee`; исходная ветка —
  `feature/dialogue-p0`; `origin` = `https://github.com/feched/griga-AGI.git`.
- `git status --porcelain` до начала работ: ` D` — 17 файлов `bug-reports/*.md` (в HEAD есть; не
  стейджились, не восстанавливались, не изменялись); `??` — `bug-reports/phase0-01/` и один личный
  untracked-файл в `docs/` (не открывался, не упоминается по имени, не индексировался).
- **Расхождение с брифами:** в `01-brief-stepa.md`/`02-brief-anton.md`/`10-stepa-plan.md` указано
  «`HEAD` = `main` = `518569c`». Фактически локальный `main` = `origin/main` =
  `985463ae54930f37b4c214bc2c44ab7726e57c85` (merge-коммит PR #2, второй родитель — `518569c`; дерево
  `main` идентично дереву `518569c`, `git diff --stat 518569c main` пуст). `main` в ходе 0.1 **не
  изменялся**; ветка `foundation` создана от `518569c`. Зафиксировано в `11-freeze.md`.
- Создана папка `bug-reports/phase0-01/tools/` (+ `tools/raw/`).

## Ш1. Заморозка: тег `v0.10.1` и ветка `foundation`

- Создан **аннотированный** тег `v0.10.1` на `518569c`: `git cat-file -t v0.10.1` → `tag`;
  `git rev-list -n1 v0.10.1` → `518569cc948eecb2db712810f4904e64ea9c5aee`; сообщение тега —
  `Phase 0.1 foundation snapshot: v0.10.1 (registry baseline, 25-reply regression)`.
- Создан и активирован тег-совместимый существующий `v0.10.1-dialogue-p0` не тронут (остаётся на
  `518569c`).
- Создана и переключена ветка `foundation` от `518569c` (`git branch --show-current` = `foundation`,
  `git rev-parse foundation` = `518569c`).
- `git status --porcelain` после: те же 17 ` D` и те же 2 untracked; новых стейджей нет.
- Артефакт: `bug-reports/phase0-01/11-freeze.md` (коммит, тег, ветка, remote, статусы до/после,
  `main` не тронут, расхождение `__version__`/CHANGELOG, отсутствие `.github/`, политика `.env`).
- **Известное расхождение (не исправлялось):** `griga/__init__.py` — `__version__ = "0.10.0"`, при
  этом `CHANGELOG.md` содержит `## [0.10.1] — 2026-12-27`. Решение вынести в 0.2/отдельный шаг.

## Ш2. Карта LLM-следов

- Инструмент: `bug-reports/phase0-01/tools/map_llm_traces.py` — сканирует **только дерево коммита
  `518569c`** (`git ls-tree -r -z` + `git show`), а не рабочую копию: dotfiles включены, удалённые в
  рабочей копии файлы читаются из коммита, untracked-файлы и сама папка `phase0-01/` не входят.
- Артефакты: `bug-reports/phase0-01/12-llm-traces.csv`, `bug-reports/phase0-01/12-llm-traces.md`.
- Фактический результат прогона: `tracked_n=271`, `binary_n=3` (`docs/screenshots/*.png`),
  `read_errors_n=0`, строк совпадений **1661**:
  - `код`: 1060 строк / 70 файлов (в т.ч. `griga/speech/stylist.py`, `tests/test_m30_llm_stylist.py`);
  - `конфиг`: 11 строк / 1 файл (`config.toml`: ollama/saiga/qwen/model/stylist); `.env.example`,
    `pyproject.toml`, `requirements.txt` просканированы, LLM-паттернов в них нет (проверка «файл
    просканирован» — в `--check`; совпадения по категории `конфиг` даёт `config.toml`);
  - `документация`: 143 строки / 10 файлов (в т.ч. `README.md`);
  - `история`: 447 строк / 30 файлов (в т.ч. `CHANGELOG.md`, `docs/DEBT.md`,
    `docs/adr/0042-model-router.md`, `bug-reports/**`).
- `sha256` CSV: `713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba`.
  `--check`: `CHECK OK: csv_rows=1661 md_rows=1661 sha256=713d...` — sha256 совпадает, md-таблица =
  CSV, 4 категории непустые, контрольные файлы 10/10, `.env` в карте отсутствует, `.github/` в дереве
  нет (`has_github_dir=false`).
- Методология по §1-В7 (включая `.env` не сканируется, бинарники по `\x00`, UTF-8/cp1251, кириллица
  `сайга/ллм/стилист/модельный роутер/языковая модель`, сортировка `path,line`) — в `12-llm-traces.md`.

## Ш3. Триаж `docs/DEBT.md`

- Инструмент: `bug-reports/phase0-01/tools/triage_debt.py` — парсит `docs/DEBT.md` из коммита
  `518569c` (`git show`), `docs/DEBT.md` не изменялся. Артефакты:
  `bug-reports/phase0-01/13-debt-triage.csv`, `bug-reports/phase0-01/13-debt-triage.md`.
- Факт: строк с ID в DEBT.md — 149; уникальных ID — **130**; дублей — 19 (закрытые пункты повторяются
  в разделе «Закрытые долги»; в CSV каждая запись один раз).
- Решения: `архив` — 72 (все `closed`), `Phase 1` — 22 (отложено с конкретной фазой), `выкинуть` — 10
  (7.7%), `Phase 0.9` — 7, `Phase 0.3` — 6, `Phase 0.4` — 5, `Phase 0.5` — 3, `Phase 0.2` — 3,
  `Phase 0.8` — 2. `needs_architect` и «висит» в финале — **0**; пустых `decision`/`rationale` — 0.
- Самостоятельно решённые спорные пункты (по правилам §1-В6, без ожидания архитектора):
  семантика/парсер/причины/анафора/мультиязычность/product-вне-Phase-0 → `Phase 1` (конкретная фаза)
  или `выкинуть`; self-model долги `DEBT-257/259/260` → `Phase 0.2` (согласовано с `16-self-model-note.md`);
  Postgres/транзакции/миграции/данные/безопасность → `0.3`/`0.4`; LLM/Верификатор/арбитр →
  `0.5`; trust/safety → `0.8`; чистка/устаревшие документы/инфраструктура → `0.9`.
- `sha256` CSV: `5fb78232a43600cf5eda74a9e331c48f830aee3b741b379edc87f6b11951b6fc`.
  `--check`: `CHECK OK: rows=130 sha256=5fb7...` (все ID покрыты, статусы/приоритеты сверены с DEBT.md,
  выборочная сверка 5 строк, `closed`→`архив`, `Phase`→заполненный `phase`, «позже» без фазы — нет).

## Ш4. Baseline регрессии 25 реплик

- Команда гейта: `.venv\Scripts\python.exe -m pytest tests/test_m45_dialog_regression.py -q`.
  **Фактический результат: 9 passed, 0 failed, 0 skipped, exit_code=0** (итоговая строка `9 passed,
  36 warnings` подтверждена прогоном с `-o addopts= -q`: двойной `-q` из `pyproject.toml addopts=-q`
  плюс `-q` в команде скрывает summary-строку, поэтому внутри capture-скрипта pytest запускается с
  `-o addopts= -q`; сам тест и команда из плана не менялись).
- Инструмент: `bug-reports/phase0-01/tools/capture_regression_baseline.py` — воспроизводит fixture
  теста (`TEXTS` импортируется из `tests/test_m45_dialog_regression.py`; тест не менялся), пишет
  `bug-reports/phase0-01/14-regression-baseline.json` и `bug-reports/phase0-01/14-regression-baseline.md`.
- Снимок: `total=25`, `allowed=25`, `FAIL=0`, `WARN=0`; у каждой реплики `intent`, `response`,
  `response_sha256` (sha256 точного текста UTF-8), `struct_sha256`, `allowed`, `verifier_message`,
  `facts` (subject/relation/object/label/status), `unknown_words`, `status` (`PASS`), `reason` (null).
  Критерий `criterion_v1` (автор — архитектор Стёпа) с таблицей контрольных утверждений §1-В3
  зафиксирован в JSON и md.
- Окружение: Python 3.10.11, pytest 9.1.1, Windows-платформа (`environment.platform`), UDPipe-модель
  **присутствует**: `data/models/russian-syntagrus-ud-2.5-191206.udpipe`, 45 859 472 байт (не
  скачивалась).
- Детерминированность: два прогона `--check` — `CHECK OK: total=25 allowed=25 failed=0
  json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f` (сравнение без
  `created_at`; md совпадает с точностью до строки «Создано»; время pytest в приложении нормализовано).
  По замечанию Даши D-01 `json_sha256` теперь считается от **нормализованного JSON без `created_at`**
  (та же форма, что участвует в сравнении `--check`) и стабилен между запусками; свежий JSON с
  `created_at` печатается отдельной строкой `raw_json_sha256=…` с пометкой, что он меняется от запуска.
  Сам артефакт `14-regression-baseline.json` и его `response_sha256`/`struct_sha256` не изменялись.
- Сопутствующие прогоны (справочно, вне гейта): полный `pytest` → **1171 passed, 6 skipped, exit 0**
  (83 с); полный `pytest` под `coverage run --branch` → exit 0, TOTAL 90%; `scripts.run_eval`
  (через `-m`) → **20/20 (100%)**; `scripts.run_multi_turn` (через `-m`) → **5/5 сценариев, 64/64
  ходов, инварианты графа 2/2**.

## Ш5. Список мёртвого кода (ничего не удалялось)

- Инструменты в локальном `.venv` (не в `requirements.txt`): **vulture 2.16, pyflakes 4.0.3,
  coverage 7.16.2**, Python 3.10.11. Сеть была доступна — установка прошла, fallback-сканер не
  понадобился.
- Сырые выводы: `bug-reports/phase0-01/tools/raw/vulture.txt` (72 строки),
  `tools/raw/pyflakes.txt` (20), `tools/raw/dynamic_grep.txt` (69), `tools/raw/coverage_run.txt`,
  `tools/raw/coverage.txt` (TOTAL 90%). Вспомогательный `.coverage` удалён, в git не попадает.
- Агрегатор: `bug-reports/phase0-01/tools/collect_dead_code.py`; артефакты:
  `bug-reports/phase0-01/15-dead-code.json`, `bug-reports/phase0-01/15-dead-code.md`.
- Итог: `items=90`: `candidate` — **23**, `excluded_dynamic` (есть статические/динамические ссылки,
  «не мёртвый») — 60, `needs_manual` (framework-callback, Enum-член, атрибут/поле класса, локальная
  переменная, неопределённый AST-контекст, напр. `except ... as`) — 7. У каждого `candidate`:
  `proof.static_refs=0`, `proof.dynamic_hits=[]`, полный `dynamic_patterns_checked`
  (`__import__`, `importlib`, `getattr`, `globals`, `eval`, `exec`, `runpy`, `pkgutil`, `import_module`),
  `vulture_confidence`, `coverage_percent` (по файлу, вспомогательно) и `evidence`.
- `sha256` JSON: `2bbb87e77116e940e52b7e28838fe75066401b4d3a32c5dbb3b63319ae764f46`; `--check` → `CHECK OK: items=90 candidates=23`.
- По замечанию Даши D-02 в методологию `15-dead-code.md` (генератор `collect_dead_code.py`) добавлено
  уточнение: для кандидатов `kind=import` `static_refs=0` означает «0 ссылок в области файла»
  (`git grep -n -w "<symbol>" 518569c -- <file>`); глобально имя может встречаться в других файлах как
  класс/импорт (пример — `Edge` в `griga/learning/forgetting.py:14`). Для не-import кандидатов поиск
  идёт по всему дереву коммита. `15-dead-code.json` перегенерирован без изменения sha256 (`2bbb87e7…`),
  md обновлён, `--check` → `CHECK OK: items=90 candidates=23`.
- Прочая находка pyflakes (не мёртвый код, не чинилась): `griga/speech/generator.py:1402` —
  `undefined name 'Mention'` (потенциальный баг, зафиксирован в `15-dead-code.md`).
- **Ничего не удалялось; удаление — блок 0.9.**

## Ш6. Self-model note и отчёт

- `bug-reports/phase0-01/16-self-model-note.md`: «Тактика ухода от статического seed self-model в
  динамику переносится в блок Phase 0 — 0.2; в 0.1 не проектируется и не решается»; ссылки на
  `DEBT-257`/`DEBT-259`/`DEBT-260` и на решения триажа (`Phase 0.2`); код/тесты/ADR не менялись.
- `bug-reports/phase0-01/17-anton-report.md` — этот файл.
- Дополнительно создана тонкая обёртка `bug-reports/phase0-01/tools/run_regression.ps1` (pytest-селектор
  + `scripts.run_eval` + `scripts.run_multi_turn` через `-m`), как предусмотрено §1-В4 плана.

## Финальная проверка границ и git-состояния

- `git rev-parse main` = `985463ae54930f37b4c214bc2c44ab7726e57c85` = `git rev-parse origin/main` —
  `main` не тронут (см. расхождение с брифом выше; `518569c` — коммит-состояние «до работ» и точка
  ветки `foundation`).
- `git cat-file -t v0.10.1` = `tag`; `git rev-list -n1 v0.10.1` = `518569cc948eecb2db712810f4904e64ea9c5aee`;
  `git rev-parse foundation` = `518569cc948eecb2db712810f4904e64ea9c5aee`; текущая ветка — `foundation`.
- `git status --porcelain`: 17 ` D bug-reports/*.md` (не стейджились и не восстанавливались) + 2
  untracked (`bug-reports/phase0-01/` и личный untracked-файл в `docs/`, имя не приводится). Новых
  изменений/стейджа вне `bug-reports/phase0-01/` нет; `git add`/`commit` не выполнялись.
- `griga/`, `tests/`, `scripts/`, `docs/` не изменялись (в рабочей копии только удаления
  `bug-reports/*.md`, существовавшие до начала работ); `.env` не читался, не цитировался и не
  сканировался; untracked личный txt не открывался и не индексировался.
- Все четыре скрипта проверены `--check` (см. выше). Коммит и пуш — **после приёмки Даши/Стёпы**
  (Ш7 плана): `git push origin v0.10.1`, `git push -u origin foundation` — не выполнялись.

## Ограничения и отклонения от плана

1. **Ожидаемые контрольные файлы в категории `конфиг`:** план (§Ш2.2) ожидал совпадения в
   `.env.example`, `pyproject.toml`, `requirements.txt`; фактически LLM-паттернов в них нет, они
   просканированы (контроль «просканирован») и категория `конфиг` непуста за счёт `config.toml`
   (11 строк). Это уточнение контроля, а не пропуск сканирования.
2. **Двойной `-q`:** из-за `addopts = "-q"` в `pyproject.toml` команда `pytest ... -q` не печатает
   строку «9 passed» (только точки). Capture-скрипт вызывает pytest с `-o addopts= -q` для подсчёта
   чисел; задокументированная команда гейта и тест не изменялись.
3. **`scripts\run_eval.py` / `scripts\run_multi_turn.py` напрямую** из корня падают с
   `ModuleNotFoundError: No module named 'griga'` (sys.path[0] = `scripts/`, а `pythonpath = ["."]`
   задан только для pytest). Через `python -m scripts.run_eval` / `python -m scripts.run_multi_turn`
   работают: 20/20 и 5/5 / 64/64. Скрипты не правились (границы 0.1); обёртка `run_regression.ps1`
   использует `-m`. Вопрос — на решение Стёпе/лиду (кандидат в 0.9/0.2).
4. **`main` в брифе и факт:** расхождение описано выше и в `11-freeze.md`; `main` не изменялся.
5. **Покрытие** — по файлу, не по символу; в приговор мёртвого кода не входит (вспомогательное
   доказательство). `scripts/demo_validation.py` отсутствует в coverage-отчёте (не импортировался в
   прогоне) — отмечено `coverage=—`.
6. Нет `.github/` в дереве `518569c` (CI отсутствует) — зафиксировано в `11-freeze.md` и LLM-карте.

## Открытые вопросы Стёпе / лиду

1. `__version__ = "0.10.0"` в `griga/__init__.py` против `CHANGELOG [0.10.1]`: обновить версию
   отдельным коммитом до релиза Phase 0 или переименовать секцию CHANGELOG? (в 0.1 не исправлялось).
2. Утвердить триаж DEBT (130 уникальных ID; `выкинуть` — 10, `Phase 1` — 22, `needs_architect` — 0),
   особенно отнесение семантических долгов к `Phase 1` и инфраструктурных (`DEBT-107/110/111`) к `0.9`.
3. Прямой запуск `scripts\run_eval.py`/`run_multi_turn.py` требует `python -m` или `PYTHONPATH=.` —
   решить, где чинить (0.2/0.9) и нужно ли обновить `docs/DIALOG_REGRESSION.md`/README.
4. Подтвердить, что `main` = `985463a` (merge PR #2, дерево = `518569c`) — нормальное состояние
   «main не тронут», и что ветка `foundation` создана от `518569c`, а не от `main`.
5. Готовность к Ш7: ждать зелёной приёмки Даши; коммит только явными путями `bug-reports/phase0-01/**`
   (без `git add -A` и без `docs/`), затем пуш тега и ветки `foundation`.

## Пути артефактов (относительно `H:\GRISHA\griga-v01`)

- `bug-reports/phase0-01/11-freeze.md`
- `bug-reports/phase0-01/12-llm-traces.csv`, `bug-reports/phase0-01/12-llm-traces.md`
- `bug-reports/phase0-01/13-debt-triage.csv`, `bug-reports/phase0-01/13-debt-triage.md`
- `bug-reports/phase0-01/14-regression-baseline.json`, `bug-reports/phase0-01/14-regression-baseline.md`
- `bug-reports/phase0-01/15-dead-code.json`, `bug-reports/phase0-01/15-dead-code.md`
- `bug-reports/phase0-01/16-self-model-note.md`, `bug-reports/phase0-01/17-anton-report.md`
- `bug-reports/phase0-01/tools/map_llm_traces.py`, `triage_debt.py`, `capture_regression_baseline.py`,
  `collect_dead_code.py`, `run_regression.ps1`, `tools/raw/{vulture,pyflakes,dynamic_grep,coverage,coverage_run}.txt`
