# Подробное руководство Griga AGI

Практическое руководство по запуску и возможностям Griga AGI v0.3.0.
Архитектура — v0.1 (ADR-015), поверх неё реализованы вехи M11–M30:
эпизодическая память, причинность, self-model, рефлексия, мета-вопросы,
личность, обработка естественного языка, Верификатор и LLM-стилист.

**Статус:** v0.3.0 (07.12.2026). Гибрид: символическое ядро + локальная
LLM для оформления проверенных фактов.

## Документы

- [`VISION.md`](VISION.md) — что и зачем.
- [`ARCHITECTURE.md`](ARCHITECTURE.md) — как устроено.
- [`GLOSSARY.md`](GLOSSARY.md) — термины.
- [`adr/`](adr/README.md) — журнал архитектурных решений.
- [`CHANGELOG.md`](../CHANGELOG.md) — история релизов.

## Scope v0.1 (ADR-015)

- Один пользователь, локальный CLI.
- Только русский язык.
- PostgreSQL (строго).
- Общий граф + один личный подграф.
- Визуализатор активного графа (D3).
- Диалог и ответы на фактические вопросы из графа.
- Без веб-поиска, исполнения кода и самоизменения кода.

## Быстрый старт

```powershell
cd H:\GRISHA\griga-v01
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m griga --version
```

### PostgreSQL

```powershell
# 1. Создать базы. Если psql не в PATH — полный путь:
#    & "C:\Program Files\PostgreSQL\18\bin\psql.exe"
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -c "CREATE DATABASE griga_v01;"
& "C:\Program Files\PostgreSQL\18\bin\psql.exe" -U postgres -c "CREATE DATABASE griga_v01_test;"

# 2. Скопировать .env.example в .env и указать свой пароль
Copy-Item .env.example .env

# 3. Создать таблицы users / nodes / edges / graph_events
.\.venv\Scripts\python.exe -m scripts.init_db

# 4. Тесты (используют griga_v01_test и очищают её)
.\.venv\Scripts\python.exe -m pytest
```

Схема лежит в [`griga/storage/schema.sql`](../griga/storage/schema.sql).

### Активация (ADR-003)

```powershell
# Демо: волна от узла «Трава» по графу из PostgreSQL
.\.venv\Scripts\python.exe -m scripts.demo_spread
```

Параметры `D=0.85`, `T=0.1`, `max_depth=3`, `top_k=5` берутся из `config.toml`.
Формула передачи: `A * W * D / max(2, log(1 + степень))`, затем clamp до `1.0`.

### Восприятие (ADR-002)

```powershell
# Разбор текста: узлы, утверждения, маркеры (без записи в БД)
.\.venv\Scripts\python.exe -m scripts.demo_perception "Трава растёт на газоне."

# Разбор + запись фактов в PostgreSQL + волна активации
.\.venv\Scripts\python.exe -m scripts.demo_perception --write
```

Парсер использует локальный UDPipe (`data/models/*.udpipe`) и pymorphy2.
Модель не хранится в git: положи файл
`russian-syntagrus-ud-2.5-191206.udpipe` в `data/models/`. Если модели нет,
включается эвристический fallback на pymorphy2, и парсер продолжает работать.

### Диалог (ADR-004, ADR-009)

```powershell
# Интерактивный диалог поверх рабочей БД griga_v01
.\.venv\Scripts\python.exe -m griga chat

# Одна реплика без REPL
.\.venv\Scripts\python.exe -m griga chat --text "Что такое трава?"

# Демо-сценарий: в памяти процесса (по умолчанию) или в PostgreSQL (--db)
.\.venv\Scripts\python.exe -m scripts.demo_dialogue
.\.venv\Scripts\python.exe -m scripts.demo_dialogue --db
```

Один ход диалога:

1. `PerceptionParser` разбирает реплику на узлы, утверждения и маркеры;
2. `apply_parse` пишет в граф **только факты** — вопросы, отрицания и
   «наверное» не сохраняются;
3. `Spreader` считает рабочую память (top-K);
4. `Generator` выбирает намерение, подбирает конструкцию из
   `griga/speech/constructions.json` и проверяет ответ мониторингом
   (не более 3 попыток, затем честное «не знаю»).

Ответы строятся только из узлов и рёбер графа. Слоты конструкции
склоняются через pymorphy2; для вопросов «да/нет» есть отдельные
конструкции (`yes_*`), поэтому на «Трава зелёная?» звучит «Да, трава —
зелёная.». Банк конструкций — данные, а не код: его можно расширять без
изменения генератора.

### Чтение длинных текстов (M31)

```powershell
# Символьный Deep Parser: только UDPipe и pymorphy2, без LLM
.\.venv\Scripts\python.exe -m griga ingest --file wiki_sun.txt
```

`DeepParser` читает текст по предложениям, разбирает придаточные
(«специалист, который передаёт знания»), причинно-следственные связи
(«промок, потому что шёл дождь») и местоимения («Он был чёрным» → о
коте), а затем пишет факты в общий слой графа (`owner_id = None`).
Команда печатает число предложений, извлечённых фактов и новых рёбер.
Каждый факт хранит исходное предложение в `source_text`, а повторный
ingest того же файла не удваивает рёбра. Сетевые запросы к Ollama во
время ingest не выполняются.

### Обучение прямо в чате (M32)

Вставлять длинный текст можно и в обычный `griga chat` — команду
`ingest` для этого знать не нужно. `Dialogue.turn` сам выбирает режим
хода:

- **обучение** — текст без `?` в конце длиннее 200 символов или
  содержит больше трёх предложений (а также плотный абзац из трёх
  предложений длиннее 120 символов);
- **разговор** — короткая реплика и любой вопрос с `?` (даже длинный).

В режиме обучения работает `DeepParser`, а факты пишутся в общий слой
графа (`owner_id = None`), поэтому они сразу видны следующим вопросам.
Ответ шаблонный, без обращения к LLM:

```
Вы: Марс — это четвертая планета от Солнца. У него есть спутники
    Фобос и Деймос. Ученые исследуют Марс, потому что надеются найти
    жизнь.
Гриша: Я прочитал этот текст. Узнал 4 новых факта. Главная тема: Марс.

Вы: Что такое Марс?
Гриша: Марс относится к категории «планета».
```

`TurnResult.mode` содержит `"ingest"` или `"chat"`, а `TurnResult.intent`
в режиме обучения равен `"ingest"` — по ним удобно различать ходы в
скриптах и трассировке.

### Обучение (ADR-005)

```powershell
# Демо: повторение факта, подтверждение/опровержение, затухание
.\.venv\Scripts\python.exe -m scripts.demo_learning
```

- **Хебб** (`griga/learning/hebb.py`): после каждого хода рёбра между
  узлами рабочей памяти усиливаются по `Δw = η × x_A × x_B` (`η=0.05`).
  Новые рёбра не создаются — только существующие.
- **Коррекция** (`griga/learning/supervised.py`): `confirm()` и `deny()`
  меняют вес ребра на `supervised_delta=0.2`; вес зажат в `[0.05, 1.0]`.
- **Забывание** (`griga/learning/forgetting.py`): раз в
  `forgetting_every_turns` ходов все веса умножаются на
  `forgetting_factor=0.99` и не опускаются ниже `min_weight`.

`Dialogue` включает обучение по умолчанию; `Dialogue(..., learning=False)`
отключает его для тестов и отладки. Журнал изменений — `dialogue.learning_log`,
а каждый ход возвращает `TurnResult.learned` и `TurnResult.forgotten`.

### Визуализатор (ADR-015 §5)

```powershell
# Граф из PostgreSQL в браузере (откроется автоматически)
.\.venv\Scripts\python.exe -m griga visualize

# Другая стартовая активация, порт и без автозапуска браузера
.\.venv\Scripts\python.exe -m griga visualize --node "трава" --port 9000 --no-browser

# Демо на данных в памяти процесса
.\.venv\Scripts\python.exe -m scripts.demo_visualize --no-browser
```

Страница на D3.js (вендорная копия в `griga/visualization/static/vendor/`)
показывает узлы, рёбра и рабочую память:

- размер и яркость узла — активация, толщина ребра — вес;
- клик по узлу или поиск запускает волну `Spreader` и подсвечивает
  активный подграф;
- «Сбросить» очищает рабочую память, «Обновить» перечитывает граф.

Сервер — только стандартная библиотека Python (`http.server`), слушает
`127.0.0.1` и не требует интернета: D3 лежит локально.

### Память и пользователи (ADR-014)

```powershell
# Диалог от имени пользователя: личные факты уходят в его подграф
.\.venv\Scripts\python.exe -m griga chat --user "Алиса"

# Список пользователей
.\.venv\Scripts\python.exe -m griga users

# Демо изоляции: общий граф против личных подграфов
.\.venv\Scripts\python.exe -m scripts.demo_memory
```

Память делится на два слоя:

- **общий граф** — узлы и рёбра с `owner_id = NULL`, видны всем;
- **личный подграф** — `owner_id = <пользователь>`, виден только владельцу.

`UserDirectory.ensure(name)` создаёт запись в `users` и личный узел
`[пользователь <имя>]`. `KnowledgeGraph(storage, owner_id=...)` загружает
только общий слой плюс подграф указанного пользователя, поэтому чужие
факты не попадают даже в память процесса. `griga chat` и `griga visualize`
принимают `--user`; имя по умолчанию берётся из `GRIGA_USER_NAME`
(иначе «пользователь»).

### Валидация и аудит (ADR-008)

```powershell
# История изменений графа из PostgreSQL (по умолчанию 20 событий)
.\.venv\Scripts\python.exe -m griga history
.\.venv\Scripts\python.exe -m griga history --limit 50

# Демо: противоречащий факт и журнал событий (в памяти)
.\.venv\Scripts\python.exe -m scripts.demo_validation
```

Валидация защищает граф от «взрыва» и противоречий:

- парсер создаёт только базовые отношения (`это`, `часть`, `свойство`,
  `связано_с`) и глагольные связи; новых типов на лету не появляется;
- **функциональные** отношения (`is_a`, `part_of`) проверяются
  `GraphValidator`: если у концепта уже есть `is_a`, противоречащий факт
  не затирает старый, а пишется с `weight=0.15` и метаданными
  `validation=conflict`, `conflicts_with`, `conflict_reason`;
- Хебб по-прежнему меняет только веса существующих рёбер.

Каждая запись узла, ребра и изменение веса пишется в `graph_events`
(`entity_type`, `entity_id`, `action`, `before`, `after`, `source`).
`griga history` показывает журнал, а снимок для визуализатора и ответы
генератора читают уже проверенный граф.

### Safety shell (ADR-010)

```powershell
# Политика и пороги без подключения к БД
.\.venv\Scripts\python.exe -m griga safety

# Демо: классы действий, approval-gate, аномалии и audit-log
.\.venv\Scripts\python.exe -m scripts.demo_safety
```

Внешний слой проверяет действия снаружи и не даёт агенту подтверждать
самого себя:

- `safe` — чтение графа, активация, генерация ответа: разрешено;
- `guarded` — запись факта, обновление веса: разрешено и аудируется;
- `approval` — удаление, отправка сообщений: в CLI approver нет, поэтому
  запрещено;
- `forbidden` — код, веб-поиск, файлы, самоизменение: запрещено всегда.

После `max_forbidden_attempts=3` запрещённых попыток shell блокируется до
перезапуска. Пороги одного хода (`max_new_nodes_per_turn=40`,
`max_new_edges_per_turn=20`, `max_conflicts_per_turn=1`) живут в
`config.toml`; превышение попадает в `TurnResult.anomalies` и в audit-log
как `anomaly`. Каждое решение `enforce` пишется в `graph_events`
(`entity_type = "safety"`, `source = "safety_shell"`).

### Agent CLI (interfaces/)

```powershell
# Интерактивная оболочка в стиле агентских CLI
.\.venv\Scripts\python.exe -m griga.interfaces.agent

# С локальной LLM (Ollama) и Верификатором
.\.venv\Scripts\python.exe -m griga.interfaces.agent --llm-stylist=on

# Или ярлык «Griga CLI» на рабочем столе (см. interfaces/create-shortcuts.ps1)
```

Каждый запуск создаёт трассировку в `logs/session_<дата>_<время>.txt`
в корне репозитория (каталог в `.gitignore`). В файле — разбор реплики,
интент, промпт LLM, её сырой ответ и вердикт Верификатора. Путь к логу
печатается при старте.

Слэш-команды: `/help`, `/status`, `/history`, `/graph`, `/export`,
`/user`, `/verbose`, `/clear`, `/quit`. После каждого ответа — компактная
трасса: намерение, конструкция, число попыток. Граф по-прежнему живёт в
PostgreSQL; `/export` сохраняет снимок в `interfaces/graph_snapshot.json`
(файл не коммитится). Подробнее — [`interfaces/README.md`](../interfaces/README.md).

Ярлык **Griga Graph** открывает живой D3-визуализатор в браузере. Его
можно держать рядом с окном чата: сервер перечитывает граф из PostgreSQL
на каждый запрос, а страница сама обновляется раз в ~2.5 с. Реплики,
написанные в CLI, появляются на графе без перезапуска и без ручной
кнопки «Обновить».

### Eval (ADR-015)

```powershell
# 20 базовых вопросов по загруженному тексту; 0 — все прошли
.\.venv\Scripts\python.exe -m scripts.run_eval

# Полный отчёт в JSON
.\.venv\Scripts\python.exe -m scripts.run_eval --json
```

Набор лежит в [`eval/`](../eval/): `corpus.txt` (18 фактов) и
`questions.json` (20 вопросов). Раннер пишет корпус в память, задаёт
вопросы и проверяет не только ожидаемые слова (с учётом склонения), но и
инварианты: намерение, отсутствие fallback, отсутствие дословного повтора
и `activation.clamp`. Прогон не требует PostgreSQL.

### Многоходовые сценарии (M11)

```powershell
# 5 сценариев по 12–14 ходов; 0 — все прошли
.\.venv\Scripts\python.exe -m scripts.run_multi_turn

# только один сценарий и машинный отчёт
.\.venv\Scripts\python.exe -m scripts.run_multi_turn --only scenario_4
.\.venv\Scripts\python.exe -m scripts.run_multi_turn --json
```

Набор лежит в [`eval/multi_turn/`](../eval/multi_turn/): знакомство и личные
факты, свойства, «не знаю → факт → ответ», коррекция отрицанием и
мини-история. Каждый сценарий идёт на **чистом** in-memory графе. Кроме
слов и намерений проверяются **инварианты графа** — например, что после
«Нет, трава зелёная» ребро `трава → синяя` погашено (`status=negated`) и
не считается присутствующим.

Текущий baseline: `64/64` ходов (100%), все 5 сценариев проходят,
инварианты графа 2/2. M12 фаза 1 закрыла личные факты и местоимения
(DEBT-207) и коррекцию отрицанием (DEBT-209); фаза 2 — определения
(DEBT-215), составные термины (DEBT-211) и второе лицо (DEBT-217);
фаза 3 — агрегацию свойств (DEBT-208), ответы «нет» (DEBT-210),
транзитивный вывод (DEBT-213) и капитализацию имён (DEBT-218);
фаза 4 — банк уточнений (DEBT-214) и умную коррекцию свойств
(DEBT-216). Подробнее —
[`eval/multi_turn/README.md`](../eval/multi_turn/README.md).

## Структура

```text
griga/
  config.py        загрузка config.toml (параметры D/T/eta/depth — не в коде)
  graph/           узлы, рёбра, онтология
  validation/      проверка противоречий перед записью (ADR-008)
  storage/         PostgreSQL, миграции, audit/versioning
  perception/      текст -> nodes / statements / markers
  thinking/        активация и рабочая память
  learning/        Хебб, обучение с учителем, забывание
  speech/          намерения, конструкции, генератор, мониторинг
  visualization/   снимок графа, локальный HTTP-сервер и D3-страница
  memory/          общий граф + личные подграфы, owner_id
  shell/           внешний safety shell (approval, audit, пороги)
  evaluation/      eval-раннер: вопросы (ADR-015) и многоходовые сценарии (M11)
  interfaces/      CLI (позже — Telegram/VK/Discord/web)
interfaces/        agent-style CLI, лаунчеры и ярлыки
docs/              спецификация и ADR (Obsidian-vault)
docs/DEBT.md       реестр нерешённых вопросов и долгов
eval/              eval-наборы: corpus/questions и multi_turn/ сценарии
scripts/           init_db и служебные скрипты
tests/             юнит- и интеграционные тесты
```

## Принципы

- Знания — только в графе. Ответы — только из графа (grounded generation).
- Параметры активации и обучения — в `config.toml`, не в коде.
- Хебб меняет только существующие рёбра; новые рёбра создаёт парсер.
- Личные данные изолированы `owner_id` на уровне запросов к БД.
- Каждое изменение графа проходит audit-log и версионирование.
