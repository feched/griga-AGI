# 11-0-7-contract.md — Канонический контракт блока 0.7 «Рефлексия v1 (гештальты)»

- **Дата:** 01.01.2027. **Ветка:** `foundation`, HEAD `b1059cf` (= `origin/foundation`; 0.6 закоммичен и запушен). **Блок:** 0.7.
- **Источник:** `10-stepa-plan.md` (решения), `00-source-plan-0.7.md` (требования). При расхождении действуют этот файл и `10-stepa-plan.md`.
- **Объём:** канонические константы/структуры/сигнатуры, metadata гештальтов, открытие/закрытие/приоритет/зуд, service-фильтр, фон `is_idle`, сон-реплей, частная/общая и агрегаты, двухфазность, интеграция с `Dialogue`/`Reflection`/`close_session`, конфиг, тесты, карта файлов.
- **Порядок реализации:** P1 (`[reflection]` + `models`/`gestalt`/`moment` + встройка в `_turn_body`) → P2 (`dream` + `close_session` до purge) → P3 (`background` + `aggregates`/`general`). P4 — проверки/отчёт. P5 (CLI `/reflect`) — урезаемо.
- **Контракт `Dialogue.turn`:** `turn(self, text: str) -> TurnResult` — сигнатура и существующие поля/семантика **не меняются**; `TurnResult` **не меняется** (новых полей нет); `close_session(self, now=None) -> ReflectionReport` — сигнатура/возврат не меняются; `PlanClaim`/`ResponsePlan`/`RESPONSE_PLAN`/`Verifier`/`Realizer`/`Generator` **не меняются**; `[tracing]`/`[sessions]` не меняются.
- **Важно (grep 0.5):** `tests/test_0_5_no_llm.py` сканирует `griga/ scripts/ interfaces/ tests/ config.toml requirements.txt pyproject.toml` регэкспом с токеном `llm` и др. токенами (`stylist|ollama|saiga|qwen|model_router|…`). В новом коде/тестах/конфиге **не писать** эти литералы (даже в комментариях/значениях); в документации `bug-reports/` можно. В новых модулях/тестах использовать формулировки «без генеративной модели», «детерминированно».
- **Важно (часы 0.3):** `tests/test_0_3_no_direct.py` запрещает `datetime.now(`/`time.time(`/`date.today(`/`time.monotonic(` и др. в `griga/**/*.py` вне allowlist. Новые модули `griga/reflection/*` и правки `dialogue.py` используют только `TimeProvider`/`now` (ISO-время — из переданного момента); allowlist **не расширять**.
- **Важно (0.6 не трогаем):** `griga/tracing/*` (включая `marks.py`), `griga/learning/reflection.py`, `griga/learning/episode.py`, `griga/graph/*`, `griga/thinking/spreader.py`, `griga/speech/*`, `griga/storage/*`, `schema.sql`, `griga/logger.py`, `griga/session/*`, `griga/environment/*`, `griga/body/*` — **без изменений**. Новые узлы — в существующих таблицах, без DDL/миграций.

---

## 1. Конфиг `[reflection]` (`griga/config.py`, `config.toml`)

```toml
[reflection]
# Блок 0.7: рефлексия v1 (гештальты, фон по is_idle, сон-реплей, агрегаты).
enabled = true
# Предел открытых гештальтов владельца (защита от роста графа).
max_open_gestalts = 200
# Простое правило «зуда» (Зейгарник): tension*w + min(occurrences,12)*w2 + min(age_hours,cap)*w3.
itch_tension_weight = 1.0
itch_occurrence_weight = 0.5
itch_age_weight = 0.1
itch_age_cap_hours = 168.0
# Порог важности («Гриша решает»): топ-гештальт с itch >= priority_threshold.
priority_threshold = 1.0
# Сон-реплей: запускается решением-правилом, не таймером/расписанием.
dream_enabled = true
dream_min_open_gestalts = 1
dream_supported_boost = 1.05
dream_contradiction_penalty = 0.95
dream_min_supported_mentions = 2
dream_max_ops = 50
# Фон: порог простоя берётся из [sessions] idle_threshold_seconds.
background_enabled = true
background_min_itch = 1.0
# Общая рефлексия: только агрегаты (счётчики/коды), не читает user:{id}.
general_enabled = true
```

```python
# griga/config.py
@dataclass(frozen=True)
class ReflectionConfig:
    """Блок 0.7: рефлексия v1 (гештальты, фон, сон-реплей, агрегаты)."""

    enabled: bool = True
    max_open_gestalts: int = 200
    itch_tension_weight: float = 1.0
    itch_occurrence_weight: float = 0.5
    itch_age_weight: float = 0.1
    itch_age_cap_hours: float = 168.0
    priority_threshold: float = 1.0
    dream_enabled: bool = True
    dream_min_open_gestalts: int = 1
    dream_supported_boost: float = 1.05
    dream_contradiction_penalty: float = 0.95
    dream_min_supported_mentions: int = 2
    dream_max_ops: int = 50
    background_enabled: bool = True
    background_min_itch: float = 1.0
    general_enabled: bool = True
```

- `Config`: `reflection: ReflectionConfig = ReflectionConfig()` (рядом с `tracing`).
- `_KNOWN_SECTIONS`: + `"reflection"`.
- `load_config`: `reflection = _section(data, "reflection")`; `enabled`/`dream_enabled`/`background_enabled`/`general_enabled` — строгий bool (как `tracing.enabled`: не bool → `ValueError`); целые — `_integer`; float — `_number`; остальные — дефолты.
- `_validate`:
  - `enabled`, `dream_enabled`, `background_enabled`, `general_enabled` — bool (проверяется при загрузке);
  - `max_open_gestalts >= 1`;
  - `itch_tension_weight >= 0`, `itch_occurrence_weight >= 0`, `itch_age_weight >= 0`, `itch_age_cap_hours >= 0`;
  - `priority_threshold >= 0`, `background_min_itch >= 0`;
  - `dream_min_open_gestalts >= 1`, `dream_min_supported_mentions >= 1`, `dream_max_ops >= 1`;
  - `dream_supported_boost > 0`, `dream_contradiction_penalty > 0` и `<= 1.0`.
- Старые конфиги без `[reflection]` → дефолты. Env-переменных не вводим. `[sessions] idle_threshold_seconds` (1800.0) и `[tracing] retention_days=7` **не меняются**.
- Сообщения об ошибках (стабильные строки): `ValueError("reflection.enabled must be a boolean")`, `ValueError("reflection.max_open_gestalts must be >= 1")`, `ValueError("reflection.priority_threshold must be >= 0")`, `ValueError("reflection.dream_supported_boost must be > 0")`, `ValueError("reflection.dream_contradiction_penalty must be in (0, 1]")`, и т.п.

---

## 2. Модуль `griga/reflection/models.py` — константы, структуры, чистые функции (P1)

Модуль **не** импортирует `graph`/`dialogue`/`storage`/`tracing`/`learning`; допустимы stdlib, `dataclasses`, `typing`, `hashlib` (для `dedup_key`); без часов/IO/сети/LLM-токенов.

```python
# griga/reflection/models.py
GESTALT_SCHEMA = "griga.gestalt.v1"
GESTALT_KIND = "gestalt"
GESTALT_SOURCE = "gestalt"
DREAM_SCHEMA = "griga.dream_replay.v1"
DREAM_KIND = "dream_replay"
DREAM_SOURCE = "dream_replay"
AGGREGATE_SCHEMA = "griga.reflection_aggregate.v1"
AGGREGATE_KIND = "reflection_aggregate"
GENERAL_SCHEMA = "griga.general_reflection.v1"
GENERAL_KIND = "general_reflection"
MOMENT_SOURCE = "reflection_moment"

VALID_GESTALT_STATUSES = frozenset({"open", "closed"})
VALID_GESTALT_CLOSE_REASONS = frozenset({"resolved", "confirmed"})  # + None для open
UNRESOLVED_VERDICTS = frozenset({"unsupported", "contradicted", "unverified", "dropped"})
RESOLVED_VERDICTS = frozenset({"supported", "soft"})

@dataclass(frozen=True)
class Gestalt:
    gestalt_id: str                 # "sha256:..." (opaque)
    owner_id: uuid.UUID
    dedup_key: str                  # "sha256:..."
    status: str                     # open|closed
    claim_hashes: tuple[str, ...] = ()
    edge_ids: tuple[uuid.UUID, ...] = ()
    node_ids: tuple[uuid.UUID, ...] = ()
    relation: str = "—"
    source_kind: str = "answer_trace"   # answer_trace|reflection|dream
    tension: float = 1.0
    occurrences: int = 1
    session_id: str = ""
    turn_id: int = 0
    last_seen_ref: str = ""          # "<session_id>:<turn_id>"
    opened_at: str = ""              # ISO
    last_seen_at: str = ""
    closed_at: str | None = None
    closed_reason: str | None = None
    reviews: int = 0
    last_reviewed_at: str | None = None

    def to_metadata(self) -> dict[str, Any]: ...
    @classmethod
    def from_metadata(cls, metadata: Mapping[str, Any]) -> "Gestalt": ...   # ValueError("gestalt metadata is invalid: <key>")

@dataclass(frozen=True)
class MomentReport:
    opened: tuple[str, ...] = ()        # gestalt_id/имена
    updated: tuple[str, ...] = ()
    closed: tuple[str, ...] = ()
    skipped: bool = False
    reason: str = ""

@dataclass(frozen=True)
class BackgroundReport:
    checked_sessions: int = 0
    idle_sessions: tuple[str, ...] = ()
    replayed_sessions: tuple[str, ...] = ()
    skipped: bool = False
    reasons: tuple[str, ...] = ()

@dataclass(frozen=True)
class DreamReport:
    owner_id: str
    session_id: str
    reason: str
    traces: int = 0
    claims_reviewed: int = 0
    gestalts_opened: int = 0
    gestalts_closed: int = 0
    edges_reinforced: int = 0
    edges_softened: int = 0
    event_id: str | None = None
    skipped_excluded: int = 0

@dataclass(frozen=True)
class AggregateDelta:
    turns: int = 0
    claims_total: int = 0
    claims_supported: int = 0
    claims_unsupported: int = 0
    claims_contradicted: int = 0
    claims_stale: int = 0
    claims_soft: int = 0
    claims_dropped: int = 0
    claims_unverified: int = 0
    epistemic_know: int = 0
    epistemic_suppose: int = 0
    epistemic_unknown: int = 0
    gestalts_opened: int = 0
    gestalts_closed: int = 0
    gestalts_resolved: int = 0
    gestalts_confirmed: int = 0
    dream_runs: int = 0
    edges_reinforced: int = 0
    edges_softened: int = 0
    verdict_counts: tuple[tuple[str, int], ...] = ()
    relation_counts: tuple[tuple[str, int], ...] = ()   # только коды RelationType/"—"

    def to_dict(self) -> dict[str, Any]: ...
    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AggregateDelta": ...

@dataclass(frozen=True)
class AggregateSnapshot:
    buckets: int = 0
    updated_at: str | None = None
    delta: AggregateDelta = AggregateDelta()

@dataclass(frozen=True)
class GeneralReport:
    buckets: int = 0
    bucket_updated_at: str | None = None
    totals: dict[str, int] = field(default_factory=dict)
    ratios: dict[str, float] = field(default_factory=dict)
    top_relation_code: str | None = None
    event_id: str | None = None
    skipped: bool = False
    reason: str = ""
```

### 2.1. `gestalt_dedup_key` (канон, без текста)
```python
def gestalt_dedup_key(
    *,
    claim_hashes: Iterable[str] = (),
    edge_ids: Iterable[uuid.UUID] = (),
    node_ids: Iterable[uuid.UUID] = (),
    relation: str = "—",
    fallback_code: str = "",
) -> str:
    """Opaque-ключ гештальта: только хэши/id/код отношения, без текста/лемм."""
    claims = sorted(str(item) for item in claim_hashes if item)
    if claims:
        material = "claims:" + ",".join(claims)
    else:
        edges = sorted(str(item) for item in edge_ids if item is not None)
        if edges:
            material = "edges:" + ",".join(edges)
        else:
            nodes = sorted(str(item) for item in node_ids if item is not None)
            if nodes:
                material = f"nodes:{','.join(nodes)}:{relation}"
            elif fallback_code:
                material = f"code:{fallback_code}:{relation}"
            else:
                material = f"relation:{relation}"
    return "sha256:" + hashlib.sha256(material.encode("utf-8")).hexdigest()
```
- Для claim из `TraceClaim`: `dedup_key = gestalt_dedup_key(claim_hashes=(claim.claim_hash,), edge_ids=claim.edge_ids, node_ids=claim.node_ids, relation=claim.relation)`; для граничного `has_unsupported` без подробных claims — `fallback_code=f"unsupported:{trace.intent}"`.
- `gestalt_id = sha256("gestalt:" + str(owner_id) + ":" + dedup_key)` → `"sha256:..."` (opaque).

### 2.2. `itch_score`, `decide_priority`, `should_act` (канон)
```python
def itch_score(gestalt: Gestalt, *, now: datetime, config: ReflectionConfig) -> float:
    """Вычисляемый «зуд» (Зейгарник) открытого гештальта. Не пишется в metadata."""
    if gestalt.status != "open":
        return 0.0
    opened = datetime.fromisoformat(gestalt.opened_at)
    if opened.tzinfo is None:
        opened = opened.replace(tzinfo=timezone.utc)
    age_hours = max(0.0, (now - opened).total_seconds() / 3600.0)
    capped_age = min(age_hours, float(config.itch_age_cap_hours))
    capped_occ = min(max(0, int(gestalt.occurrences)), 12)
    score = (
        float(gestalt.tension) * float(config.itch_tension_weight)
        + capped_occ * float(config.itch_occurrence_weight)
        + capped_age * float(config.itch_age_weight)
    )
    return round(max(0.0, score), 6)


def decide_priority(
    gestalts: Iterable[Gestalt], *, now: datetime, config: ReflectionConfig
) -> list[tuple[float, Gestalt]]:
    """Простое правило «Гриша сам решает, что важнее»: сортировка по зуду."""
    scored = [
        (itch_score(item, now=now, config=config), item)
        for item in gestalts
        if item.status == "open"
    ]
    scored.sort(key=lambda pair: (-pair[0], pair[1].opened_at, pair[1].gestalt_id))
    return scored


def should_act(
    top: tuple[float, Gestalt] | None, *, config: ReflectionConfig
) -> bool:
    return top is not None and top[0] >= float(config.priority_threshold)


def should_run_dream(
    open_gestalts: Sequence[Gestalt],
    trace_count: int,
    *,
    now: datetime,
    config: ReflectionConfig,
) -> bool:
    if not config.enabled or not config.dream_enabled:
        return False
    if len(open_gestalts) < int(config.dream_min_open_gestalts):
        return False
    if int(trace_count) <= 0:
        return False
    top = decide_priority(open_gestalts, now=now, config=config)
    top_item = top[0] if top else None
    return should_act(top_item, config=config)
```
- При `now` naive → `ValueError("now must be timezone-aware")`; `opened_at` пустой/нечитаемый → `ValueError` (внутри `try` в вызывающем коде → debug; тесты используют корректные ISO).
- Никаких обращений к графу/БД/часам внутри `models.py`.

---

## 3. `griga/reflection/gestalt.py` — хранение, открытие, закрытие (P1)

```python
# griga/reflection/gestalt.py
def gestalt_node_name(dedup_key: str) -> str:
    """Opaque-имя узла: "gestalt_" + 16 hex после "sha256:" (без текста)."""
    raw = dedup_key.split(":", 1)[1] if dedup_key.startswith("sha256:") else dedup_key
    return "gestalt_" + raw[:16]

def load_gestalt(node: Any) -> Gestalt: ...          # ValueError("gestalt metadata is invalid: <key>")

def is_gestalt_node(node: Any) -> bool:
    """NodeType.EVENT and metadata.kind == "gestalt"."""

def list_gestalts(
    graph: Any,
    *,
    owner_id: uuid.UUID | None = None,
    status: str | None = None,
) -> list[Node]: ...

def find_open_gestalts(graph: Any, *, owner_id: uuid.UUID) -> list[Node]: ...
def find_gestalt_by_dedup(
    graph: Any, *, owner_id: uuid.UUID, dedup_key: str
) -> Node | None: ...

def open_gestalt(
    graph: Any,
    *,
    owner_id: uuid.UUID | None,
    dedup_key: str,
    claim_hashes: Iterable[str] = (),
    edge_ids: Iterable[uuid.UUID] = (),
    node_ids: Iterable[uuid.UUID] = (),
    relation: str = "—",
    source_kind: str = "answer_trace",
    session_id: str,
    turn_id: int = 0,
    now: datetime,
    config: Config,
) -> tuple[Node | None, str]:   # (узел, "created"|"updated"|"closed"? open возвращает created/updated/skipped)
    """
    Открывает или усиливает гештальт (идемпотентно):
    - owner_id is None / not config.reflection.enabled → (None, "skipped");
    - нет открытого с тем же dedup_key:
        если len(find_open_gestalts(owner)) >= config.reflection.max_open_gestalts →
        (None, "capped"); иначе создаёт Node(EVENT, scope="user", origin="inferred",
        owner_id=owner_id, metadata=Gestalt(...).to_metadata()) через graph.add_node(node, session_id=...);
    - есть открытый: если metadata["last_seen_ref"] == f"{session_id}:{turn_id}" — без изменений
      (updated, без инкремента); иначе occurrences += 1, tension += 1.0, last_seen_at=now,
      last_seen_ref=..., session_id/turn_id=последние; сохраняет через graph.storage.save_node(node).
    """

def close_gestalt(
    graph: Any,
    node_or_id: Any,
    *,
    reason: str,
    now: datetime,
    config: Config | None = None,
) -> bool:
    """Переводит open → closed (reason ∈ {"resolved","confirmed"}), ставит closed_at=now.
    Уже закрытый — no-op (False); персистит через graph.storage.save_node(node)."""

def apply_trace_to_gestalts(
    graph: Any,
    trace: Any,                    # AnswerTrace | None
    *,
    owner_id: uuid.UUID | None,
    session_id: str,
    turn_id: int,
    now: datetime,
    config: Config,
) -> MomentReport:
    """
    Фаза A (короткая) и пост-сессионная сверка по трассе:
    - skip: trace is None, owner_id is None, not config.reflection.enabled,
      trace.scope != "user" (легаси-трасса "session");
    - для каждого claim trace.claims:
        verdict in UNRESOLVED_VERDICTS or dropped → open_gestalt(dedup_key по claim);
        verdict in RESOLVED_VERDICTS → find_gestalt_by_dedup(open) → close_gestalt(reason="resolved");
    - если trace.has_unsupported и len(trace.claims) == 0 → open_gestalt(fallback_code=f"unsupported:{trace.intent}");
    - порядок: сначала закрытия по resolved, затем открытия/усиления; лимит; без текста/лемм.
    """

def apply_reflection_report_to_gestalts(
    graph: Any,
    report: Any,                   # ReflectionReport (M51)
    *,
    owner_id: uuid.UUID | None,
    session_id: str,
    now: datetime,
    config: Config,
) -> MomentReport:
    """
    Пост-сессия по M51:
    - modified/created EdgeChange с operation=="conflict_triple" → open_gestalt
      (edge_ids=(edge_id,), relation из graph._edge, source_kind="reflection",
       dedup_key = gestalt_dedup_key(edge_ids=(edge_id,), relation=...));
    - modified с after_status=="confirmed" и operation in {"repeat","conflict_slot"} →
      закрыть открытые гештальты, ссылающиеся на этот edge_id (reason="confirmed");
    - owner_id is None → no-op; без новых рёбер/текста.
    """

def purge_gestalts_for_user(graph: Any, owner_id: uuid.UUID) -> int:
    """(опционально, P5/хук 0.9) Удаляет gestalt-узлы владельца и их graph_events
    через graph.delete_node / storage.delete_graph_events; возвращает счётчик."""
```

**Правила узла (канон):**
- `Node(name=gestalt_node_name(dedup_key), node_type=NodeType.EVENT, metadata=gestalt.to_metadata(), owner_id=owner_id, scope="user", origin="inferred", confidence=1.0)`.
- Metadata **обязательные ключи**: `schema=="griga.gestalt.v1"`, `kind=="gestalt"`, `source=="gestalt"`, `service is False`, `owner_id` (uuid строка), `session_id` (непустая строка), `scope=="user"`, `gestalt_id`, `dedup_key`, `status` (`open|closed`), `claim_hashes`, `edge_ids`, `node_ids`, `relation`, `source_kind`, `tension` (float ≥0), `occurrences` (int ≥1), `last_seen_ref`, `turn_id` (int), `opened_at` (ISO aware), `last_seen_at` (ISO aware), `closed_at` (ISO|null), `closed_reason` (`resolved|confirmed|null`), `reviews` (int ≥0), `last_reviewed_at` (ISO|null). Нет ключей `subject/object/label/text`, нет имён узлов/лемм/сырых реплик.
- `graph.add_node` даёт стандартное audit-событие `graph_events` (`entity_type="node", action="create", source="gestalt", owner_id, scope="user", session_id`). Обновление metadata — `graph.storage.save_node(existing)` (как `AnswerTraceWriter`, `tracing/service.py:101–106`), **без** нового узла и без нового audit-события.
- `service=False` и `kind="gestalt"` **не добавляется** в `SERVICE_NODE_KINDS` (`marks.py` не меняется). Рёбра к контентным узлам в 0.7 **не создаются**.

---

## 4. `griga/reflection/moment.py` и интеграция в `Dialogue._turn_body` (P1)

```python
# griga/reflection/moment.py
class MomentReflection:
    """Фаза A: короткая рефлексия в моменте по текущей AnswerTrace (без новой модели)."""

    def __init__(
        self,
        graph: Any,
        config: Config,
        *,
        clock: TimeProvider | None = None,
    ) -> None: ...

    def observe(
        self,
        trace: Any,                       # AnswerTrace | None
        *,
        owner_id: uuid.UUID | None,
        session_id: str,
        turn_id: int,
        now: datetime | None = None,
    ) -> MomentReport:
        """now = now or clock.now(); применяет apply_trace_to_gestalts; не бросает наружу
        ошибки графа/данных? — нет: исключения пробрасываются, их глушит Dialogue."""
```

**`Dialogue` (аддитивно; сигнатуры `__init__`/`turn`/`close_session` не меняются):**
- В `__init__` после блока 0.6 (`dialogue.py:348–352`):
  ```python
  from griga.reflection.moment import MomentReflection
  ...
  self.moment_reflection = MomentReflection(self.graph, self.config)
  ```
  (параметры `__init__` не добавляются; часы `MomentReflection` по умолчанию `SystemTimeProvider`).
- В `_turn_body` **сразу после** строки `answer_trace = self._record_answer_trace(plan, memory)` (`dialogue.py:887`), до `if self.learning_enabled:` (891):
  ```python
  if answer_trace is not None:
      self._moment_reflection(answer_trace)
  ```
- Новый приватный метод:
  ```python
  def _moment_reflection(self, trace: AnswerTrace) -> None:
      if self.owner_id is None or not self.config.reflection.enabled:
          return
      try:
          report = self.moment_reflection.observe(
              trace,
              owner_id=self.owner_id,
              session_id=self.session_id,
              turn_id=trace.turn_id,
              # now не передаём: время берёт TimeProvider внутри MomentReflection
          )
      except Exception:  # noqa: BLE001 - фаза A не должна ронять ход
          logging.getLogger(__name__).debug("moment reflection failed", exc_info=True)
          return
      self._trace("REFLECTION_MOMENT", {
          "opened": len(report.opened),
          "updated": len(report.updated),
          "closed": len(report.closed),
          "skipped": bool(report.skipped),
          "reason": report.reason,
      })
  ```
  **Важно:** `now` брать из `self.moment_reflection`/`TimeProvider` (например, `MomentReflection` хранит `clock` и делает `now = now or self.clock.now()`; в `Dialogue` часы не читаются — `Dialogue` не вводит прямых часов, как в 0.3; `observe(...)` вызывается без `now`, чтобы время взял `TimeProvider` внутри `MomentReflection`). В `Dialogue` не должно появиться `datetime.now(` (сканер `test_0_3_no_direct.py`).
- `Dialogue.turn(self, text: str) -> TurnResult` и `TurnResult` **не меняются**; `TurnResult.answer_trace.default is None` сохраняется. В легаси (`owner_id=None`) `_moment_reflection` не вызывается (guard) → регрессия 25 и старые тесты без изменений.
- `_trace("REFLECTION_MOMENT", ...)` — новый шаг в JSONL; payload только счётчики/коды (общий санитайзер `logger.py` обработает; `logger.py` не меняется). Текст в лог не пишется.

---

## 5. `griga/reflection/dream.py` — сон-реплей (P2)

```python
# griga/reflection/dream.py
class DreamDecision:
    """Простое правило «запускать ли сон-реплей» (не таймер, не расписание)."""

    @staticmethod
    def should_run(
        graph: Any,
        *,
        owner_id: uuid.UUID | None,
        session_id: str | None,
        now: datetime,
        config: Config,
    ) -> bool: ...

def has_dream_replay(
    graph: Any, *, owner_id: uuid.UUID, session_id: str
) -> Node | None:
    """Узел kind=="dream_replay" этого владельца/сессии или None."""

class DreamReplay:
    """Пересмотр весов/статусов по answer_trace без генеративной модели (как M51)."""

    def __init__(
        self,
        graph: Any,
        config: Config,
        *,
        clock: TimeProvider | None = None,
    ) -> None: ...

    def run(
        self,
        *,
        owner_id: uuid.UUID | None,
        session_id: str | None = None,
        reason: str = "decision",
        exclude_edge_ids: Iterable[uuid.UUID] = (),
        now: datetime | None = None,
    ) -> DreamReport | None:
        """
        1) owner_id is None / not config.reflection.enabled / not config.reflection.dream_enabled →
           None (легаси/выкл; граф не меняется).
        2) existing = has_dream_replay(owner_id, session_id) → вернуть DreamReport из metadata
           (идемпотентность, как Reflection._existing_report).
        3) moment = now or self.clock.now().
        4) traces = list_answer_traces(self.graph, owner_id=owner_id, session_id=session_id);
           если traces пусто → None (не пишем событие).
        5) decision: открытые гештальты владельца; если not should_run_dream(..., trace_count=len(traces))
           и reason=="decision" → None (решение ложно — не пишем); явный reason!="decision" может
           выполнить при наличии трейсов и открытых гештальтов (см. ниже).
        6) операции (см. §5.1), с exclude = set(exclude_edge_ids) | изменённые/созданные M51
           рёбра этой сессии (из узла reflection с episode_id/session_id, если есть).
        7) запись узла-события kind="dream_replay" (service=True) и возврат DreamReport.
        """
```

### 5.1. Операции сон-реплея (канон)
- **`gestalt_review`** (всегда при запуске): для каждого открытого гештальта владельца:
  - если в claims трасс есть claim с `verdict in RESOLVED_VERDICTS` и совпадающим `dedup_key` (или `edge_ids` пересекается) → `close_gestalt(..., reason="resolved", now=moment)`; `gestalts_closed += 1`, `gestalts_resolved += 1`;
  - иначе `reviews += 1`, `last_reviewed_at = moment.isoformat()` (через `graph.storage.save_node`); **статус от времени не меняется**.
- **`reinforce_supported`**: собрать по `trace.claims` claims с `verdict in {"supported","soft"}` и `source=="symbolic"`:
  - множество `edge_ids` (из claim.edge_ids; claim.node_ids без рёбер не используется);
  - для каждого `edge_id`, которого нет в `exclude` и который есть в графе/`_all_edges`, активен (`edge.is_active`):
    - считать `mentions[edge_id]` = число различных `(trace.session_id, trace.turn_id)` упоминаний;
    - `after = clamp_round(edge.weight * config.reflection.dream_supported_boost)` (`min(Edge.MAX_WEIGHT, max(Edge.MIN_WEIGHT, w))`, `round(..., 6)`); если `after != before` → `EdgeService(self.graph).update_weight(edge, after)` (как в `reflection.py:321–322`);
    - если `edge.status == STATUS_ASSERTED` и `mentions[edge_id] >= config.reflection.dream_min_supported_mentions` → `self.graph.set_status(edge, STATUS_CONFIRMED, source="reflection:dream")` (как `reflection.py:324–326`);
    - `edges_reinforced += 1` при изменении веса/статуса; `ops += 1`; при `ops >= dream_max_ops` — остановить циклы (остальное не трогать).
- **`soften_contradicted`**: для claims с `verdict=="contradicted"` (и `source=="symbolic"`):
  - для каждого `edge_id` вне `exclude`, активного: `after = clamp(weight * config.reflection.dream_contradiction_penalty)`; если изменилось — `update_weight`; `edges_softened += 1`; `ops += 1`; лимит `dream_max_ops`.
  - `metadata["validation"]="conflict"` **не** ставится (это операция M51 `conflict_triple`, `reflection.py:450–465`) — M51 не дублируется.
- **Запрещено:** создавать новые рёбра/узлы контента, менять статусы на `stale`/`negated`/`retracted`, вызывать `Reflection` M51, читать логи/текст, писать имена/леммы в metadata, использовать прямые часы.
- **Событие `dream_replay` (канон):** `Node(name=f"dream_replay_{session_id or 'all'}", node_type=NodeType.EVENT, owner_id=owner_id, scope="user", origin="inferred", confidence=1.0, metadata={...})`, `service=True`. Metadata: `schema="griga.dream_replay.v1"`, `kind="dream_replay"`, `service=True`, `source="dream_replay"`, `owner_id` (str), `session_id` (str), `scope="user"`, `reason`, `replay_key=sha256(f"{owner_id}|{session_id}")`, `created_at` (ISO из `TimeProvider`/`moment`), счётчики `traces/claims_reviewed/gestalts_opened/gestalts_closed/edges_reinforced/edges_softened/skipped_excluded`, `changed_edge_ids` (uuid-строки), `closed_gestalt_ids`, без текста/имён/лемм. Создаётся через `graph.add_node(node, session_id=session_id)` (audit `source="dream_replay"`).

### 5.2. Интеграция в `Dialogue.close_session` (P2, канон)
Существующий метод (`dialogue.py:1613–1662`) меняется **только вставкой** блока между `report = Reflection(self.graph).run(self.episode)` (1630) и `if self.config.tracing.enabled and self.owner_id is not None:` (1631):
```python
        report = Reflection(self.graph).run(self.episode)
        # Блок 0.7: сверка гештальтов/сон-реплей по answer_trace ДО purge 0.6.
        if self.owner_id is not None and self.config.reflection.enabled:
            try:
                self._post_session_reflection(report)
            except Exception:  # noqa: BLE001 - 0.7 не должен ломать M51/purge
                logging.getLogger(__name__).debug(
                    "post-session reflection failed", exc_info=True
                )
        if self.config.tracing.enabled and self.owner_id is not None:
            ...
```
```python
    def _post_session_reflection(self, report: ReflectionReport) -> None:
        now = self.moment_reflection.clock.now()   # TimeProvider, не datetime.now
        # 1) по трассам ДО purge: закрытие resolved/открытие неразрешённых
        traces = list_answer_traces(
            self.graph, owner_id=self.owner_id, session_id=self.session_id
        )
        for node in traces:
            trace = load_answer_trace(node)
            apply_trace_to_gestalts(
                self.graph, trace,
                owner_id=self.owner_id, session_id=self.session_id,
                turn_id=trace.turn_id, now=now, config=self.config,
            )
        # 2) по M51: conflict_triple → открыть; confirmed → закрыть
        apply_reflection_report_to_gestalts(
            self.graph, report,
            owner_id=self.owner_id, session_id=self.session_id,
            now=now, config=self.config,
        )
        # 3) сон-реплей по решению-правилу (идемпотентен по owner/session)
        excluded = {
            change.edge_id for change in (*report.modified, *report.created)
        }
        DreamReplay(self.graph, self.config, clock=self.moment_reflection.clock).run(
            owner_id=self.owner_id,
            session_id=self.session_id,
            reason="close_session",
            exclude_edge_ids=excluded,
            now=now,
        )
```
- **Порядок неизменен для 0.6:** M51 `Reflection.run` → 0.7 читает трассы до purge → 0.6 `purge_answer_traces` (строки 1631–1641) → `answer_traces.clear()`/`last_answer_trace=None` (1642–1643). Purge/каскад 0.6 не меняются; `test_0_6_trace_cascade.py` зелёный.
- Повторный `close_session` возвращает `self.reflection` (1617–1618) — блок 0.7 не повторяется; `DreamReplay.run` дополнительно идемпотентен по `(owner_id, session_id)`.
- Явный запуск: `Dialogue.sleep_replay(*, now: datetime | None = None) -> DreamReport | None` — вызывает `DreamReplay(...).run(owner_id=self.owner_id, session_id=self.session_id, reason="explicit", now=now)` при `self.owner_id is not None and self.config.reflection.enabled` (иначе `None`); читает трассы, пока они живы (до закрытия/retention). Ошибки — как в других API: пусть пробрасываются (тесты) или debug в CLI; в `turn` не вызывается.
- `Dialogue._post_session_reflection` также сбрасывает? ничего не сбрасывает; `self.answer_traces` очищает существующий код 0.6 (1642).

---

## 6. `griga/reflection/background.py` — фон `is_idle` без цикла (P3)

```python
# griga/reflection/background.py
def is_session_idle(meta: SessionMeta, *, now: datetime) -> bool:
    """Делегирует SessionMeta.is_idle_at(now) (порог — meta.idle_threshold_seconds)."""

class BackgroundTrigger:
    """Триггер фона: только проверка is_idle по явному вызову; без потоков/цикла/таймера."""

    def __init__(
        self,
        graph: Any,
        config: Config,
        *,
        clock: TimeProvider | None = None,
    ) -> None: ...

    def check(
        self,
        *,
        session_meta: SessionMeta | None = None,
        registry: Any | None = None,
        owner_id: uuid.UUID | None = None,
        now: datetime | None = None,
    ) -> BackgroundReport:
        """
        moment = now or self.clock.now().
        if not config.reflection.enabled or not config.reflection.background_enabled:
            return BackgroundReport(skipped=True, reasons=("disabled",)).
        Кандидаты:
        - если session_meta задана и is_session_idle(session_meta, now=moment) →
          [session_meta] (владелец = owner_id or session_meta.user_id);
        - иначе если registry задан → registry.idle(moment) (SessionRegistry.idle,
          session/registry.py:84–97; порог из config.sessions.idle_threshold_seconds),
          фильтр по owner_id если задан;
        - иначе → skipped=True, reasons=("no_source",).
        Для каждого кандидата (владелец не None, config.reflection.enabled):
          - открытые гештальты владельца; если пусто → reason "no_gestalts";
          - top = decide_priority(...)[0]; should_act(top) → иначе reason "below_threshold";
          - если has_dream_replay(graph, owner_id=owner, session_id=meta.session_id) уже есть →
            reason "already_replayed";
          - иначе DreamReplay(graph, config, clock=...).run(owner_id=owner,
            session_id=meta.session_id, reason="idle", now=moment);
            replayed_sessions += (meta.session_id,).
        Возвращает BackgroundReport; граф не меняется, если ничего не запущено.
        """
```

**Интеграция в `Dialogue` (аддитивно):**
```python
    def maybe_background_reflection(
        self, *, now: datetime | None = None
    ) -> BackgroundReport:
        """Явная проверка фона (is_idle) для текущей сессии/реестра. Без цикла/потоков."""
        from griga.reflection.background import BackgroundTrigger
        trigger = BackgroundTrigger(self.graph, self.config)
        return trigger.check(
            session_meta=self.session_meta,
            registry=self.registry,
            owner_id=self.owner_id,
            now=now,
        )
```
- **Где вызывается:** только явно — из CLI/agent точки входа (до/после сессии) или командой `/reflect` (P5, урезаемо), или пользователем/агентом. **Не** вызывается из `Dialogue.turn` (там `_touch_session` сразу обновляет `last_activity_at`, `dialogue.py:690–695`) и **не** запускается по таймеру/в `__init__`.
- **`NoopBackgroundLoop`/`ManualEnvironment`** не изменяются и не используются для запуска (`tick()` → `LoopReport()`, `run_forever` → `NotImplementedError`, `is_running=False`; `environment/stubs.py:54–77`). Потоков/`sleep`/таймеров в `griga/reflection/*` нет.
- `background_min_itch` проверяется в `check` (`top[0] >= max(priority_threshold, background_min_itch)`? Канон: `top[0] >= max(config.priority_threshold, config.background_min_itch)` — при дефолтах оба 1.0). Если `should_act` уже по `priority_threshold`, используем `top[0] >= background_min_itch` как дополнительное условие фона; `should_run_dream` использует `priority_threshold`. Формулировка канона: `check` проходит, если `top is not None and top[0] >= max(config.priority_threshold, config.background_min_itch)`.

---

## 7. `griga/reflection/aggregates.py` — частная vs общая, агрегаты (P3)

```python
# griga/reflection/aggregates.py
def build_aggregate_delta(
    *,
    turns: int = 0,
    traces: Sequence[Any] = (),            # AnswerTrace | metadata-словари (только счётчики/вердикты)
    moment_reports: Sequence[MomentReport] = (),
    dream_reports: Sequence[DreamReport] = (),
    closed_gestalts: Sequence[Gestalt] = (),
) -> AggregateDelta:
    """Чистая функция: суммирует только счётчики/коды (verdict_counts, relation_counts,
    epistemic_*), без id/имён/текста/claim_hash. Ничего не читает из графа."""

class AggregateStore:
    """Запись/чтение глобальных агрегат-бакетов (service=True, scope=global, owner_id=None)."""

    def __init__(self, storage_or_graph: Any, config: Config, *, clock: TimeProvider | None = None) -> None: ...

    def record(self, delta: AggregateDelta, *, now: datetime | None = None) -> Node:
        """
        moment = now or clock.now(); накапливает counters в узел
        name="reflection_aggregate_global", NodeType.EVENT, owner_id=None, scope="global",
        origin="inferred", confidence=1.0, metadata kind="reflection_aggregate", service=True,
        schema="griga.reflection_aggregate.v1", source="reflection", owner_id=None,
        scope="global", counters (AggregateDelta.to_dict), buckets=1, updated_at=ISO.
        Запись — через безвладельческий системный граф:
          graph = storage_or_graph if isinstance(... KnowledgeGraph) and owner_id is None
                  else KnowledgeGraph(storage, owner_id=None)   # _is_user_context()=False → ACL ok
        Существующий бакет ищется по имени+NodeType.EVENT+owner_id=None; при наличии —
        storage.save_node (merge counters, updated_at), иначе graph.add_node.
        Никаких user-данных; при ошибке ACL в пользовательском графе — не пытаться обойти:
        использовать системный контекст (см. §7.1).
        """

    def snapshot(self) -> AggregateSnapshot:
        """Читает ТОЛЬКО узлы с owner_id is None and scope=="global" and kind=="reflection_aggregate"
        (проверка owner_id/scope ДО чтения metadata); суммирует counters; возвращает AggregateSnapshot."""

class GeneralReflection:
    """Общая рефлексия: принимает ТОЛЬКО AggregateSnapshot, не граф и не owner_id."""

    def __init__(self, config: Config, *, clock: TimeProvider | None = None) -> None: ...

    def run(
        self, snapshot: AggregateSnapshot, *, now: datetime | None = None
    ) -> GeneralReport:
        """
        Считает производные: totals (суммы счётчиков), ratios (доли, округление 4),
        top_relation_code (по relation_counts, tie-break — лексикографически).
        Никаких id/имён/текста/owner_id; event_id=None (запись — отдельно).
        """

def record_reflection_aggregate(
    storage_or_graph: Any, delta: AggregateDelta, *,
    config: Config | None = None, now: datetime | None = None,
) -> Node: ...

def load_aggregate_snapshot(
    storage_or_graph: Any, *, config: Config | None = None
) -> AggregateSnapshot: ...

def run_general_reflection(
    storage_or_graph: Any, config: Config, *, now: datetime | None = None
) -> GeneralReport:
    """
    snapshot = load_aggregate_snapshot(...); report = GeneralReflection(config).run(snapshot, now=now);
    если config.reflection.general_enabled: пишет/обновляет глобальный сервисный узел
    name="general_reflection_global", kind="general_reflection", schema="griga.general_reflection.v1",
    service=True, source="reflection", scope="global", owner_id=None, origin="inferred",
    metadata: totals/ratios/top_relation_code/buckets/updated_at (без id/имён/текста);
    иначе — только возвращает отчёт.
    """
```

### 7.1. Частная / общая: границы и ACL (канон)
- **Частная:** `MomentReflection`, `DreamReplay`, `apply_*` работают с `Dialogue.graph` (владельческий граф, `owner_id` задан): видны только global + user-узлы этого владельца (storage-фильтр `load_all_nodes(owner)`), `self` — только при `include_self=True`, `quarantine` — только при `include_quarantine=True`. Пишут только `scope="user"` (гештальты, `dream_replay`). Чужие `user`-узлы не читаются/не меняются. ACL/канон+зеркало/промоушен не обходятся.
- **Общая:** `GeneralReflection` **не принимает** граф/`owner_id`/`storage` — только `AggregateSnapshot`. `load_aggregate_snapshot` читает **только** глобальные бакеты (`owner_id is None and scope=="global" and metadata.kind=="reflection_aggregate"`), проверяя `owner_id`/`scope` до обращения к metadata; узлы `scope in {"user","self","quarantine","session"}` и `owner_id is not None` игнорируются. В `AggregateDelta`/бакетах/`GeneralReport` нет `owner_id`/`session_id`/UUID узлов/рёбер/`claim_hash`/имён/лемм/текста; `relation_counts` — только коды `RelationType`/`"—"`.
- **Запись глобальных узлов:** только через безвладельческий контекст (`KnowledgeGraph(storage, owner_id=None)` — `_is_user_context()` возвращает False, `graph.py:393–397`, поэтому `_check_acl_write` пропускает `scope="global", origin="inferred"`). Из пользовательского графа запись в `global` с `origin="inferred"` по-прежнему запрещена (`ScopeViolationError`); тесты это подтверждают. `quarantine` не читается/не промоутится. `general_reflection`/`reflection_aggregate` — `service=True` → `is_service_node=True`, в активацию/темы/видимые узлы не попадают (`marks.py` не меняется).
- **Кто запускает:** `AggregateStore.record`/`record_reflection_aggregate` — явный вызов после частной рефлексии (не автоматически в `close_session`, чтобы не менять побочные эффекты 0.6-тестов; `Dialogue.reflection_aggregate_delta()` — чистый расчёт для вызывающего); `run_general_reflection` — явный вызов/команда (`/reflect general` — P5, урезаемо). Таймеров нет.
- **Новые таблицы/DDL/миграции:** нет; используются `nodes`/`graph_events` (`schema.sql`), `delete_graph_events`/`delete_node` 0.6.

---

## 8. Сводка сигнатур и точек интеграции

```python
# griga/dialogue.py (аддитивно; существующие сигнатуры не меняются)
class Dialogue:
    # __init__: + self.moment_reflection = MomentReflection(self.graph, self.config)
    def _moment_reflection(self, trace: AnswerTrace) -> None: ...
    def _post_session_reflection(self, report: ReflectionReport) -> None: ...
    def sleep_replay(self, *, now: datetime | None = None) -> DreamReport | None: ...
    def maybe_background_reflection(self, *, now: datetime | None = None) -> BackgroundReport: ...
    def reflection_aggregate_delta(self, *, now: datetime | None = None) -> AggregateDelta | None: ...
```

| Точка | Что делает 0.7 | Что не меняется |
|---|---|---|
| `Dialogue.__init__` | создаёт `MomentReflection` (аддитивно) | параметры/существующие поля |
| `Dialogue._turn_body` после `_record_answer_trace` (887) | `_moment_reflection(answer_trace)` в try/except | `Dialogue.turn(self, text)`, `TurnResult`, парсинг/генерация/верификация/эпизод |
| `Dialogue.close_session` между 1630 и 1631 | `_post_session_reflection(report)`: сверка гештальтов + `DreamReplay` по решению, чтение трасс до purge | `Reflection.run` (M51), purge 0.6 (1631–1641), `answer_traces.clear()`, возврат `ReflectionReport`, идемпотентность 1617–1618 |
| `Dialogue.sleep_replay` / `maybe_background_reflection` | явные API | `turn`/`close_session` их не вызывают автоматически (кроме post-session dream внутри close_session) |
| `config.toml` / `config.py` | `[reflection]` + `ReflectionConfig` | `[sessions]`, `[tracing]`, остальные секции |
| `griga/tracing/*`, `learning/reflection.py`, `learning/episode.py`, `graph/*`, `spreader.py`, `speech/*`, `storage/*`, `schema.sql`, `logger.py`, `environment/*`, `session/*` | — | **без изменений** |

---

## 9. Логи (JSONL) 0.7

Новые шаги `Dialogue._trace` (проходят через общий санитайзер `logger.py`, без правок `logger.py`; `logs/` в `.gitignore`, в граф не пишутся — DEBT-104):
- `REFLECTION_MOMENT` — `{"opened": int, "updated": int, "closed": int, "skipped": bool, "reason": str}`.
- `GESTALT` (опционально) — `{"action": "open"|"close"|"cap", "gestalt_hash": str, "reason": str}` (только короткие строки/хэш).
- `DREAM_REPLAY` — счётчики `traces/claims_reviewed/gestalts_opened/gestalts_closed/edges_reinforced/edges_softened/skipped_excluded`, `reason`.
- `BACKGROUND_REFLECTION` — `checked_sessions/idle_sessions` (счётчики или id сессий ≤64), `replayed_sessions`, `skipped`, `reasons`.
- `GENERAL_REFLECTION` — `buckets`, `totals`/`ratios` (числа), `top_relation_code`, `skipped`.
Без сырых текстов/имён/лемм; при `include_text=false` санитайзер превратит длинные строки в `{len, sha256}`. События создаются только при реальном действии/вызове; в легаси/выкл — не эмитятся.

---

## 10. Отношение к 0.6 и retention (канон, коротко)

1. **`[tracing] retention_days = 7` не меняется** (`config.py:160–166`, `config.toml:104–112`); `purge_answer_traces`/`purge_expired_answer_traces`/`purge_answer_traces_for_user` (`tracing/service.py:234–294`) не меняются.
2. **`close_session`:** `Reflection.run` (M51) → 0.7 читает `answer_trace` до purge → `purge_answer_traces` (0.6) → очистка сессии. Purge/каскад 0.6 сохраняются; `tests/test_0_6_trace_cascade.py:240–274` зелёный; после close трасс сессии в графе 0.
3. **Межсессионная рефлексия** не читает `answer_trace` после закрытия сессии (их уже нет); носитель — гештальты (`user`) + событие `dream_replay`; гештальты purge трасс не затрагивает.
4. **Автосвип** `purge_expired_answer_traces` в 0.7 не вызывается (ни в `Dialogue.__init__`, ни в `turn`/`close_session`); явный вызов остаётся; свип — 0.9/явная команда.
5. **Новые узлы 0.7** (`gestalt`, `dream_replay`, `reflection_aggregate`, `general_reflection`) в БД — без DDL; удаление пользователя/DEBT-015 — 0.9 (хук `purge_gestalts_for_user` — опционально P5).

---

## 11. Тесты 0.7 (обязательные файлы и проверки)

| Файл (новый) | Минимум проверок |
|---|---|
| `tests/test_0_7_reflection_config.py` | `Config().reflection == ReflectionConfig(...)` дефолты; `load_config()` из `config.toml`; кастомная `[reflection]`; старый конфиг без секции → дефолты; невалидные значения (`max_open_gestalts=0`, `priority_threshold=-1`, `dream_supported_boost=0`, `dream_contradiction_penalty=0/1.1`, bool вместо int, строка вместо bool) → `ValueError`; `"reflection"` в `_KNOWN_SECTIONS`; `[sessions]`/`[tracing]` не изменились |
| `tests/test_0_7_gestalt_model.py` | `gestalt_dedup_key` детерминирован, без кириллицы/лемм/текста; `Gestalt.to/from_metadata` валидация; `open_gestalt`: `NodeType.EVENT`, `kind=="gestalt"`, `service is False`, `scope=="user"`, `origin=="inferred"`, `owner_id`, имя `gestalt_<16hex>`, нет `subject/object/label/text` и слов реплики; `owner_id=None`/`enabled=False` → не создаётся; повтор `dedup_key` → тот же узел, `occurrences/tension` растут, один `last_seen_ref` не двоится; лимит `max_open_gestalts`; `close_gestalt` (`resolved`/`confirmed`) идемпотентен; `itch_score` растёт от occurrences/now, ограничен `itch_age_cap_hours`; `decide_priority` сортировка/tie-break; `should_act`/`should_run_dream` границы; `is_service_node(gestalt) is False`, `"gestalt" not in SERVICE_NODE_KINDS`; `Spreader` на графе с гештальтом без рёбер не активирует его; `griga/tracing/marks.py` не изменён (AST/поведение) |
| `tests/test_0_7_moment_reflection.py` | `Dialogue` с `owner_id` + `MemoryStorage`: ход с неподтверждённым claim → гештальт открыт (`source_kind="answer_trace"`), `REFLECTION_MOMENT` в логе без текста; ход с `supported/soft` по тому же `dedup_key` → гештальт закрыт (`resolved`); `has_unsupported` без подробных claims → открыт с fallback-кодом; легаси `owner_id=None` → гештальтов нет, `len(graph.nodes)` и `answer_trace`-узлов как в 0.6; `inspect.signature(Dialogue.turn)` == `["self","text"]`; `TurnResult.__dataclass_fields__["answer_trace"].default is None`; ошибка в `observe` (monkeypatch) не роняет `turn`; `TurnResult` без новых полей |
| `tests/test_0_7_background_idle.py` | `SessionMeta.is_idle_at` (`last_activity_at=None` → False; ровно порог/больше; naive → `ValueError`); `SessionRegistry.idle(FakeTimeProvider)` с порогом из `config.sessions.idle_threshold_seconds`; `is_session_idle`; `BackgroundTrigger.check`: без источника → skipped; активная сессия → skipped; idle без гештальтов/ниже порога → skipped; idle + открытые гештальты → `DreamReplay` выполнен (`replayed_sessions`), повторно — `already_replayed`; `clock.advance(...)` без явного `check`/`maybe_background_reflection` граф/узлы не меняются; нет потоков (`threading.active_count` не растёт), нет `sleep`; `NoopBackgroundLoop.tick()` → нули, `run_forever` → `NotImplementedError`; `Dialogue.turn` не вызывает фон |
| `tests/test_0_7_dream_replay.py` | `DreamReplay.run` на `MemoryStorage` с `owner_id` и записанными `answer_trace`-узлами (созданными `AnswerTraceWriter`): `supported` claim с ребром → вес увеличился (`dream_supported_boost`), при ≥2 упоминаниях `asserted` → `confirmed`; `contradicted` → вес уменьшился (`dream_contradiction_penalty`), `validation="conflict"` не ставится; `gestalt_review` закрывает подходящий гештальт `resolved`, иначе `reviews += 1`, `last_reviewed_at`; рёбра из `exclude_edge_ids` не тронуты; `dream_max_ops` ограничивает; повторный запуск → тот же результат, вес не меняется второй раз; событие `kind=="dream_replay"`, `service is True`, metadata без текста/имён/лемм; `owner_id=None`/`dream_enabled=False` → `None`, граф не меняется; `should_run_dream`: нет гештальтов/трасс/ниже порога → False; `reflection.py` M51 не изменён (поведение/тесты 0.6 зелёные); нет запрещённых токенов grep 0.5 |
| `tests/test_0_7_private_general.py` | Частная: два владельца A/B — гештальты/сон-реплей A не видят и не меняют узлы/рёбра B; `self`/`quarantine` не читаются при `include_self=False`/`include_quarantine=False`; запись только `scope="user"`. Общая: `GeneralReflection.run` принимает только `AggregateSnapshot` (сигнатура без graph/owner_id); `load_aggregate_snapshot` возвращает только глобальные бакеты (`kind=="reflection_aggregate"`, `owner_id is None`, `scope=="global"`), игнорируя user/self/quarantine-узлы (включая spy-узлы, чьё metadata не должно читаться); `build_aggregate_delta` не содержит id/имён/текста/claim_hash; `AggregateDelta`/бакет/`GeneralReport` не содержат UUID/имён/текста; `record_reflection_aggregate` создаёт `scope="global"`, `owner_id=None`, `service=True`, не вызывает `ScopeViolationError`; попытка записать `global`+`inferred` из пользовательского графа по-прежнему `ScopeViolationError`; `general_reflection` — `global`+`service=True`; `test_0_2_*`/карантин зелёные |
| `tests/test_0_7_two_phase_retention.py` | Интеграция: ход с неподтверждённым claim → гештальт (фаза A) + `answer_trace`-узел; `close_session()`: `report` M51 не None, 0.7 прочитал трассу до purge (гештальт закрыт/обновлён, `dream_replay` создан по решению), затем 0.6 purge удалил узел трассы этой сессии и его события, `dialogue.answer_traces == []`, `last_answer_trace is None`; гештальт и `dream_replay` живы после close; трасса другой сессии/владельца жива; повторный `close_session` возвращает тот же `report`, не плодит узлы; `config.tracing.retention_days == 7` и `load_config` без изменений; `purge_expired_answer_traces` не вызывается автоматически (monkeypatch/счётчик); легаси `owner_id=None` — как 0.6 (гештальтов/dream нет); `test_0_6_trace_cascade.py` зелёный |

**Существующие тесты:** не переписывать/не ослаблять; прогнать полный `pytest -q -o addopts=` (`1333 + новые passed, 0 failed, 0 skipped`), `[pg]` (`7 passed` или явный skip-фиксация), `tests/test_0_5_realizer_regression.py` + `tests/test_m45_dialog_regression.py` (25/25 sha = baseline), `capture_regression_baseline.py --check` (CHECK OK), `test_0_6_*.py` (48), `test_0_5_no_llm.py`, `test_0_5_russian_only.py`, `test_0_5_construction_nodes.py` (175/36), `test_0_3_no_direct.py`, `test_0_4_logs.py`, `test_0_5_logs_plan.py`, `test_0_4_scope_origin.py`, `test_0_2_*`, `test_spreader.py`, `test_m50_*`, `test_m20_causality.py`, `test_m39_penguins.py`.

---

## 12. Карта файлов 0.7

**Новые файлы (код):**
- `griga/reflection/__init__.py` — реэкспорт (без тяжёлых импортов).
- `griga/reflection/models.py` — константы, `Gestalt`, `MomentReport`, `BackgroundReport`, `DreamReport`, `AggregateDelta`, `AggregateSnapshot`, `GeneralReport`, `gestalt_dedup_key`, `itch_score`, `decide_priority`, `should_act`, `should_run_dream`, `build_aggregate_delta` (чистые).
- `griga/reflection/gestalt.py` — `gestalt_node_name`, `load_gestalt`, `is_gestalt_node`, `list_gestalts`, `find_open_gestalts`, `find_gestalt_by_dedup`, `open_gestalt`, `close_gestalt`, `apply_trace_to_gestalts`, `apply_reflection_report_to_gestalts`, (опц.) `purge_gestalts_for_user`.
- `griga/reflection/moment.py` — `MomentReflection` (фаза A).
- `griga/reflection/dream.py` — `DreamDecision`, `DreamReplay`, `has_dream_replay`.
- `griga/reflection/background.py` — `is_session_idle`, `BackgroundTrigger`.
- `griga/reflection/aggregates.py` — `AggregateStore`, `GeneralReflection`, `record_reflection_aggregate`, `load_aggregate_snapshot`, `run_general_reflection`.

**Изменяемые файлы (код/конфиг):**
- `griga/config.py`, `config.toml` — `ReflectionConfig`, `[reflection]`, `_KNOWN_SECTIONS`, парсинг/валидация.
- `griga/dialogue.py` — `self.moment_reflection` в `__init__`, `_moment_reflection` и вызов в `_turn_body` после строки 887, `_post_session_reflection` и вставка в `close_session` между 1630 и 1631, `sleep_replay`, `maybe_background_reflection`, `reflection_aggregate_delta`.
- **Опционально (P5, урезаемо):** `griga/interfaces/cli.py` (`/reflect`), `griga/interfaces/agent.py` (только если успеваем).

**Новые тесты:** `tests/test_0_7_reflection_config.py`, `test_0_7_gestalt_model.py`, `test_0_7_moment_reflection.py`, `test_0_7_background_idle.py`, `test_0_7_dream_replay.py`, `test_0_7_private_general.py`, `test_0_7_two_phase_retention.py`.

**Не меняются:** `griga/learning/reflection.py`, `griga/learning/episode.py`, `griga/tracing/*` (+`marks.py`, `explain_templates.json`), `griga/graph/*`, `griga/thinking/spreader.py`, `griga/speech/*`, `griga/storage/*`, `griga/storage/schema.sql`, `griga/logger.py`, `griga/session/*`, `griga/environment/*`, `griga/body/*`, `griga/memory/users.py`, `griga/perception/*`, `.env`, baseline 0.1, `30-regression-realizer.json`.

---

## 13. Сообщения/ошибки (стабильные строки)

- `ValueError("gestalt metadata is invalid: <key>")` — `Gestalt.from_metadata`/`load_gestalt`.
- `ValueError("now must be timezone-aware")` — `itch_score`/`is_session_idle`/`BackgroundTrigger`/`DreamReplay` при naive `now`.
- `ValueError("reflection.<field> ...")` — валидация `[reflection]`.
- `ValueError("aggregate metadata is invalid: <key>")` — `AggregateDelta.from_dict`/`AggregateSnapshot`.
- Новых пользовательских текстов-ответов в `.py` нет; в тестах не использовать запрещённые grep 0.5 токены.

---

## 14. Что НЕ делаем в 0.7 (границы)

Phase 2/3 (полная self-модель, воспитание/отношения, математическое доказательство гештальта, мышление/выбор действия, фоновый цикл); trust 0.8; хвосты/DEBT-015 0.9; генеративная модель (удалена в 0.5); en/zh; потоки/диск/гормоны; новые `NodeType`/таблицы/DDL/миграции; новые интенты/конструкции (36/175); изменение `Dialogue.turn`/`TurnResult`/контракта 0.4–0.6; изменение `marks.py`/`service`-фильтра 0.6; изменение `retention_days=7`/purge в `close_session`; автосвип `purge_expired_answer_traces`; рефлексия по расписанию/таймеру/фон. циклу; запись в рабочую БД; перезапись baseline; ADR 0.2–0.6 и живые доки (зона пользователя/0.9).
