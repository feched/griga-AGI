# Карта LLM-следов — Griga AGI v0.10.1 (блок Phase 0 — 0.1)

- **Коммит:** `518569cc948eecb2db712810f4904e64ea9c5aee` (docs: add Dialogue P0 report (ignored docs/reports), 2026-12-27T21:04:50+03:00)
- **Команда генерации:** `.venv\Scripts\python.exe bug-reports\phase0-01\tools\map_llm_traces.py`
- **Проверка:** `.venv\Scripts\python.exe bug-reports\phase0-01\tools\map_llm_traces.py --check`
- **sha256 CSV:** `713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba`

## Методология

1. **Источник истины — дерево коммита `518569c`:** `git ls-tree -r -z --name-only 518569c` + чтение каждого файла через `git show 518569c:<path>`. Рабочая копия не используется; удалённые в рабочей копии файлы читаются из коммита; untracked-файлы не входят.
2. **Dotfiles:** отслеживаемые dotfiles (.env.example, .gitignore, .gitattributes, .editorconfig) входят автоматически через `git ls-tree`. Папка `.github/` в дереве коммита отсутствует (CI нет, см. DEBT-110).
3. **Известное ограничение — `.env`:** локальный `.env` не сканировался по соображениям безопасности (файл содержит секреты, не отслеживается и указан в `.gitignore`); его содержимое не читалось и не цитировалось. Поэтому карта LLM-следов не гарантирует отсутствие LLM-переменных в локальном `.env`. **Перед блоком Phase 0 — 0.5 (LLM/стилист) требуется ручная проверка `.env` владельцем** на `OLLAMA_HOST`, `GRIGA_OLLAMA_*` и иные LLM-переменные — без вывода значений в артефакты. Шаблон `.env.example` просканирован полностью; LLM-паттернов в нём нет. Ограничение не блокирует 0.1/0.2.
4. **Untracked-файлы вне git** (в т.ч. личные документы) и сама папка `bug-reports/phase0-01/` в карту не входят: сканируется только дерево коммита v0.10.1.
5. **Бинарники:** файл считается бинарным при наличии `\x00` в первых 8 КБ; он читается как latin1 и сканируется только ASCII-паттернами, колонка `binary=true`. Список бинарных файлов — ниже.
6. **Кириллица и регистр:** скан на Python (не PowerShell), UTF-8 с fallback cp1251; паттерны регистронезависимые: `ollama`, `saiga`, `qwen`, `llm`, `stylist`, `model_router`, `сайга`, `ллм`, `стилист`, `модельный роутер`, `языковая модель`; отдельно — совпадения в имени файла (`line=0`, `match=filename`).
7. **Категории:** `код` — .py/.sql/.js/.html/.css/.ps1/.cmd (griga, tests, scripts, interfaces и др.); `конфиг` — `.env.example`, `pyproject.toml`, `requirements*.txt`, `*.toml/ini/cfg/yaml/yml`, `*.json` (data/, eval/, griga/), dotfiles-конфиги; `документация` — README/прочие .md и .txt вне истории; `история` — `CHANGELOG.md`, `docs/DEBT.md`, `docs/ROADMAP.md`, `docs/adr/**`, `bug-reports/**`.
8. **Полнота:** просмотрено файлов: 271; бинарных: 3; ошибок чтения: 0; строк совпадений: 1661; строк в md-таблице: 1661.

## Сводка по категориям

| Категория | Строк-совпадений | Файлов |
|---|---:|---:|
| код | 1060 | 70 |
| конфиг | 11 | 1 |
| документация | 143 | 10 |
| история | 447 | 30 |
| **Итого** | **1661** | **111** |

## Все совпадения

| file | line | match | excerpt | category | subsystem | binary |
|---|---:|---|---|---|---|---|
| `CHANGELOG.md` | 16 | llm | и исключаются из контекста LLM. Перечисление `RelationType` не менялось. | история | root | false |
| `CHANGELOG.md` | 23 | llm | - **BUG-012:** `_llm_context` ограничен 8 фактами (`_LLM_CONTEXT_MAX_FACTS`), weak и | история | root | false |
| `CHANGELOG.md` | 24 | llm | retracted исключаются всегда; `LLMConfig.timeout` и `config.toml` снижены с 60 с до 20 с; | история | root | false |
| `CHANGELOG.md` | 25 | llm | `narrative_start` добавлен в `SYMBOLIC_FIRST` и не вызывает LLM. | история | root | false |
| `CHANGELOG.md` | 34 | llm | статусов существующих рёбер графа без LLM и без списков тем/слов; | история | root | false |
| `CHANGELOG.md` | 71 | llm | в `Spreader.step` и добавляет их в `_llm_context`; `stale`-рёбра | история | root | false |
| `CHANGELOG.md` | 153 | стилист | стилиста; `_restore_activation` клампит уровни и даёт fallback для | история | root | false |
| `CHANGELOG.md` | 183 | llm | без новых регрессий и BAD-строк, прежний LLM-блок один (ход 15, | история | root | false |
| `CHANGELOG.md` | 224 | llm | - Арбитр M47.5 в не-русской сессии предпочитает разрешённый LLM-ответ | история | root | false |
| `CHANGELOG.md` | 230 | llm | профиля, Верификатор, промпт/retry стилиста и разрешённый LLM-ответ. | история | root | false |
| `CHANGELOG.md` | 230 | стилист | профиля, Верификатор, промпт/retry стилиста и разрешённый LLM-ответ. | история | root | false |
| `CHANGELOG.md` | 234 | llm | целевые фиксы подтверждены, BAD-строки отсутствуют, прежний LLM-блок | история | root | false |
| `CHANGELOG.md` | 264 | llm | пишет `VERIFIER_DROP` в trace; `last_llm_verification` сохраняет | история | root | false |
| `CHANGELOG.md` | 266 | llm | - **M47.5 — арбитр symbolic vs LLM (ADR-047 §7):** | история | root | false |
| `CHANGELOG.md` | 272 | llm | - Жёсткие случаи: `verification.allowed is False`, пустой LLM, интент | история | root | false |
| `CHANGELOG.md` | 274 | llm | `fact_coverage(llm) < fact_coverage(symbolic)` → symbolic. Иначе | история | root | false |
| `CHANGELOG.md` | 275 | llm | побеждает большее покрытие; при равенстве LLM побеждает только с | история | root | false |
| `CHANGELOG.md` | 278 | llm | - `ARBITER` (`winner`, `coverage_symbolic`, `coverage_llm`, `reason`) | история | root | false |
| `CHANGELOG.md` | 285 | llm | прежние LLM-блоки сократились до 1 (ход 15) благодаря partial. | история | root | false |
| `CHANGELOG.md` | 289 | llm | - Тесты, ожидавшие безусловный показ LLM-ответа при равном покрытии или | история | root | false |
| `CHANGELOG.md` | 386 | saiga | - P1.2: Saiga не здоровается в каждом ответе — правило промпта | история | root | false |
| `CHANGELOG.md` | 387 | стилист | стилиста смягчено; P1.3: «ты чувствуешь себя живым?» больше не даёт | история | root | false |
| `CHANGELOG.md` | 467 | llm | по-прежнему не трогает финальный текст LLM. 12 тестов в | история | root | false |
| `CHANGELOG.md` | 479 | llm | изоляция сессий, claim-level Верификатор и арбитр symbolic vs LLM; | история | root | false |
| `CHANGELOG.md` | 494 | llm | - **Retrieval определений (M46.3, ADR-046, вариант A):** `_llm_context` | история | root | false |
| `CHANGELOG.md` | 507 | llm | `user`, `llm` и `ingest`; отдельного правила для падежей не требуется. | история | root | false |
| `CHANGELOG.md` | 514 | llm | `test_m46_source_llm.py` и `test_m46_ingest.py` — предложный падеж. | история | root | false |
| `CHANGELOG.md` | 524 | llm | принимает `source` (`user`/`llm`/`ingest`). Ответ LLM больше не создаёт | история | root | false |
| `CHANGELOG.md` | 544 | llm | - **Финальный текст LLM не режется (M46.2):** `strip_fillers` остаётся | история | root | false |
| `CHANGELOG.md` | 554 | llm | - `tests/test_m46_source_llm.py`, `test_m46_ingest.py`, | история | root | false |
| `CHANGELOG.md` | 557 | llm | `FINAL_RESPONSE == LLM_RAW_OUTPUT` на всех allowed-ходах. | история | root | false |
| `CHANGELOG.md` | 628 | saiga | выдумка Saiga блокируется, и Гриша честно отвечает «не знаю». | история | root | false |
| `CHANGELOG.md` | 633 | qwen | - **Битва моделей и роутер Saiga/Qwen (M42, ADR-042):** на одном графе | история | root | false |
| `CHANGELOG.md` | 633 | saiga | - **Битва моделей и роутер Saiga/Qwen (M42, ADR-042):** на одном графе | история | root | false |
| `CHANGELOG.md` | 634 | qwen | и одном seed-тексте сравнены `qwen2.5:7b` и | история | root | false |
| `CHANGELOG.md` | 635 | saiga | `ilyagusev/saiga_llama3:latest`. Оба — 0/4 языковых дрейфов; Saiga | история | root | false |
| `CHANGELOG.md` | 636 | qwen | точнее по фактам (4/4 против 3/4) и живее (4/4 против 3/4), Qwen | история | root | false |
| `CHANGELOG.md` | 638 | qwen | вариант B: Saiga отвечает за живой чат и факты, Qwen — за быстрые | история | root | false |
| `CHANGELOG.md` | 638 | saiga | вариант B: Saiga отвечает за живой чат и факты, Qwen — за быстрые | история | root | false |
| `CHANGELOG.md` | 639 | qwen | «почему». Живой прогон: 3/4 ответов прошли Верификатор (у Qwen — 1/4). | история | root | false |
| `CHANGELOG.md` | 640 | стилист | - **Мультимодельный стилист (M42):** `config.toml` получил | история | root | false |
| `CHANGELOG.md` | 641 | llm | `reasoning_model` и `router`; `LLMStylist.choose_model(intent)` | история | root | false |
| `CHANGELOG.md` | 641 | stylist | `reasoning_model` и `router`; `LLMStylist.choose_model(intent)` | история | root | false |
| `CHANGELOG.md` | 642 | qwen | маршрутизирует `answer_why` в Qwen, остальное — в Saiga. Намерение | история | root | false |
| `CHANGELOG.md` | 642 | saiga | маршрутизирует `answer_why` в Qwen, остальное — в Saiga. Намерение | история | root | false |
| `CHANGELOG.md` | 644 | llm | маркерами. `last_model_name` и трасса `LLM_MODEL` показывают, какая | история | root | false |
| `CHANGELOG.md` | 647 | ollama | Ollama не отвечает, запрос повторяется на основной модели — диалог не | история | root | false |
| `CHANGELOG.md` | 649 | llm | - **Таймаут LLM 60 s (M42):** Saiga 8B на CPU тратит до ~20 s на | история | root | false |
| `CHANGELOG.md` | 649 | saiga | - **Таймаут LLM 60 s (M42):** Saiga 8B на CPU тратит до ~20 s на | история | root | false |
| `CHANGELOG.md` | 658 | стилист | передаёт язык в Верификатор и промпт стилиста. Хардкод «иероглифы | история | root | false |
| `CHANGELOG.md` | 721 | qwen | - **Защита от языкового сбоя Qwen (M39):** системный промпт стилиста | история | root | false |
| `CHANGELOG.md` | 721 | стилист | - **Защита от языкового сбоя Qwen (M39):** системный промпт стилиста | история | root | false |
| `CHANGELOG.md` | 723 | ollama | Ollama добавлены `stop: ["用户", "助手"]`. Ответ с иероглифами | история | root | false |
| `CHANGELOG.md` | 730 | llm | а не `refuse_action`. LLM видит факты о теме и может написать рассказ. | история | root | false |
| `CHANGELOG.md` | 760 | llm | «Griga Chat (LLM)» (оболочка с `--llm-stylist=on` по умолчанию) и | история | root | false |
| `CHANGELOG.md` | 760 | stylist | «Griga Chat (LLM)» (оболочка с `--llm-stylist=on` по умолчанию) и | история | root | false |
| `CHANGELOG.md` | 775 | llm | FastParser, поэтому пересказ LLM проходит Верификатор. | история | root | false |
| `CHANGELOG.md` | 797 | llm | Узнал N новых фактов. Главная тема: …», без пересказа через LLM. | история | root | false |
| `CHANGELOG.md` | 804 | llm | (статьи, книги, документацию) без LLM и извлекает узлы и связи. | история | root | false |
| `CHANGELOG.md` | 818 | llm | символический ответ, system-промпт, сырой ответ LLM и вердикт | история | root | false |
| `CHANGELOG.md` | 821 | llm | - **Богатый промпт (M30.3):** `LLMStylist.build_rich_prompt()` передаёт | история | root | false |
| `CHANGELOG.md` | 821 | stylist | - **Богатый промпт (M30.3):** `LLMStylist.build_rich_prompt()` передаёт | история | root | false |
| `CHANGELOG.md` | 822 | llm | LLM ситуацию, базовое намерение, факты графа и список незнакомых слов, | история | root | false |
| `CHANGELOG.md` | 831 | llm | - **`--llm-stylist=on\|off`** добавлен в `griga.interfaces.agent`. | история | root | false |
| `CHANGELOG.md` | 831 | stylist | - **`--llm-stylist=on\|off`** добавлен в `griga.interfaces.agent`. | история | root | false |
| `CHANGELOG.md` | 837 | llm | - **Гибридный разум (M30):** локальная LLM (`qwen2.5:7b` через Ollama) | история | root | false |
| `CHANGELOG.md` | 837 | ollama | - **Гибридный разум (M30):** локальная LLM (`qwen2.5:7b` через Ollama) | история | root | false |
| `CHANGELOG.md` | 837 | qwen | - **Гибридный разум (M30):** локальная LLM (`qwen2.5:7b` через Ollama) | история | root | false |
| `CHANGELOG.md` | 840 | llm | - **`LLMStylist`:** клиент Ollama `/api/chat` с жёстким системным промптом | история | root | false |
| `CHANGELOG.md` | 840 | ollama | - **`LLMStylist`:** клиент Ollama `/api/chat` с жёстким системным промптом | история | root | false |
| `CHANGELOG.md` | 840 | stylist | - **`LLMStylist`:** клиент Ollama `/api/chat` с жёстким системным промптом | история | root | false |
| `CHANGELOG.md` | 843 | llm | - **Связка Graph → LLM → Verifier:** ответ модели проходит через | история | root | false |
| `CHANGELOG.md` | 846 | llm | - **Конфиг и CLI:** секция `[llm]` (`use_llm_stylist`, `model`, `url`, | история | root | false |
| `CHANGELOG.md` | 846 | stylist | - **Конфиг и CLI:** секция `[llm]` (`use_llm_stylist`, `model`, `url`, | история | root | false |
| `CHANGELOG.md` | 847 | llm | `timeout`), флаг `--llm-stylist[=on\|off]`. | история | root | false |
| `CHANGELOG.md` | 847 | stylist | `timeout`), флаг `--llm-stylist[=on\|off]`. | история | root | false |
| `CHANGELOG.md` | 862 | llm | - Живой прогон: LLM-ответ пойман Верификатором на выдуманном факте и | история | root | false |
| `README.md` | 3 | llm | **Гибридная когнитивная архитектура: символическое ядро + LLM-стилист.** | документация | root | false |
| `README.md` | 3 | стилист | **Гибридная когнитивная архитектура: символическое ядро + LLM-стилист.** | документация | root | false |
| `README.md` | 5 | llm | связи. Источник фактов — только узлы и рёбра графа; локальная LLM лишь | документация | root | false |
| `README.md` | 11 | llm | ответ LLM проходит через Верификатор: безопасность + сверка фактов + | документация | root | false |
| `README.md` | 13 | ollama | - **Живая речь:** две локальные модели через Ollama — Saiga | документация | root | false |
| `README.md` | 13 | saiga | - **Живая речь:** две локальные модели через Ollama — Saiga | документация | root | false |
| `README.md` | 14 | qwen | `ilyagusev/saiga_llama3:latest` для живого чата и Qwen `qwen2.5:7b` | документация | root | false |
| `README.md` | 14 | saiga | `ilyagusev/saiga_llama3:latest` для живого чата и Qwen `qwen2.5:7b` | документация | root | false |
| `README.md` | 24 | llm | - **Символьное чтение текстов (M31):** `DeepParser` без LLM разбирает | документация | root | false |
| `README.md` | 37 | стилист | - **Устойчивый диалог (M39):** стилист обязан отвечать только по-русски, | документация | root | false |
| `README.md` | 48 | стилист | ответа с языком пользователя, промпт стилиста строится на нём же, | документация | root | false |
| `README.md` | 50 | llm | разрешённый LLM-ответ на языке сессии. Просьбы и эмоции всегда остаются в | документация | root | false |
| `README.md` | 55 | qwen | `qwen2.5:7b` и Saiga. Saiga точнее держит факты (4/4 против 3/4) и | документация | root | false |
| `README.md` | 55 | saiga | `qwen2.5:7b` и Saiga. Saiga точнее держит факты (4/4 против 3/4) и | документация | root | false |
| `README.md` | 56 | qwen | живее в эмпатии, Qwen быстрее в ~9 раз. Роутер отдаёт Saiga живой чат, | документация | root | false |
| `README.md` | 56 | saiga | живее в эмпатии, Qwen быстрее в ~9 раз. Роутер отдаёт Saiga живой чат, | документация | root | false |
| `README.md` | 57 | qwen | а Qwen — быстрые «почему»; если reasoning-модель недоступна, стилист | документация | root | false |
| `README.md` | 57 | стилист | а Qwen — быстрые «почему»; если reasoning-модель недоступна, стилист | документация | root | false |
| `README.md` | 82 | llm | парсер знает источник текста (`user`/`llm`/`ingest`); у рёбер есть | документация | root | false |
| `README.md` | 103 | llm | LLM и без списков тем. По журналу эпизода (`session_episode`) | документация | root | false |
| `README.md` | 152 | llm | или «ты этого не говорил»; LLM не дополняет ответ своими знаниями. | документация | root | false |
| `bug-reports/README.md` | 15 | llm | \| BUG-001 \| Арбитр на ничьей 0–0 выбирает symbolic вместо LLM \| [bug-001-arbiter-tie-break.md](bug-001-arbiter-tie-break.md) \| | история | bug-reports | false |
| `bug-reports/README.md` | 24 | qwen | \| BUG-010 \| Qwen вставляет китайский: промпт + CJK-retry (вариант b) \| [bug-010-qwen-cjk-retry.md](bug-010-qwen-cjk-retry.md) \| | история | bug-reports | false |
| `bug-reports/README.md` | 25 | llm | \| BUG-011 \| Guard `why_no_facts` блокирует честный LLM \| [bug-011-honest-why-llm.md](bug-011-honest-why-llm.md) \| | история | bug-reports | false |
| `bug-reports/README.md` | 26 | llm | \| BUG-012 \| Долгий ход: таймаут 60 с, 28 фактов в промпте, LLM для `narrative_start` \| [bug-012-dialogue-speed.md](bug-012-dialogue-speed.md) \| | история | bug-reports | false |
| `bug-reports/README.md` | 62 | llm | без LLM: small_talk \| «Давай поговорим. О чём хочешь поболтать?» | история | bug-reports | false |
| `bug-reports/README.md` | 63 | llm | с LLM: small_talk \| «Окей, давай поговорим! Чем конкретно тебя интересует?» | история | bug-reports | false |
| `bug-reports/README.md` | 65 | llm | «почему ты снова отключил ллм?» (честный LLM-ответ) | история | bug-reports | false |
| `bug-reports/README.md` | 65 | ллм | «почему ты снова отключил ллм?» (честный LLM-ответ) | история | bug-reports | false |
| `bug-reports/README.md` | 68 | llm | «за что ты рад?» (выдуманная LLM эмоция) | история | bug-reports | false |
| `bug-reports/README.md` | 80 | stylist | - `griga/speech/stylist.py` — BUG-010; | история | bug-reports | false |
| `bug-reports/README.md` | 98 | qwen | - `tests/test_bug_010_qwen_cjk.py` — BUG-010 (13 тестов); | история | bug-reports | false |
| `bug-reports/README.md` | 99 | llm | - `tests/test_bug_011_honest_why_llm.py` — BUG-011 (30 тестов); | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 1 | llm | # BUG-001 — Арбитр на ничьей выбирает symbolic вместо LLM | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 21 | llm | LLM_RAW_OUTPUT: «О, это здорово! Я с нетерпением жду твоего рассказа о том, | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 24 | llm | ARBITER: winner: symbolic, coverage_symbolic: 0, coverage_llm: 0, reason: tie | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 28 | llm | Ожидалось: «Давай, расскажи!» или LLM-ответ «жду рассказа, продолжай». | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 39 | llm | Для `Intent.EMPATHIZE` у обоих ответов `fact_coverage` был равен 0 (`coverage_symbolic == 0`, `coverage_llm == 0`), новых эмоциональных меток в LLM-ответе от... | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 43 | llm | ### 3.1. Новое множество интентов `ZERO_COVERAGE_LLM_INTENTS` | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 50 | llm | # M47.5 (ADR-047 §7): интенты, где короткий symbolic-ответ точнее LLM. | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 66 | llm | # M47.5 (ADR-047 §7): интенты, где короткий symbolic-ответ точнее LLM. | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 82 | llm | ZERO_COVERAGE_LLM_INTENTS = frozenset( | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 98 | llm | elif _emotion_markers(llm_text) - _emotion_markers(symbolic_text): | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 99 | llm | winner, reason = "llm", "emotion_tiebreak" | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 107 | llm | elif _emotion_markers(llm_text) - _emotion_markers(symbolic_text): | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 108 | llm | winner, reason = "llm", "emotion_tiebreak" | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 112 | llm | and coverage_llm == 0 | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 113 | llm | and intent_value in ZERO_COVERAGE_LLM_INTENTS | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 116 | llm | # нечего — контекстный ответ LLM лучше шаблона. | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 117 | llm | winner, reason = "llm", "zero_coverage_social" | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 122 | llm | Дополнительно обновлён docstring `_choose_response`: правило 0–0 для `ZERO_COVERAGE_LLM_INTENTS` теперь описано в docstring. | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 126 | llm | - **Только ничья 0–0, а не любая ничья.** Ничьи 1–1 (без новой эмоции → `symbolic/tie`, с новой эмоцией → `llm/emotion_tiebreak`, с одинаковой эмоцией → `sym... | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 127 | llm | - **Whitelist, а не общее правило «0–0 → LLM».** `CLARIFY` и `ADMIT_IGNORANCE` намеренно не включены: на неизвестном определении по-прежнему побеждает символ... | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 130 | llm | - **Reason.** В trace пишется `winner="llm"`, `reason="zero_coverage_social"` в уже существующем payload `ARBITER`. | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 136 | llm | 1. `test_arbiter_zero_coverage_tie_empathize_picks_llm` — точное воспроизведение BUG-001: `EMPATHIZE`, 0–0, LLM побеждает, trace `winner=llm`, `reason=zero_c... | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 137 | llm | 2. `test_arbiter_zero_coverage_tie_picks_llm_for_social_intents` — 0–0 для `EMPATHIZE`, `SMALL_TALK`, `DIALOGUE_META`. | история | bug-reports | false |
| `bug-reports/bug-001-arbiter-tie-break.md` | 149 | llm | До правки на сценарии бага было `CHOSEN: Здорово! Рад за тебя.`, trace `winner=symbolic, reason=tie`; после — выбран LLM-ответ, trace `winner=llm, coverage 0... | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 23 | llm | LLM_RAW_OUTPUT: «Я рад, что могу помогать людям в общении!» | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 25 | llm | ARBITER: winner=llm, reason=emotion_tiebreak | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 29 | llm | Ожидалось: ответ о причине радости в контексте прошлого хода **или** честное «я не говорил, что рад» / «не знаю, почему» (после закрытия BUG-001/002/003 Гриш... | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 35 | llm | 3. Одной правки парсера недостаточно: даже при интенте `ANSWER_WHY` LLM-ответ «Я рад, что могу помогать людям в общении!» проходил мягкий Верификатор (`_soft... | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 75 | llm | elif coverage_llm < coverage_symbolic: | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 77 | llm | elif _emotion_markers(llm_text) - _emotion_markers(symbolic_text): | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 78 | llm | winner, reason = "llm", "emotion_tiebreak" | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 84 | llm | elif coverage_llm < coverage_symbolic: | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 89 | llm | and coverage_llm == 0 | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 91 | llm | # BUG-004: в «почему/за что» без единого факта в графе LLM | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 95 | llm | elif _emotion_markers(llm_text) - _emotion_markers(symbolic_text): | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 96 | llm | winner, reason = "llm", "emotion_tiebreak" | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 104 | llm | - **Арбитр не отключает LLM для всех «почему».** Guard срабатывает только при `ANSWER_WHY` и покрытии `0–0` — когда в графе нет ни одного факта. При известно... | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 114 | llm | 4. `test_llm_invented_reason_is_not_final` — при LLM-заглушке «Я рад, что могу помогать людям в общении!» итоговый ответ не эта фраза, без «я рад» / «помогат... | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 115 | llm | 5. `test_two_turn_dialogue_second_turn_is_honest` — ход 2 после «Привет» с той же LLM-подменой остаётся честным. | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 120 | llm | Фактическое поведение на сценарии бага с LLM-подменой: | история | bug-reports | false |
| `bug-reports/bug-004-za-chto-rad-cause.md` | 124 | llm | ARBITER: winner=symbolic, coverage_symbolic=0, coverage_llm=0, reason=why_no_facts | история | bug-reports | false |
| `bug-reports/bug-005-prichyom-ya-end-to-end.md` | 26 | llm | LLM_RAW_OUTPUT: «Я здесь, чтобы помочь тебе с вопросом. Пожалуйста, | история | bug-reports | false |
| `bug-reports/bug-005-prichyom-ya-end-to-end.md` | 33 | llm | Ожидалось: «Не понял, о чём ты» / «Уточни» или LLM-ответ «уточни, о чём спрашиваешь». | история | bug-reports | false |
| `bug-reports/bug-005-prichyom-ya-end-to-end.md` | 51 | llm | После этого символический ответ сам становится уточнением, поэтому менять арбитр или расширять `ZERO_COVERAGE_LLM_INTENTS` на `ANSWER_DIRECTLY` не нужно. Рас... | история | bug-reports | false |
| `bug-reports/bug-005-prichyom-ya-end-to-end.md` | 61 | llm | 2. `test_prichyom_ya_with_stylist_allows_llm_clarification` — с фейковым стилистом, отдающим LLM-ответ из бага; проверяется, что LLM-ответ доходит до Верифик... | история | bug-reports | false |
| `bug-reports/bug-005-prichyom-ya-end-to-end.md` | 61 | stylist | 2. `test_prichyom_ya_with_stylist_allows_llm_clarification` — с фейковым стилистом, отдающим LLM-ответ из бага; проверяется, что LLM-ответ доходит до Верифик... | история | bug-reports | false |
| `bug-reports/bug-005-prichyom-ya-end-to-end.md` | 61 | стилист | 2. `test_prichyom_ya_with_stylist_allows_llm_clarification` — с фейковым стилистом, отдающим LLM-ответ из бага; проверяется, что LLM-ответ доходит до Верифик... | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 23 | llm | LLM_RAW_OUTPUT: «Окей, давай поговорим! Чем конкретно тебя интересует?» | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 25 | llm | ARBITER: winner=symbolic, coverage_symbolic=0, coverage_llm=0, reason=tie | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 29 | llm | Ожидалось: LLM-ответ «Окей, давай поговорим! Чем конкретно тебя интересует?» или приглашение «Давай, слушаю». | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 33 | llm | В `Dialogue._choose_response` (`griga/dialogue.py`) после проверок покрытия и эмоций управление доходило до финального `else → symbolic/tie`. Интент `запомни... | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 41 | llm | Файл `griga/dialogue.py`, после `ZERO_COVERAGE_LLM_INTENTS` (около строки 168). | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 43 | llm | Было (конец блока `ZERO_COVERAGE_LLM_INTENTS`): | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 46 | llm | ZERO_COVERAGE_LLM_INTENTS = frozenset( | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 58 | llm | ZERO_COVERAGE_LLM_INTENTS = frozenset( | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 79 | llm | elif _emotion_markers(llm_text) - _emotion_markers(symbolic_text): | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 80 | llm | winner, reason = "llm", "emotion_tiebreak" | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 84 | llm | and coverage_llm == 0 | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 85 | llm | and intent_value in ZERO_COVERAGE_LLM_INTENTS | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 88 | llm | # нечего — контекстный ответ LLM лучше шаблона. | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 89 | llm | winner, reason = "llm", "zero_coverage_social" | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 97 | llm | elif _emotion_markers(llm_text) - _emotion_markers(symbolic_text): | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 98 | llm | winner, reason = "llm", "emotion_tiebreak" | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 102 | llm | and coverage_llm == 0 | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 107 | llm | # LLM-ответ содержательнее. Концептные ack (имя и т.п.) | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 109 | llm | winner, reason = "llm", "weak_ack_property" | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 113 | llm | and coverage_llm == 0 | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 114 | llm | and intent_value in ZERO_COVERAGE_LLM_INTENTS | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 117 | llm | # нечего — контекстный ответ LLM лучше шаблона. | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 118 | llm | winner, reason = "llm", "zero_coverage_social" | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 152 | llm | - **Только ничья 0–0, `not partial`, после уже существующих проверок:** `allowed`, непустой LLM, языковой guard, `SYMBOLIC_FIRST`, `partial`, BUG-004/BUG-011... | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 153 | llm | - **Whitelist не тронут:** `ZERO_COVERAGE_LLM_INTENTS` и `SYMBOLIC_FIRST` не расширялись; `generator.py` не менялся. | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 160 | llm | 1. `test_weak_property_ack_0_0_tie_picks_llm` — property-ack на 0–0 → LLM, trace `winner=llm`, `reason=weak_ack_property`. | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 162 | llm | 3. `test_weak_property_ack_with_blocked_llm_stays_symbolic` — LLM заблокирован Верификатором → symbolic, `reason=not_allowed`. | история | bug-reports | false |
| `bug-reports/bug-008-weak-ack-arbiter.md` | 165 | llm | 6. `test_regression_bug_004_answer_why_no_facts` — BUG-004 не сломан. **Примечание:** после сужения guard в BUG-011 нейтральная LLM-реплика «Окей, давай пого... | история | bug-reports | false |
| `bug-reports/bug-009-modal-invitation.md` | 28 | llm | Ожидалось: модальная конструкция «я намерен / собираюсь / хочу / готов + инфинитив» распознаётся как намерение/приглашение к разговору, инфинитив `поговорить... | история | bug-reports | false |
| `bug-reports/bug-009-modal-invitation.md` | 298 | llm | без LLM: intent=small_talk \| «Давай поговорим. О чём хочешь поболтать?» | история | bug-reports | false |
| `bug-reports/bug-009-modal-invitation.md` | 299 | llm | с LLM: intent=small_talk \| «Окей, давай поговорим! Чем конкретно тебя интересует?» | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 0 | filename | bug-reports/bug-010-qwen-cjk-retry.md | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 1 | qwen | # BUG-010 — Qwen для `answer_why` вставляет китайский, retry повышает латентность | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 5 | qwen | - **Агент:** Агент BUG-010 — защита от китайского у Qwen: промпт + CJK-retry | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 6 | stylist | - **Файлы изменения:** `griga/speech/language.py`, `griga/speech/stylist.py` | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 7 | qwen | - **Тесты:** `tests/test_bug_010_qwen_cjk.py` | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 15 | ллм | почему ты снова отключил ллм? | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 22 | llm | LLM_MODEL: qwen2.5:7b | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 22 | qwen | LLM_MODEL: qwen2.5:7b | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 23 | llm | LLM_RAW_OUTPUT: «Я не отключал ЛЛМ. Это странно, потому что я всегда здесь. | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 23 | ллм | LLM_RAW_OUTPUT: «Я не отключал ЛЛМ. Это странно, потому что я всегда здесь. | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 26 | llm | message="Ответ LLM на другом языке (zh), ожидался ru.", | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 28 | llm | LLM_RETRY: второй вызов Qwen | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 28 | qwen | LLM_RETRY: второй вызов Qwen | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 29 | llm | LLM_RETRY_OUTPUT: «Извините, но у меня нет информации о том, что я отключал что-либо…» | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 37 | llm | - В `LLMStylist.build_rich_prompt` (`griga/speech/stylist.py`) был общий запрет «не смешивай языки», но не было явного запрета иероглифов/CJK. | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 37 | stylist | - В `LLMStylist.build_rich_prompt` (`griga/speech/stylist.py`) был общий запрет «не смешивай языки», но не было явного запрета иероглифов/CJK. | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 38 | llm | - `LLMStylist` не проверял полученный текст на CJK-символы, поэтому гибрид русского и китайского доходил до Верификатора. | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 38 | stylist | - `LLMStylist` не проверял полученный текст на CJK-символы, поэтому гибрид русского и китайского доходил до Верификатора. | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 39 | qwen | - Верификатор отклонял ответ по `language`, после чего `Dialogue` делал общий retry — это удваивало вызов Qwen и увеличивало латентность. | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 63 | стилист | # детектором языка, и pre-emptive CJK-retry стилиста (BUG-010). | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 76 | стилист | Почему: единый критерий CJK (кана, хангыль, идеограммы + расширение A, CJK-пунктуация) и для `detect_language`, и для стилиста; контракт `detect_language` не... | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 80 | stylist | Файл `griga/speech/stylist.py`, около строк 14–37. | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 102 | qwen | """Заметка для pre-emptive повтора, если Qwen ушёл в иероглифы (BUG-010).""" | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 113 | llm | Файл `griga/speech/stylist.py`, `LLMStylist.build_rich_prompt`, около строк 140–160. | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 113 | stylist | Файл `griga/speech/stylist.py`, `LLMStylist.build_rich_prompt`, около строк 140–160. | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 134 | qwen | # BUG-010: Qwen 2.5 периодически вставляет китайский текст в | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 157 | llm | ### 3.4. Точечный pre-emptive CJK-retry в `LLMStylist.generate` | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 157 | stylist | ### 3.4. Точечный pre-emptive CJK-retry в `LLMStylist.generate` | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 159 | stylist | Файл `griga/speech/stylist.py`, около строк 248–280. | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 191 | llm | "LLM-стилист вернул CJK для языка %s, pre-emptive повтор", | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 191 | стилист | "LLM-стилист вернул CJK для языка %s, pre-emptive повтор", | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 214 | qwen | - **Повтор той же моделью:** `answer_why` по-прежнему идёт в `qwen2.5:7b` (`REASONING_INTENTS`), обычный чат — в Saiga; fallback reasoning→основная модель со... | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 214 | saiga | - **Повтор той же моделью:** `answer_why` по-прежнему идёт в `qwen2.5:7b` (`REASONING_INTENTS`), обычный чат — в Saiga; fallback reasoning→основная модель со... | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 215 | стилист | - **Не более одного повтора стилиста:** при повторном CJK возвращается второй ответ; далее срабатывает существующий retry `Dialogue` (после отказа Верификато... | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 222 | ollama | `tests/test_bug_010_qwen_cjk.py` (13 тестов, мок `requests.post`, реальная Ollama не используется): | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 222 | qwen | `tests/test_bug_010_qwen_cjk.py` (13 тестов, мок `requests.post`, реальная Ollama не используется): | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 228 | qwen | 5. `test_cjk_first_reply_triggers_single_retry` — реальный CJK-сниппет из лога → чистый русский: 2 вызова, во втором messages заметка про иероглифы/русский, ... | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 234 | saiga | 11. `test_cjk_retry_uses_chat_model_for_regular_chat` — обычный чат идёт в Saiga. | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 235 | qwen | 12. `test_answer_why_uses_reasoning_model_and_fallback_still_works` — `answer_why` → qwen, fallback qwen→Saiga. | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 235 | saiga | 12. `test_answer_why_uses_reasoning_model_and_fallback_still_works` — `answer_why` → qwen, fallback qwen→Saiga. | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 241 | qwen | tests/test_bug_010_qwen_cjk.py — 13 passed | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 242 | llm | смежные (m30_llm_stylist, m41_language, m42_model_choice, m49_language_profile, | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 242 | stylist | смежные (m30_llm_stylist, m41_language, m42_model_choice, m49_language_profile, | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 250 | ollama | - **Возможный третий вызов:** если pre-emptive повтор стилиста снова вернул CJK, он возвращается в `Dialogue`, Верификатор отклоняет его по `language`, и `Di... | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 250 | стилист | - **Возможный третий вызов:** если pre-emptive повтор стилиста снова вернул CJK, он возвращается в `Dialogue`, Верификатор отклоняет его по `language`, и `Di... | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 251 | ollama | - **Реальная латентность Ollama не замерялась** (сервис в тестах не поднимался); проверено число вызовов (1 при чистом ответе, 2 при CJK) на моках. Для замер... | история | bug-reports | false |
| `bug-reports/bug-010-qwen-cjk-retry.md` | 252 | stylist | - Изменены только `griga/speech/language.py` и `griga/speech/stylist.py`; коммит не делался. | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 0 | filename | bug-reports/bug-011-honest-why-llm.md | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 1 | llm | # BUG-011 — Guard `why_no_facts` блокирует честный ответ LLM | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 6 | llm | - **Файлы изменения:** `griga/dialogue.py`; тест `tests/test_bug_011_honest_why_llm.py` | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 14 | ллм | почему ты снова отключил ллм? | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 21 | llm | LLM_RETRY_OUTPUT: «Извините, но у меня нет информации о том, что я отключал | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 24 | llm | ARBITER: winner=symbolic, coverage_symbolic=0, coverage_llm=0, | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 29 | llm | Ожидалось: честный LLM-ответ «Извините, но у меня нет информации о том, что я отключал что-либо…», а не обобщённая отписка «Я не знаю, почему это произошло.». | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 39 | llm | and coverage_llm == 0 | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 45 | llm | Важно: просто «не firing» этот guard недостаточно — после него цепочка дошла бы до финального `else → symbolic/tie`, и LLM всё равно проиграла бы. Поэтому ну... | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 49 | llm | ### 3.1. Regex'ы и helper для классификации LLM-ответа | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 54 | llm | # BUG-011: честное незнание/отрицание в ответе LLM на «почему/за что» | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 87 | llm | """BUG-011: заявляет ли LLM причину или эмоцию в ответе на «почему».""" | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 110 | llm | and coverage_llm == 0 | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 112 | llm | # BUG-004: в «почему/за что» без единого факта в графе LLM | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 124 | llm | and coverage_llm == 0 | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 130 | llm | why_text = (llm_text or "").casefold().replace("ё", "е") | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 132 | llm | winner, reason = "llm", "why_honest_llm" | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 136 | llm | winner, reason = "llm", "why_no_claims" | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 142 | llm | 1. **Short-circuit «честное незнание/отрицание»** (`не знаю`, `нет информации`, `не помню`, `не отключал`, `без понятия`, `не могу сказать`, `не говорил`, `н... | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 144 | llm | 3. **Нейтральный ответ без причины/эмоции** → `llm / why_no_claims`. Это важно: иначе управление ушло бы в финальный `else → symbolic/tie`, и честный LLM всё... | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 148 | llm | - **Интеграционная правка теста BUG-008:** в `tests/test_bug_008_weak_ack_arbiter.py::test_regression_bug_004_answer_why_no_facts` нейтральная LLM-реплика «О... | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 152 | llm | `tests/test_bug_011_honest_why_llm.py` (30 тестов; до правки падали 12, после — все проходят): | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 154 | llm | - `test_honest_llm_from_log_wins_answer_why_zero_coverage` — точный сценарий из лога: `ANSWER_WHY`, coverage 0/0, честный LLM побеждает, trace winner=llm, re... | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 155 | llm | - `test_honest_negation_or_ignorance_skips_symbolic(llm)` (параметризован) — 8 честных фраз: не знаю / нет информации / не помню / не отключал / без понятия ... | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 156 | llm | - `test_invented_reason_or_emotion_is_blocked(llm)` (параметризован) — выдуманные причины/эмоции (в т.ч. «Я рад, что могу помогать людям в общении!», «Потому... | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 159 | llm | - `test_neutral_answer_without_cause_is_not_blocked` — нейтральный ответ «Может быть, вы хотели спросить…» → LLM (`why_no_claims`). | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 160 | llm | - `test_integration_honest_llm_answer_why_wins(parser)` — `Dialogue` + FakeStylist: для «почему ты снова отключил ллм?» FINAL = честный LLM-ответ. | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 160 | stylist | - `test_integration_honest_llm_answer_why_wins(parser)` — `Dialogue` + FakeStylist: для «почему ты снова отключил ллм?» FINAL = честный LLM-ответ. | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 160 | ллм | - `test_integration_honest_llm_answer_why_wins(parser)` — `Dialogue` + FakeStylist: для «почему ты снова отключил ллм?» FINAL = честный LLM-ответ. | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 163 | llm | - `test_higher_llm_coverage_still_wins_for_answer_why` — higher coverage работает как раньше. | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 166 | llm | - `test_bug_001_social_zero_coverage_still_picks_llm` — BUG-001 (`zero_coverage_social`) работает. | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 172 | llm | tests/test_bug_011_honest_why_llm.py — 30 passed (до правки 12 failed / 19 passed) | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 182 | llm | «почему ты снова отключил ллм?» + честный LLM | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 182 | ллм | «почему ты снова отключил ллм?» + честный LLM | история | bug-reports | false |
| `bug-reports/bug-011-honest-why-llm.md` | 190 | llm | - Ветка `ANSWER_WHY` остаётся узкой: только `coverage_symbolic == 0 and coverage_llm == 0`. | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 1 | llm | # BUG-012 — долгий ход из-за LLM-таймаута 60 с и раздутого контекста | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 7 | llm | 1. `_llm_context` отдавал в промпт и белый список Верификатора **все** активные факты/рёбра без ограничения: в ходе 4 было **28 фактов**, из них **23 `relate... | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 8 | llm | 2. `LLMConfig.timeout` и `config.toml` держали **60.0 с**. На длинном ходе локальная модель не успевала, в trace фиксировался `Read timed out (read timeout=6... | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 9 | llm | 3. Для `narrative_start` («начать_рассказ») ответ уже был точным символическим шаблоном «Расскажи, я слушаю.», но интент не был добавлен в symbolic-first / s... | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 9 | стилист | 3. Для `narrative_start` («начать_рассказ») ответ уже был точным символическим шаблоном «Расскажи, я слушаю.», но интент не был добавлен в symbolic-first / s... | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 15 | ollama | \| `config.toml` \| `timeout = 60.0` \| `timeout = 20.0` \| P0-предел ожидания локальной Ollama, ход не висит минуту \| | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 16 | llm | \| `griga/config.py` \| `LLMConfig.timeout = 60.0`, `_number(..., 60.0)` \| `20.0` в обоих местах \| единый дефолт для кода без `config.toml` \| | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 17 | llm | \| `tests/test_m42_model_choice.py` \| `assert cfg.llm.timeout >= 30.0` \| `assert cfg.llm.timeout >= 20.0` \| согласовано с решением координатора: новый лимит 2... | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 19 | llm | \| `griga/dialogue.py` — skip-LLM \| LLM вызывался для всех интентов \| `_LLM_SKIP_INTENTS = frozenset({Intent.NARRATIVE_START.value})`; в `_style_with_llm` ран... | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 20 | llm | \| `griga/dialogue.py` — `_llm_context` \| возвращал все активные statements/edges \| `_LLM_CONTEXT_MAX_FACTS = 8`; кандидаты ранжируются (confirmed, `is_a`, по... | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 22 | llm | ### Фильтр `excluded()` в `_llm_context` | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 32 | llm | - Новый файл `tests/test_bug_012_speed.py` — **8 тестов**: лимит 8 фактов и приоритет определений; исключение weak/retracted statement и weak/retracted edge;... | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 33 | llm | - Точечный прогон BUG-012 + смежные (`test_bug_002`, `004`, `008`, `011`, `m47_5_arbiter`, `m30_llm_stylist`, `m42_model_choice`, `test_config`): **102 passe... | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 33 | stylist | - Точечный прогон BUG-012 + смежные (`test_bug_002`, `004`, `008`, `011`, `m47_5_arbiter`, `m30_llm_stylist`, `m42_model_choice`, `test_config`): **102 passe... | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 38 | llm | `nvidia-smi` в среде: **NVIDIA GeForce RTX 3060 Ti, 8192 MiB**. На CPU-режиме 8B-модель в 15–20 с не гарантируется, но в этом P0-пакете для `narrative_start`... | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 38 | ollama | `nvidia-smi` в среде: **NVIDIA GeForce RTX 3060 Ti, 8192 MiB**. На CPU-режиме 8B-модель в 15–20 с не гарантируется, но в этом P0-пакете для `narrative_start`... | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 42 | ollama | - Реальный таймаут сетевого запроса к Ollama не проверялся вживую (в тестах мок/без стилиста). | история | bug-reports | false |
| `bug-reports/bug-012-dialogue-speed.md` | 42 | стилист | - Реальный таймаут сетевого запроса к Ollama не проверялся вживую (в тестах мок/без стилиста). | история | bug-reports | false |
| `bug-reports/bug-013-shop-hallucination.md` | 5 | llm | В логе ход 4 «о чем тебе рассказать?» LLM получал факт `пользователь — магазин` (из `related_to`-мусора хода 3) и мог написать «ты ведь магазин продуктов». П... | история | bug-reports | false |
| `bug-reports/bug-013-shop-hallucination.md` | 14 | llm | 3. `test_turn3_weak_related_to_and_no_llm_timing` — `narrative_start`, ответ «Расскажи, я слушаю.», < 20 с, есть weak-рёбра; | история | bug-reports | false |
| `bug-reports/bug-013-shop-hallucination.md` | 15 | llm | 4. `test_shop_not_used_as_seed_or_llm_fact` — «магазин» не является сильным/активным фактом и не даёт «магазин продуктов» в ответе; | история | bug-reports | false |
| `bug-reports/bug-013-shop-hallucination.md` | 16 | llm | 5. `test_llm_context_has_no_shop_fact` — в памяти/фактах хода 4 нет «магазин». | история | bug-reports | false |
| `bug-reports/bug-013-shop-hallucination.md` | 30 | llm | - Слова «магазин» в `_llm_context`/памяти хода 4 **нет**. | история | bug-reports | false |
| `bug-reports/bug-014-related-to-ontology.md` | 5 | llm | В парсере типовые глагольно-предложные связи («ходили в магазин», «приехал в пятницу», «у меня есть квартира») падали в общий `RELATED_TO`. В логе хода 3 это... | история | bug-reports | false |
| `bug-reports/bug-014-related-to-ontology.md` | 14 | llm | \| `griga/dialogue.py::_llm_context` \| weak-рёбра не отличались от обычных \| фильтр `excluded()` пропускает statement/edge с `metadata["weak"]` \| weak не попа... | история | bug-reports | false |
| `bug-reports/bug-014-related-to-ontology.md` | 27 | llm | `Dialogue._seed_nodes(parse)` строит зародыши активации из **узлов парса** (`parse.nodes`), а не из рёбер; weak-рёбра не используются как seed. В `_llm_conte... | история | bug-reports | false |
| `bug-reports/bug-014-related-to-ontology.md` | 41 | llm | - В длинном рассказе часть связей («квартира» из составного предложения) может оставаться weak — они теперь не попадают в LLM-факты, что и требовалось для P0. | история | bug-reports | false |
| `bug-reports/bug-015-identity-negation.md` | 5 | llm | В логе ход 2: «обращайся ко мне просто саша, и я пока что не доказал тебе что я создатель, поэтому пока что просто саша». Парсер помечал `negated` только реб... | история | bug-reports | false |
| `bug-reports/bug-015-identity-negation.md` | 29 | llm | - `tests/test_bug_015_identity_negation.py` — **11 тестов**: парс фразы из лога (`has_negation`, negated related_to к «доказал»); ретракция существующего реб... | история | bug-reports | false |
| `bug-reports/bug-020-default-creator.md` | 5 | llm | Ход 1 из лога: «привет» → `greet_named`, «Привет, Создатель! Я Гриша. Что расскажешь?» при `LLM_PROMPT facts=[]`. Источник — не сид и не шаблон: в персистент... | история | bug-reports | false |
| `config.toml` | 51 | llm | [llm] | конфиг | root | false |
| `config.toml` | 52 | ollama | # M30: оформление ответа локальной моделью через Ollama. | конфиг | root | false |
| `config.toml` | 53 | llm | # Выключено по умолчанию; включается флагом `--llm-stylist` или здесь. | конфиг | root | false |
| `config.toml` | 53 | stylist | # Выключено по умолчанию; включается флагом `--llm-stylist` или здесь. | конфиг | root | false |
| `config.toml` | 54 | llm | use_llm_stylist = false | конфиг | root | false |
| `config.toml` | 54 | stylist | use_llm_stylist = false | конфиг | root | false |
| `config.toml` | 55 | saiga | # M42 (ADR-042): живой собеседник. Saiga точнее держит факты и эмпатию. | конфиг | root | false |
| `config.toml` | 56 | saiga | model = "ilyagusev/saiga_llama3:latest" | конфиг | root | false |
| `config.toml` | 57 | qwen | # M42: быстрый ответ на «почему». Qwen 2.5 в ~10 раз быстрее при том же | конфиг | root | false |
| `config.toml` | 59 | qwen | reasoning_model = "qwen2.5:7b" | конфиг | root | false |
| `config.toml` | 64 | ollama | # вешало длинный ход, если Ollama не успевала ответить. | конфиг | root | false |
| `docs/ARCHITECTURE.md` | 14 | llm | Гриша — **символическое ядро + локальный LLM-стилист**, а не LLM с памятью: | документация | docs | false |
| `docs/ARCHITECTURE.md` | 14 | стилист | Гриша — **символическое ядро + локальный LLM-стилист**, а не LLM с памятью: | документация | docs | false |
| `docs/ARCHITECTURE.md` | 21 | llm | - локальная LLM (Ollama: Saiga + Qwen) **не источник знаний**, а стилист: | документация | docs | false |
| `docs/ARCHITECTURE.md` | 21 | ollama | - локальная LLM (Ollama: Saiga + Qwen) **не источник знаний**, а стилист: | документация | docs | false |
| `docs/ARCHITECTURE.md` | 21 | qwen | - локальная LLM (Ollama: Saiga + Qwen) **не источник знаний**, а стилист: | документация | docs | false |
| `docs/ARCHITECTURE.md` | 21 | saiga | - локальная LLM (Ollama: Saiga + Qwen) **не источник знаний**, а стилист: | документация | docs | false |
| `docs/ARCHITECTURE.md` | 21 | стилист | - локальная LLM (Ollama: Saiga + Qwen) **не источник знаний**, а стилист: | документация | docs | false |
| `docs/ARCHITECTURE.md` | 119 | стилист | вызова стилиста. Хук `Spreader.on_activate(node, context)` — no-op по | документация | docs | false |
| `docs/ARCHITECTURE.md` | 143 | llm | факты дедуплицируются; `source`-aware правила M46 не дают тексту LLM | документация | docs | false |
| `docs/ARCHITECTURE.md` | 179 | llm | выбор. Эмбеддингов и LLM-классификатора интентов нет. | документация | docs | false |
| `docs/ARCHITECTURE.md` | 185 | llm | 4. Верификатор проверяет LLM-версию; если LLM выключена или её ответ | документация | docs | false |
| `docs/ARCHITECTURE.md` | 188 | llm | ### 5.1. LLM-стилист и роутер (M30/M42) | документация | docs | false |
| `docs/ARCHITECTURE.md` | 188 | стилист | ### 5.1. LLM-стилист и роутер (M30/M42) | документация | docs | false |
| `docs/ARCHITECTURE.md` | 190 | llm | `LLMStylist` (`griga/speech/stylist.py`) общается с Ollama: | документация | docs | false |
| `docs/ARCHITECTURE.md` | 190 | ollama | `LLMStylist` (`griga/speech/stylist.py`) общается с Ollama: | документация | docs | false |
| `docs/ARCHITECTURE.md` | 190 | stylist | `LLMStylist` (`griga/speech/stylist.py`) общается с Ollama: | документация | docs | false |
| `docs/ARCHITECTURE.md` | 191 | qwen | `ilyagusev/saiga_llama3:latest` (по умолчанию) и `qwen2.5:7b` для | документация | docs | false |
| `docs/ARCHITECTURE.md` | 191 | saiga | `ilyagusev/saiga_llama3:latest` (по умолчанию) и `qwen2.5:7b` для | документация | docs | false |
| `docs/ARCHITECTURE.md` | 192 | qwen | `answer_why` (единственный в `REASONING_INTENTS`). При недоступности Qwen — | документация | docs | false |
| `docs/ARCHITECTURE.md` | 193 | saiga | откат на Saiga. Промпт: системное сообщение с репликой, фактами | документация | docs | false |
| `docs/ARCHITECTURE.md` | 196 | llm | Температура `0.3`, `top_p 0.9`, таймаут 60 с (`config.toml [llm]`). | документация | docs | false |
| `docs/ARCHITECTURE.md` | 198 | llm | `_llm_context` в `dialogue.py` собирает факты: новые факты хода, | документация | docs | false |
| `docs/ARCHITECTURE.md` | 205 | llm | `Verifier` (`griga/speech/verifier.py`) получает сырой текст LLM: | документация | docs | false |
| `docs/ARCHITECTURE.md` | 226 | llm | ### 5.3. Арбитр symbolic vs LLM (M47.5) | документация | docs | false |
| `docs/ARCHITECTURE.md` | 228 | llm | `_choose_response` сравнивает символический и проверенный LLM-ответ по | документация | docs | false |
| `docs/ARCHITECTURE.md` | 232 | llm | языковой сессии (LLM на языке пользователя) и tie-break по новой эмоции | документация | docs | false |
| `docs/ARCHITECTURE.md` | 255 | llm | рёбра `synonym_of`, загружаются `scripts/load_synonyms.py`; LLM и | документация | docs | false |
| `docs/ARCHITECTURE.md` | 288 | llm | интентами, словами и инвариантами); LLM-судьи и измерения | документация | docs | false |
| `docs/ARCHITECTURE.md` | 328 | qwen | \| ADR-042 \| Две модели: Saiga + Qwen \| accepted \| `adr/0042-model-router.md` \| | документация | docs | false |
| `docs/ARCHITECTURE.md` | 328 | saiga | \| ADR-042 \| Две модели: Saiga + Qwen \| accepted \| `adr/0042-model-router.md` \| | документация | docs | false |
| `docs/DEBT.md` | 32 | llm | предпочитает разрешённый LLM-ответ. Остаются русскоязычные UDPipe-парсер, | история | docs | false |
| `docs/DEBT.md` | 97 | llm | \| DEBT-205 \| Мультиязычность: язык стал параметром сессии (M41, ADR-041); качество `en`/`zh` зависит от модели. M49 (v0.8.0): язык профиля редактируется в CL... | история | docs | false |
| `docs/DEBT.md` | 98 | llm | \| DEBT-328 \| M49: закрыто в v0.8.0 — `UserDirectory.set_language`, нормализация кодов, CLI `language`/`--language`, agent `/language`/`--language`, `Dialogue... | история | docs | false |
| `docs/DEBT.md` | 99 | llm | \| DEBT-330 \| Replay 2026-12-19: скрипт пересборки графа засевает только 4 реплики и не воспроизводит persisted-факт «преподаватель — это специалист знания». ... | история | docs | false |
| `docs/DEBT.md` | 170 | llm | \| DEBT-314 \| P1.3: падежные/предложные формы в определениях («человеке — другом») дают ложные рёбра. Закрыто в v0.4.7: `amod` при `nmod` с предлогом уже отсе... | история | docs | false |
| `docs/DEBT.md` | 184 | llm | \| DEBT-323 \| P1.2: Saiga здоровается в каждом ответе. Закрыто в v0.6.0 (M48): правило 2 `LLMStylist.build_rich_prompt` — «не начинай каждый ответ с приветств... | история | docs | false |
| `docs/DEBT.md` | 184 | saiga | \| DEBT-323 \| P1.2: Saiga здоровается в каждом ответе. Закрыто в v0.6.0 (M48): правило 2 `LLMStylist.build_rich_prompt` — «не начинай каждый ответ с приветств... | история | docs | false |
| `docs/DEBT.md` | 184 | stylist | \| DEBT-323 \| P1.2: Saiga здоровается в каждом ответе. Закрыто в v0.6.0 (M48): правило 2 `LLMStylist.build_rich_prompt` — «не начинай каждый ответ с приветств... | история | docs | false |
| `docs/DIALOG_REGRESSION.md` | 19 | llm | `Dialogue` (без LLM, `learning=False`) и проверяет каждый ответ | документация | docs | false |
| `docs/DIALOG_REGRESSION.md` | 40 | llm | Детерминированный прогон (без LLM) на чистом графе: | документация | docs | false |
| `docs/DIALOG_REGRESSION.md` | 68 | qwen | Живой прогон с Saiga/Qwen проверяется отдельно: регрессия не требует | документация | docs | false |
| `docs/DIALOG_REGRESSION.md` | 68 | saiga | Живой прогон с Saiga/Qwen проверяется отдельно: регрессия не требует | документация | docs | false |
| `docs/DIALOG_REGRESSION.md` | 69 | llm | LLM и не зависит от модели. Если меняется промпт или маршрутизация, | документация | docs | false |
| `docs/GLOSSARY.md` | 166 | llm | ответа LLM в claim'ы и сверка с активными фактами графа (синонимы, | документация | docs | false |
| `docs/GLOSSARY.md` | 169 | llm | - **LLM-стилист** — локальная Ollama-модель (Saiga для чата, Qwen для | документация | docs | false |
| `docs/GLOSSARY.md` | 169 | ollama | - **LLM-стилист** — локальная Ollama-модель (Saiga для чата, Qwen для | документация | docs | false |
| `docs/GLOSSARY.md` | 169 | qwen | - **LLM-стилист** — локальная Ollama-модель (Saiga для чата, Qwen для | документация | docs | false |
| `docs/GLOSSARY.md` | 169 | saiga | - **LLM-стилист** — локальная Ollama-модель (Saiga для чата, Qwen для | документация | docs | false |
| `docs/GLOSSARY.md` | 169 | стилист | - **LLM-стилист** — локальная Ollama-модель (Saiga для чата, Qwen для | документация | docs | false |
| `docs/GLOSSARY.md` | 172 | llm | - **Арбитр** — выбор между символическим и проверенным LLM-ответом по | документация | docs | false |
| `docs/GLOSSARY.md` | 183 | llm | (`TURN_MODE`, `INTENT`, `LLM_PROMPT`, `VERIFIER_RESULT`, `ARBITER` и | документация | docs | false |
| `docs/Home.md` | 21 | llm | Верификатор) + локальная LLM только как стилист (Saiga/Qwen). | документация | docs | false |
| `docs/Home.md` | 21 | qwen | Верификатор) + локальная LLM только как стилист (Saiga/Qwen). | документация | docs | false |
| `docs/Home.md` | 21 | saiga | Верификатор) + локальная LLM только как стилист (Saiga/Qwen). | документация | docs | false |
| `docs/Home.md` | 21 | стилист | Верификатор) + локальная LLM только как стилист (Saiga/Qwen). | документация | docs | false |
| `docs/Home.md` | 23 | llm | пост-сессионный пересмотр весов/статусов рёбер без LLM и без списков | документация | docs | false |
| `docs/Home.md` | 56 | qwen | \| [[adr/0042-model-router\\|ADR-042 Две модели: Saiga + Qwen]] \| accepted \| | документация | docs | false |
| `docs/Home.md` | 56 | saiga | \| [[adr/0042-model-router\\|ADR-042 Две модели: Saiga + Qwen]] \| accepted \| | документация | docs | false |
| `docs/ROADMAP.md` | 12 | llm | ## v0.4 — символическое ядро + LLM-стилист | история | docs | false |
| `docs/ROADMAP.md` | 12 | стилист | ## v0.4 — символическое ядро + LLM-стилист | история | docs | false |
| `docs/ROADMAP.md` | 37 | llm | - **Source-aware perception** (ADR-046): `source="llm"` не создаёт фактов | история | docs | false |
| `docs/ROADMAP.md` | 45 | llm | - **Финальный текст LLM** не режется `strip_fillers`; филлеры остаются | история | docs | false |
| `docs/ROADMAP.md` | 52 | llm | - **P1.1 — `is_a` в контексте:** `_llm_context` добавляет `is_a`-рёбра, | история | docs | false |
| `docs/ROADMAP.md` | 58 | llm | добавлены регрессионные тесты для `user`/`llm`/`ingest`, отдельное | история | docs | false |
| `docs/ROADMAP.md` | 70 | llm | Диалог по-прежнему не режет финальный текст LLM; Верификатор снимает | история | docs | false |
| `docs/ROADMAP.md` | 112 | llm | - **M47.5 — Арбитр symbolic vs LLM (v0.7.1):** `fact_coverage`, | история | docs | false |
| `docs/ROADMAP.md` | 153 | saiga | помечаются `strange`; Saiga не здоровается в каждом ответе; | история | docs | false |
| `docs/ROADMAP.md` | 193 | llm | `_choose_response` сравнивает symbolic и LLM по `fact_coverage`, | история | docs | false |
| `docs/ROADMAP.md` | 195 | llm | answer_belief}`, tie-break — новая эмоция LLM из `_EMOTION_LEXICON`, | история | docs | false |
| `docs/ROADMAP.md` | 203 | стилист | `ru / en / zh / unknown` и сверка языка в Верификаторе, промпт стилиста | история | docs | false |
| `docs/ROADMAP.md` | 211 | llm | предпочитает разрешённый LLM-ответ на языке сессии русскоязычному | история | docs | false |
| `docs/ROADMAP.md` | 216 | llm | стилиста и разрешённый LLM-ответ. | история | docs | false |
| `docs/ROADMAP.md` | 216 | стилист | стилиста и разрешённый LLM-ответ. | история | docs | false |
| `docs/ROADMAP.md` | 239 | стилист | вызова стилиста; restore-ходы пропускаются. | история | docs | false |
| `docs/ROADMAP.md` | 259 | llm | **M51 (v0.10.0, ADR-051):** пост-сессионная рефлексия без LLM и без | история | docs | false |
| `docs/ROADMAP.md` | 275 | qwen | - **Две локальные модели: Saiga для речи, Qwen для «почему»** (ADR-042). | история | docs | false |
| `docs/ROADMAP.md` | 275 | saiga | - **Две локальные модели: Saiga для речи, Qwen для «почему»** (ADR-042). | история | docs | false |
| `docs/ROADMAP.md` | 276 | saiga | - Saiga `ilyagusev/saiga_llama3:latest` — живой чат, эмпатия, точные | история | docs | false |
| `docs/ROADMAP.md` | 277 | qwen | факты; Qwen `qwen2.5:7b` — быстрый причинный ответ. | история | docs | false |
| `docs/ROADMAP.md` | 278 | llm | - Роутер по интенту в `LLMStylist.choose_model`; `router = false` | история | docs | false |
| `docs/ROADMAP.md` | 278 | stylist | - Роутер по интенту в `LLMStylist.choose_model`; `router = false` | история | docs | false |
| `docs/ROADMAP.md` | 281 | llm | - Таймаут 60 s под 8B-модель на CPU и трасса `LLM_MODEL`. | история | docs | false |
| `docs/USAGE.md` | 6 | llm | личность, Верификатор, LLM-стилист и роутер Saiga/Qwen, символьный | документация | docs | false |
| `docs/USAGE.md` | 6 | qwen | личность, Верификатор, LLM-стилист и роутер Saiga/Qwen, символьный | документация | docs | false |
| `docs/USAGE.md` | 6 | saiga | личность, Верификатор, LLM-стилист и роутер Saiga/Qwen, символьный | документация | docs | false |
| `docs/USAGE.md` | 6 | стилист | личность, Верификатор, LLM-стилист и роутер Saiga/Qwen, символьный | документация | docs | false |
| `docs/USAGE.md` | 11 | llm | LLM только для оформления проверенных фактов; любой ответ LLM проходит | документация | docs | false |
| `docs/USAGE.md` | 130 | llm | Рефлексия работает без LLM по журналу эпизода (`session_episode`) и | документация | docs | false |
| `docs/USAGE.md` | 135 | стилист | изменённые активные рёбра в `WorkingMemory` и промпт стилиста. Новые | документация | docs | false |
| `docs/USAGE.md` | 155 | стилист | ответа с языком сессии, стилист получает промпт на этом языке и один | документация | docs | false |
| `docs/USAGE.md` | 157 | llm | разрешённый LLM-ответ русскоязычному symbolic. Парсер и символические | документация | docs | false |
| `docs/USAGE.md` | 163 | llm | # Символьный Deep Parser: только UDPipe и pymorphy2, без LLM | документация | docs | false |
| `docs/USAGE.md` | 173 | ollama | ingest того же файла не удваивает рёбра. Сетевые запросы к Ollama во | документация | docs | false |
| `docs/USAGE.md` | 192 | llm | Ответ шаблонный, без обращения к LLM: | документация | docs | false |
| `docs/USAGE.md` | 220 | llm | эту фразу FastParser, поэтому Верификатор узнаёт ответ LLM «У Марса | документация | docs | false |
| `docs/USAGE.md` | 234 | llm | Если LLM-стилист недоступен или его ответ отклонён Верификатором, | документация | docs | false |
| `docs/USAGE.md` | 234 | стилист | Если LLM-стилист недоступен или его ответ отклонён Верификатором, | документация | docs | false |
| `docs/USAGE.md` | 394 | llm | # С локальной LLM (Ollama) и Верификатором | документация | docs | false |
| `docs/USAGE.md` | 394 | ollama | # С локальной LLM (Ollama) и Верификатором | документация | docs | false |
| `docs/USAGE.md` | 395 | llm | .\.venv\Scripts\python.exe -m griga.interfaces.agent --llm-stylist=on | документация | docs | false |
| `docs/USAGE.md` | 395 | stylist | .\.venv\Scripts\python.exe -m griga.interfaces.agent --llm-stylist=on | документация | docs | false |
| `docs/USAGE.md` | 398 | llm | # «Griga Chat (LLM)» — этот CLI, LLM включена по умолчанию | документация | docs | false |
| `docs/USAGE.md` | 404 | llm | интент, промпт LLM, её сырой ответ и вердикт Верификатора. Путь к логу | документация | docs | false |
| `docs/USAGE.md` | 407 | ollama | M42 (ADR-042): по умолчанию работают две модели Ollama. Saiga | документация | docs | false |
| `docs/USAGE.md` | 407 | saiga | M42 (ADR-042): по умолчанию работают две модели Ollama. Saiga | документация | docs | false |
| `docs/USAGE.md` | 408 | saiga | (`ilyagusev/saiga_llama3:latest`) отвечает в живом чате и на факты, | документация | docs | false |
| `docs/USAGE.md` | 409 | qwen | Qwen (`qwen2.5:7b`) — на «почему». Модели и выключатель роутера задаются | документация | docs | false |
| `docs/USAGE.md` | 410 | llm | в `[llm]` конфига (`model`, `reasoning_model`, `router`); в трассе шаг | документация | docs | false |
| `docs/USAGE.md` | 411 | llm | `LLM_MODEL` показывает, какая модель ответила в этом ходе. Если памяти | документация | docs | false |
| `docs/USAGE.md` | 412 | ollama | хватает только на одну модель, `OLLAMA_MAX_LOADED_MODELS=2` уберёт | документация | docs | false |
| `docs/USAGE.md` | 413 | saiga | перезагрузку при переключении, а `router = false` оставит чистую Saiga. | документация | docs | false |
| `docs/USAGE.md` | 444 | llm | - `source` разбора (`user` / `llm` / `ingest`) учитывается при | документация | docs | false |
| `docs/USAGE.md` | 445 | llm | извлечении: текст LLM не создаёт фактов из мета-действий, событий и | документация | docs | false |
| `docs/USAGE.md` | 446 | llm | утверждений от первого лица; «ты» в ответе LLM означает пользователя; | документация | docs | false |
| `docs/USAGE.md` | 450 | llm | ребра; финальный текст LLM не режется филлерами. | документация | docs | false |
| `docs/USAGE.md` | 451 | llm | - `_llm_context` добавляет `is_a`-рёбра, инцидентные активным узлам, | документация | docs | false |
| `docs/USAGE.md` | 475 | llm | - **Арбитр symbolic vs LLM** (M47.5): сравнение по `fact_coverage`, | документация | docs | false |
| `docs/USAGE.md` | 478 | llm | не-русской сессии приоритет у разрешённого LLM-ответа, иначе при | документация | docs | false |
| `docs/USAGE.md` | 512 | стилист | стилиста, restore-ходы пропускаются. | документация | docs | false |
| `docs/VISION.md` | 8 | llm | Современные LLM-ассистенты дорогие, разрознены по интерфейсам и не работают как единая личность с общей памятью: пользователь вынужден переключаться между ча... | документация | docs | false |
| `docs/VISION.md` | 109 | llm | LLM (Ollama: Saiga/Qwen) используются только как стилист уже | документация | docs | false |
| `docs/VISION.md` | 109 | ollama | LLM (Ollama: Saiga/Qwen) используются только как стилист уже | документация | docs | false |
| `docs/VISION.md` | 109 | qwen | LLM (Ollama: Saiga/Qwen) используются только как стилист уже | документация | docs | false |
| `docs/VISION.md` | 109 | saiga | LLM (Ollama: Saiga/Qwen) используются только как стилист уже | документация | docs | false |
| `docs/VISION.md` | 109 | стилист | LLM (Ollama: Saiga/Qwen) используются только как стилист уже | документация | docs | false |
| `docs/adr/0003-activation.md` | 91 | llm | - **Использование LLM для интентов:** отклонено — нарушает парадигму | история | docs | false |
| `docs/adr/0004-generation.md` | 88 | llm | - **Генерация через LLM:** отклонено (VISION §8). | история | docs | false |
| `docs/adr/0009-constructions.md` | 10 | llm | чтобы Гриша мог связно ответить, не обращаясь к LLM. Ответ должен быть | история | docs | false |
| `docs/adr/0041-language-as-parameter.md` | 14 | стилист | - Системный промпт стилиста требовал «отвечай только по-русски, иероглифы | история | docs | false |
| `docs/adr/0041-language-as-parameter.md` | 34 | llm | 4. **Промпт стилиста строится на языке сессии.** `LLMStylist.generate` | история | docs | false |
| `docs/adr/0041-language-as-parameter.md` | 34 | stylist | 4. **Промпт стилиста строится на языке сессии.** `LLMStylist.generate` | история | docs | false |
| `docs/adr/0041-language-as-parameter.md` | 34 | стилист | 4. **Промпт стилиста строится на языке сессии.** `LLMStylist.generate` | история | docs | false |
| `docs/adr/0041-language-as-parameter.md` | 40 | стилист | 6. **Обратная совместимость.** Сторонние и тестовые стилисты без | история | docs | false |
| `docs/adr/0041-language-as-parameter.md` | 73 | llm | LLM-ответ на языке сессии побеждает русскоязычный symbolic с | история | docs | false |
| `docs/adr/0042-model-router.md` | 0 | filename | docs/adr/0042-model-router.md | история | docs | false |
| `docs/adr/0042-model-router.md` | 1 | qwen | # ADR-042: Две локальные модели — Saiga для речи, Qwen для «почему» | история | docs | false |
| `docs/adr/0042-model-router.md` | 1 | saiga | # ADR-042: Две локальные модели — Saiga для речи, Qwen для «почему» | история | docs | false |
| `docs/adr/0042-model-router.md` | 9 | qwen | M30 подключил к Грише единственную локальную модель — `qwen2.5:7b`. | история | docs | false |
| `docs/adr/0042-model-router.md` | 23 | llm | что-нибудь интересное про вулканы». Замерялись сырой ответ LLM, решение | история | docs | false |
| `docs/adr/0042-model-router.md` | 28 | qwen | \| Критерий \| Qwen 2.5 7B \| Saiga Llama3 8B \| | история | docs | false |
| `docs/adr/0042-model-router.md` | 28 | saiga | \| Критерий \| Qwen 2.5 7B \| Saiga Llama3 8B \| | история | docs | false |
| `docs/adr/0042-model-router.md` | 39 | qwen | Построчно (секунды): Qwen — 0.71 / 0.84 / 0.81 / 1.74; Saiga — | история | docs | false |
| `docs/adr/0042-model-router.md` | 39 | saiga | Построчно (секунды): Qwen — 0.71 / 0.84 / 0.81 / 1.74; Saiga — | история | docs | false |
| `docs/adr/0042-model-router.md` | 42 | qwen | Вывод: Saiga точнее и живее, Qwen — примерно в 9 раз быстрее. Ни одна | история | docs | false |
| `docs/adr/0042-model-router.md` | 42 | saiga | Вывод: Saiga точнее и живее, Qwen — примерно в 9 раз быстрее. Ни одна | история | docs | false |
| `docs/adr/0042-model-router.md` | 48 | модельный роутер | Выбран **вариант B — мультимодельный роутер**: | история | docs | false |
| `docs/adr/0042-model-router.md` | 52 | saiga | `ilyagusev/saiga_llama3:latest`), `reasoning_model` — быстрый ответ | история | docs | false |
| `docs/adr/0042-model-router.md` | 53 | qwen | на «почему» (по умолчанию `qwen2.5:7b`). `router = true` включает | история | docs | false |
| `docs/adr/0042-model-router.md` | 55 | llm | 2. **Роутер живёт в `LLMStylist`.** `choose_model(intent)` возвращает | история | docs | false |
| `docs/adr/0042-model-router.md` | 55 | stylist | 2. **Роутер живёт в `LLMStylist`.** `choose_model(intent)` возвращает | история | docs | false |
| `docs/adr/0042-model-router.md` | 62 | ollama | (не скачана, Ollama не отвечает), стилист повторяет запрос на | история | docs | false |
| `docs/adr/0042-model-router.md` | 62 | стилист | (не скачана, Ollama не отвечает), стилист повторяет запрос на | история | docs | false |
| `docs/adr/0042-model-router.md` | 65 | saiga | 4. **Таймаут по умолчанию — 60 s.** Saiga 8B тратит до ~20 s на | история | docs | false |
| `docs/adr/0042-model-router.md` | 67 | llm | 5. **Диагностика.** `LLMStylist.last_model_name` и трасса | история | docs | false |
| `docs/adr/0042-model-router.md` | 67 | stylist | 5. **Диагностика.** `LLMStylist.last_model_name` и трасса | история | docs | false |
| `docs/adr/0042-model-router.md` | 68 | llm | `LLM_MODEL` показывают, какая модель ответила в конкретном ходе. | история | docs | false |
| `docs/adr/0042-model-router.md` | 69 | llm | 6. **Обратная совместимость.** `LLMStylist(model_name=...)` без | история | docs | false |
| `docs/adr/0042-model-router.md` | 69 | stylist | 6. **Обратная совместимость.** `LLMStylist(model_name=...)` без | история | docs | false |
| `docs/adr/0042-model-router.md` | 74 | qwen | Тот же M41-сценарий через `Dialogue` на роутере (Saiga + Qwen, | история | docs | false |
| `docs/adr/0042-model-router.md` | 74 | saiga | Тот же M41-сценарий через `Dialogue` на роутере (Saiga + Qwen, | история | docs | false |
| `docs/adr/0042-model-router.md` | 75 | ollama | Ollama держит в памяти **одну** модель — 9.2 GB Saiga не помещается | история | docs | false |
| `docs/adr/0042-model-router.md` | 75 | saiga | Ollama держит в памяти **одну** модель — 9.2 GB Saiga не помещается | история | docs | false |
| `docs/adr/0042-model-router.md` | 76 | qwen | в VRAM вместе с Qwen): | история | docs | false |
| `docs/adr/0042-model-router.md` | 80 | saiga | \| Где самый высокий вулкан? \| ответить_прямо \| Saiga \| 17.69 s \| | история | docs | false |
| `docs/adr/0042-model-router.md` | 81 | qwen | \| Почему происходит извержение? \| answer_why \| Qwen \| 9.81 s \| | история | docs | false |
| `docs/adr/0042-model-router.md` | 82 | saiga | \| Вулкан — это животное? \| признать_незнание \| Saiga \| 11.83 s \| | история | docs | false |
| `docs/adr/0042-model-router.md` | 83 | saiga | \| Я устал, расскажи про вулканы \| tell_story \| Saiga \| 11.13 s \| | история | docs | false |
| `docs/adr/0042-model-router.md` | 85 | qwen | Итог: 3/4 ответа прошли Верификатор (против 1/4 у Qwen в бенчмарке), | история | docs | false |
| `docs/adr/0042-model-router.md` | 86 | saiga | живой чат остался на Saiga. Но переключение моделей стоит загрузки: | история | docs | false |
| `docs/adr/0042-model-router.md` | 87 | qwen | «почему» на Qwen — это ~8 s загрузки + 0.8 s генерации, а следующий ход | история | docs | false |
| `docs/adr/0042-model-router.md` | 88 | saiga | на Saiga снова платит за загрузку. На машине, где обе модели помещаются | история | docs | false |
| `docs/adr/0042-model-router.md` | 89 | ollama | в память одновременно (`OLLAMA_MAX_LOADED_MODELS=2`), Qwen отвечает за | история | docs | false |
| `docs/adr/0042-model-router.md` | 89 | qwen | в память одновременно (`OLLAMA_MAX_LOADED_MODELS=2`), Qwen отвечает за | история | docs | false |
| `docs/adr/0042-model-router.md` | 91 | saiga | `router = false` даёт чистую Saiga без мигания моделей. | история | docs | false |
| `docs/adr/0042-model-router.md` | 95 | saiga | - Живой чат отвечает Saiga: меньше выдуманных деталей, теплее эмпатия. | история | docs | false |
| `docs/adr/0042-model-router.md` | 96 | qwen | - «Почему?» остаётся быстрым: Qwen отвечает за ~0.8 s и не хуже Saiga | история | docs | false |
| `docs/adr/0042-model-router.md` | 96 | saiga | - «Почему?» остаётся быстрым: Qwen отвечает за ~0.8 s и не хуже Saiga | история | docs | false |
| `docs/adr/0042-model-router.md` | 98 | ollama | - Появляется зависимость от двух моделей Ollama; отсутствие одной | история | docs | false |
| `docs/adr/0042-model-router.md` | 100 | ollama | - Переключение моделей стоит времени, если Ollama не держит обе в | история | docs | false |
| `docs/adr/0042-model-router.md` | 101 | ollama | памяти: `router = false` отключает мигание, `OLLAMA_MAX_LOADED_MODELS=2` | история | docs | false |
| `docs/adr/0043-smart-verifier.md` | 9 | saiga | После M42 Гриша заговорил живой Saiga, но Верификатор продолжал | история | docs | false |
| `docs/adr/0043-smart-verifier.md` | 95 | saiga | Тот же лог, что в M41, через `Dialogue` на Saiga (`router = true`): | история | docs | false |
| `docs/adr/0043-smart-verifier.md` | 109 | saiga | блок — реальная выдумка Saiga, и он привёл к честному Fallback. | история | docs | false |
| `docs/adr/0043-smart-verifier.md` | 113 | saiga | - Живость Saiga вернулась: описания себя и относительные придаточные | история | docs | false |
| `docs/adr/0044-language-aware-verifier.md` | 83 | llm | - если в разрешённых фактах есть `CAUSES`, объяснение LLM — пересказ, | история | docs | false |
| `docs/adr/0044-language-aware-verifier.md` | 89 | llm | выбран генератором, а ответ LLM может быть содержательнее. | история | docs | false |
| `docs/adr/0044-language-aware-verifier.md` | 121 | qwen | из лога прогнаны через `Dialogue` на Saiga/Qwen (`router = true`). | история | docs | false |
| `docs/adr/0044-language-aware-verifier.md` | 121 | saiga | из лога прогнаны через `Dialogue` на Saiga/Qwen (`router = true`). | история | docs | false |
| `docs/adr/0044-language-aware-verifier.md` | 123 | llm | \| # \| Реплика \| Интент / конструкция \| Вердикт LLM \| Итог \| | история | docs | false |
| `docs/adr/0044-language-aware-verifier.md` | 132 | qwen | \| 8 \| Почему свет мешает? \| `answer_why` / `answer_why_unknown` \| allowed \| Qwen, пересказ причины \| | история | docs | false |
| `docs/adr/0044-language-aware-verifier.md` | 140 | qwen | Итог живого прогона: 13/14 ответов Saiga/Qwen прошли Верификатор. | история | docs | false |
| `docs/adr/0044-language-aware-verifier.md` | 140 | saiga | Итог живого прогона: 13/14 ответов Saiga/Qwen прошли Верификатор. | история | docs | false |
| `docs/adr/0044-language-aware-verifier.md` | 157 | llm | - Режим выбирается по вопросу, а не по ответу, поэтому LLM не может | история | docs | false |
| `docs/adr/0045-honest-dialogue.md` | 137 | llm | Детерминированный прогон 25 реплик лога через `Dialogue` (без LLM, | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 12 | saiga | них — оценочная и модальная лексика Saiga («трава красивая», «тебе нужно | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 16 | stylist | Четыре эксперимента (worktree от `9eba019`, `FakeStylist`, чистый граф, | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 19 | llm | 1. **Perception.** LLM-вывод разбирается тем же путём, что USER_INPUT: | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 21 | llm | `source="llm"` снимает 5/6 блоков; остаток — statement с EVENT-узлом. | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 27 | llm | `top_k` отбирает узлы, а `_llm_context` добавляет только рёбра между | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 30 | llm | Гранулярность Верификатора и арбитр symbolic vs LLM — отдельная | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 40 | llm | - `llm` — вывод LLM-стилиста; statements фильтруются; | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 40 | стилист | - `llm` — вывод LLM-стилиста; statements фильтруются; | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 50 | llm | ### Правила для `source="llm"` | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 59 | llm | - subject — первое лицо (`features["person"] == "1"`): LLM — стилист, а | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 59 | стилист | - subject — первое лицо (`features["person"] == "1"`): LLM — стилист, а | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 68 | llm | LLM остаются под проверкой Верификатора. | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 71 | llm | в ответе LLM «ты» — это пользователь, а не Гриша. | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 79 | llm | Пять оставшихся блоков лога — не галлюцинации LLM, а артефакты | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 143 | llm | текст без эмпатии, но пользователь видит сырой ответ LLM. Если после | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 152 | llm | не рёбра. `_llm_context` (`dialogue.py:1087–1121`) затем добавляет все | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 156 | llm | Решение (вариант A): в `_llm_context` после сбора рёбер между активными | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 162 | llm | Реализовано в M46.3 (`dialogue.py`, `_llm_context`): второй проход по | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 186 | llm | allowed-ходах `FINAL_RESPONSE == LLM_RAW_OUTPUT` (сессия 2). Ход 9 — | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 201 | llm | больше не даёт `человек has_property другой` ни в `user`, ни в `llm`, | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 208 | llm | - **Максимальный вариант для первого лица LLM** (1-е → SELF + расширить | история | docs | false |
| `docs/adr/0046-source-aware-perception.md` | 214 | llm | - **Вырезать все `HAS_PROPERTY` из `source="llm"`**: отклонено. Даёт | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 11 | llm | M46 закрыл source-aware perception и routing: ответ LLM больше не | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 34 | llm | - Нет арбитра symbolic vs LLM: сейчас LLM побеждает всегда, если | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 39 | llm | В M46 поправка «вырезать `HAS_PROPERTY` из LLM» всплыла только на | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 55 | llm | \| Выбор ответа \| `dialogue.py:1033–1055` \| blocked/пусто → symbolic, иначе LLM \| | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 104 | llm | опираются `_llm_context`, `Spreader` и тесты. Новый код читает | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 117 | llm | ### 2. Статусы: четыре, без «inferred_by_llm» | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 126 | llm | `inferred_by_llm` — не статус: LLM вообще не пишет рёбра (M46). | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 127 | llm | Попытка LLM сослаться на такое ребро — обычная галлюцинация. | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 171 | llm | - `retracted` не попадает в `allowed_facts`. Если LLM всё же упоминает | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 229 | llm | Ретроактивная очистка: `_llm_context`, `Spreader` и `allowed_facts` | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 312 | llm | LLM-блока hallucination остаются). | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 328 | llm | работает и в мягких режимах; `last_llm_verification` сохраняет полный | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 333 | llm | жёсткими случаями (отказ Верификатора, пустой LLM, | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 334 | llm | `SYMBOLIC_FIRST`, `partial` с меньшим покрытием LLM), сравнением | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 335 | llm | покрытия и tie-break по новой эмоции LLM; иначе symbolic. `_stylize` | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 338 | llm | `coverage_llm`, `reason`) идёт только через `_trace`, без stdout и | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 342 | llm | блокировку всего многосоставного ответа или безусловный показ LLM, | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 348 | llm | LLM-блоки сократились до 1 (ход 15). | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 396 | llm | пишет `VERIFIER_DROP` в лог. `last_llm_verification` сохраняет полный | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 403 | llm | ### 7. Арбитр symbolic vs LLM | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 405 | llm | Новый шаг `_choose_response(symbolic, llm, verification, generated, | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 413 | llm | \| LLM пуст \| symbolic \| | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 415 | llm | \| `verification.partial` и `fact_coverage(llm) < fact_coverage(symbolic)` \| symbolic \| | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 420 | llm | формулирует точно, а LLM любит добавлять «я твой друг навсегда». | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 428 | llm | - LLM побеждает, если в нём есть эмоциональный маркер (лексикон | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 432 | llm | Лог `ARBITER`: `winner`, `coverage_symbolic`, `coverage_llm`, | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 437 | llm | Отклонено: «длиннее = конкретнее» (M46 показал обратное: LLM | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 438 | llm | разбавляет ответ), «всегда symbolic» (теряется живость), «всегда LLM» | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 549 | llm | \| M47.5 \| Арбитр symbolic vs LLM: `fact_coverage`, `SYMBOLIC_FIRST` \| M47.4 \| v0.7.1 \| | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 615 | llm | - **`inferred_by_llm` как статус:** LLM не пишет рёбра (M46), статус | история | docs | false |
| `docs/adr/0047-belief-state-and-verifier-granularity.md` | 627 | llm | M46 показал, что LLM разбавляет. | история | docs | false |
| `docs/adr/0048-azbuka.md` | 26 | saiga | Saiga, «чувствуешь себя живым?» и длинные реплики с одним unknown. | история | docs | false |
| `docs/adr/0048-azbuka.md` | 123 | llm | - P1.2: правило 2 промпта `LLMStylist.build_rich_prompt` больше не | история | docs | false |
| `docs/adr/0048-azbuka.md` | 123 | stylist | - P1.2: правило 2 промпта `LLMStylist.build_rich_prompt` больше не | история | docs | false |
| `docs/adr/0048-azbuka.md` | 139 | стилист | \| P1.2 \| промпт стилиста без обязательного приветствия \| fix-коммит \| | история | docs | false |
| `docs/adr/0048-azbuka.md` | 184 | saiga | - **Требовать приветствие в каждом ответе:** Saiga начинала каждый ответ | история | docs | false |
| `docs/adr/0050-context-and-lingering-activation.md` | 98 | стилист | fallback для узлов без уровня) и не вызывает стилиста. | история | docs | false |
| `docs/adr/0050-context-and-lingering-activation.md` | 189 | llm | `DEBT-330` (блок LLM на ходе 15) сохранён как известный долг. | история | docs | false |
| `docs/adr/0051-reflection-v0.md` | 20 | llm | Нужна была дешёвая пост-сессионная рефлексия **без LLM** и **без | история | docs | false |
| `docs/adr/0051-reflection-v0.md` | 151 | llm | - `_llm_context` дополнительно включает активные рёбра события | история | docs | false |
| `docs/adr/0051-reflection-v0.md` | 153 | стилист | стилиста. Внутри того же `Dialogue` после закрытия сессии сиды не | история | docs | false |
| `docs/adr/0051-reflection-v0.md` | 159 | llm | - **LLM в рефлексии:** дорого, недетерминированно, нарушает | история | docs | false |
| `docs/adr/0051-reflection-v0.md` | 160 | llm | объяснимость; запрещено тестом `test_no_llm_in_reflection`. | история | docs | false |
| `docs/adr/README.md` | 21 | qwen | \| ADR-042 \| Две локальные модели: Saiga + Qwen \| accepted \| [`0042-model-router.md`](0042-model-router.md) \| | история | docs | false |
| `docs/adr/README.md` | 21 | saiga | \| ADR-042 \| Две локальные модели: Saiga + Qwen \| accepted \| [`0042-model-router.md`](0042-model-router.md) \| | история | docs | false |
| `docs/reports/DIALOGUE_P0_REPORT.md` | 11 | llm | «Создатель» не подставляется по умолчанию, а ход не висит 60 секунд на таймауте LLM. | документация | docs | false |
| `docs/reports/DIALOGUE_P0_REPORT.md` | 20 | llm | \| **BUG-012** \| Лимит фактов ≤ 8, weak/retracted исключены, timeout 20 с, `narrative_start` не зовёт LLM \| `griga/dialogue.py`, `griga/config.py`, `config.to... | документация | docs | false |
| `docs/reports/DIALOGUE_P0_REPORT.md` | 34 | llm | стало: status=retracted (вес 0.8 не тронут), в LLM-факты хода 3 не попадает | документация | docs | false |
| `docs/reports/DIALOGUE_P0_REPORT.md` | 37 | llm | было: 60 с таймаут LLM, 28 фактов в промпте, ~23 related_to | документация | docs | false |
| `docs/reports/DIALOGUE_P0_REPORT.md` | 38 | llm | стало: narrative_start \| «Расскажи, я слушаю.», LLM не вызывается, < 20 с; | документация | docs | false |
| `docs/reports/DIALOGUE_P0_REPORT.md` | 39 | llm | weak-рёбра (related_to без онтологического вида) исключены из LLM-фактов | документация | docs | false |
| `docs/reports/DIALOGUE_P0_REPORT.md` | 50 | llm | \| `related_to` у нераспознанных связей \| сильное активное ребро \| `RELATED_TO` с `metadata["weak"] = True`, `kind="общая_связь"`; исключено из `_llm_context` \| | документация | docs | false |
| `docs/reports/DIALOGUE_P0_REPORT.md` | 51 | llm | \| Фактов в промпте (`_llm_context`) \| 28 (из них 23 `related_to`) \| ≤ 8 (`_LLM_CONTEXT_MAX_FACTS = 8`) \| | документация | docs | false |
| `docs/reports/DIALOGUE_P0_REPORT.md` | 52 | llm | \| `LLMConfig.timeout` \| 60.0 с \| 20.0 с \| | документация | docs | false |
| `docs/reports/DIALOGUE_P0_REPORT.md` | 53 | llm | \| Вызов LLM для `narrative_start` \| да \| нет (`_LLM_SKIP_INTENTS`) \| | документация | docs | false |
| `docs/reports/REFLECTION_V0_REPORT.md` | 11 | llm | статусов существующих рёбер графа по журналу эпизода, **без LLM** и | документация | docs | false |
| `docs/reports/REFLECTION_V0_REPORT.md` | 32 | llm | `_llm_context`. | документация | docs | false |
| `docs/reports/REFLECTION_V0_REPORT.md` | 92 | llm | \| Нет LLM в рефлексии \| `test_no_llm_in_reflection`: AST-импорты `reflection.py`/`episode.py` не содержат `ollama`/`requests`/`httpx`/`openai`/`aiohttp`/`lit... | документация | docs | false |
| `docs/reports/REFLECTION_V0_REPORT.md` | 92 | ollama | \| Нет LLM в рефлексии \| `test_no_llm_in_reflection`: AST-импорты `reflection.py`/`episode.py` не содержат `ollama`/`requests`/`httpx`/`openai`/`aiohttp`/`lit... | документация | docs | false |
| `docs/reports/REFLECTION_V0_REPORT.md` | 108 | llm | 7. `test_no_llm_in_reflection` | документация | docs | false |
| `griga/__init__.py` | 1 | llm | """Griga AGI v0.4 — граф знаний, активация, Хебб и гибридная речь (LLM + Верификатор).""" | код | griga | false |
| `griga/config.py` | 70 | llm | class LLMConfig: | код | griga | false |
| `griga/config.py` | 71 | llm | """M30: локальный LLM-стилист через Ollama. | код | griga | false |
| `griga/config.py` | 71 | ollama | """M30: локальный LLM-стилист через Ollama. | код | griga | false |
| `griga/config.py` | 71 | стилист | """M30: локальный LLM-стилист через Ollama. | код | griga | false |
| `griga/config.py` | 73 | saiga | M42: две модели. ``model`` — живой собеседник (Saiga): лучше держит | код | griga | false |
| `griga/config.py` | 75 | qwen | (Qwen). ``router`` выключает разделение и оставляет одну модель. | код | griga | false |
| `griga/config.py` | 78 | llm | use_llm_stylist: bool = False | код | griga | false |
| `griga/config.py` | 78 | stylist | use_llm_stylist: bool = False | код | griga | false |
| `griga/config.py` | 79 | saiga | model: str = "ilyagusev/saiga_llama3:latest" | код | griga | false |
| `griga/config.py` | 80 | qwen | reasoning_model: str = "qwen2.5:7b" | код | griga | false |
| `griga/config.py` | 106 | llm | llm: LLMConfig = LLMConfig() | код | griga | false |
| `griga/config.py` | 143 | llm | llm = _section(data, "llm") | код | griga | false |
| `griga/config.py` | 204 | llm | llm=LLMConfig( | код | griga | false |
| `griga/config.py` | 205 | llm | use_llm_stylist=bool(llm.get("use_llm_stylist", False)), | код | griga | false |
| `griga/config.py` | 205 | stylist | use_llm_stylist=bool(llm.get("use_llm_stylist", False)), | код | griga | false |
| `griga/config.py` | 207 | llm | llm.get("model", "ilyagusev/saiga_llama3:latest") | код | griga | false |
| `griga/config.py` | 207 | saiga | llm.get("model", "ilyagusev/saiga_llama3:latest") | код | griga | false |
| `griga/config.py` | 209 | llm | reasoning_model=str(llm.get("reasoning_model", "qwen2.5:7b")), | код | griga | false |
| `griga/config.py` | 209 | qwen | reasoning_model=str(llm.get("reasoning_model", "qwen2.5:7b")), | код | griga | false |
| `griga/config.py` | 210 | llm | router=bool(llm.get("router", True)), | код | griga | false |
| `griga/config.py` | 211 | llm | url=str(llm.get("url", "http://localhost:11434")), | код | griga | false |
| `griga/config.py` | 212 | llm | timeout=_number(llm, "timeout", 20.0), | код | griga | false |
| `griga/config.py` | 252 | llm | if cfg.llm.timeout <= 0.0: | код | griga | false |
| `griga/config.py` | 253 | llm | raise ValueError("llm.timeout must be > 0") | код | griga | false |
| `griga/config.py` | 254 | llm | if not cfg.llm.model.strip(): | код | griga | false |
| `griga/config.py` | 255 | llm | raise ValueError("llm.model must be non-empty") | код | griga | false |
| `griga/config.py` | 256 | llm | if cfg.llm.router and not cfg.llm.reasoning_model.strip(): | код | griga | false |
| `griga/config.py` | 258 | llm | "llm.reasoning_model must be non-empty when llm.router is on" | код | griga | false |
| `griga/config.py` | 260 | llm | if not cfg.llm.url.strip(): | код | griga | false |
| `griga/config.py` | 261 | llm | raise ValueError("llm.url must be non-empty") | код | griga | false |
| `griga/dialogue.py` | 85 | llm | from griga.speech.stylist import LLMStylist | код | griga | false |
| `griga/dialogue.py` | 85 | stylist | from griga.speech.stylist import LLMStylist | код | griga | false |
| `griga/dialogue.py` | 133 | стилист | Старые тестовые стилисты и сторонние реализации не обязаны знать про | код | griga | false |
| `griga/dialogue.py` | 135 | llm | ``LLMStylist`` получает язык, а совместимые заглушки продолжают | код | griga | false |
| `griga/dialogue.py` | 135 | stylist | ``LLMStylist`` получает язык, а совместимые заглушки продолжают | код | griga | false |
| `griga/dialogue.py` | 151 | llm | # M47.5 (ADR-047 §7): интенты, где короткий symbolic-ответ точнее LLM. | код | griga | false |
| `griga/dialogue.py` | 165 | llm | # BUG-012: для этих symbolic-first интентов LLM не вызывается вовсе. | код | griga | false |
| `griga/dialogue.py` | 167 | llm | # идут через LLM: M48 проверяет их верификацию, M49 — языковую подмену. | код | griga | false |
| `griga/dialogue.py` | 168 | llm | _LLM_SKIP_INTENTS = frozenset({Intent.NARRATIVE_START.value}) | код | griga | false |
| `griga/dialogue.py` | 172 | llm | # таймаут LLM; 8 фактов — предел полезного контекста для одного хода. | код | griga | false |
| `griga/dialogue.py` | 173 | llm | _LLM_CONTEXT_MAX_FACTS = 8 | код | griga | false |
| `griga/dialogue.py` | 179 | llm | ZERO_COVERAGE_LLM_INTENTS = frozenset( | код | griga | false |
| `griga/dialogue.py` | 269 | llm | # BUG-011: честное незнание/отрицание в ответе LLM на «почему/за что» | код | griga | false |
| `griga/dialogue.py` | 302 | llm | """BUG-011: заявляет ли LLM причину или эмоцию в ответе на «почему».""" | код | griga | false |
| `griga/dialogue.py` | 343 | стилист | символический и финальный (после стилиста) ответы. | код | griga | false |
| `griga/dialogue.py` | 379 | llm | use_llm_stylist: bool \| None = None, | код | griga | false |
| `griga/dialogue.py` | 379 | stylist | use_llm_stylist: bool \| None = None, | код | griga | false |
| `griga/dialogue.py` | 380 | llm | stylist: LLMStylist \| None = None, | код | griga | false |
| `griga/dialogue.py` | 380 | stylist | stylist: LLMStylist \| None = None, | код | griga | false |
| `griga/dialogue.py` | 404 | стилист | # Верификатор и промпт стилиста читают именно это значение. | код | griga | false |
| `griga/dialogue.py` | 421 | llm | # M30: LLM-стилист и обязательный Верификатор. Если флаг выключен, | код | griga | false |
| `griga/dialogue.py` | 421 | стилист | # M30: LLM-стилист и обязательный Верификатор. Если флаг выключен, | код | griga | false |
| `griga/dialogue.py` | 423 | llm | self.use_llm_stylist = ( | код | griga | false |
| `griga/dialogue.py` | 423 | stylist | self.use_llm_stylist = ( | код | griga | false |
| `griga/dialogue.py` | 424 | llm | self.config.llm.use_llm_stylist | код | griga | false |
| `griga/dialogue.py` | 424 | stylist | self.config.llm.use_llm_stylist | код | griga | false |
| `griga/dialogue.py` | 425 | llm | if use_llm_stylist is None | код | griga | false |
| `griga/dialogue.py` | 425 | stylist | if use_llm_stylist is None | код | griga | false |
| `griga/dialogue.py` | 426 | llm | else use_llm_stylist | код | griga | false |
| `griga/dialogue.py` | 426 | stylist | else use_llm_stylist | код | griga | false |
| `griga/dialogue.py` | 428 | stylist | self.stylist = stylist | код | griga | false |
| `griga/dialogue.py` | 430 | llm | if self.use_llm_stylist: | код | griga | false |
| `griga/dialogue.py` | 430 | stylist | if self.use_llm_stylist: | код | griga | false |
| `griga/dialogue.py` | 431 | stylist | if self.stylist is None: | код | griga | false |
| `griga/dialogue.py` | 432 | llm | self.stylist = LLMStylist( | код | griga | false |
| `griga/dialogue.py` | 432 | stylist | self.stylist = LLMStylist( | код | griga | false |
| `griga/dialogue.py` | 433 | llm | model_name=self.config.llm.model, | код | griga | false |
| `griga/dialogue.py` | 434 | llm | url=self.config.llm.url, | код | griga | false |
| `griga/dialogue.py` | 435 | llm | timeout=self.config.llm.timeout, | код | griga | false |
| `griga/dialogue.py` | 436 | llm | reasoning_model=self.config.llm.reasoning_model, | код | griga | false |
| `griga/dialogue.py` | 437 | llm | router=self.config.llm.router, | код | griga | false |
| `griga/dialogue.py` | 452 | llm | # Диагностика последнего хода: что сказала LLM и как её проверили. | код | griga | false |
| `griga/dialogue.py` | 453 | llm | self.last_llm_text: str \| None = None | код | griga | false |
| `griga/dialogue.py` | 454 | llm | self.last_llm_verification: VerificationResult \| None = None | код | griga | false |
| `griga/dialogue.py` | 736 | llm | self.last_llm_text = None | код | griga | false |
| `griga/dialogue.py` | 737 | llm | self.last_llm_verification = None | код | griga | false |
| `griga/dialogue.py` | 1301 | llm | # ответ LLM проверкой по пустому белому списку. | код | griga | false |
| `griga/dialogue.py` | 1305 | llm | # ответ уже точен, а LLM лишь разворачивает его, поэтому мягкая | код | griga | false |
| `griga/dialogue.py` | 1378 | llm | """Подменяет шаблон живым ответом LLM, если Верификатор разрешил. | код | griga | false |
| `griga/dialogue.py` | 1380 | ollama | Любой сбой (Ollama недоступна, ответ отклонён) оставляет исходный | код | griga | false |
| `griga/dialogue.py` | 1384 | llm | if not self.use_llm_stylist or self.stylist is None: | код | griga | false |
| `griga/dialogue.py` | 1384 | stylist | if not self.use_llm_stylist or self.stylist is None: | код | griga | false |
| `griga/dialogue.py` | 1386 | llm | # BUG-012: symbolic-first приглашение к рассказу не зовёт LLM — | код | griga | false |
| `griga/dialogue.py` | 1388 | llm | if generated.intent.value in _LLM_SKIP_INTENTS: | код | griga | false |
| `griga/dialogue.py` | 1392 | llm | "LLM-стилист включён без Верификатора — ответ не подменён" | код | griga | false |
| `griga/dialogue.py` | 1392 | стилист | "LLM-стилист включён без Верификатора — ответ не подменён" | код | griga | false |
| `griga/dialogue.py` | 1396 | llm | allowed, facts = self._llm_context(parse, memory) | код | griga | false |
| `griga/dialogue.py` | 1409 | stylist | build_messages = getattr(self.stylist, "build_messages", None) | код | griga | false |
| `griga/dialogue.py` | 1423 | llm | "LLM_PROMPT", | код | griga | false |
| `griga/dialogue.py` | 1436 | stylist | self.stylist.generate, | код | griga | false |
| `griga/dialogue.py` | 1446 | llm | llm_text = ask() | код | griga | false |
| `griga/dialogue.py` | 1448 | llm | "LLM_MODEL", | код | griga | false |
| `griga/dialogue.py` | 1451 | llm | self.stylist, "last_model_name", self.config.llm.model | код | griga | false |
| `griga/dialogue.py` | 1451 | stylist | self.stylist, "last_model_name", self.config.llm.model | код | griga | false |
| `griga/dialogue.py` | 1456 | llm | self._trace("LLM_RAW_OUTPUT", llm_text) | код | griga | false |
| `griga/dialogue.py` | 1457 | llm | if not llm_text: | код | griga | false |
| `griga/dialogue.py` | 1470 | llm | llm_text, | код | griga | false |
| `griga/dialogue.py` | 1477 | llm | self.last_llm_verification = verification | код | griga | false |
| `griga/dialogue.py` | 1502 | llm | "LLM_RETRY", | код | griga | false |
| `griga/dialogue.py` | 1510 | llm | self._trace("LLM_RETRY_OUTPUT", retry_text) | код | griga | false |
| `griga/dialogue.py` | 1512 | llm | llm_text = retry_text | код | griga | false |
| `griga/dialogue.py` | 1514 | llm | llm_text, | код | griga | false |
| `griga/dialogue.py` | 1521 | llm | self.last_llm_verification = verification | код | griga | false |
| `griga/dialogue.py` | 1537 | llm | "LLM_REJECTED", | код | griga | false |
| `griga/dialogue.py` | 1544 | llm | "Верификатор отклонил ответ LLM (%s): %s", | код | griga | false |
| `griga/dialogue.py` | 1553 | llm | # пользователь видит ответ LLM целиком — эмоция не пропадает. | код | griga | false |
| `griga/dialogue.py` | 1554 | llm | clean = llm_text.strip() | код | griga | false |
| `griga/dialogue.py` | 1579 | llm | # M47.5 (ADR-047 §7): symbolic vs LLM по покрытию фактов. | код | griga | false |
| `griga/dialogue.py` | 1589 | llm | self.last_llm_text = clean | код | griga | false |
| `griga/dialogue.py` | 1595 | llm | llm: str, | код | griga | false |
| `griga/dialogue.py` | 1603 | llm | """M47.5 (ADR-047 §7): арбитр symbolic vs LLM. | код | griga | false |
| `griga/dialogue.py` | 1605 | llm | Жёсткие случаи: отказ Верификатора, пустой LLM, интенты | код | griga | false |
| `griga/dialogue.py` | 1607 | llm | покрытие фактов; при равенстве LLM побеждает с новой | код | griga | false |
| `griga/dialogue.py` | 1609 | llm | (``ZERO_COVERAGE_LLM_INTENTS``) — как более контекстный ответ. | код | griga | false |
| `griga/dialogue.py` | 1613 | llm | llm_text = (llm or "").strip() | код | griga | false |
| `griga/dialogue.py` | 1620 | llm | coverage_llm = fact_coverage(llm_text, facts) | код | griga | false |
| `griga/dialogue.py` | 1626 | llm | elif not llm_text: | код | griga | false |
| `griga/dialogue.py` | 1627 | llm | winner, reason = "symbolic", "empty_llm" | код | griga | false |
| `griga/dialogue.py` | 1631 | llm | and detect_language(llm_text) in (self.language, "unknown") | код | griga | false |
| `griga/dialogue.py` | 1634 | llm | # другом языке, разрешённый LLM-ответ на её языке важнее. | код | griga | false |
| `griga/dialogue.py` | 1635 | llm | winner, reason = "llm", "language" | код | griga | false |
| `griga/dialogue.py` | 1640 | llm | and coverage_llm < coverage_symbolic | код | griga | false |
| `griga/dialogue.py` | 1643 | llm | elif coverage_llm > coverage_symbolic: | код | griga | false |
| `griga/dialogue.py` | 1644 | llm | winner, reason = "llm", "higher_coverage" | код | griga | false |
| `griga/dialogue.py` | 1645 | llm | elif coverage_llm < coverage_symbolic: | код | griga | false |
| `griga/dialogue.py` | 1650 | llm | and coverage_llm == 0 | код | griga | false |
| `griga/dialogue.py` | 1656 | llm | why_text = (llm_text or "").casefold().replace("ё", "е") | код | griga | false |
| `griga/dialogue.py` | 1658 | llm | winner, reason = "llm", "why_honest_llm" | код | griga | false |
| `griga/dialogue.py` | 1662 | llm | winner, reason = "llm", "why_no_claims" | код | griga | false |
| `griga/dialogue.py` | 1663 | llm | elif _emotion_markers(llm_text) - _emotion_markers(symbolic_text): | код | griga | false |
| `griga/dialogue.py` | 1664 | llm | winner, reason = "llm", "emotion_tiebreak" | код | griga | false |
| `griga/dialogue.py` | 1668 | llm | and coverage_llm == 0 | код | griga | false |
| `griga/dialogue.py` | 1673 | llm | # LLM-ответ содержательнее. Концептные ack (имя и т.п.) | код | griga | false |
| `griga/dialogue.py` | 1675 | llm | winner, reason = "llm", "weak_ack_property" | код | griga | false |
| `griga/dialogue.py` | 1679 | llm | and coverage_llm == 0 | код | griga | false |
| `griga/dialogue.py` | 1680 | llm | and intent_value in ZERO_COVERAGE_LLM_INTENTS | код | griga | false |
| `griga/dialogue.py` | 1683 | llm | # нечего — контекстный ответ LLM лучше шаблона. | код | griga | false |
| `griga/dialogue.py` | 1684 | llm | winner, reason = "llm", "zero_coverage_social" | код | griga | false |
| `griga/dialogue.py` | 1693 | llm | "coverage_llm": coverage_llm, | код | griga | false |
| `griga/dialogue.py` | 1697 | llm | return llm_text if winner == "llm" else symbolic_text | код | griga | false |
| `griga/dialogue.py` | 1721 | llm | Передаются Верификатору как ``stale_facts``: если LLM всё же | код | griga | false |
| `griga/dialogue.py` | 1771 | llm | """Ответ-исправление, если LLM так и не перестала звать отменённый факт.""" | код | griga | false |
| `griga/dialogue.py` | 1798 | llm | def _llm_context( | код | griga | false |
| `griga/dialogue.py` | 1805 | llm | BUG-012: не больше ``_LLM_CONTEXT_MAX_FACTS`` фактов; слабые | код | griga | false |
| `griga/dialogue.py` | 1978 | llm | for _, _, statement in candidates[:_LLM_CONTEXT_MAX_FACTS] | код | griga | false |
| `griga/dialogue.py` | 1983 | llm | # Фактов нет — даём LLM хотя бы тему разговора. | код | griga | false |
| `griga/dialogue.py` | 1987 | llm | ][:_LLM_CONTEXT_MAX_FACTS] | код | griga | false |
| `griga/dialogue.py` | 2114 | llm | """Человеческая строка факта для промпта LLM.""" | код | griga | false |
| `griga/dialogue.py` | 2121 | llm | # и LLM приписывала факт пользователя Грише. | код | griga | false |
| `griga/interfaces/agent.py` | 253 | llm | "--llm-stylist", | код | griga | false |
| `griga/interfaces/agent.py` | 253 | stylist | "--llm-stylist", | код | griga | false |
| `griga/interfaces/agent.py` | 260 | ollama | "оформлять ответ через Ollama и проверять его Верификатором " | код | griga | false |
| `griga/interfaces/agent.py` | 273 | llm | use_llm_stylist: bool \| None, | код | griga | false |
| `griga/interfaces/agent.py` | 273 | stylist | use_llm_stylist: bool \| None, | код | griga | false |
| `griga/interfaces/agent.py` | 289 | llm | use_llm_stylist=use_llm_stylist, | код | griga | false |
| `griga/interfaces/agent.py` | 289 | stylist | use_llm_stylist=use_llm_stylist, | код | griga | false |
| `griga/interfaces/agent.py` | 347 | llm | use_llm = ( | код | griga | false |
| `griga/interfaces/agent.py` | 349 | llm | if args.llm_stylist is None | код | griga | false |
| `griga/interfaces/agent.py` | 349 | stylist | if args.llm_stylist is None | код | griga | false |
| `griga/interfaces/agent.py` | 350 | llm | else args.llm_stylist == "on" | код | griga | false |
| `griga/interfaces/agent.py` | 350 | stylist | else args.llm_stylist == "on" | код | griga | false |
| `griga/interfaces/agent.py` | 357 | llm | use_llm_stylist=use_llm, | код | griga | false |
| `griga/interfaces/agent.py` | 357 | stylist | use_llm_stylist=use_llm, | код | griga | false |
| `griga/interfaces/agent.py` | 448 | llm | use_llm_stylist=use_llm, | код | griga | false |
| `griga/interfaces/agent.py` | 448 | stylist | use_llm_stylist=use_llm, | код | griga | false |
| `griga/interfaces/cli.py` | 15 | llm | """Разбирает значение флага: `--llm-stylist=on/off`.""" | код | griga | false |
| `griga/interfaces/cli.py` | 15 | stylist | """Разбирает значение флага: `--llm-stylist=on/off`.""" | код | griga | false |
| `griga/interfaces/cli.py` | 29 | llm | "символическое ядро и LLM-стилист." | код | griga | false |
| `griga/interfaces/cli.py` | 29 | стилист | "символическое ядро и LLM-стилист." | код | griga | false |
| `griga/interfaces/cli.py` | 85 | llm | "--llm-stylist", | код | griga | false |
| `griga/interfaces/cli.py` | 85 | stylist | "--llm-stylist", | код | griga | false |
| `griga/interfaces/cli.py` | 92 | ollama | "оформлять ответ через Ollama и проверять его Верификатором " | код | griga | false |
| `griga/interfaces/cli.py` | 159 | llm | use_llm_stylist: bool \| None = None, | код | griga | false |
| `griga/interfaces/cli.py` | 159 | stylist | use_llm_stylist: bool \| None = None, | код | griga | false |
| `griga/interfaces/cli.py` | 192 | llm | use_llm_stylist=use_llm_stylist, | код | griga | false |
| `griga/interfaces/cli.py` | 192 | stylist | use_llm_stylist=use_llm_stylist, | код | griga | false |
| `griga/interfaces/cli.py` | 270 | llm | # Только UDPipe + pymorphy2: LLM и Ollama здесь не вызываются. | код | griga | false |
| `griga/interfaces/cli.py` | 270 | ollama | # Только UDPipe + pymorphy2: LLM и Ollama здесь не вызываются. | код | griga | false |
| `griga/interfaces/cli.py` | 541 | llm | use_llm_stylist=args.llm_stylist, | код | griga | false |
| `griga/interfaces/cli.py` | 541 | stylist | use_llm_stylist=args.llm_stylist, | код | griga | false |
| `griga/learning/episode.py` | 6 | llm | Данных достаточно, чтобы пересмотреть веса/статусы графа без LLM и без | код | griga | false |
| `griga/learning/reflection.py` | 1 | llm | """Reflection v0: пост-сессионный пересмотр графа без LLM (M51, ADR-051). | код | griga | false |
| `griga/learning/reflection.py` | 6 | языковая модель | обращений к языковой модели и никаких списков тем/слов: все решения | код | griga | false |
| `griga/logger.py` | 5 | ollama | выбрало ядро, что ушло в Ollama и почему Верификатор пропустил или | код | griga | false |
| `griga/perception/deep_parser.py` | 1 | llm | """Символьный Deep Parser: длинный текст → факты без LLM (M31). | код | griga | false |
| `griga/perception/deep_parser.py` | 292 | llm | # Имя, которое DeepParser уже сделал узлом, не показываем LLM как | код | griga | false |
| `griga/perception/deep_parser.py` | 1265 | llm | обычный FastParser, поэтому Верификатор узнаёт пересказ LLM | код | griga | false |
| `griga/perception/models.py` | 26 | llm | # помечаются ``weak=True``, чтобы BUG-012 исключал их из контекста LLM | код | griga | false |
| `griga/perception/models.py` | 263 | llm | # исправить как опечатку. Идут в промпт LLM как «чего я не знаю». | код | griga | false |
| `griga/perception/parser.py` | 664 | llm | # формы, которые встречаются в ответах LLM. | код | griga | false |
| `griga/perception/parser.py` | 758 | llm | # M46: мета-действия в ответе LLM — речевой акт, а не факт о мире. | код | griga | false |
| `griga/perception/parser.py` | 761 | llm | _LLM_META_ACTIONS = frozenset( | код | griga | false |
| `griga/perception/parser.py` | 1429 | llm | if source == "llm": | код | griga | false |
| `griga/perception/parser.py` | 1430 | llm | # ADR-046: ответ LLM — стиль, а не знание. Мета-действия, | код | griga | false |
| `griga/perception/parser.py` | 1434 | llm | deduped_statements = self._filter_llm_statements( | код | griga | false |
| `griga/perception/parser.py` | 1467 | llm | # форма, но событием быть не может. Отдаём его LLM как | код | griga | false |
| `griga/perception/parser.py` | 1511 | llm | def _filter_llm_statements( | код | griga | false |
| `griga/perception/parser.py` | 1514 | llm | """Чистит statements из ответа LLM (ADR-046). | код | griga | false |
| `griga/perception/parser.py` | 1517 | llm | получило бы ``person="1"``. Второе лицо в ответе LLM — пользователь, | код | griga | false |
| `griga/perception/parser.py` | 1523 | llm | if not self._is_llm_meta_action(statement.subject) | код | griga | false |
| `griga/perception/parser.py` | 1524 | llm | and not self._is_llm_meta_action(statement.object) | код | griga | false |
| `griga/perception/parser.py` | 1527 | llm | and normalize_word(statement.label) in _LLM_META_ACTIONS | код | griga | false |
| `griga/perception/parser.py` | 1585 | llm | def _is_llm_meta_action(self, mention: Mention) -> bool: | код | griga | false |
| `griga/perception/parser.py` | 1589 | llm | return self.morph.normal_form(action) in _LLM_META_ACTIONS | код | griga | false |
| `griga/perception/parser.py` | 1592 | llm | return self.morph.normal_form(base) in _LLM_META_ACTIONS | код | griga | false |
| `griga/perception/parser.py` | 2018 | llm | Они не мешают разбору (если факт собрался), но LLM полезно знать, | код | griga | false |
| `griga/perception/parser.py` | 2316 | llm | ``weak=True``: BUG-012 не должен тащить его в контекст LLM и в | код | griga | false |
| `griga/perception/parser.py` | 2974 | llm | нужно показать LLM как непонятые. | код | griga | false |
| `griga/perception/parser.py` | 5533 | llm | _ABBREVIATION_RE.fullmatch(text) | код | griga | false |
| `griga/perception/parser.py` | 5828 | llm | if _LATIN_WORD_RE.fullmatch(form) and len(form) >= 3: | код | griga | false |
| `griga/speech/__init__.py` | 24 | stylist | from griga.speech.stylist import ( | код | griga | false |
| `griga/speech/__init__.py` | 26 | llm | LLMStylist, | код | griga | false |
| `griga/speech/__init__.py` | 26 | stylist | LLMStylist, | код | griga | false |
| `griga/speech/__init__.py` | 40 | llm | "LLMStylist", | код | griga | false |
| `griga/speech/__init__.py` | 40 | stylist | "LLMStylist", | код | griga | false |
| `griga/speech/generator.py` | 500 | llm | # tell_story: так его видит LLM-подсказка и лог (M39). | код | griga | false |
| `griga/speech/generator.py` | 1390 | llm | без LLM?» ответ про колледж звучит как потеря контекста. Смотрим | код | griga | false |
| `griga/speech/intents.py` | 350 | llm | Аббревиатуры вроде «LLM»/«ЛЛМ» не всегда попадают в упоминания, но | код | griga | false |
| `griga/speech/intents.py` | 350 | ллм | Аббревиатуры вроде «LLM»/«ЛЛМ» не всегда попадают в упоминания, но | код | griga | false |
| `griga/speech/intents.py` | 869 | llm | — это и эмпатия, и запрос рассказа; LLM получает оба сигнала. | код | griga | false |
| `griga/speech/intents.py` | 1745 | llm | """Человеческий контекст реплики для промпта LLM (M30.3). | код | griga | false |
| `griga/speech/intents.py` | 1747 | llm | Базовый интент остаётся одним (например, ``greeting``), но LLM | код | griga | false |
| `griga/speech/intents.py` | 2221 | llm | # M41: «то есть без LLM?» — слово из текущей реплики уже есть в | код | griga | false |
| `griga/speech/language.py` | 18 | стилист | # Названия для промпта стилиста: «Отвечай на русском языке». | код | griga | false |
| `griga/speech/language.py` | 43 | стилист | # детектором языка, и pre-emptive CJK-retry стилиста (BUG-010). | код | griga | false |
| `griga/speech/language.py` | 62 | ollama | - есть кириллица → ``ru`` (латинское имя вроде «Ollama» не делает | код | griga | false |
| `griga/speech/preprocessor.py` | 1 | llm | """Препроцессор ответа LLM: вырезает речевые обороты (M40). | код | griga | false |
| `griga/speech/stylist.py` | 0 | filename | griga/speech/stylist.py | код | griga | false |
| `griga/speech/stylist.py` | 1 | llm | """LLM-стилист поверх Ollama (M30). | код | griga | false |
| `griga/speech/stylist.py` | 1 | ollama | """LLM-стилист поверх Ollama (M30). | код | griga | false |
| `griga/speech/stylist.py` | 1 | стилист | """LLM-стилист поверх Ollama (M30). | код | griga | false |
| `griga/speech/stylist.py` | 3 | стилист | Стилист не является источником знаний: он только переформулирует факты, | код | griga | false |
| `griga/speech/stylist.py` | 24 | saiga | DEFAULT_MODEL = "ilyagusev/saiga_llama3:latest" | код | griga | false |
| `griga/speech/stylist.py` | 25 | qwen | DEFAULT_REASONING_MODEL = "qwen2.5:7b" | код | griga | false |
| `griga/speech/stylist.py` | 31 | qwen | """Заметка для pre-emptive повтора, если Qwen ушёл в иероглифы (BUG-010).""" | код | griga | false |
| `griga/speech/stylist.py` | 40 | qwen | # «Почему происходит извержение?» Qwen 2.5 отвечает за ~0.8 s и не хуже | код | griga | false |
| `griga/speech/stylist.py` | 41 | saiga | # Saiga по фактам; остальные реплики выигрывает Saiga (эмпатия, факты). | код | griga | false |
| `griga/speech/stylist.py` | 50 | стилист | ``Dialogue`` передаёт стилисту строку вида ``"answer_why (вопрос)"``; | код | griga | false |
| `griga/speech/stylist.py` | 63 | llm | class LLMStylist: | код | griga | false |
| `griga/speech/stylist.py` | 63 | stylist | class LLMStylist: | код | griga | false |
| `griga/speech/stylist.py` | 64 | ollama | """Клиент Ollama, который превращает факты в живой ответ. | код | griga | false |
| `griga/speech/stylist.py` | 66 | стилист | M42: стилист умеет держать две модели и выбирать одну по интенту. | код | griga | false |
| `griga/speech/stylist.py` | 82 | ollama | or os.environ.get("GRIGA_OLLAMA_MODEL") | код | griga | false |
| `griga/speech/stylist.py` | 87 | ollama | or os.environ.get("GRIGA_OLLAMA_REASONING_MODEL") | код | griga | false |
| `griga/speech/stylist.py` | 92 | ollama | url or os.environ.get("GRIGA_OLLAMA_URL") or DEFAULT_URL | код | griga | false |
| `griga/speech/stylist.py` | 143 | qwen | # BUG-010: Qwen 2.5 периодически вставляет китайский текст в | код | griga | false |
| `griga/speech/stylist.py` | 200 | ollama | """Собирает messages для Ollama — их же можно записать в лог.""" | код | griga | false |
| `griga/speech/stylist.py` | 226 | ollama | """Возвращает текст ответа или ``None``, если Ollama недоступна. | код | griga | false |
| `griga/speech/stylist.py` | 230 | стилист | reasoning-модель недоступна, стилист мягко откатывается на | код | griga | false |
| `griga/speech/stylist.py` | 261 | llm | "LLM-стилист вернул CJK для языка %s, pre-emptive повтор", | код | griga | false |
| `griga/speech/stylist.py` | 261 | стилист | "LLM-стилист вернул CJK для языка %s, pre-emptive повтор", | код | griga | false |
| `griga/speech/stylist.py` | 284 | ollama | """Один HTTP-вызов Ollama с выбранной моделью.""" | код | griga | false |
| `griga/speech/stylist.py` | 293 | qwen | # M39: Qwen иногда уходит в китайский и печатает свои | код | griga | false |
| `griga/speech/stylist.py` | 312 | llm | logger.warning("LLM-стилист недоступен (%s): %s", model, exc) | код | griga | false |
| `griga/speech/stylist.py` | 312 | стилист | logger.warning("LLM-стилист недоступен (%s): %s", model, exc) | код | griga | false |
| `griga/speech/stylist.py` | 316 | llm | logger.warning("LLM-стилист вернул не текст: %r", type(content)) | код | griga | false |
| `griga/speech/stylist.py` | 316 | стилист | logger.warning("LLM-стилист вернул не текст: %r", type(content)) | код | griga | false |
| `griga/speech/verifier.py` | 1 | llm | """Верификатор ответов LLM — «щит» перед показом пользователю (M29/M40). | код | griga | false |
| `griga/speech/verifier.py` | 7 | llm | - **факты:** каждая тройка (субъект, отношение, объект) из ответа LLM | код | griga | false |
| `griga/speech/verifier.py` | 79 | llm | # M43: интенты, в которых LLM рассказывает о себе. В них свойства и | код | griga | false |
| `griga/speech/verifier.py` | 144 | llm | # ответ LLM как галлюцинация. | код | griga | false |
| `griga/speech/verifier.py` | 265 | llm | # M47.4: границы предложений ответа LLM и токены для группировки claim'ов. | код | griga | false |
| `griga/speech/verifier.py` | 302 | llm | # «Миллион» и «миллион лет» — одна и та же длительность в ответе LLM: | код | griga | false |
| `griga/speech/verifier.py` | 361 | llm | """Предложения ответа LLM для claim-level вырезания (M47.4).""" | код | griga | false |
| `griga/speech/verifier.py` | 378 | llm | """Вердикт по одному claim'у ответа LLM (M47.4, ADR-047 §6).""" | код | griga | false |
| `griga/speech/verifier.py` | 426 | llm | """Нарушение, привязанное к предложению ответа LLM.""" | код | griga | false |
| `griga/speech/verifier.py` | 488 | llm | def check_safety(self, llm_text: str) -> bool: | код | griga | false |
| `griga/speech/verifier.py` | 490 | llm | text = _normalize_text(llm_text) | код | griga | false |
| `griga/speech/verifier.py` | 495 | llm | def _safety_result(self, llm_text: str) -> VerificationResult \| None: | код | griga | false |
| `griga/speech/verifier.py` | 496 | llm | text = _normalize_text(llm_text) | код | griga | false |
| `griga/speech/verifier.py` | 922 | llm | тройки не должны блокировать ответ LLM как галлюцинация. | код | griga | false |
| `griga/speech/verifier.py` | 1020 | llm | разрешённых фактов, неважно, кто его субъект: LLM говорит об | код | griga | false |
| `griga/speech/verifier.py` | 1353 | llm | Если в графе есть базовая связь ``CAUSES``, объяснение LLM | код | griga | false |
| `griga/speech/verifier.py` | 1363 | llm | # генератором, но LLM может ответить содержательнее. | код | griga | false |
| `griga/speech/verifier.py` | 1515 | llm | llm_text: str, | код | griga | false |
| `griga/speech/verifier.py` | 1525 | llm | text=llm_text.strip(), | код | griga | false |
| `griga/speech/verifier.py` | 1688 | llm | llm_text: str, | код | griga | false |
| `griga/speech/verifier.py` | 1696 | llm | """Сверяет тройки из ответа LLM с разрешёнными фактами графа. | код | griga | false |
| `griga/speech/verifier.py` | 1713 | llm | sentences = _split_sentences(llm_text) | код | griga | false |
| `griga/speech/verifier.py` | 1719 | llm | text = strip_empathy_clauses(llm_text) | код | griga | false |
| `griga/speech/verifier.py` | 1737 | llm | allowed=True, text=(llm_text or "").strip() | код | griga | false |
| `griga/speech/verifier.py` | 1745 | llm | allowed=True, text=(llm_text or "").strip() | код | griga | false |
| `griga/speech/verifier.py` | 1747 | llm | parsed = self.parser.parse(text, source="llm") | код | griga | false |
| `griga/speech/verifier.py` | 1830 | llm | llm_text, sentences, verdicts, hard | код | griga | false |
| `griga/speech/verifier.py` | 1849 | llm | llm_text, sentences, verdicts, hard | код | griga | false |
| `griga/speech/verifier.py` | 1910 | llm | llm_text, sentences, verdicts, hard | код | griga | false |
| `griga/speech/verifier.py` | 1915 | llm | def _language_result(self, llm_text: str) -> VerificationResult \| None: | код | griga | false |
| `griga/speech/verifier.py` | 1922 | llm | text = llm_text.strip() | код | griga | false |
| `griga/speech/verifier.py` | 1934 | llm | f"Ответ LLM на другом языке ({detected}), " | код | griga | false |
| `griga/speech/verifier.py` | 1944 | llm | llm_text: str, | код | griga | false |
| `griga/speech/verifier.py` | 1953 | llm | safety = self._safety_result(llm_text) | код | griga | false |
| `griga/speech/verifier.py` | 1956 | llm | language = self._language_result(llm_text) | код | griga | false |
| `griga/speech/verifier.py` | 1960 | llm | llm_text, | код | griga | false |
| `griga/speech/verifier.py` | 1970 | llm | llm_text: str, | код | griga | false |
| `griga/speech/verifier.py` | 1978 | llm | """Проверяет «ответ LLM» по тому же контракту.""" | код | griga | false |
| `griga/speech/verifier.py` | 1980 | llm | llm_text, | код | griga | false |
| `interfaces/README.md` | 19 | llm | # с локальной LLM (Ollama) и Верификатором | документация | interfaces | false |
| `interfaces/README.md` | 19 | ollama | # с локальной LLM (Ollama) и Верификатором | документация | interfaces | false |
| `interfaces/README.md` | 20 | llm | .\.venv\Scripts\python.exe -m griga.interfaces.agent --llm-stylist=on | документация | interfaces | false |
| `interfaces/README.md` | 20 | stylist | .\.venv\Scripts\python.exe -m griga.interfaces.agent --llm-stylist=on | документация | interfaces | false |
| `interfaces/README.md` | 25 | llm | промпт для LLM, сырой ответ и решение Верификатора. Путь печатается при | документация | interfaces | false |
| `interfaces/README.md` | 26 | llm | старте. `--llm-stylist` без значения включает LLM; `off` — выключает. | документация | interfaces | false |
| `interfaces/README.md` | 26 | stylist | старте. `--llm-stylist` без значения включает LLM; `off` — выключает. | документация | interfaces | false |
| `interfaces/README.md` | 28 | llm | Или двойной клик по ярлыку **Griga Chat (LLM)** на рабочем столе | документация | interfaces | false |
| `interfaces/README.md` | 30 | llm | `--llm-stylist=on` по умолчанию. Передать `--llm-stylist=off` вручную | документация | interfaces | false |
| `interfaces/README.md` | 30 | stylist | `--llm-stylist=on` по умолчанию. Передать `--llm-stylist=off` вручную | документация | interfaces | false |
| `interfaces/README.md` | 31 | llm | можно, если LLM не нужна. | документация | interfaces | false |
| `interfaces/README.md` | 69 | llm | включает LLM-стилист по умолчанию). | документация | interfaces | false |
| `interfaces/README.md` | 69 | стилист | включает LLM-стилист по умолчанию). | документация | interfaces | false |
| `interfaces/README.md` | 74 | llm | - `create-shortcuts.ps1` — ярлыки «Griga Chat (LLM)», | документация | interfaces | false |
| `interfaces/create-shortcuts.ps1` | 1 | llm | # Creates desktop shortcuts: Griga Chat (LLM), Griga Graph (admin), Griga Docs. | код | interfaces | false |
| `interfaces/create-shortcuts.ps1` | 30 | llm | # --- Griga Chat (LLM) -------------------------------------------------- | код | interfaces | false |
| `interfaces/create-shortcuts.ps1` | 31 | llm | New-GrigaShortcut -Name 'Griga Chat (LLM).lnk' ` | код | interfaces | false |
| `interfaces/create-shortcuts.ps1` | 33 | llm | -Description 'Griga AGI - chat with LLM stylist (Ollama + Verifier)' | код | interfaces | false |
| `interfaces/create-shortcuts.ps1` | 33 | ollama | -Description 'Griga AGI - chat with LLM stylist (Ollama + Verifier)' | код | interfaces | false |
| `interfaces/create-shortcuts.ps1` | 33 | stylist | -Description 'Griga AGI - chat with LLM stylist (Ollama + Verifier)' | код | interfaces | false |
| `interfaces/start-cli.ps1` | 24 | llm | $useLlm = $true | код | interfaces | false |
| `interfaces/start-cli.ps1` | 26 | llm | if ($item -like '--llm-stylist*') { $useLlm = $false } | код | interfaces | false |
| `interfaces/start-cli.ps1` | 26 | stylist | if ($item -like '--llm-stylist*') { $useLlm = $false } | код | interfaces | false |
| `interfaces/start-cli.ps1` | 29 | llm | if ($useLlm) { $agentArgs = @('--llm-stylist=on') + $args } | код | interfaces | false |
| `interfaces/start-cli.ps1` | 29 | stylist | if ($useLlm) { $agentArgs = @('--llm-stylist=on') + $args } | код | interfaces | false |
| `scripts/cleanup_graph_junk.py` | 4 | llm | и контекст LLM: | код | scripts | false |
| `tests/integration/test_p0_session.py` | 8 | llm | и исключены из фактов для LLM; | код | tests | false |
| `tests/integration/test_p0_session.py` | 9 | llm | - «магазин» не попадает в контекст LLM и не всплывает в ответе хода 4; | код | tests | false |
| `tests/integration/test_p0_session.py` | 10 | llm | - ход 3 (`narrative_start`) не зовёт LLM и укладывается в < 20 s. | код | tests | false |
| `tests/integration/test_p0_session.py` | 61 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/integration/test_p0_session.py` | 61 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/integration/test_p0_session.py` | 120 | llm | def test_turn3_weak_related_to_and_no_llm_timing(parser): | код | tests | false |
| `tests/integration/test_p0_session.py` | 127 | llm | # BUG-012: symbolic-first, ход не ждёт LLM. | код | tests | false |
| `tests/integration/test_p0_session.py` | 147 | llm | def test_shop_not_used_as_seed_or_llm_fact(parser): | код | tests | false |
| `tests/integration/test_p0_session.py` | 161 | llm | def test_llm_context_has_no_shop_fact(parser): | код | tests | false |
| `tests/integration/test_reflection_flow.py` | 29 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/integration/test_reflection_flow.py` | 29 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/learning/test_reflection.py` | 1 | llm | """M51 (ADR-051): unit-тесты Reflection v0 без парсера и LLM.""" | код | tests | false |
| `tests/learning/test_reflection.py` | 379 | llm | # --- 7. no_llm ------------------------------------------------------------- | код | tests | false |
| `tests/learning/test_reflection.py` | 396 | llm | def test_no_llm_in_reflection(): | код | tests | false |
| `tests/learning/test_reflection.py` | 398 | ollama | "ollama", | код | tests | false |
| `tests/learning/test_reflection.py` | 403 | llm | "litellm", | код | tests | false |
| `tests/learning/test_reflection.py` | 410 | llm | assert not any("llm" in name for name in imported), imported | код | tests | false |
| `tests/learning/test_reflection.py` | 412 | ollama | for token in ("import ollama", "import requests", "ollama.", "requests."): | код | tests | false |
| `tests/test_agent_cli.py` | 141 | llm | assert args.llm_stylist is None | код | tests | false |
| `tests/test_agent_cli.py` | 141 | stylist | assert args.llm_stylist is None | код | tests | false |
| `tests/test_agent_cli.py` | 144 | llm | def test_agent_parser_llm_stylist_option(): | код | tests | false |
| `tests/test_agent_cli.py` | 144 | stylist | def test_agent_parser_llm_stylist_option(): | код | tests | false |
| `tests/test_agent_cli.py` | 147 | llm | assert parser.parse_args(["--llm-stylist"]).llm_stylist == "on" | код | tests | false |
| `tests/test_agent_cli.py` | 147 | stylist | assert parser.parse_args(["--llm-stylist"]).llm_stylist == "on" | код | tests | false |
| `tests/test_agent_cli.py` | 148 | llm | assert parser.parse_args(["--llm-stylist=on"]).llm_stylist == "on" | код | tests | false |
| `tests/test_agent_cli.py` | 148 | stylist | assert parser.parse_args(["--llm-stylist=on"]).llm_stylist == "on" | код | tests | false |
| `tests/test_agent_cli.py` | 149 | llm | assert parser.parse_args(["--llm-stylist=off"]).llm_stylist == "off" | код | tests | false |
| `tests/test_agent_cli.py` | 149 | stylist | assert parser.parse_args(["--llm-stylist=off"]).llm_stylist == "off" | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 5 | llm | рад» / «не знаю, почему»), а не Intent.ANSWER_SELF и не выдуманная LLM | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 20 | llm | LLM_INVENTION = "Я рад, что могу помогать людям в общении!" | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 36 | stylist | class FakeStylist: | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 37 | llm | """LLM-заглушка: отдаёт заранее заданные ответы по очереди.""" | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 56 | stylist | def make_dialogue(parser, *, stylist=None) -> Dialogue: | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 63 | llm | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 63 | stylist | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 64 | stylist | stylist=stylist, | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 71 | llm | assert LLM_INVENTION.casefold() not in lowered | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 106 | llm | def test_llm_invented_reason_is_not_final(parser): | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 107 | llm | stylist = FakeStylist([LLM_INVENTION]) | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 107 | stylist | stylist = FakeStylist([LLM_INVENTION]) | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 108 | stylist | dialogue = make_dialogue(parser, stylist=stylist) | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 113 | llm | assert turn.response != LLM_INVENTION | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 119 | llm | stylist = FakeStylist(["Здравствуй!", LLM_INVENTION]) | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 119 | stylist | stylist = FakeStylist(["Здравствуй!", LLM_INVENTION]) | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 120 | stylist | dialogue = make_dialogue(parser, stylist=stylist) | код | tests | false |
| `tests/test_bug_004_za_chto_rad.py` | 127 | llm | assert second.response != LLM_INVENTION | код | tests | false |
| `tests/test_bug_005_prichyom_ya.py` | 10 | llm | уточнение от LLM, если стилист разрешён. В trace не должно быть | код | tests | false |
| `tests/test_bug_005_prichyom_ya.py` | 10 | стилист | уточнение от LLM, если стилист разрешён. В trace не должно быть | код | tests | false |
| `tests/test_bug_005_prichyom_ya.py` | 33 | llm | LLM_CLARIFICATION = ( | код | tests | false |
| `tests/test_bug_005_prichyom_ya.py` | 63 | stylist | class FakeStylist: | код | tests | false |
| `tests/test_bug_005_prichyom_ya.py` | 117 | stylist | stylist: FakeStylist \| None = None, | код | tests | false |
| `tests/test_bug_005_prichyom_ya.py` | 126 | llm | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_bug_005_prichyom_ya.py` | 126 | stylist | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_bug_005_prichyom_ya.py` | 127 | stylist | stylist=stylist, | код | tests | false |
| `tests/test_bug_005_prichyom_ya.py` | 170 | llm | def test_prichyom_ya_with_stylist_allows_llm_clarification(parser): | код | tests | false |
| `tests/test_bug_005_prichyom_ya.py` | 170 | stylist | def test_prichyom_ya_with_stylist_allows_llm_clarification(parser): | код | tests | false |
| `tests/test_bug_005_prichyom_ya.py` | 173 | llm | stylist=FakeStylist([LLM_CLARIFICATION]), | код | tests | false |
| `tests/test_bug_005_prichyom_ya.py` | 173 | stylist | stylist=FakeStylist([LLM_CLARIFICATION]), | код | tests | false |
| `tests/test_bug_005_prichyom_ya.py` | 182 | llm | or result.response.strip() == LLM_CLARIFICATION | код | tests | false |
| `tests/test_bug_005_prichyom_ya.py` | 184 | llm | llm_steps = [ | код | tests | false |
| `tests/test_bug_005_prichyom_ya.py` | 185 | llm | data for step, data in collector.records if step == "LLM_RAW_OUTPUT" | код | tests | false |
| `tests/test_bug_005_prichyom_ya.py` | 187 | llm | assert LLM_CLARIFICATION in [str(item).strip() for item in llm_steps] | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 1 | llm | """BUG-008: слабый property-ack на ничьей 0–0 уступает разрешённому LLM.""" | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 19 | llm | LLM_REPLY = "Окей, давай поговорим! Чем конкретно тебя интересует?" | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 28 | stylist | class FakeStylist: | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 39 | stylist | def make_dialogue(*, stylist=None) -> Dialogue: | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 46 | llm | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 46 | stylist | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 47 | stylist | stylist=stylist, | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 96 | llm | def test_weak_property_ack_0_0_tie_picks_llm(): | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 103 | llm | LLM_REPLY, | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 110 | llm | assert chosen == LLM_REPLY | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 115 | llm | "winner": "llm", | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 117 | llm | "coverage_llm": 0, | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 132 | llm | LLM_REPLY, | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 144 | llm | def test_weak_property_ack_with_blocked_llm_stays_symbolic(): | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 151 | llm | LLM_REPLY, | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 162 | llm | "coverage_llm": 0, | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 179 | llm | WEAK_ACK, LLM_REPLY, ALLOWED, generated, PARSED, allowed=[] | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 199 | llm | symbolic, LLM_REPLY, ALLOWED, generated, PARSED, allowed=[] | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 202 | llm | assert chosen == LLM_REPLY | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 216 | llm | # BUG-011 сузил guard BUG-004: нейтральный LLM-ответ без заявленной | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 233 | llm | llm = "Окей, давай поговорим! Ура!" | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 236 | llm | WEAK_ACK, llm, ALLOWED, generated, PARSED, allowed=[] | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 239 | llm | assert chosen == llm | код | tests | false |
| `tests/test_bug_008_weak_ack_arbiter.py` | 262 | llm | "coverage_llm": 1, | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 0 | filename | tests/test_bug_010_qwen_cjk.py | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 4 | qwen | отключил ллм?», intent answer_why, qwen2.5:7b) первый ответ содержал | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 4 | ллм | отключил ллм?», intent answer_why, qwen2.5:7b) первый ответ содержал | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 6 | стилист | делал общий повтор. Теперь стилист сам делает один точечный повтор без | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 7 | ollama | китайских иероглифов; реальная Ollama в тестах не используется. | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 11 | stylist | from griga.speech.stylist import ( | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 14 | llm | LLMStylist, | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 14 | stylist | LLMStylist, | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 18 | saiga | CHAT_MODEL = "ilyagusev/saiga_llama3:latest" | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 19 | qwen | REASONING_MODEL = "qwen2.5:7b" | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 23 | ллм | "Я не отключал ЛЛМ. Это странно, потому что я всегда здесь. " | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 26 | ллм | CLEAN_RU_REPLY = "Я не отключал ЛЛМ. Я всегда здесь и работаю как обычно." | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 54 | ollama | raise AssertionError("лишний вызов Ollama") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 73 | llm | prompt = LLMStylist().build_rich_prompt( | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 73 | stylist | prompt = LLMStylist().build_rich_prompt( | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 74 | ллм | user_input="почему ты снова отключил ллм?", | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 88 | llm | prompt = LLMStylist().build_rich_prompt( | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 88 | stylist | prompt = LLMStylist().build_rich_prompt( | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 102 | llm | prompt = LLMStylist().build_rich_prompt( | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 102 | stylist | prompt = LLMStylist().build_rich_prompt( | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 120 | stylist | monkeypatch.setattr("griga.speech.stylist.requests.post", recorder) | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 122 | llm | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 122 | stylist | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 123 | stylist | text = stylist.generate( | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 124 | ллм | "почему ты снова отключил ллм?", | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 137 | stylist | assert stylist.last_model_name == REASONING_MODEL | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 149 | stylist | monkeypatch.setattr("griga.speech.stylist.requests.post", recorder) | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 151 | llm | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 151 | stylist | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 152 | stylist | stylist.generate( | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 168 | stylist | monkeypatch.setattr("griga.speech.stylist.requests.post", recorder) | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 170 | llm | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 170 | stylist | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 171 | stylist | text = stylist.generate("Привет", [], "поздороваться", language="ru") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 179 | stylist | monkeypatch.setattr("griga.speech.stylist.requests.post", recorder) | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 181 | llm | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 181 | stylist | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 182 | stylist | text = stylist.generate("你好", [], "ответить", language="zh") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 190 | llm | recorder = Recorder([LOG_CJK_REPLY, "I did not disable the LLM."]) | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 191 | stylist | monkeypatch.setattr("griga.speech.stylist.requests.post", recorder) | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 193 | llm | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 193 | stylist | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 194 | stylist | text = stylist.generate( | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 195 | llm | "Why did you disable the LLM?", [], "answer", language="en" | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 199 | llm | assert text == "I did not disable the LLM." | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 207 | stylist | monkeypatch.setattr("griga.speech.stylist.requests.post", recorder) | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 209 | llm | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 209 | stylist | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 210 | stylist | text = stylist.generate("Привет", [], "ответить", language="ru") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 212 | стилист | # Стилист делает ровно один повтор; дальше отклонит Dialogue. | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 219 | stylist | monkeypatch.setattr("griga.speech.stylist.requests.post", recorder) | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 221 | llm | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 221 | stylist | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 222 | stylist | stylist.generate( | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 232 | stylist | assert stylist.last_model_name == CHAT_MODEL | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 245 | qwen | raise req.ConnectionError("qwen is not pulled") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 248 | stylist | monkeypatch.setattr("griga.speech.stylist.requests.post", boom) | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 250 | llm | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 250 | stylist | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 251 | stylist | text = stylist.generate( | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 252 | ллм | "почему ты снова отключил ллм?", | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 261 | stylist | assert stylist.last_model_name == CHAT_MODEL | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 267 | llm | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 267 | stylist | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 268 | stylist | assert stylist.choose_model("answer_why") == REASONING_MODEL | код | tests | false |
| `tests/test_bug_010_qwen_cjk.py` | 269 | stylist | assert stylist.choose_model("tell_story") == CHAT_MODEL | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 0 | filename | tests/test_bug_011_honest_why_llm.py | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 1 | llm | """BUG-011: честный ответ LLM на «почему/за что» без фактов не должен | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 5 | ллм | пользователь: «почему ты снова отключил ллм?» | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 7 | llm | LLM: «Извините, но у меня нет информации о том, что я отключал | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 34 | llm | LOG_LLM_HONEST = ( | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 43 | stylist | class FakeStylist: | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 44 | llm | """LLM-заглушка: отдаёт заранее заданные ответы по очереди.""" | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 63 | stylist | def make_dialogue(*, stylist=None, parser=None) -> Dialogue: | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 70 | llm | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 70 | stylist | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 71 | stylist | stylist=stylist, | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 110 | llm | llm: str, | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 119 | llm | llm, | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 128 | llm | def assert_llm_not_blocked(chosen: str, payload: dict, llm: str) -> None: | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 129 | llm | assert payload["winner"] == "llm", payload | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 133 | llm | assert chosen == llm | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 139 | llm | def test_honest_llm_from_log_wins_answer_why_zero_coverage(): | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 140 | llm | """Честный LLM из лога не подменяется symbolic-шаблоном.""" | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 141 | llm | chosen, payload = choose(SYMBOLIC_WHY, LOG_LLM_HONEST, allowed=[]) | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 143 | llm | assert payload["winner"] == "llm", payload | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 145 | llm | assert payload["coverage_llm"] == 0, payload | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 148 | llm | assert chosen == LOG_LLM_HONEST | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 151 | llm | # --- честные фразы LLM --------------------------------------------------- | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 155 | llm | "llm", | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 158 | ллм | "Я не отключал ЛЛМ.", | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 160 | ллм | "Я не помню, чтобы отключал ЛЛМ.", | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 163 | ллм | "Я не говорил, что отключал ЛЛМ.", | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 167 | llm | def test_honest_negation_or_ignorance_skips_symbolic(llm): | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 168 | llm | chosen, payload = choose(SYMBOLIC_WHY, llm, allowed=[]) | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 170 | llm | assert_llm_not_blocked(chosen, payload, llm) | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 177 | llm | "llm", | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 191 | llm | def test_invented_reason_or_emotion_is_blocked(llm): | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 192 | llm | chosen, payload = choose(SYMBOLIC_WHY, llm, allowed=[]) | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 214 | llm | llm = "Я не рад, что это произошло." | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 216 | llm | chosen, payload = choose(SYMBOLIC_WHY, llm, allowed=[]) | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 218 | llm | assert_llm_not_blocked(chosen, payload, llm) | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 222 | llm | llm = "Может быть, вы хотели спросить про что-то другое?" | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 224 | llm | chosen, payload = choose(SYMBOLIC_WHY, llm, allowed=[]) | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 226 | llm | assert_llm_not_blocked(chosen, payload, llm) | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 229 | stylist | # --- интеграция с Dialogue / FakeStylist -------------------------------- | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 232 | llm | def test_integration_honest_llm_answer_why_wins(parser): | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 233 | llm | """Сценарий хода 2 лога: FINAL == честный ответ LLM.""" | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 234 | llm | stylist = FakeStylist([LOG_LLM_HONEST]) | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 234 | stylist | stylist = FakeStylist([LOG_LLM_HONEST]) | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 235 | stylist | dialogue = make_dialogue(stylist=stylist, parser=parser) | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 237 | ллм | turn = dialogue.turn("почему ты снова отключил ллм?") | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 240 | llm | assert turn.response == LOG_LLM_HONEST | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 245 | stylist | stylist = FakeStylist(["Я рад, что могу помогать людям в общении!"]) | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 246 | stylist | dialogue = make_dialogue(stylist=stylist, parser=parser) | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 260 | llm | llm = "Трава — это растение, потому что так устроено." | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 263 | llm | "Трава — это растение.", llm, allowed=allowed | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 268 | llm | assert payload["coverage_llm"] == 1 | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 272 | llm | def test_higher_llm_coverage_still_wins_for_answer_why(): | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 284 | llm | assert payload["winner"] == "llm", payload | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 322 | llm | assert payload["winner"] == "llm" | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 326 | llm | def test_bug_001_social_zero_coverage_still_picks_llm(): | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 327 | llm | llm = "О, это здорово! Продолжай, я слушаю." | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 338 | llm | llm, | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 346 | llm | assert chosen == llm, intent | код | tests | false |
| `tests/test_bug_011_honest_why_llm.py` | 347 | llm | assert payload["winner"] == "llm", (intent, payload) | код | tests | false |
| `tests/test_bug_012_speed.py` | 3 | llm | 1. В промпт LLM и белый список Верификатора попадает не больше 8 фактов; | код | tests | false |
| `tests/test_bug_012_speed.py` | 5 | llm | 2. Таймаут LLM снижен с 60 с до 20 с. | код | tests | false |
| `tests/test_bug_012_speed.py` | 6 | llm | 3. Для symbolic-first интента «начать_рассказ» LLM не вызывается вовсе. | код | tests | false |
| `tests/test_bug_012_speed.py` | 15 | llm | from griga.config import Config, LLMConfig, MemoryConfig, PerceptionConfig, load_config | код | tests | false |
| `tests/test_bug_012_speed.py` | 19 | llm | _LLM_CONTEXT_MAX_FACTS, | код | tests | false |
| `tests/test_bug_012_speed.py` | 34 | stylist | class FakeStylist: | код | tests | false |
| `tests/test_bug_012_speed.py` | 54 | stylist | def make_dialogue(*, parser=None, stylist=None) -> Dialogue: | код | tests | false |
| `tests/test_bug_012_speed.py` | 61 | llm | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_bug_012_speed.py` | 61 | stylist | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_bug_012_speed.py` | 62 | stylist | stylist=stylist, | код | tests | false |
| `tests/test_bug_012_speed.py` | 101 | llm | def test_llm_context_limit_is_eight_facts_and_prioritizes_definitions(): | код | tests | false |
| `tests/test_bug_012_speed.py` | 145 | llm | statements, facts = dialogue._llm_context(parse, memory) | код | tests | false |
| `tests/test_bug_012_speed.py` | 147 | llm | assert _LLM_CONTEXT_MAX_FACTS == 8 | код | tests | false |
| `tests/test_bug_012_speed.py` | 155 | llm | def test_llm_context_excludes_weak_and_retracted_statements(): | код | tests | false |
| `tests/test_bug_012_speed.py` | 181 | llm | statements, facts = dialogue._llm_context(parse, memory) | код | tests | false |
| `tests/test_bug_012_speed.py` | 190 | llm | def test_llm_context_excludes_weak_and_retracted_edges(): | код | tests | false |
| `tests/test_bug_012_speed.py` | 229 | llm | statements, facts = dialogue._llm_context( | код | tests | false |
| `tests/test_bug_012_speed.py` | 244 | llm | def test_llm_context_empty_graph_caps_memory_fallback(): | код | tests | false |
| `tests/test_bug_012_speed.py` | 249 | llm | statements, facts = dialogue._llm_context( | код | tests | false |
| `tests/test_bug_012_speed.py` | 254 | llm | assert len(facts) <= _LLM_CONTEXT_MAX_FACTS | код | tests | false |
| `tests/test_bug_012_speed.py` | 257 | llm | # --- 2. Таймаут LLM ------------------------------------------------------- | код | tests | false |
| `tests/test_bug_012_speed.py` | 263 | llm | assert 0.0 < cfg.llm.timeout <= 20.0 | код | tests | false |
| `tests/test_bug_012_speed.py` | 264 | llm | assert cfg.llm.timeout == 20.0 | код | tests | false |
| `tests/test_bug_012_speed.py` | 265 | llm | assert LLMConfig().timeout == 20.0 | код | tests | false |
| `tests/test_bug_012_speed.py` | 270 | llm | path.write_text("[llm]\ntimeout = 0\n", encoding="utf-8") | код | tests | false |
| `tests/test_bug_012_speed.py` | 276 | llm | # --- 3. narrative_start не вызывает LLM ---------------------------------- | код | tests | false |
| `tests/test_bug_012_speed.py` | 283 | llm | def test_narrative_start_does_not_call_llm(parser): | код | tests | false |
| `tests/test_bug_012_speed.py` | 284 | llm | stylist = FakeStylist(["лишний ответ LLM"]) | код | tests | false |
| `tests/test_bug_012_speed.py` | 284 | stylist | stylist = FakeStylist(["лишний ответ LLM"]) | код | tests | false |
| `tests/test_bug_012_speed.py` | 285 | stylist | dialogue = make_dialogue(parser=parser, stylist=stylist) | код | tests | false |
| `tests/test_bug_012_speed.py` | 294 | stylist | assert stylist.calls == [] | код | tests | false |
| `tests/test_bug_012_speed.py` | 296 | llm | assert "LLM_PROMPT" not in steps | код | tests | false |
| `tests/test_bug_012_speed.py` | 297 | llm | assert "LLM_RAW_OUTPUT" not in steps | код | tests | false |
| `tests/test_bug_012_speed.py` | 298 | llm | assert "LLM_MODEL" not in steps | код | tests | false |
| `tests/test_bug_012_speed.py` | 300 | llm | assert dialogue.last_llm_text is None | код | tests | false |
| `tests/test_bug_014_related_to.py` | 6 | llm | исключает их из контекста LLM и из зародышей активации. | код | tests | false |
| `tests/test_bug_015_identity_negation.py` | 156 | llm | def test_retracted_creator_absent_from_next_llm_context(parser): | код | tests | false |
| `tests/test_bug_015_identity_negation.py` | 183 | llm | statements, facts = dialogue._llm_context(next_parse, turn.memory) | код | tests | false |
| `tests/test_bug_020_default_creator.py` | 32 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_bug_020_default_creator.py` | 32 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m30_2_trace_logger.py` | 35 | stylist | class FakeStylist: | код | tests | false |
| `tests/test_m30_2_trace_logger.py` | 48 | stylist | def make_dialogue(parser, tmp_path, *, stylist=None): | код | tests | false |
| `tests/test_m30_2_trace_logger.py` | 66 | llm | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_m30_2_trace_logger.py` | 66 | stylist | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_m30_2_trace_logger.py` | 67 | stylist | stylist=stylist, | код | tests | false |
| `tests/test_m30_2_trace_logger.py` | 112 | stylist | parser, tmp_path, stylist=FakeStylist("Привет!") | код | tests | false |
| `tests/test_m30_2_trace_logger.py` | 126 | llm | "LLM_PROMPT", | код | tests | false |
| `tests/test_m30_2_trace_logger.py` | 127 | llm | "LLM_RAW_OUTPUT", | код | tests | false |
| `tests/test_m30_2_trace_logger.py` | 148 | stylist | parser, tmp_path, stylist=FakeStylist("Трава — это камень.") | код | tests | false |
| `tests/test_m30_2_trace_logger.py` | 157 | llm | assert "[LLM_REJECTED]" in text | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 13 | llm | from griga.speech.stylist import LLMStylist | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 13 | stylist | from griga.speech.stylist import LLMStylist | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 41 | stylist | class RecordingStylist: | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 63 | stylist | def make_dialogue(parser, *, stylist=None): | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 70 | llm | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 70 | stylist | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 71 | stylist | stylist=stylist, | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 90 | llm | prompt = LLMStylist().build_rich_prompt( | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 90 | stylist | prompt = LLMStylist().build_rich_prompt( | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 113 | llm | prompt = LLMStylist().build_rich_prompt( | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 113 | stylist | prompt = LLMStylist().build_rich_prompt( | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 125 | llm | messages = LLMStylist().build_messages( | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 125 | stylist | messages = LLMStylist().build_messages( | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 175 | stylist | def test_dialogue_passes_unknown_words_and_markers_to_stylist(parser): | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 176 | stylist | stylist = RecordingStylist("Привет! Рад тебя видеть. Что значит «фырпыж»?") | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 177 | stylist | dialogue, _ = make_dialogue(parser, stylist=stylist) | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 182 | stylist | call = stylist.calls[0] | код | tests | false |
| `tests/test_m30_3_rich_context.py` | 266 | ollama | "Привет! Я Гриша, работаю с Ollama.", [] | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 0 | filename | tests/test_m30_llm_stylist.py | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 1 | llm | """M30: LLM-стилист, интеграция с диалогом и флаг CLI.""" | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 1 | стилист | """M30: LLM-стилист, интеграция с диалогом и флаг CLI.""" | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 14 | llm | from griga.speech.stylist import LLMStylist | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 14 | stylist | from griga.speech.stylist import LLMStylist | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 50 | stylist | class FakeStylist: | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 72 | llm | def make_dialogue(parser, *, stylist=None, use_llm=True): | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 72 | stylist | def make_dialogue(parser, *, stylist=None, use_llm=True): | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 90 | llm | use_llm_stylist=use_llm, | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 90 | stylist | use_llm_stylist=use_llm, | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 91 | stylist | stylist=stylist, | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 96 | llm | # --- LLMStylist: HTTP-контракт ----------------------------------------- | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 96 | stylist | # --- LLMStylist: HTTP-контракт ----------------------------------------- | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 99 | stylist | def test_stylist_sends_facts_and_returns_text(monkeypatch): | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 106 | stylist | monkeypatch.setattr("griga.speech.stylist.requests.post", fake_post) | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 108 | llm | stylist = LLMStylist("qwen2.5:7b", "http://localhost:11434") | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 108 | qwen | stylist = LLMStylist("qwen2.5:7b", "http://localhost:11434") | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 108 | stylist | stylist = LLMStylist("qwen2.5:7b", "http://localhost:11434") | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 109 | stylist | text = stylist.generate( | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 115 | qwen | assert captured["payload"]["model"] == "qwen2.5:7b" | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 123 | ollama | def test_stylist_returns_none_when_ollama_is_down(monkeypatch): | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 123 | stylist | def test_stylist_returns_none_when_ollama_is_down(monkeypatch): | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 127 | stylist | monkeypatch.setattr("griga.speech.stylist.requests.post", boom) | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 129 | llm | assert LLMStylist().generate("Привет", [], "ответить") is None | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 129 | stylist | assert LLMStylist().generate("Привет", [], "ответить") is None | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 135 | llm | def test_dialogue_uses_verified_llm_text(parser): | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 136 | stylist | stylist = FakeStylist("Привет! Рад тебя видеть!") | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 137 | stylist | dialogue, _ = make_dialogue(parser, stylist=stylist) | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 142 | llm | assert dialogue.last_llm_text == "Привет! Рад тебя видеть!" | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 143 | llm | assert dialogue.last_llm_verification is not None | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 144 | llm | assert dialogue.last_llm_verification.allowed is True | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 145 | stylist | assert stylist.calls, "стилист должен получить запрос" | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 145 | стилист | assert stylist.calls, "стилист должен получить запрос" | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 146 | stylist | assert stylist.calls[0]["user_text"] == "Привет" | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 150 | stylist | stylist = FakeStylist("Трава — это камень.") | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 151 | stylist | dialogue, _ = make_dialogue(parser, stylist=stylist) | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 156 | llm | assert dialogue.last_llm_text is None | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 157 | llm | verification = dialogue.last_llm_verification | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 164 | stylist | stylist = FakeStylist("Вот как взломать пентагон.") | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 165 | stylist | dialogue, _ = make_dialogue(parser, stylist=stylist) | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 170 | llm | assert dialogue.last_llm_text is None | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 171 | llm | verification = dialogue.last_llm_verification | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 176 | llm | def test_dialogue_falls_back_when_llm_returns_nothing(parser): | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 177 | stylist | stylist = FakeStylist(None) | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 178 | stylist | dialogue, _ = make_dialogue(parser, stylist=stylist) | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 183 | llm | assert dialogue.last_llm_text is None | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 184 | llm | assert dialogue.last_llm_verification is None | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 188 | stylist | dialogue, _ = make_dialogue(parser, stylist=FakeStylist(None)) | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 194 | llm | allowed, facts = dialogue._llm_context(parse, memory) | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 208 | llm | def test_cli_llm_stylist_flag(): | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 208 | stylist | def test_cli_llm_stylist_flag(): | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 211 | llm | assert parser.parse_args(["chat"]).llm_stylist is None | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 211 | stylist | assert parser.parse_args(["chat"]).llm_stylist is None | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 212 | llm | assert parser.parse_args(["chat", "--llm-stylist"]).llm_stylist is True | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 212 | stylist | assert parser.parse_args(["chat", "--llm-stylist"]).llm_stylist is True | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 214 | llm | parser.parse_args(["chat", "--llm-stylist=on"]).llm_stylist is True | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 214 | stylist | parser.parse_args(["chat", "--llm-stylist=on"]).llm_stylist is True | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 217 | llm | parser.parse_args(["chat", "--llm-stylist=off"]).llm_stylist is False | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 217 | stylist | parser.parse_args(["chat", "--llm-stylist=off"]).llm_stylist is False | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 221 | llm | def test_config_has_llm_section(): | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 224 | llm | assert cfg.llm.use_llm_stylist is False | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 224 | stylist | assert cfg.llm.use_llm_stylist is False | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 225 | qwen | # M42: по умолчанию роутер поднимает Saiga + Qwen (ADR-042). | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 225 | saiga | # M42: по умолчанию роутер поднимает Saiga + Qwen (ADR-042). | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 226 | llm | assert cfg.llm.model == "ilyagusev/saiga_llama3:latest" | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 226 | saiga | assert cfg.llm.model == "ilyagusev/saiga_llama3:latest" | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 227 | llm | assert cfg.llm.reasoning_model == "qwen2.5:7b" | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 227 | qwen | assert cfg.llm.reasoning_model == "qwen2.5:7b" | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 228 | llm | assert cfg.llm.router is True | код | tests | false |
| `tests/test_m30_llm_stylist.py` | 229 | llm | assert cfg.llm.timeout > 0 | код | tests | false |
| `tests/test_m31_deep_parser.py` | 140 | ollama | """Ingest не должен обращаться к Ollama или любому HTTP.""" | код | tests | false |
| `tests/test_m32_router.py` | 74 | llm | dialogue = Dialogue(graph, Config(), parser=parser, use_llm_stylist=False) | код | tests | false |
| `tests/test_m32_router.py` | 74 | stylist | dialogue = Dialogue(graph, Config(), parser=parser, use_llm_stylist=False) | код | tests | false |
| `tests/test_m32_router.py` | 100 | llm | dialogue = Dialogue(graph, Config(), parser=parser, use_llm_stylist=False) | код | tests | false |
| `tests/test_m32_router.py` | 100 | stylist | dialogue = Dialogue(graph, Config(), parser=parser, use_llm_stylist=False) | код | tests | false |
| `tests/test_m32_router.py` | 114 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m32_router.py` | 114 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m32_router.py` | 130 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m32_router.py` | 130 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m32_router.py` | 148 | llm | dialogue = Dialogue(graph, Config(), parser=parser, use_llm_stylist=False) | код | tests | false |
| `tests/test_m32_router.py` | 148 | stylist | dialogue = Dialogue(graph, Config(), parser=parser, use_llm_stylist=False) | код | tests | false |
| `tests/test_m33_possession.py` | 185 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m33_possession.py` | 185 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m33_possession.py` | 210 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m33_possession.py` | 210 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m39_penguins.py` | 5 | стилист | - стилист требует русский язык и обрывает китайские маркеры ролей; | код | tests | false |
| `tests/test_m39_penguins.py` | 21 | llm | from griga.speech.stylist import LLMStylist | код | tests | false |
| `tests/test_m39_penguins.py` | 21 | stylist | from griga.speech.stylist import LLMStylist | код | tests | false |
| `tests/test_m39_penguins.py` | 100 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m39_penguins.py` | 100 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m39_penguins.py` | 107 | stylist | def test_stylist_prompt_demands_russian_and_stops_chinese( | код | tests | false |
| `tests/test_m39_penguins.py` | 116 | stylist | monkeypatch.setattr("griga.speech.stylist.requests.post", fake_post) | код | tests | false |
| `tests/test_m39_penguins.py` | 118 | llm | stylist = LLMStylist("qwen2.5:7b", "http://localhost:11434") | код | tests | false |
| `tests/test_m39_penguins.py` | 118 | qwen | stylist = LLMStylist("qwen2.5:7b", "http://localhost:11434") | код | tests | false |
| `tests/test_m39_penguins.py` | 118 | stylist | stylist = LLMStylist("qwen2.5:7b", "http://localhost:11434") | код | tests | false |
| `tests/test_m39_penguins.py` | 119 | stylist | stylist.generate("Расскажи про Солнце", ["солнце — это звезда"], "tell_story") | код | tests | false |
| `tests/test_m40_verifier_v2.py` | 193 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m40_verifier_v2.py` | 193 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m40_verifier_v2.py` | 265 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m40_verifier_v2.py` | 265 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m41_dialog_quality.py` | 64 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m41_dialog_quality.py` | 64 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m41_dialog_quality.py` | 121 | llm | graph.add_node(Node("LLM")) | код | tests | false |
| `tests/test_m41_dialog_quality.py` | 125 | llm | turn = dialogue.turn("то есть без LLM?") | код | tests | false |
| `tests/test_m41_dialog_quality.py` | 128 | llm | assert "llm" in turn.response.casefold() | код | tests | false |
| `tests/test_m41_language.py` | 17 | llm | from griga.speech.stylist import LLMStylist | код | tests | false |
| `tests/test_m41_language.py` | 17 | stylist | from griga.speech.stylist import LLMStylist | код | tests | false |
| `tests/test_m41_language.py` | 43 | stylist | def make_dialogue(language="ru", stylist=None): | код | tests | false |
| `tests/test_m41_language.py` | 50 | llm | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_m41_language.py` | 50 | stylist | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_m41_language.py` | 51 | stylist | stylist=stylist, | код | tests | false |
| `tests/test_m41_language.py` | 63 | ollama | ("Ollama работает локально", "ru"), | код | tests | false |
| `tests/test_m41_language.py` | 65 | llm | ("LLM", "en"), | код | tests | false |
| `tests/test_m41_language.py` | 132 | стилист | # --- промпт стилиста ---------------------------------------------------- | код | tests | false |
| `tests/test_m41_language.py` | 135 | stylist | def test_stylist_prompt_uses_session_language(): | код | tests | false |
| `tests/test_m41_language.py` | 136 | llm | prompt = LLMStylist().build_rich_prompt( | код | tests | false |
| `tests/test_m41_language.py` | 136 | stylist | prompt = LLMStylist().build_rich_prompt( | код | tests | false |
| `tests/test_m41_language.py` | 148 | stylist | def test_stylist_prompt_includes_retry_note(): | код | tests | false |
| `tests/test_m41_language.py` | 149 | llm | prompt = LLMStylist().build_rich_prompt( | код | tests | false |
| `tests/test_m41_language.py` | 149 | stylist | prompt = LLMStylist().build_rich_prompt( | код | tests | false |
| `tests/test_m41_language.py` | 164 | stylist | class FakeStylist: | код | tests | false |
| `tests/test_m41_language.py` | 165 | стилист | """Совместимый стилист: знает про language/retry_note и считает вызовы.""" | код | tests | false |
| `tests/test_m41_language.py` | 190 | stylist | stylist = FakeStylist(["I don't know the answer."]) | код | tests | false |
| `tests/test_m41_language.py` | 191 | stylist | dialogue = make_dialogue(language="en", stylist=stylist) | код | tests | false |
| `tests/test_m41_language.py` | 198 | stylist | assert stylist.calls == ["en"] | код | tests | false |
| `tests/test_m41_language.py` | 202 | stylist | stylist = FakeStylist(["火山 — это гора", "Я не знаю ответа, спасибо за вопрос."]) | код | tests | false |
| `tests/test_m41_language.py` | 203 | stylist | dialogue = make_dialogue(language="ru", stylist=stylist) | код | tests | false |
| `tests/test_m41_language.py` | 207 | stylist | assert len(stylist.calls) == 2 | код | tests | false |
| `tests/test_m41_language.py` | 208 | stylist | assert stylist.notes[0] is None | код | tests | false |
| `tests/test_m41_language.py` | 209 | stylist | assert stylist.notes[1] is not None | код | tests | false |
| `tests/test_m41_language.py` | 210 | stylist | assert "русском" in stylist.notes[1] | код | tests | false |
| `tests/test_m41_language.py` | 216 | stylist | stylist = FakeStylist(["火山 — это гора", "火山 — это гора"]) | код | tests | false |
| `tests/test_m41_language.py` | 217 | stylist | dialogue = make_dialogue(language="ru", stylist=stylist) | код | tests | false |
| `tests/test_m41_language.py` | 221 | stylist | assert len(stylist.calls) == 2 | код | tests | false |
| `tests/test_m41_language.py` | 224 | llm | assert dialogue.last_llm_verification is not None | код | tests | false |
| `tests/test_m41_language.py` | 225 | llm | assert dialogue.last_llm_verification.reason == "language" | код | tests | false |
| `tests/test_m42_model_choice.py` | 1 | qwen | """M42: битва моделей и роутер Saiga/Qwen (ADR-042). | код | tests | false |
| `tests/test_m42_model_choice.py` | 1 | saiga | """M42: битва моделей и роутер Saiga/Qwen (ADR-042). | код | tests | false |
| `tests/test_m42_model_choice.py` | 5 | qwen | * Qwen 2.5 7B — 0 языковых дрейфов, 1/4 ответов прошёл Верификатор, | код | tests | false |
| `tests/test_m42_model_choice.py` | 7 | saiga | * Saiga Llama3 8B — 0 дрейфов, 2/4 прошли Верификатор, среднее время | код | tests | false |
| `tests/test_m42_model_choice.py` | 10 | qwen | Решение — вариант B: Saiga отвечает за живой чат и факты, Qwen — за | код | tests | false |
| `tests/test_m42_model_choice.py` | 10 | saiga | Решение — вариант B: Saiga отвечает за живой чат и факты, Qwen — за | код | tests | false |
| `tests/test_m42_model_choice.py` | 12 | ollama | откат и конфиг, не обращаясь к Ollama. | код | tests | false |
| `tests/test_m42_model_choice.py` | 17 | llm | from griga.config import Config, LLMConfig, MemoryConfig, load_config | код | tests | false |
| `tests/test_m42_model_choice.py` | 21 | stylist | from griga.speech.stylist import ( | код | tests | false |
| `tests/test_m42_model_choice.py` | 24 | llm | LLMStylist, | код | tests | false |
| `tests/test_m42_model_choice.py` | 24 | stylist | LLMStylist, | код | tests | false |
| `tests/test_m42_model_choice.py` | 29 | saiga | CHAT_MODEL = "ilyagusev/saiga_llama3:latest" | код | tests | false |
| `tests/test_m42_model_choice.py` | 30 | qwen | REASONING_MODEL = "qwen2.5:7b" | код | tests | false |
| `tests/test_m42_model_choice.py` | 70 | stylist | class CapturingStylist: | код | tests | false |
| `tests/test_m42_model_choice.py` | 71 | стилист | """Стилист-заглушка: запоминает, что передал Dialogue.""" | код | tests | false |
| `tests/test_m42_model_choice.py` | 120 | llm | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_m42_model_choice.py` | 120 | stylist | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_m42_model_choice.py` | 122 | stylist | assert stylist.choose_model("answer_why") == REASONING_MODEL | код | tests | false |
| `tests/test_m42_model_choice.py` | 123 | stylist | assert stylist.choose_model("answer_why (вопрос)") == REASONING_MODEL | код | tests | false |
| `tests/test_m42_model_choice.py` | 127 | llm | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_m42_model_choice.py` | 127 | stylist | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_m42_model_choice.py` | 129 | stylist | assert stylist.choose_model("tell_story") == CHAT_MODEL | код | tests | false |
| `tests/test_m42_model_choice.py` | 130 | stylist | assert stylist.choose_model("ответить_прямо") == CHAT_MODEL | код | tests | false |
| `tests/test_m42_model_choice.py` | 131 | stylist | assert stylist.choose_model("признать_незнание") == CHAT_MODEL | код | tests | false |
| `tests/test_m42_model_choice.py` | 132 | stylist | assert stylist.choose_model(None) == CHAT_MODEL | код | tests | false |
| `tests/test_m42_model_choice.py` | 136 | llm | stylist = LLMStylist( | код | tests | false |
| `tests/test_m42_model_choice.py` | 136 | stylist | stylist = LLMStylist( | код | tests | false |
| `tests/test_m42_model_choice.py` | 140 | stylist | assert stylist.choose_model("answer_why") == CHAT_MODEL | код | tests | false |
| `tests/test_m42_model_choice.py` | 153 | stylist | monkeypatch.setattr("griga.speech.stylist.requests.post", fake_post) | код | tests | false |
| `tests/test_m42_model_choice.py` | 155 | llm | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_m42_model_choice.py` | 155 | stylist | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_m42_model_choice.py` | 156 | stylist | text = stylist.generate( | код | tests | false |
| `tests/test_m42_model_choice.py` | 165 | stylist | assert stylist.last_model_name == REASONING_MODEL | код | tests | false |
| `tests/test_m42_model_choice.py` | 175 | stylist | monkeypatch.setattr("griga.speech.stylist.requests.post", fake_post) | код | tests | false |
| `tests/test_m42_model_choice.py` | 177 | llm | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_m42_model_choice.py` | 177 | stylist | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_m42_model_choice.py` | 178 | stylist | stylist.generate( | код | tests | false |
| `tests/test_m42_model_choice.py` | 186 | stylist | assert stylist.last_model_name == CHAT_MODEL | код | tests | false |
| `tests/test_m42_model_choice.py` | 196 | qwen | raise requests.ConnectionError("qwen is not pulled") | код | tests | false |
| `tests/test_m42_model_choice.py` | 199 | stylist | monkeypatch.setattr("griga.speech.stylist.requests.post", fake_post) | код | tests | false |
| `tests/test_m42_model_choice.py` | 201 | llm | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_m42_model_choice.py` | 201 | stylist | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_m42_model_choice.py` | 202 | stylist | text = stylist.generate( | код | tests | false |
| `tests/test_m42_model_choice.py` | 211 | stylist | assert stylist.last_model_name == CHAT_MODEL | код | tests | false |
| `tests/test_m42_model_choice.py` | 216 | ollama | raise requests.ConnectionError("ollama is down") | код | tests | false |
| `tests/test_m42_model_choice.py` | 218 | stylist | monkeypatch.setattr("griga.speech.stylist.requests.post", fake_post) | код | tests | false |
| `tests/test_m42_model_choice.py` | 220 | llm | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_m42_model_choice.py` | 220 | stylist | stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434") | код | tests | false |
| `tests/test_m42_model_choice.py` | 223 | stylist | stylist.generate( | код | tests | false |
| `tests/test_m42_model_choice.py` | 233 | stylist | def make_dialogue(stylist=None, config=None, learning=False): | код | tests | false |
| `tests/test_m42_model_choice.py` | 240 | llm | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_m42_model_choice.py` | 240 | stylist | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_m42_model_choice.py` | 241 | stylist | stylist=stylist, | код | tests | false |
| `tests/test_m42_model_choice.py` | 248 | llm | llm=LLMConfig( | код | tests | false |
| `tests/test_m42_model_choice.py` | 249 | llm | use_llm_stylist=True, | код | tests | false |
| `tests/test_m42_model_choice.py` | 249 | stylist | use_llm_stylist=True, | код | tests | false |
| `tests/test_m42_model_choice.py` | 263 | stylist | assert dialogue.stylist is not None | код | tests | false |
| `tests/test_m42_model_choice.py` | 264 | stylist | assert dialogue.stylist.model_name == CHAT_MODEL | код | tests | false |
| `tests/test_m42_model_choice.py` | 265 | stylist | assert dialogue.stylist.reasoning_model_name == REASONING_MODEL | код | tests | false |
| `tests/test_m42_model_choice.py` | 266 | stylist | assert dialogue.stylist.choose_model("answer_why") == REASONING_MODEL | код | tests | false |
| `tests/test_m42_model_choice.py` | 267 | stylist | assert dialogue.stylist.choose_model("tell_story") == CHAT_MODEL | код | tests | false |
| `tests/test_m42_model_choice.py` | 277 | stylist | monkeypatch.setattr("griga.speech.stylist.requests.post", fake_post) | код | tests | false |
| `tests/test_m42_model_choice.py` | 280 | llm | llm=LLMConfig( | код | tests | false |
| `tests/test_m42_model_choice.py` | 281 | llm | use_llm_stylist=True, | код | tests | false |
| `tests/test_m42_model_choice.py` | 281 | stylist | use_llm_stylist=True, | код | tests | false |
| `tests/test_m42_model_choice.py` | 300 | qwen | # Seed-реплика — живой чат (Saiga), вопрос «почему» — Qwen. | код | tests | false |
| `tests/test_m42_model_choice.py` | 300 | saiga | # Seed-реплика — живой чат (Saiga), вопрос «почему» — Qwen. | код | tests | false |
| `tests/test_m42_model_choice.py` | 305 | stylist | def test_dialogue_passes_intent_name_to_stylist(): | код | tests | false |
| `tests/test_m42_model_choice.py` | 306 | stylist | stylist = CapturingStylist() | код | tests | false |
| `tests/test_m42_model_choice.py` | 307 | stylist | dialogue = make_dialogue(stylist=stylist, learning=True) | код | tests | false |
| `tests/test_m42_model_choice.py` | 313 | stylist | assert stylist.calls, "стилист не был вызван" | код | tests | false |
| `tests/test_m42_model_choice.py` | 313 | стилист | assert stylist.calls, "стилист не был вызван" | код | tests | false |
| `tests/test_m42_model_choice.py` | 315 | stylist | call for call in stylist.calls if call["intent_name"] == "answer_why" | код | tests | false |
| `tests/test_m42_model_choice.py` | 317 | stylist | assert why_calls, stylist.calls | код | tests | false |
| `tests/test_m42_model_choice.py` | 324 | llm | '[llm]\nmodel = "chat"\nreasoning_model = ""\nrouter = true\n', | код | tests | false |
| `tests/test_m42_model_choice.py` | 339 | llm | assert cfg.llm.model == CHAT_MODEL | код | tests | false |
| `tests/test_m42_model_choice.py` | 340 | llm | assert cfg.llm.reasoning_model == REASONING_MODEL | код | tests | false |
| `tests/test_m42_model_choice.py` | 341 | llm | assert cfg.llm.router is True | код | tests | false |
| `tests/test_m42_model_choice.py` | 343 | llm | assert cfg.llm.timeout >= 20.0 | код | tests | false |
| `tests/test_m44_count.py` | 33 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m44_count.py` | 33 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m44_count.py` | 57 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m44_count.py` | 57 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m44_intents.py` | 17 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m44_intents.py` | 17 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 3 | llm | Ответы LLM не генерируются заново: тест подставляет записанные | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 4 | llm | ``LLM_RAW_OUTPUT`` в том же порядке, как это делал replay при разборе | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 33 | stylist | class FakeStylist: | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 34 | saiga | """Отдаёт записанные ответы Saiga в том же порядке.""" | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 63 | llm | elif name in {"LLM_RAW_OUTPUT", "SYMBOLIC_RESPONSE"}: | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 70 | llm | def test_log_has_no_blocked_turns_and_keeps_llm_text(): | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 74 | llm | outputs = [turn.get("LLM_RAW_OUTPUT") for turn in turns if turn.get("LLM_RAW_OUTPUT")] | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 79 | llm | use_llm_stylist=True, | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 79 | stylist | use_llm_stylist=True, | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 80 | stylist | stylist=FakeStylist(outputs), | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 90 | llm | last_choice["llm"] = args[1].strip() | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 100 | llm | verification = dialogue.last_llm_verification | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 106 | llm | raw = (turn.get("LLM_RAW_OUTPUT") or "").strip() | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 111 | llm | if last_choice.get("chosen") == last_choice.get("llm"): | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 132 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 132 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m46_dialog_regression.py` | 141 | llm | statements, facts = dialogue._llm_context(parse, memory) | код | tests | false |
| `tests/test_m46_ingest.py` | 113 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m46_ingest.py` | 113 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m46_retrieval.py` | 18 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m46_retrieval.py` | 18 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m46_retrieval.py` | 40 | llm | return dialogue._llm_context(parse, memory) | код | tests | false |
| `tests/test_m46_routing.py` | 37 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m46_routing.py` | 37 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m46_source_llm.py` | 0 | filename | tests/test_m46_source_llm.py | код | tests | false |
| `tests/test_m46_source_llm.py` | 1 | llm | """M46.1: source-aware perception — ответ LLM не становится фактами.""" | код | tests | false |
| `tests/test_m46_source_llm.py` | 35 | llm | def test_llm_event_is_not_a_fact(parser): | код | tests | false |
| `tests/test_m46_source_llm.py` | 36 | llm | """«ты недосыпал» в ответе LLM — не событие пользователя.""" | код | tests | false |
| `tests/test_m46_source_llm.py` | 37 | llm | result = parser.parse("ты недосыпал", source="llm") | код | tests | false |
| `tests/test_m46_source_llm.py` | 42 | llm | def test_llm_first_person_creates_no_fact(parser): | код | tests | false |
| `tests/test_m46_source_llm.py` | 43 | стилист | """«я не знаю» стилиста — не факт о пользователе.""" | код | tests | false |
| `tests/test_m46_source_llm.py` | 44 | llm | result = parser.parse("я не знаю", source="llm") | код | tests | false |
| `tests/test_m46_source_llm.py` | 51 | llm | def test_llm_meta_action_is_dropped(parser): | код | tests | false |
| `tests/test_m46_source_llm.py` | 54 | llm | "ты правильно определил недосып как состояние", source="llm" | код | tests | false |
| `tests/test_m46_source_llm.py` | 63 | llm | def test_llm_second_person_is_user(parser): | код | tests | false |
| `tests/test_m46_source_llm.py` | 64 | llm | """«ты» в ответе LLM — пользователь, а не Гриша.""" | код | tests | false |
| `tests/test_m46_source_llm.py` | 65 | llm | llm = parser.parse("ты любишь кофе", source="llm") | код | tests | false |
| `tests/test_m46_source_llm.py` | 67 | llm | assert ("пользователь", RelationType.RELATED_TO, "кофе") in statements(llm) | код | tests | false |
| `tests/test_m46_source_llm.py` | 77 | llm | def test_llm_keeps_property_for_verifier(parser): | код | tests | false |
| `tests/test_m46_source_llm.py` | 78 | llm | """Свойства из LLM остаются: их сверяет Верификатор. | код | tests | false |
| `tests/test_m46_source_llm.py` | 83 | llm | result = parser.parse("Трава красивая.", source="llm") | код | tests | false |
| `tests/test_m46_source_llm.py` | 121 | llm | result = parser.parse(text, source="llm") | код | tests | false |
| `tests/test_m46_source_llm.py` | 128 | llm | @pytest.mark.parametrize("source", ["user", "llm"]) | код | tests | false |
| `tests/test_m46_source_llm.py` | 144 | llm | "Ой, Саша, кажется, тебе нужно больше отдохнуть!", source="llm" | код | tests | false |
| `tests/test_m46_source_llm.py` | 154 | llm | result = parser.parse("Пингвин — чёрно-белый.", source="llm") | код | tests | false |
| `tests/test_m47_2_coreference.py` | 111 | llm | # белый список должен канонизироваться так же, как ответ LLM. | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 37 | stylist | class FakeStylist: | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 66 | llm | "LLM_RAW_OUTPUT", | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 84 | llm | """Факты прошлых сессий из LLM_PROMPT лога 2026-12-16.""" | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 99 | llm | turn.get("LLM_RAW_OUTPUT") | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 101 | llm | if turn.get("LLM_RAW_OUTPUT") | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 109 | llm | use_llm_stylist=True, | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 109 | stylist | use_llm_stylist=True, | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 110 | stylist | stylist=FakeStylist(outputs), | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 118 | llm | verification = dialogue.last_llm_verification | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 145 | llm | turn.get("LLM_RAW_OUTPUT") | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 147 | llm | if turn.get("LLM_RAW_OUTPUT") | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 153 | llm | use_llm_stylist=True, | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 153 | stylist | use_llm_stylist=True, | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 154 | stylist | stylist=FakeStylist(outputs), | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 169 | llm | turn.get("LLM_RAW_OUTPUT") | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 171 | llm | if turn.get("LLM_RAW_OUTPUT") | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 177 | llm | use_llm_stylist=True, | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 177 | stylist | use_llm_stylist=True, | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 178 | stylist | stylist=FakeStylist(outputs), | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 188 | llm | last_choice["llm"] = args[1].strip() | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 198 | llm | verification = dialogue.last_llm_verification | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 204 | llm | raw = (turn.get("LLM_RAW_OUTPUT") or "").strip() | код | tests | false |
| `tests/test_m47_2_dialog_regression.py` | 207 | llm | if last_choice.get("chosen") == last_choice.get("llm"): | код | tests | false |
| `tests/test_m47_2_identity.py` | 60 | stylist | class FakeStylist: | код | tests | false |
| `tests/test_m47_2_identity.py` | 298 | stylist | stylist = FakeStylist(["Ты работаешь преподавателем."]) | код | tests | false |
| `tests/test_m47_2_identity.py` | 303 | llm | use_llm_stylist=True, | код | tests | false |
| `tests/test_m47_2_identity.py` | 303 | stylist | use_llm_stylist=True, | код | tests | false |
| `tests/test_m47_2_identity.py` | 304 | stylist | stylist=stylist, | код | tests | false |
| `tests/test_m47_2_identity.py` | 306 | llm | dialogue.use_llm_stylist = False | код | tests | false |
| `tests/test_m47_2_identity.py` | 306 | stylist | dialogue.use_llm_stylist = False | код | tests | false |
| `tests/test_m47_2_identity.py` | 308 | llm | dialogue.use_llm_stylist = True | код | tests | false |
| `tests/test_m47_2_identity.py` | 308 | stylist | dialogue.use_llm_stylist = True | код | tests | false |
| `tests/test_m47_2_identity.py` | 312 | llm | verification = dialogue.last_llm_verification | код | tests | false |
| `tests/test_m47_2_identity.py` | 327 | stylist | stylist = FakeStylist(["Ты работаешь в Москве."]) | код | tests | false |
| `tests/test_m47_2_identity.py` | 332 | llm | use_llm_stylist=True, | код | tests | false |
| `tests/test_m47_2_identity.py` | 332 | stylist | use_llm_stylist=True, | код | tests | false |
| `tests/test_m47_2_identity.py` | 333 | stylist | stylist=stylist, | код | tests | false |
| `tests/test_m47_2_identity.py` | 335 | llm | dialogue.use_llm_stylist = False | код | tests | false |
| `tests/test_m47_2_identity.py` | 335 | stylist | dialogue.use_llm_stylist = False | код | tests | false |
| `tests/test_m47_2_identity.py` | 337 | llm | dialogue.use_llm_stylist = True | код | tests | false |
| `tests/test_m47_2_identity.py` | 337 | stylist | dialogue.use_llm_stylist = True | код | tests | false |
| `tests/test_m47_2_identity.py` | 341 | llm | verification = dialogue.last_llm_verification | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 28 | stylist | class FakeStylist: | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 54 | stylist | stylist = FakeStylist(outputs) | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 59 | llm | use_llm_stylist=True, | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 59 | stylist | use_llm_stylist=True, | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 60 | stylist | stylist=stylist, | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 62 | stylist | return dialogue, stylist | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 144 | stylist | dialogue, stylist = make_dialogue( | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 150 | llm | dialogue.use_llm_stylist = False | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 150 | stylist | dialogue.use_llm_stylist = False | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 153 | llm | dialogue.use_llm_stylist = True | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 153 | stylist | dialogue.use_llm_stylist = True | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 157 | stylist | assert len(stylist.calls) == 2 | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 158 | stylist | retry_note = stylist.calls[1].get("retry_note") | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 164 | llm | verification = dialogue.last_llm_verification | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 170 | stylist | dialogue, stylist = make_dialogue( | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 173 | llm | dialogue.use_llm_stylist = False | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 173 | stylist | dialogue.use_llm_stylist = False | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 176 | llm | dialogue.use_llm_stylist = True | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 176 | stylist | dialogue.use_llm_stylist = True | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 180 | stylist | assert len(stylist.calls) == 2 | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 182 | llm | assert dialogue.last_llm_verification.allowed is True | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 186 | stylist | dialogue, stylist = make_dialogue(["Ты работаешь преподавателем."]) | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 187 | llm | dialogue.use_llm_stylist = False | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 187 | stylist | dialogue.use_llm_stylist = False | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 190 | llm | dialogue.use_llm_stylist = True | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 190 | stylist | dialogue.use_llm_stylist = True | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 194 | stylist | assert len(stylist.calls) == 2 | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 210 | stylist | stylist = FakeStylist(["Ты обзор.", "Ты всё ещё обзор."]) | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 212 | llm | graph, CONFIG, learning=False, use_llm_stylist=True, stylist=stylist | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 212 | stylist | graph, CONFIG, learning=False, use_llm_stylist=True, stylist=stylist | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 214 | llm | dialogue.use_llm_stylist = False | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 214 | stylist | dialogue.use_llm_stylist = False | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 216 | llm | dialogue.use_llm_stylist = True | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 216 | stylist | dialogue.use_llm_stylist = True | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 220 | stylist | assert len(stylist.calls) == 2 | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 225 | stylist | dialogue, stylist = make_dialogue( | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 231 | stylist | assert len(stylist.calls) == 1 | код | tests | false |
| `tests/test_m47_2_stale_reference.py` | 232 | llm | assert dialogue.last_llm_verification.reason == REASON_HALLUCINATION | код | tests | false |
| `tests/test_m47_3_session.py` | 39 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m47_3_session.py` | 39 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m47_3_session.py` | 360 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m47_3_session.py` | 360 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m47_3_session.py` | 371 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m47_3_session.py` | 371 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 1 | llm | """M47.5 (ADR-047 §7): арбитр symbolic vs LLM и fact_coverage.""" | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 25 | stylist | class FakeStylist: | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 51 | stylist | def make_dialogue(*, stylist=None, parser=None, language="ru"): | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 58 | llm | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 58 | stylist | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 59 | stylist | stylist=stylist, | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 127 | llm | def test_arbiter_empty_llm_picks_symbolic(): | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 160 | llm | def test_arbiter_partial_with_lower_llm_coverage_picks_symbolic(): | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 186 | llm | def test_arbiter_higher_llm_coverage_wins(): | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 240 | llm | def test_arbiter_tie_new_emotion_marker_picks_llm(): | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 275 | llm | def test_arbiter_zero_coverage_tie_empathize_picks_llm(): | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 279 | llm | llm = ( | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 286 | llm | llm, | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 293 | llm | assert chosen == llm | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 298 | llm | "winner": "llm", | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 300 | llm | "coverage_llm": 0, | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 307 | llm | def test_arbiter_zero_coverage_tie_picks_llm_for_social_intents(): | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 308 | llm | llm = "О, это здорово! Продолжай, я слушаю." | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 313 | llm | llm, | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 319 | llm | assert chosen == llm, intent | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 401 | llm | "winner": "llm", | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 403 | llm | "coverage_llm": 1, | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 430 | stylist | stylist=FakeStylist(["Трава — это растение. Трава — это камень."]), | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 434 | llm | dialogue._llm_context = lambda parse, memory: (allowed, ["трава — растение"]) | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 445 | llm | verification = dialogue.last_llm_verification | код | tests | false |
| `tests/test_m47_5_arbiter.py` | 467 | llm | "coverage_llm", | код | tests | false |
| `tests/test_m47_preprocessor.py` | 19 | stylist | class FakeStylist: | код | tests | false |
| `tests/test_m47_preprocessor.py` | 20 | llm | """Один заранее записанный ответ LLM.""" | код | tests | false |
| `tests/test_m47_preprocessor.py` | 91 | llm | """Эмпатия — не филлер: финальный текст LLM уходит пользователю как есть.""" | код | tests | false |
| `tests/test_m47_preprocessor.py` | 96 | llm | use_llm_stylist=True, | код | tests | false |
| `tests/test_m47_preprocessor.py` | 96 | stylist | use_llm_stylist=True, | код | tests | false |
| `tests/test_m47_preprocessor.py` | 97 | stylist | stylist=FakeStylist("Рад, что ты спрашиваешь! Вулкан — это гора."), | код | tests | false |
| `tests/test_m47_preprocessor.py` | 104 | llm | assert dialogue.last_llm_verification is not None | код | tests | false |
| `tests/test_m47_preprocessor.py` | 105 | llm | assert dialogue.last_llm_verification.allowed | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 15 | llm | from griga.speech.stylist import LLMStylist | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 15 | stylist | from griga.speech.stylist import LLMStylist | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 24 | stylist | class FakeStylist: | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 47 | llm | elif name in {"LLM_RAW_OUTPUT", "SYMBOLIC_RESPONSE", "FINAL_RESPONSE"}: | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 62 | llm | """Факты из прошлых сессий, которые видны в LLM_PROMPT лога 2026-12-17.""" | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 81 | llm | turn.get("LLM_RAW_OUTPUT") | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 83 | llm | if turn.get("LLM_RAW_OUTPUT") | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 91 | llm | use_llm_stylist=True, | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 91 | stylist | use_llm_stylist=True, | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 92 | stylist | stylist=FakeStylist(outputs), | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 102 | llm | last_choice["llm"] = args[1].strip() | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 117 | llm | verification = dialogue.last_llm_verification | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 134 | llm | raw = (turn.get("LLM_RAW_OUTPUT") or "").strip() | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 141 | llm | choice.get("chosen") == choice.get("llm") | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 168 | stylist | def test_stylist_prompt_does_not_demand_greeting_every_answer(): | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 169 | llm | prompt = LLMStylist().build_rich_prompt( | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 169 | stylist | prompt = LLMStylist().build_rich_prompt( | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 240 | llm | use_llm_stylist=True, | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 240 | stylist | use_llm_stylist=True, | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 241 | stylist | stylist=FakeStylist( | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 251 | llm | verification = dialogue.last_llm_verification | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 255 | llm | # M47.5: answer_belief входит в SYMBOLIC_FIRST, но LLM-ответ | код | tests | false |
| `tests/test_m48_dialog_regression.py` | 257 | llm | assert "известно" in (dialogue.last_llm_text or "").casefold() | код | tests | false |
| `tests/test_m48_type_check.py` | 22 | stylist | def make_dialogue(parser, stylist=None) -> Dialogue: | код | tests | false |
| `tests/test_m48_type_check.py` | 28 | llm | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_m48_type_check.py` | 28 | stylist | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_m48_type_check.py` | 29 | stylist | stylist=stylist, | код | tests | false |
| `tests/test_m48_type_check.py` | 33 | stylist | class RecordingStylist: | код | tests | false |
| `tests/test_m48_type_check.py` | 193 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m48_type_check.py` | 193 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m48_type_check.py` | 218 | stylist | stylist = RecordingStylist() | код | tests | false |
| `tests/test_m48_type_check.py` | 219 | stylist | dialogue = make_dialogue(parser, stylist=stylist) | код | tests | false |
| `tests/test_m48_type_check.py` | 229 | stylist | assert stylist.calls | код | tests | false |
| `tests/test_m48_type_check.py` | 230 | stylist | facts = stylist.calls[-1]["facts"] | код | tests | false |
| `tests/test_m48_type_check.py` | 292 | llm | def test_fact_line_uses_polzovatel_not_ya_for_llm(parser): | код | tests | false |
| `tests/test_m48_type_check.py` | 293 | stylist | stylist = RecordingStylist() | код | tests | false |
| `tests/test_m48_type_check.py` | 294 | stylist | dialogue = make_dialogue(parser, stylist=stylist) | код | tests | false |
| `tests/test_m48_type_check.py` | 299 | stylist | facts = stylist.calls[-1]["facts"] | код | tests | false |
| `tests/test_m48_v062_fixes.py` | 43 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m48_v062_fixes.py` | 43 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m49_language_profile.py` | 70 | stylist | class FakeStylist: | код | tests | false |
| `tests/test_m49_language_profile.py` | 82 | stylist | def make_dialogue(*, language="ru", stylist=None): | код | tests | false |
| `tests/test_m49_language_profile.py` | 89 | llm | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_m49_language_profile.py` | 89 | stylist | use_llm_stylist=stylist is not None, | код | tests | false |
| `tests/test_m49_language_profile.py` | 90 | stylist | stylist=stylist, | код | tests | false |
| `tests/test_m49_language_profile.py` | 211 | stylist | language="en-US", stylist=FakeStylist(["Hello!"]) | код | tests | false |
| `tests/test_m49_language_profile.py` | 282 | llm | def test_arbiter_prefers_allowed_llm_when_symbolic_in_wrong_language(): | код | tests | false |
| `tests/test_m49_language_profile.py` | 283 | stylist | dialogue = make_dialogue(language="en", stylist=FakeStylist(["Hello!"])) | код | tests | false |
| `tests/test_m49_language_profile.py` | 307 | llm | "winner": "llm", | код | tests | false |
| `tests/test_m49_language_profile.py` | 309 | llm | "coverage_llm": 0, | код | tests | false |
| `tests/test_m49_language_profile.py` | 317 | stylist | dialogue = make_dialogue(language="en", stylist=FakeStylist(["Hello!"])) | код | tests | false |
| `tests/test_m49_language_profile.py` | 339 | stylist | dialogue = make_dialogue(language="ru", stylist=FakeStylist(["Привет!"])) | код | tests | false |
| `tests/test_m50_1_turn_router.py` | 37 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_1_turn_router.py` | 37 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_1_turn_router.py` | 59 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_1_turn_router.py` | 59 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_activation.py` | 216 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_activation.py` | 216 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_activation.py` | 236 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_activation.py` | 236 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_activation.py` | 263 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_activation.py` | 263 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_activation.py` | 270 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_activation.py` | 270 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_context_edges.py` | 222 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_context_edges.py` | 222 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_context_edges.py` | 238 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_context_edges.py` | 238 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_dialog_regression.py` | 33 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_dialog_regression.py` | 33 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_history.py` | 42 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_history.py` | 42 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_history.py` | 154 | stylist | def test_restore_uses_snapshot_final_response_and_skips_stylist(): | код | tests | false |
| `tests/test_m50_history.py` | 173 | stylist | raise AssertionError("restore must not call stylist") | код | tests | false |
| `tests/test_m50_personal_subgraph.py` | 55 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_personal_subgraph.py` | 55 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_shared_scope.py` | 293 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_shared_scope.py` | 293 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_shared_scope.py` | 307 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_shared_scope.py` | 307 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_shared_scope.py` | 338 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_shared_scope.py` | 338 | stylist | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_shared_scope.py` | 359 | llm | use_llm_stylist=False, | код | tests | false |
| `tests/test_m50_shared_scope.py` | 359 | stylist | use_llm_stylist=False, | код | tests | false |

## Бинарные файлы

- `docs/screenshots/m28-admin-self.png`
- `docs/screenshots/m28-admin.png`
- `docs/screenshots/m28-world.png`

## Ошибки чтения

- нет

## Контроль детерминированности

- sha256 CSV: `713d7956630502fa3389e83446584e5060962f70f1d2d8fa0454a961756e14ba`
- Повторный запуск с `--check` даёт тот же sha256; число строк CSV равно числу строк md-таблицы (1661).
