# Интерфейсы Griga AGI

Здесь лежат точки входа для человека. Сам граф живёт в PostgreSQL
(`griga_v01`), а не в файле: интерфейс подключается к нему и показывает
только то, что доступно пользователю. Внешняя генеративная модель не используется: ответ строит
символический realizer v0 из плана ответа (`ResponsePlan` + эпистемика
`know` / `suppose` / `unknown`), Верификатор проверяет текст перед
показом.

## CLI-оболочка (agent style)

```powershell
# из корня репозитория
.\.venv\Scripts\python.exe -m griga.interfaces.agent

# от имени пользователя
.\.venv\Scripts\python.exe -m griga.interfaces.agent --user "Алиса"

# сразу с языком профиля (ru | en | zh)
.\.venv\Scripts\python.exe -m griga.interfaces.agent --user Ann --language en

# без Хебба и забывания в этой сессии
.\.venv\Scripts\python.exe -m griga.interfaces.agent --no-learning
```

Каждый запуск пишет трассировку хода в `logs/session_<дата>_<время>.txt`
и JSONL `logs/session_<дата>_<время>.jsonl` (корень репозитория, каталог
в `.gitignore`): разбор реплики, интент, план ответа realizer'а и решение
Верификатора; JSONL — schema `griga.trace.v1`, по умолчанию без сырых
текстов (`include_text = false`), с `dt_ms` и счётчиками. Логи в граф не
пишутся. Пути печатаются при старте.

Или двойной клик по ярлыку **Griga Chat** на рабочем столе
(создаётся `create-shortcuts.ps1`): ярлык запускает ту же оболочку.

Команды agent CLI:

| Команда | Что делает |
|---|---|
| `/help` (`/?`) | список команд |
| `/status` | узлы, рёбра, ходы, последнее намерение, сессия/бюджет |
| `/history [N]` | последние N событий audit-log (по умолчанию 10) |
| `/graph` | живой D3-визуализатор графа (открывается в фоне, чат продолжается) |
| `/export [путь]` | снимок графа в JSON (по умолчанию `interfaces/graph_snapshot.json`) |
| `/user <имя>` | переключить личный подграф (граф и `Dialogue` пересоздаются, новая сессия) |
| `/language [код]` | показать или сменить язык профиля (`ru`/`en`/`zh`) |
| `/reflect [подкоманда]` | рефлексия v1: сводка (без аргумента), `sleep`, `background`, `aggregate`, `general`, `help` |
| `/verbose on\|off` | показывать или скрыть строку трассировки |
| `/clear` | очистить экран |
| `/quit` (`/exit`) | выход, закрытие сессии и рефлексия M51 |

Обычный текст уходит в диалог: факты пишутся в граф, вопросы получают
ответ из графа. Строка под ответом показывает намерение, конструкцию и
число попыток — как трасса агента.

## Диалоговое окно `griga chat`

```powershell
.\.venv\Scripts\python.exe -m griga chat
.\.venv\Scripts\python.exe -m griga chat --user "Алиса" --language ru
.\.venv\Scripts\python.exe -m griga chat --text "Привет"       # один ход
.\.venv\Scripts\python.exe -m griga chat --resume              # последняя открытая CLI-сессия
.\.venv\Scripts\python.exe -m griga chat --session <session_id>  # конкретная открытая сессия
```

`--session <id>` приоритетнее `--resume`; при возврате история и эпизод
восстанавливаются, активация прошлых ходов — нет, второй слот не
спрашивается. Команды `chat`: `/help` (`/?`), `/status`, `/why`
(объяснить последний ответ без внешней модели по `answer_trace`), `/history [N]`
(последние N реплик), `/sessions`, `/graph`,
`/reflect [sleep|background|aggregate|general|help]`, `/exit`/`/quit`.
После хода печатается компактная строка состояния (ход, сессия, слоты,
активные узлы).

`/reflect` — общий обработчик `griga/interfaces/reflect_cli.py` для
`chat` и `agent`: без аргумента выводит сводку сессии; подкоманды
`sleep`, `background`, `aggregate`, `general`, `help`; в легаси-сессии
без `SessionMeta`/`SessionRegistry` или при `[reflection] enabled=false`
возвращает guard-сообщение. Вывод — только счётчики, коды и короткие id.

Ручная пост-сессионная рефлексия M51 по сохранённому эпизоду:

```powershell
.\.venv\Scripts\python.exe -m griga reflect --session <session_id>
```

Прочие команды `python -m griga`: `ingest --file <путь>`, `status`,
`visualize` (`--admin`, `--user`, `--node`), `users`, `history`,
`safety`, `language <ru|en|zh> --user <имя>`, `promote <edge_id>` /
`unpromote <edge_id>` (`--reason`, `--admin`), `--version`.

## Граф

- Долговременный граф — PostgreSQL, **8 таблиц**: `users`, `nodes`,
  `edges`, `graph_events`, `sessions`, `user_quotas`, `resource_pool`,
  `trust_sources`.
- Снимок для отладки — `/export` или `scripts/demo_visualize.py`.
- Визуализатор — `/graph` (локально, `127.0.0.1:8765`, без интернета),
  лимит снимка `[visualization] max_nodes = 2000`.
- Ярлык **Griga Graph (admin)** на рабочем столе открывает визуализатор
  с админ-панелью и **общим миром** (`?admin=true&owner_id=global`), без
  активного среза текущего диалога.
- Ярлык **Griga Graph (all, admin)** открывает админ-панель со **всем
  мозгом** — общим миром, личными подграфами всех пользователей и
  Self-Model (`?admin=true&owner_id=all`).
- Визуализатор работает одновременно с чатом: сервер перечитывает граф из
  PostgreSQL на каждый запрос, страница опрашивает его раз в ~2.5 с и
  сохраняет позиции узлов; `/graph` в чате по-прежнему подсвечивает
  активный срез текущего диалога. Если сервер уже запущен, повторный клик
  по ярлыку просто открывает нужную вкладку браузера.

`graph_snapshot.json` не коммитится: в нём могут быть личные факты.

## Файлы

- `start-cli.ps1` — запуск оболочки (проверяет `.venv` и `.env`).
- `start-cli.cmd` — двойной клик для Windows.
- `start-graph.ps1` — запуск визуализатора с общим миром и админ-панелью.
- `start-graph-all.ps1` — запуск админ-панели со всем мозгом (все миры).
- `start-graph.cmd` — двойной клик для Windows.
- `create-shortcuts.ps1` — ярлыки «Griga Chat», «Griga Graph (admin)»,
  «Griga Graph (all, admin)» и «Griga Docs» на рабочем столе.
