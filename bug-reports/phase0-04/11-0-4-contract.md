# 11-0-4-contract.md — Контракт блока 0.4 «Тело v0»

Канонический контракт для Антона и Даши. Источник решений — `10-stepa-plan.md` (§0). Здесь — точные сигнатуры, поля, формат JSONL, правила, таблица точек `scope`/`origin`, тесты и карта файлов. Никаких новых таблиц БД и миграций 0.4 не вводит.

---

## 1. CLI-диалог (`griga/interfaces/cli.py`, `commands.py`, `dialogue.py`, `episode.py`)

### 1.1 Флаги и режимы

- `griga chat [--user U] [--text T] [--llm-stylist on|off] [--language ru|en|zh] [--resume] [--session ID]`
  - `--resume` (новый `store_true`) — возобновить последнюю открытую сессию пользователя канала `cli`; `--session ID` (существующий аргумент, для `chat` — id для возобновления) — возобновить конкретную; если задан `--session`, он приоритетнее `--resume`.
  - Без флагов — новая сессия (поведение 0.3 сохраняется). `--text` работает в обоих режимах; вывод `--text` — только `Гриша: <ответ>` и прежняя заметка о конфликте (строку состояния **не** печатаем).
  - Ошибки: не найден/закрыт/чужой/не-CLI `--session`, нет открытой сессии при `--resume` → сообщение в stdout и `rc=2`, диалог не создаётся, квота не списывается.
- `griga reflect --session ID` — без изменений.
- Аргументы `--host`, `--port`, `--no-browser`, `--admin`, `--node`, `--limit`, `--user`, `--llm-stylist`, `--language`, `--file`, `--session`, `--reason` и `choices` команд не удаляем; добавляется только `--resume`.

### 1.2 Вспомогательные функции (чистые, тестируемые)

```python
# griga/interfaces/commands.py (общий для cli.py и agent.py; agent.py реэкспортирует parse_command/AgentCommand)
@dataclass(frozen=True)
class AgentCommand:
    name: str
    argument: str = ""

def parse_command(text: str) -> AgentCommand | None: ...  # «/status 5» → AgentCommand("/status", "5"); обычный текст → None

# griga/interfaces/cli.py
def select_resume_session(
    registry: SessionRegistry,
    owner_id: uuid.UUID,
    *,
    channel: Channel = Channel.CLI,
    session_id: str | None = None,
) -> SessionMeta | None:
    """Открытая сессия владельца (и канала cli): конкретная или последняя по активности."""
    # registry.list(owner_id=owner_id, status="open", limit=200, refresh=True)
    # фильтр meta.channel is channel; если session_id — точное совпадение
    # сортировка по (meta.last_activity_at or meta.timestamp) по убыванию

def format_dialogue_history(history: list[tuple[str, str]], limit: int = 10) -> list[str]: ...
    # последние limit пар: "Вы: …", "Гриша: …"; пусто → ["История диалога пуста."]

def format_state_line(
    *,
    session_id: str,
    turn_index: int,
    budget: SessionBudget | None,
    active_names: Sequence[str] = (),
    max_names: int = 3,
) -> str: ...
    # "[ход 3 · сессия abc12345 · слоты 1/4 · активные: трава, растение]"
    # budget=None → без блока слотов; active_names пусто → "активные: —"

def format_chat_status(
    *,
    dialogue,
    user,
    budget: SessionBudget | None,
    clock: TimeProvider,
    background_loop=None,
    trace_paths: tuple[str, ...] = (),
) -> str: ...
    # строки: пользователь/язык; session_id; канал; статус open; старт (format_moment + describe_relative);
    # ходов в сессии; бюджет (слоты: лимит/использовано/свободно; диск MB); последнее намерение;
    # активные top-k (имя + активация) из последнего TurnSnapshot / working_memory; логи (txt/jsonl);
    # «фон: выкл (Phase 1/3)» при NoopBackgroundLoop; при наличии — «сессия возобновлена».

def format_sessions(sessions: list[SessionMeta], clock: TimeProvider, *, limit: int = 10) -> list[str]: ...
    # "abc12345  cli  open  активность: 5 минут назад" (относительное время через describe_relative)
```

### 1.3 `Dialogue` и `EpisodeJournal` (аддитивно)

```python
# griga/learning/episode.py
class EpisodeJournal:
    def __init__(
        self,
        session_id: str,
        owner_id: uuid.UUID | None = None,
        *,
        started_at: datetime | None = None,
        episode_id: str | None = None,
        episode: SessionEpisode | None = None,   # NEW: готовый эпизод для продолжения
    ) -> None: ...
    # если episode передан: self.episode = episode; episode.session_id должен совпадать (иначе ValueError);
    # episode.ended_at = None; turns/created_edge_ids сохраняются; started_at/episode_id из episode.

# griga/dialogue.py
class Dialogue:
    def __init__(
        self,
        graph: KnowledgeGraph,
        config: Config | None = None,
        *,
        ...  # все существующие параметры без изменений
        session_meta: SessionMeta | None = None,
        registry: object | None = None,
        resume_episode: SessionEpisode | None = None,   # NEW
    ) -> None: ...
    # Если resume_episode передан и resume_episode.session_id == self.session_id:
    #   EpisodeJournal(..., started_at=session_meta.timestamp, episode=resume_episode);
    #   self.history = [(t.user_text, t.assistant_text) for t in resume_episode.turns];
    #   self.turn_index = len(resume_episode.turns);
    #   self.last_response = resume_episode.turns[-1].assistant_text if turns else None;
    #   self.session_history = [] (активация прошлых ходов не восстанавливается — M50);
    #   recent_events/recent_facts/activation_state остаются пустыми.
    # Если resume_episode.session_id != self.session_id → ValueError("resume_episode mismatch").
    # Без resume_episode поведение идентично 0.3 (легаси-тесты не меняются).
```

- `close_session()` не меняет семантику: `EpisodeJournal.close()` + `persist` + `registry.close` (идемпотентно) + `Reflection.run`; повторный запуск для того же `episode_id` возвращает существующий отчёт (`Reflection._existing_report`), дубль узла не создаётся.
- `Dialogue` не читает часы; `turn()` не меняется (`_touch_session` уже есть).

### 1.4 `_run_chat` (сигнатура и поток)

```python
def _run_chat(
    cfg,
    once_text: str | None = None,
    user_name: str | None = None,
    use_llm_stylist: bool | None = None,
    language: str | None = None,
    *,
    resume: bool = False,
    session_id: str | None = None,
    storage=None,               # NEW: инъекция для тестов; None → PostgresStorage (как раньше)
) -> int: ...
```

Поток (по шагам):
1. `load_dotenv()`; если `storage is None` — подключить `PostgresStorage` + `init_schema` (ошибка → rc=1, как раньше); `owns_storage = True`, иначе использовать переданный; без `with storage:` — `try/finally` с `storage.close()` только при `owns_storage`.
2. `user = _resolve_user(storage, user_name)`; язык — как раньше.
3. `clock = SystemTimeProvider()`; `registry = SessionRegistry(storage, cfg, clock)`; `resources = ResourceManager(storage, cfg, clock)`; `environment = ManualEnvironment(clock)`; `background_loop = NoopBackgroundLoop(environment)`; `body = BodyStub(resources, environment)`.
4. **Сессия:**
   - **Новая:** `budget = body.acquire(user.id, Channel.CLI, slots=1, disk_mb=0.0)` (при `QuotaExceededError` — `print(f"Недоступно: {exc}")`, rc=2); `now = clock.now()`; `meta = SessionMeta(user_id=user.id, session_id=uuid4().hex, channel=Channel.CLI, timestamp=now, language=user.language, budget=budget, last_activity_at=now, idle_threshold_seconds=cfg.sessions.idle_threshold_seconds)`; `meta = registry.register(meta)`; `held_slot = True`.
   - **Возврат (`resume` или `session_id`):** `target = select_resume_session(...)`; при `None` — сообщение, rc=2 (без acquire); `meta = target`; `held_slot = True` (слот уже удерживается сессией; `body.acquire` не вызывается); `budget = meta.budget`.
5. `graph = KnowledgeGraph(storage, owner_id=user.id, session_meta=meta)`; `episode = load_episode(graph, meta.session_id) if resumed else None`; `logger = SessionLogger(clock=clock, session_id=meta.session_id, channel=Channel.CLI.value, include_text=cfg.logging.include_text, max_event_chars=cfg.logging.max_event_chars)`; `dialogue = Dialogue(graph, cfg, owner_id=user.id, session_id=meta.session_id, session_meta=meta, registry=registry, use_llm_stylist=use_llm_stylist, trace_logger=logger, language=user.language, resume_episode=episode)`; печать путей логов (`Трассировка: <txt>` и `JSONL: <jsonl>`).
6. **Цикл (интерактив):** баннер: пользователь, `Сессия: <id>` (+ « (возобновлена)»), язык, слоты, подсказка команд (`/help`), путь логов. `input("Вы: ")`; пусто → continue; выходные слова (`выход/exit/quit/пока/спать`) и `/exit`/`/quit` → `print("Гриша: До встречи.")`, break; `/…` → `parse_command` и обработка (ниже); иначе `turn = dialogue.turn(text)`; `_report_turn(turn)` (без изменений); `last_memory = turn.memory`; `if server: server.set_memory(turn.memory)`; печать `format_state_line(...)` (интерактивно).
7. **`--text`:** `turn = dialogue.turn(once_text)`; `_report_turn(turn)`; `dialogue.close_session()` (как сейчас); без строки состояния.
8. **Завершение (всегда):** если были ходы (или resume) — `dialogue.close_session()` (для resume — чтобы сохранить объединённый эпизод; можно всегда — `close_session` идемпотентен; для новой сессии с 0 ходов эпизод не сохраняем, как сейчас); в `finally`: `registry.close(meta.session_id)` (идемпотентно, try/except), `if held_slot: body.release(user.id, slots=1, disk_mb=0.0)` (try/except).
9. **Команды в `chat`:**

| Команда | Действие |
|---|---|
| `/help`, `/?` | список команд (одна печать) |
| `/status` | `format_chat_status(...)`; активные top-k — из последнего `turn.memory` (или `dialogue.activation_state`) |
| `/history [N]` | `format_dialogue_history(dialogue.history, N)` (по умолчанию 10; нечисловой аргумент → подсказка) |
| `/sessions` | `format_sessions(registry.list(owner_id=user.id, limit=20), clock)` — открытые/закрытые с пометкой статуса |
| `/graph` | `open_live_visualizer(graph, cfg, memory=last_memory)` → фоновый сервер (если уже слушает `cfg.visualization`/8765 — открыть URL `?owner_id=live`), печать URL; при ошибке порта — сообщение, чат продолжается |
| `/exit`, `/quit` | выход (закрыть сессию) |

Неизвестная команда → `Неизвестная команда: <name>. /help — список.` (ход не выполняется).

10. **Состояние после хода:** `format_state_line(session_id=short, turn_index=dialogue.turn_index, budget=budget, active_names=[item.name for item in turn.memory.items])`. `budget` — из `meta.budget` (снимок на момент acquire; после resume — из сохранённой меты). В интерактивном режиме печатается после `_report_turn`; в `--text` — нет.
11. **Совместимость тестов:** `test_cli.py` (парсер/статус) не ломается; новые `--resume` не влияет на существующие вызовы `main([...])`.

### 1.5 `agent.py` (минимально)

- `from griga.interfaces.commands import AgentCommand, parse_command` (реэкспорт сохраняет `test_agent_cli.py`).
- `format_status(..., session_id: str | None = None, budget: SessionBudget | None = None, background: bool = False)` — новые параметры со значениями по умолчанию; в `/status` выводятся строки «сессия»/«слоты», если переданы; «фон: выкл (Phase 1/3)».
- `main`: `environment = ManualEnvironment(clock)`, `background_loop = NoopBackgroundLoop(environment)`, `body = BodyStub(resources, environment)`; `acquire/release` — через `body`; `SessionLogger` вместо `TraceLogger` (передаётся в `_new_dialogue` как `trace_logger`). Остальное поведение и команды не меняются.

---

## 2. Визуализация D3 (`griga/visualization/*`, `config.py`, `cli.py`)

### 2.1 Сервер

```python
class VisualizerServer:
    def __init__(self, graph, config=None, *, host=DEFAULT_HOST, port=DEFAULT_PORT, live=True) -> None: ...
    def set_memory(self, memory: WorkingMemory | None) -> None: ...   # NEW: поток-безопасная замена ссылки
    def snapshot(self, scope: str | None = None) -> GraphSnapshot: ...  # scope ∈ {None/"global", "self", "live", UUID}
```
- `_scope` в `_Handler`: `owner_id` из query; допустимые значения: `""` → `None`, `"self"`, `"live"`, иначе UUID (ошибка → 400 как раньше).
- `_scope_data("live")` → `list(self.graph.nodes.values())`, `list(self.graph.edges.values())` (уже отфильтрованный срез `KnowledgeGraph`: global + user + session). Для `griga visualize` `graph = KnowledgeGraph(storage, owner_id=user.id)` → live = срез пользователя; для `/graph` в чате — срез текущей сессии.
- `snapshot(scope)`:
  - `meta = {"scope": scope or "global", "source": "dialogue" if (scope == "live" and self.memory is not None) else ...}`; при наличии `self.graph.session_meta` — `meta["session_id"] = meta.session_id` (необязательно).
  - Ограничение: `max_nodes = max(1, int(self.config.visualization.max_nodes))`; если узлов в срезе больше — оставить первые `max_nodes` после сортировки по имени (как `build_snapshot_from`), рёбра — только между оставшимися; `meta["total_node_count"]`, `meta["total_edge_count"]`, `meta["truncated"] = True/False`.
  - `build_snapshot_from(nodes, edges, self.memory, meta=meta)` — формат `NodeView/EdgeView` не меняется; `generated_at` как раньше.
- `activate(name, scope)`: для `scope="live"` ищет узел в `self.graph.nodes` (без `_all_graph()`), `Spreader(self.graph, self.config).activate([node], top_k=self.config.memory.top_k)` — как сейчас; для остальных срезов без изменений.
- HTTP: `/api/graph?owner_id=live` → снимок; `/api/health`, `/api/users`, `/api/activate`, `/api/reset` без изменений.

### 2.2 UI (`static/index.html`, `static/app.js`)

- `index.html`: в `<nav class="views">` добавить кнопку `<button id="view-live" type="button" class="view-button" data-scope="live">⚡ Активный срез</button>` (рядом с `view-global`).
- `app.js`:
  - `scopeQuery(scope)` уже формирует `?owner_id=<scope>`; `switchView("live")` работает как для self/user.
  - при загрузке: прочитать `new URLSearchParams(location.search).get("owner_id")` — если задан (`live`/`self`/UUID) → `currentScope = value`, `updateViewButtons()`, `load()` на старте (чтобы `/graph` открывал сразу live).
  - `updateStats`: если `meta.source === "dialogue"` — показывать «активация из диалога» вместо `last_query`; `meta.truncated` — строка «показано N из total».
  - существующее поведение (опрос 2.5 с, зум, драг, клик-активация, админ-панель) не менять.
- Статика отдаётся локально (`vendor/d3.min.js`), без сети; новые зависимости не добавлять.

### 2.3 Конфиг

```python
# griga/config.py
@dataclass(frozen=True)
class VisualizationConfig:
    max_nodes: int = 500
```
- `Config.visualization: VisualizationConfig = VisualizationConfig()`; `load_config` читает `[visualization] max_nodes`; `_validate`: `max_nodes >= 1`.
- `config.toml`:
```toml
[visualization]
# Блок 0.4: предел узлов в снимке D3-визуализатора (защита браузера/JSON).
max_nodes = 500
```

### 2.4 `/graph` в чате

- Хелпер `open_live_visualizer(graph, cfg, *, memory=None, open_browser=True) -> tuple[VisualizerServer | None, str | None]` (например, в `griga/interfaces/graph_view.py`; `agent._open_visualizer` может делегировать):
  - если `http://127.0.0.1:<port>/api/health` уже отвечает — открыть `browser.open(url + "?owner_id=live")`, вернуть `(None, url)` (чужой/старый сервер не пересоздаём);
  - иначе `server = VisualizerServer(graph, cfg, host="127.0.0.1", port=cfg.visualization.port или 8765)` — нового поля `port` в `VisualizationConfig` не вводим: используем `DEFAULT_PORT`/свободный порт 0? Решение: `port=8765` как в `agent._open_visualizer`, при занятом порте — `port=0` (свободный) и печать фактического URL; `server.start_background()`; `server.set_memory(memory)`; `webbrowser.open(server.url() + "?owner_id=live")` (если `open_browser`); вернуть `(server, url)`.
- В `_run_chat` хранить `live_server`; после каждого хода вызывать `live_server.set_memory(turn.memory)` (если сервер наш). Фоновый сервер не блокирует чат; при выходе `httpd.shutdown()`/`thread` — daemon, достаточно оставить как в `agent` (daemon-поток), либо `shutdown` в `finally` (не обязательно для DoD; сделать в `finally` для чистоты тестов).

---

## 3. Relative time (`griga/session/relative_time.py`, `perception/timeutil.py`)

### 3.1 API

```python
# griga/session/relative_time.py (stdlib + griga.session.time_provider)
@dataclass(frozen=True)
class RelativeTimeResult:
    iso: str | None           # "YYYY-MM-DD" для kind="date", ISO datetime для kind="datetime", None для kind="none"
    kind: str                 # "none" | "date" | "datetime"
    label: str | None         # нормализованное выражение: "вчера", "через час", "в субботу", ...
    delta_seconds: int | None  # для duration/relative (может быть отрицательным), иначе None

def resolve_relative(text: str, now: datetime) -> RelativeTimeResult: ...
def describe_relative(moment: datetime, now: datetime, *, language: str = "ru") -> str: ...
def format_moment(moment: datetime, now: datetime, *, language: str = "ru") -> str: ...

class RelativeTimeResolver:
    def __init__(self, clock: TimeProvider) -> None: ...
    def now(self) -> datetime: ...
    def resolve(self, text: str) -> RelativeTimeResult: ...
    def describe(self, moment: datetime, *, now: datetime | None = None) -> str: ...
    def format_moment(self, moment: datetime, *, now: datetime | None = None) -> str: ...
```

- Все `datetime` — aware (`ValueError` на naive). Принимаем tz из `now` (для `SystemTimeProvider` — UTC).
- Никаких прямых `datetime.now()`/`time.time()`/`date.today()` в модуле (проверяет сканер 0.3).

### 3.2 Правила `resolve_relative(text, now)`

Порядок проверки (первое совпадение): явная ISO-дата `YYYY-MM-DD` → относительный день → длительность → день недели.

1. **ISO-дата** (как в `timeutil`): `YYYY-MM-DD` → `iso=value.isoformat(), kind="date", label=None, delta_seconds=None` (невалидная дата — пропустить, искать дальше).
2. **Относительные дни** (слова в нижнем регистре, ё→е): `сегодня` → 0, `вчера` → −1, `позавчера` → −2, `завтра` → +1, `послезавтра` → +2. `iso = (now.date() + timedelta(days=delta)).isoformat()`, `kind="date"`, `label=слово` (нормализованное без ё), `delta_seconds = delta*86400`.
3. **Длительности:** шаблон `\bчерез\s+(?:(полчаса)|(\d+)\s*(секунд[аы]?|минут[аы]?|час(?:а|ов)?|день|дня|дней|недел[юи]|недель|месяц(?:а|ев)?|год(?:а|лет)?))` (регистр/ё не важны). Единицы: секунда=1, минута=60, час=3600, день=86400, неделя=7*86400, месяц≈30*86400, год≈365*86400; «через час» = 3600; «полчаса» = 1800; `kind="datetime"`, `iso = (now + timedelta(seconds=Δ)).isoformat()`, `label` — нормализованная подстрока (например, «через час»), `delta_seconds=Δ`. Отрицательный/нулевой N допускается (0 → сейчас).
4. **Дни недели:** формы винительного падежа: `понедельник`, `вторник`, `среду`, `четверг`, `пятницу`, `субботу`, `воскресенье` (индекс 0..6). Маркеры:
   - «в прошлую/прошлый <день>» → последний прошедший: `back = (now.weekday() - target) % 7; back = back or 7; date = now.date() - timedelta(days=back)`;
   - «в следующую/следующий <день>» → строго после сегодня: `fwd = (target - now.weekday()) % 7; fwd = fwd or 7; date = now.date() + timedelta(days=fwd)`;
   - «в <день>» → ближайший будущий, включая сегодня: `fwd = (target - now.weekday()) % 7; date = now.date() + timedelta(days=fwd)`.
   `kind="date"`, `iso=date.isoformat()`, `label` — исходная нормализованная фраза («в субботу», «в прошлую субботу»), `delta_seconds=(date - now.date()).days*86400`.
5. Иначе — `RelativeTimeResult(iso=None, kind="none", label=None, delta_seconds=None)`.

**Семантика по умолчанию:** «в субботу» = ближайшая будущая суббота (включая сегодня). Прошедшее событие формулируется «в прошлую субботу». Автоопределение времени глагола — Phase 1 (ограничение фиксируется).

### 3.3 `describe_relative(moment, now, *, language="ru")`

- `delta = moment - now` (aware); `abs_seconds = abs(delta.total_seconds())`.
- Если `abs_seconds < 24*3600`: длительность:
  - < 60 c → «сейчас»;
  - < 3600 c → «через N минут(ы)/минут» / «N минут назад» (N = max(1, round(abs/60)); 1 → «через минуту»/«минуту назад»);
  - < 86400 c → «через час» / «час назад» при N=1 час; иначе «через N часа/часов» / «N часа/часов назад» (N = round(abs/3600), min 1; для 23.5 ч → «через 24 часа»? используем floor/round: N = max(1, int(round(abs/3600))); при N=24 — «через 24 часа»).
- Иначе календарные дни `day_diff = (moment.date() - now.date()).days` в tz `now`:
  - 0 → «сегодня»; −1 «вчера»; +1 «завтра»; −2 «позавчера»; +2 «послезавтра»;
  - ±3…±6 → для будущего «в <день недели Acc.>» (например, «в субботу»), для прошлого «в прошлую/прошлый <день>» (Acc.);
  - иначе → `format_moment(moment, now)` без времени? Решение: «26 декабря» (для дат без времени) / `format_moment` если moment имеет ненулевое время? Упростим: для дальних дат — `format_moment(moment, now)` (включая время), это согласовано с концертом. Тесты фиксируют.
- Русские склонения — функция `_plural_ru(n, one, few, many)`.

### 3.4 `format_moment(moment, now, *, language="ru")`

- `"{d} {month_gen}, {weekday}, {HH:MM}"`, например **«26 декабря, суббота, 21:00»**.
- Месяцы (родительный): января, февраля, марта, апреля, мая, июня, июля, августа, сентября, октября, ноября, декабря.
- Дни недели: понедельник, вторник, среда, четверг, пятница, суббота, воскресенье.
- Если `moment.year != now.year` → `"{d} {month_gen} {year}, {weekday}, {HH:MM}"`.
- Время — в tz `moment` (UTC при `SystemTimeProvider`), `HH:MM` (секунды опускаются).

### 3.5 Интеграция

- `griga/perception/timeutil.py`: сохранить публичные имена `RELATIVE_DAYS` (для совместимости), `find_date_expression(text, now=None)`, `event_date(text, now=None)`. В `find_date_expression`: `now_aware = now or SystemTimeProvider().now()`; вызвать `resolve_relative(text, now_aware)`; если `result.kind in {"date", "datetime"}` — вернуть `(iso_date_part, result.label)` (для datetime — `result.iso[:10]`); для «сегодня/вчера/…» метка та же, что раньше (нормализованная без ё); поведение для явных ISO-дат сохраняется; иначе — `(None, None)`.
- `parser.py`: `self.clock` уже `SystemTimeProvider().now` / инъекция; менять вызовы не нужно — они получают расширенные даты; тесты `test_m19_timeline.py` должны остаться зелёными. (Опционально, не блокер: не создавать концепты для слов, вошедших в распознанное относительное выражение — только при зелёном полном pytest.)
- `cli.py`: `/status` показывает старт сессии через `format_moment(meta.timestamp, clock.now())` и `describe_relative(meta.last_activity_at or meta.timestamp, clock.now())`.
- Готовность к 0.5: `RelativeTimeResolver(clock)` доступен генератору/реализатору; `SessionMeta.timestamp` (0.3) — точка отсчёта сессии.

### 3.6 Сценарий «концерт» (обязательный тест)

```python
now = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)  # воскресенье
moment = datetime(2026, 12, 26, 21, 0, tzinfo=timezone.utc)
assert format_moment(moment, now) == "26 декабря, суббота, 21:00"
assert describe_relative(moment, now) == "вчера"
assert resolve_relative("вчера", now).iso == "2026-12-26"
assert resolve_relative("через час", datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)).iso == "2026-12-30T13:00:00+00:00"
assert resolve_relative("в субботу", datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)).iso == "2027-01-02"
# интеграция: PerceptionParser(cfg, clock=fake.now) на «я вчера ходил на концерт в 21:00»
# → событие/узел с metadata date="2026-12-26", time="21:00", date_label="вчера";
# вопрос «Что я делал вчера?» (или «Что я ел вчера?» из m19) фильтрует по 2026-12-26.
```

---

## 4. Структурированные логи (`griga/logger.py`, `config.py`)

### 4.1 Классы и сигнатуры

```python
# griga/logger.py (дополнение; TraceLogger не меняется)
class StructuredLogger:
    def __init__(
        self,
        log_dir: str | os.PathLike[str] = DEFAULT_LOG_DIR,
        *,
        clock: TimeProvider | None = None,
        session_id: str | None = None,
        channel: str | None = None,
        include_text: bool = False,
        max_event_chars: int = 8192,
        base_name: str | None = None,
    ) -> None: ...
    # filepath: Path = log_dir / f"{base_name or 'session_<ts>'}.jsonl";
    # clock: TimeProvider (по умолчанию SystemTimeProvider()); ts = clock.now().isoformat();
    # seq с 1; turn: 0, +1 при event == "USER_INPUT"; prev_ts для dt_ms (int, >=0);
    # append одной JSON-строки: {"schema":"griga.trace.v1","seq":..,"ts":..,"session_id":..,
    #   "channel":..,"turn":..,"event":..,"dt_ms":..,"data":..}, ensure_ascii=False
    def log(self, step: str, data: Any) -> None: ...
    def close(self) -> None: ...  # no-op/совместимость

class SessionLogger:
    def __init__(
        self,
        log_dir: str | os.PathLike[str] = DEFAULT_LOG_DIR,
        *,
        clock: TimeProvider | None = None,
        session_id: str | None = None,
        channel: str | None = None,
        include_text: bool = False,
        max_event_chars: int = 8192,
    ) -> None: ...
    text: TraceLogger
    structured: StructuredLogger
    @property
    def filepath(self) -> Path: ...      # путь .txt (совместимость с Dialogue.logger.filepath)
    @property
    def jsonl_path(self) -> Path: ...   # путь .jsonl
    def log(self, step: str, data: Any) -> None: ...  # пишет в оба
```

- `Dialogue.__init__`: если `trace_logger` не передан и `trace=True` → `self.logger = SessionLogger(clock=SystemTimeProvider(), include_text=self.config.logging.include_text, max_event_chars=self.config.logging.max_event_chars)`; если передан `TraceLogger`/`SessionLogger` — используется как есть (duck typing `.log`; `.filepath`). `Dialogue._trace` не меняется.
- CLI/agent: `logger = SessionLogger(clock=clock, session_id=meta.session_id, channel=meta.channel.value, include_text=cfg.logging.include_text, max_event_chars=cfg.logging.max_event_chars)`; передают `trace_logger=logger`; печатают `Трассировка: {logger.filepath}` и `JSONL: {logger.jsonl_path}`.

### 4.2 Схема JSONL v1

Одна строка = один JSON-объект (UTF-8, `ensure_ascii=False`), без вложенных переносов:

| Поле | Тип | Описание |
|---|---|---|
| `schema` | str | `"griga.trace.v1"` |
| `seq` | int | 1, 2, 3, … в рамках файла |
| `ts` | str | ISO 8601 aware UTC (из `TimeProvider.now()`) |
| `session_id` | str/null | из конструктора |
| `channel` | str/null | `cli`/`agent`/… из конструктора |
| `turn` | int | 0 до первого хода; +1 на `USER_INPUT`; все события хода — с текущим номером |
| `event` | str | имя шага `Dialogue._trace` в верхнем регистре (`USER_INPUT`, `INTENT`, `FINAL_RESPONSE`, …) |
| `dt_ms` | int | мс с предыдущего события (по `clock.now()`; ≥0) |
| `data` | object | редактированный payload (см. ниже); всегда объект |

### 4.3 Редактирование `data` (по умолчанию `include_text=false`)

- Правило: никаких сырых текстов пользователя/ответов/лемм; сохраняем длины, sha256 (hex, utf-8), коды, счётчики, булевы, числа, короткие служебные строки (intent, construction_id, reason, language, model, winner, event-коды).
- Таблица по событиям (минимально обязательная; прочие — общий санитайзер):

| `event` | `data` (include_text=false) |
|---|---|
| `USER_INPUT` | `{"text_len": int, "text_sha256": str}` |
| `TURN_MODE` | `{"mode": "dialogue"|"ingest"}` (как пришло string → `{"value": str}`) |
| `PARSER_NODES` | `{"count": int, "types": {type: count}}` |
| `PARSER_STATEMENTS` | `{"count": int, "relations": {rel: count}, "questions": int}` |
| `PARSER_MARKERS` | только скалярные/булевы поля (без списков строк), либо `{"keys": [...]}` при сложности |
| `PARSER_ERROR` | `{"code"/"message": str}` усечённо (если содержит сырой текст — hash) |
| `GRAPH_APPLIED` | как есть `{"nodes","edges","conflicts"}` |
| `ACTIVATION` | `{"count": int, "items": [{"type": str, "activation": float}], "max_activation": float}` (без имён) |
| `INTENT` | как есть (строка) |
| `SYMBOLIC_RESPONSE`, `FINAL_RESPONSE`, `LLM_RAW_OUTPUT`, `LLM_RETRY_OUTPUT` | `{"text_len": int, "text_sha256": str}` |
| `LLM_PROMPT` | `{"system_len", "user_len", "facts_count", "unknown_words_count", "intent_hint", "language"}` |
| `LLM_MODEL` | как есть `{"model", "intent"}` |
| `VERIFIER_RESULT` | `{"allowed": bool, "reason": str, "message_len": int, "message_sha256": str, "violations_count": int, "violation_codes": [str]}` (код — часть до `:`; если нет — `"violation"`) |
| `LLM_RETRY` | `{"reason": str, "language": str}` (+ `message_len/sha`) |
| `LLM_REJECTED` | `{"reason": str, "fallback_len": int}` |
| `VERIFIER_DROP` | `{"dropped_count": int, "text_len": int}` |
| `ARBITER` | как есть `{"winner","coverage_symbolic","coverage_llm","reason"}` |
| `REFLECTION` | как есть (id/operations/счётчики) |
| `DEEP_PARSE` | как есть `{"sentences": int, "facts": int}` |

- Общий санитайзер для неизвестных/новых шагов: dict/list рекурсивно (глубина ≤ 5, элементов ≤ 50/100), строки: если длина ≤ 64 и соответствует `^[A-Za-z0-9_.:/+-]+$` — оставить; иначе `{"len": int, "sha256": str}`; длинные структуры усекать до `max_event_chars` с `"truncated": true`.
- При `include_text=true` — `data` пишется как в `TraceLogger` (json-совместимое, `default=str`), с тем же ограничением длины строки (`max_event_chars`, усечение с `"truncated": true`).

### 4.4 Конфиг `[logging]`

```python
@dataclass(frozen=True)
class LoggingConfig:
    include_text: bool = False
    max_event_chars: int = 8192
```
- `Config.logging`; `load_config`: `logging = _section(data, "logging")`; `include_text=bool(logging.get("include_text", False))`; `max_event_chars=_integer(logging, "max_event_chars", 8192)`; `_validate`: `max_event_chars >= 256`.
- `config.toml`:
```toml
[logging]
# Блок 0.4: структурированный JSONL-лог (logs/session_*.jsonl); сырые тексты — только в txt-трейсе.
include_text = false
max_event_chars = 8192
```

### 4.5 Приватность/гигиена

- Файлы: `logs/session_<ts>.txt` (TraceLogger) + `logs/session_<ts>.jsonl` (StructuredLogger) с общим stem; уникальность имён при коллизии секунды — как в `TraceLogger` (SessionLogger создаёт TraceLogger первым, затем StructuredLogger с `base_name = text.filepath.stem`).
- `logs/` и `*.jsonl` уже в `.gitignore` — проверить в тесте; логи не коммитятся.
- Логи не пишутся в граф: `griga/logger.py` не импортирует storage/graph/dialogue; тест проверяет неизменность числа узлов/рёбер после ходов с логом.
- DEBT-015/014 — вне 0.4.

---

## 5. `Environment` / `BackgroundLoop` (`griga/environment/`)

```
griga/environment/__init__.py   # экспорт Environment, BackgroundLoop, EnvironmentEvent, LoopReport, ManualEnvironment, NoopBackgroundLoop
griga/environment/protocols.py
griga/environment/stubs.py
```

```python
# protocols.py
@dataclass(frozen=True)
class EnvironmentEvent:
    kind: str
    payload: dict[str, Any] = field(default_factory=dict)
    at: datetime | None = None  # aware UTC или None

@runtime_checkable
class Environment(Protocol):
    @property
    def clock(self) -> TimeProvider: ...
    def now(self) -> datetime: ...
    def submit(self, event: EnvironmentEvent) -> None: ...
    def poll(self, *, limit: int = 0) -> list[EnvironmentEvent]: ...  # 0 = все
    def is_stopping(self) -> bool: ...
    def request_stop(self) -> None: ...

@dataclass(frozen=True)
class LoopReport:
    ticks: int = 0
    processed_events: int = 0
    actions: tuple[str, ...] = ()
    stopped: bool = False

@runtime_checkable
class BackgroundLoop(Protocol):
    @property
    def environment(self) -> Environment: ...
    @property
    def is_running(self) -> bool: ...
    def tick(self, *, now: datetime | None = None) -> LoopReport: ...
    def run_forever(self, *, max_ticks: int | None = None) -> LoopReport: ...
    def request_stop(self) -> None: ...

# stubs.py
class ManualEnvironment:
    def __init__(self, clock: TimeProvider) -> None: ...
    # deque; submit → append (не принимает события после request_stop? — принимает, но poll вернёт; is_stopping=True);
    # poll(limit=0) → list и очистить (limit>0 — первые limit); now() = clock.now(); request_stop → _stopping=True

class NoopBackgroundLoop:
    def __init__(self, environment: Environment) -> None: ...
    is_running → False
    tick(*, now=None) -> LoopReport()  # нули; ничего не вызывает, не пишет в граф/лог
    run_forever(*, max_ticks=None) -> LoopReport: raise NotImplementedError("background loop is deferred to Phase 1/3")
    request_stop() -> None: pass
```

- Пакет не импортирует `griga.dialogue/graph/storage/...` (только `griga.session.time_provider`, stdlib, `griga.environment`). Потоков, таймеров, `sleep`, сети нет.
- Встройка: CLI/agent создают `environment = ManualEnvironment(clock)`, `background_loop = NoopBackgroundLoop(environment)`; `BodyStub(resources, environment)`; `/status` — «фон: выкл (Phase 1/3)»; в `Dialogue` не передаются. `run_forever` не вызывается.

---

## 6. `Body` (`griga/body/`)

```
griga/body/__init__.py   # Body, BodyStub, ThreadHandle, DiskAllocation
griga/body/body.py
```

```python
# body.py
class ThreadHandle(Protocol):
    name: str
    def join(self, timeout: float | None = None) -> None: ...

class DiskAllocation(Protocol):
    mb: float
    def release(self) -> None: ...

@runtime_checkable
class Body(Protocol):
    @property
    def resources(self) -> ResourceManager: ...
    @property
    def supports_threads(self) -> bool: ...
    @property
    def supports_disk(self) -> bool: ...
    @property
    def environment(self) -> Environment | None: ...
    def acquire(self, owner_id, channel: Channel, *, slots: int = 1, disk_mb: float = 0.0) -> SessionBudget: ...
    def release(self, owner_id, *, slots: int | None = None, disk_mb: float | None = None,
                budget: SessionBudget | None = None) -> SessionBudget: ...
    def available(self, owner_id) -> SessionBudget: ...
    def pool(self) -> SessionBudget: ...
    def spawn_thread(self, owner_id, *, name: str = "") -> ThreadHandle: ...
    def allocate_disk(self, owner_id, *, mb: float) -> DiskAllocation: ...

class BodyStub:
    """Фасад над ResourceManager; потоки/диск не реализованы (Phase 4)."""
    def __init__(self, resources: ResourceManager, environment: Environment | None = None) -> None: ...
    supports_threads → False
    supports_disk → False
    # acquire/release/available/pool — делегируют self.resources (сигнатуры совпадают)
    def spawn_thread(...) -> ThreadHandle: raise NotImplementedError("threads are deferred to Phase 4")
    def allocate_disk(...) -> DiskAllocation: raise NotImplementedError("disk is deferred to Phase 4")
```

- `BodyStub` не хранит состояние, не ходит в storage напрямую, не дублирует `ResourceManager`; таблицы/DDL не меняются.
- Точки входа (`cli._run_chat`, `agent.main`): `resources = ResourceManager(storage, cfg, clock)`; `body = BodyStub(resources, environment)`; `acquire`/`release` — через `body`. Тесты 0.3 `test_0_3_integration.py` проверяют наличие `resources.release` в исходниках — если строка станет `body.release`, обновить проверку на `body.release` (или сохранить упоминание `resources` как аргумент `BodyStub`; не ломать 0.3-тесты — проверить и при необходимости точечно поправить только эту проверку с пометкой в отчёте).

---

## 7. `scope`/`origin`: правила и точки (`griga/graph/*`, `perception/materialize.py`, `learning/*`, `memory/users.py`)

Допустимые значения (CHECK 0.2): `scope` узлов ∈ {`global`,`user`,`self`,`quarantine`}; `scope` рёбер ∈ {`global`,`user`,`session`,`self`,`quarantine`}; `origin` ∈ {`system`,`legacy`,`user`,`promoted`,`inferred`}. Новые записи — никогда `NULL`; `metadata["scope"]`/`metadata["origin"]` для новых записей синхронны колонкам (как уже делают рёбра).

### 7.1 Хелперы (новый `griga/graph/layers.py` или функции в `graph.py`)

```python
def default_node_layer(node: Node) -> tuple[str, str]:
    """scope, origin по умолчанию, если не заданы явно."""
    scope = node.scope or str(node.metadata.get("scope") or "") or (
        "global" if node.owner_id is None else "user"
    )
    origin = node.origin or (str(node.metadata.get("origin")) if node.metadata.get("origin") else None) or _default_origin(node)
    return scope, origin

def default_edge_layer(edge: Edge) -> tuple[str, str]:
    scope = edge.scope or str(edge.metadata.get("scope") or "") or (
        "user" if edge.owner_id is not None else "global"
    )
    origin = edge.origin or (str(edge.metadata.get("origin")) if edge.metadata.get("origin") else None) or _default_origin(edge)
    return scope, origin

def _default_origin(item) -> str:
    meta = item.metadata or {}
    if meta.get("seed") == "self_model" or meta.get("azbuka") or meta.get("source") in {"self_model","azbuka","synonyms","seed"} or meta.get("seed") in {"self_model","azbuka","synonyms","seed"}:
        return "system"
    if item.owner_id is not None:
        return "user"
    return "legacy"
```

### 7.2 Точки (обязательно все)

| Файл/функция | Изменение |
|---|---|
| `griga/perception/materialize.py::_ensure_node` | Для нового узла вычислить `scope`/`origin`: quarantine → (`quarantine`,`user`); user-контекст (личный) → (`user`,`user`); legacy/ingest без session (`owner_id is None`) → (`global`,`legacy`); писать в `Node(scope=..., origin=...)` и `metadata.setdefault("scope"/"origin", ...)`. Явный `scope/origin` из аргументов не перетирать. |
| `griga/perception/materialize.py::_new_edge` | Если `metadata["scope"]` пуст → `scope = "user"` при `owner_id` (кроме quarantine) иначе `"global"`; `origin = metadata.get("origin") or ("user" if owner_id else "legacy")`; quarantine → owner None, (`quarantine`,`user`). |
| `griga/graph/graph.py::add_node` | После существующей ACL-проверки (её условия и вызов не менять!): если `node.scope is None` или `node.origin is None` → `scope, origin = default_node_layer(node)`; присвоить `node.scope`, `node.origin`; `metadata` не переписывать (кроме уже существующего поведения). Не трогать `self`/`quarantine` явные значения. |
| `griga/graph/graph.py::add_edge` | После ACL-проверки и разрешения `edge.owner_id` (из узлов, строки 457–458): если `edge.scope is None`/`edge.origin is None` → `default_edge_layer(edge)`; присвоить. Условия ACL и `enforce_acl` не менять. |
| `griga/learning/episode.py::save_episode` | Новый узел эпизода: `scope = "user" if episode.owner_id else "global"`, `origin = "inferred"`. Существующий узел — не меняем слои (только metadata). |
| `griga/learning/reflection.py` (`_create_reflection_node`, ~737–743) | Новый узел рефлексии: `scope = "user" if episode.owner_id else "global"`, `origin = "inferred"`. |
| `griga/memory/users.py::_create_user_node`, `_ensure_user_node` | `scope = "user" if owner_id else "global"`, `origin = "system"`. |
| `griga/memory/users.py::_merge_node` | Копируемый `Edge(...)` получает `scope=edge.scope`, `origin=edge.origin` (если пусто — нормализовать `default_edge_layer` до сохранения). |
| `griga/graph/azbuka.py::_ensure_global_node`, `_ensure_azbuka_edge` | `Node(..., scope="global", origin="system")`; `Edge(..., scope="global", origin="system")`. |
| `griga/perception/materialize.py::_apply_statement` (existing/новые) | Проверить, что `_new_edge`/`_ensure_node` покрывают все ветки (повтор, quarantine, legacy ingest, user/session). |
| `griga/dialogue.py::_ensure_self_node/_seed_self_model` | Уже `global/system` — не менять. |
| `griga/graph/edge_service.py` | Рёбра уже нормализуются (`_normalize_layer`/`_contribute`/`ensure_mirror`) — не дублировать; `sync_batch` использует `_normalize_layer` (строка 389). |

**Не ломать 0.2:** ACL-проверка (`_check_acl_write`), карантин (`_apply_scope`), канон+зеркало (`EdgeService`), self-путь (`SelfFactsProvider`/`include_self`), запрет `shared` — без изменений; для явно заданных слоёв поведение идентично.

**Проверка инварианта:** после любого сценария на `MemoryStorage` все узлы/рёбра хранилища имеют `scope`/`origin` не `None` и в допустимых множествах; `scripts/migrate_0_2.py --check` остаётся `CHECK OK`; `[pg]`-smoke в `test_0_4_scope_origin.py` (создание узла/ребра временным пользователем → колонки не NULL → очистка).

---

## 8. Тесты (файлы и минимальные проверки)

| Файл | Обязательные проверки |
|---|---|
| `tests/test_0_4_cli_dialog.py` | `parse_command` общий; `select_resume_session` (последняя открытая CLI, фильтр пользователя/канала, конкретный id, закрытая/чужая → None); `format_state_line`/`format_chat_status`/`format_dialogue_history`/`format_sessions`; `Dialogue(resume_episode=...)` восстанавливает history/turn_index/last_response, mismatch → ValueError; `EpisodeJournal(episode=...)`; `_run_chat(storage=MemoryStorage(), ...)` с fake input: ход, `/status`, `/history`, `/exit`; сессия регистрируется/закрывается; `--text` вывод без строки состояния; `--resume`/`--session` парсер; неверный id → rc=2; легаси `Dialogue` без меты; `--resume` не берёт второй слот (slots_used=1). |
| `tests/test_0_4_relative_time.py` | `resolve_relative`: все относительные дни, длительности («через час», «через 2 часа», «через 30 минут», «через полчаса», «через 3 дня», «через неделю»), дни недели («в субботу» 24.12.2026 → 26.12.2026; «в прошлую субботу» → 19.12.2026; «в следующую субботу» → 26.12.2026/по правилу), ISO-дата, none; naive → ValueError; `describe_relative` («сейчас», «через минуту», «через час», «вчера», «завтра», «в субботу», «в прошлую субботу»); `format_moment` (концерт «26 декабря, суббота, 21:00», другой год); `RelativeTimeResolver(FakeTimeProvider)`; интеграция с `PerceptionParser(cfg, clock=fake.now)` на «я вчера ходил на концерт в 21:00»; `test_m19_timeline.py` зелёный; нет прямых часов (сканер). |
| `tests/test_0_4_logs.py` | `StructuredLogger`/`SessionLogger` создают `.txt`+`.jsonl`; каждая строка — валидный JSON; поля схемы; `seq`/`turn`/`dt_ms` с FakeTime; шаги Dialogue пишутся; `include_text=false` — нет сырых реплик (проверка подстроки), есть `text_len`/`text_sha256`; `include_text=true` — есть; `VERIFIER_RESULT`/`ARBITER` содержат `allowed/reason/winner/coverage`; граф не меняется; `logger.py` без импортов storage/graph; `.gitignore` содержит `logs/` и `*.jsonl`; `TraceLogger` тесты зелёные. |
| `tests/test_0_4_environment.py` | `ManualEnvironment` (clock/now/submit/poll/limit/stop); `NoopBackgroundLoop` (tick → нули; run_forever → NotImplementedError; is_running False); `isinstance(..., Environment/BackgroundLoop)`; без роста потоков (`threading.active_count`); запрет обратных импортов. |
| `tests/test_0_4_body.py` | `BodyStub` делегирует `acquire/release/available/pool` (сравнение с `ResourceManager`); `supports_threads/supports_disk` False; `spawn_thread`/`allocate_disk` → NotImplementedError; `isinstance(body, Body)`; `cli.py`/`agent.py` используют `BodyStub`. |
| `tests/test_0_4_scope_origin.py` | Инвариант non-NULL по всем точкам (см. §7.2): user-диалог, quarantine, legacy ingest `apply_parse(owner_id=None)`, `save_episode`, узел рефлексии, `UserDirectory.ensure`, `load_azbuka`, `_merge_node`; значения в допустимых множествах; 0.2 ACL/карантин/канон+зеркало не сломаны (`test_0_2_*` зелёные); `[pg]`-smoke non-NULL (skip без БД). |
| `tests/test_0_4_pg_acl.py` (`[pg]`) | CHECK `scope/origin` на nodes/edges (недопустимое значение → ошибка); частичные уникальные индексы (дубль в слое → ошибка/дедуп); фильтры `include_self`/`include_quarantine` в SQL; ACL-запрет записи в general; skip без БД. |
| `tests/test_0_4_visualization_live.py` | `scope="live"` отдаёт видимый срез (global+user+session); `set_memory` подсвечивает active; HTTP `/api/graph?owner_id=live`; `max_nodes` + `truncated`; `index.html` содержит `data-scope="live"`; старые тесты визуализации зелёные. |
| `tests/test_0_3_no_direct.py` (дополнение) | Без изменения allowlist: обратные импорты для `griga/environment/`, `griga/body/`, `griga/session/relative_time.py`; runtime-mock через `BodyStub.acquire/release` и `NoopBackgroundLoop.tick` (диск/часы не читаются). |

---

## 9. Конфиг и DDL

- **DDL:** новых таблиц/колонок **нет**. `sessions/user_quotas/resource_pool` (0.3) переиспользуются как есть; `sessions.metadata` уже хранит `budget`/`language`/`started_at` (0.3). Миграция 0.4 не требуется.
- **`config.toml`:** добавляются секции
```toml
[visualization]
# Блок 0.4: предел узлов в снимке D3-визуализатора.
max_nodes = 500

[logging]
# Блок 0.4: JSONL-лог (logs/session_*.jsonl); сырые тексты — только в txt-трейсе.
include_text = false
max_event_chars = 8192
```
- **`griga/config.py`:** `VisualizationConfig(max_nodes=500)`, `LoggingConfig(include_text=False, max_event_chars=8192)`, поля `Config.visualization`, `Config.logging`; парсинг в `load_config` (`_section`, `_integer`, bool); `_validate`: `max_nodes >= 1`, `max_event_chars >= 256`.
- Старые конфиги без секций → дефолты; `test_config.py` и `test_0_3_config.py` не ломаются.

---

## 10. Карта файлов 0.4

**Новые:** `griga/session/relative_time.py`; `griga/environment/__init__.py`, `protocols.py`, `stubs.py`; `griga/body/__init__.py`, `body.py`; `griga/interfaces/commands.py`; (опционально) `griga/interfaces/graph_view.py`; `griga/graph/layers.py` (или хелперы в `graph.py`); тесты `tests/test_0_4_*.py`.

**Изменяемые:** `griga/logger.py`; `griga/config.py`; `config.toml`; `griga/interfaces/cli.py`; `griga/interfaces/agent.py`; `griga/dialogue.py`; `griga/learning/episode.py`; `griga/learning/reflection.py`; `griga/perception/timeutil.py`; `griga/perception/materialize.py`; `griga/graph/graph.py`; `griga/graph/azbuka.py`; `griga/memory/users.py`; `griga/visualization/server.py`; `griga/visualization/static/index.html`; `griga/visualization/static/app.js`; `tests/test_0_3_no_direct.py` (дополнение без allowlist); при необходимости `tests/test_0_3_integration.py` (строка про `resources.release` → `body.release`).

**Не трогаем:** `griga/session/{models,time_provider,registry,resources}.py` (контракт 0.3), `griga/storage/schema.sql` (новых таблиц нет), `griga/graph/edge_service.py` (0.2), `griga/thinking/spreader.py` (0.3 уже принимает `session_meta`), `tests/test_m45_dialog_regression.py`, baseline JSON/MD `bug-reports/phase0-01/14-regression-baseline.*`, `main`, 17 удалённых, личный txt, `.env`.
