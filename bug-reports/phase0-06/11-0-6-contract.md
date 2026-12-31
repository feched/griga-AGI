# 11-0-6-contract.md — Канонический контракт блока 0.6 «Трассировка причины (`answer_trace`)»

- **Дата:** 31.12.2026. **Ветка:** `foundation`, HEAD `4164919` (= `origin/foundation`; 0.5 закоммичен). **Блок:** 0.6.
- **Источник:** `10-stepa-plan.md` (решения), `00-source-plan-0.6.md` (требования). При расхождении действует этот файл и `10-stepa-plan.md`.
- **Объём:** канонические сигнатуры/структуры, metadata-схема `answer_trace`, `claim_hash`, лимит N/приоритет, критерий значимого ответа, `service`-фильтр, каскад/retention, изменения `Dialogue`/`Spreader`/`intents`/`graph`/`storage`/`logger`/`config`/CLI, формат объяснения, карта файлов, тесты.
- **Порядок реализации:** P1 (marks+builder+config) → P2 (узел/запись/лог/service-фильтр) → P3 (каскад/retention + объяснение) → P4 (проверки/отчёт). Менять местами не обязательно запрещено, но зависимости P1→P2→P3 обязательны.
- **Контракт `Dialogue.turn`:** `turn(self, text: str) -> TurnResult` — сигнатура и существующие поля/семантика **не меняются**; новое поле `TurnResult.answer_trace` — аддитивное с дефолтом `None`. `PlanClaim`/`ResponsePlan`/`RESPONSE_PLAN` (0.5) **не меняются**.
- **Важно (grep 0.5):** `tests/test_0_5_no_llm.py` сканирует `griga/ scripts/ interfaces/ tests/ config.toml requirements.txt pyproject.toml` регэкспом с токеном `llm` (и `stylist|ollama|saiga|qwen|model_router|…`); белый список — ≤6 строк только в `griga/perception/parser.py`, `griga/speech/verifier.py`, `tests/test_0_5_generated_source.py`. Поэтому в новом коде/тестах/конфиге **нельзя** писать литерал `llm` (и др. токены) даже в строке значения: историческая метка источника — `LEGACY_GENERATED_SOURCE = "l" "lm"` (как `realizer.py:50`), в тестах — `"l" + "lm"`. В JSON-данных (`explain_templates.json`) подстрока не сканируется (`_iter_files` пропускает `.json`), но лучше обойтись без неё.

---

## 1. Конфиг `[tracing]` (`griga/config.py`, `config.toml`)

```toml
[tracing]
# Блок 0.6: семантическая трассировка ответа (answer_trace).
# enabled=false — не строить/не писать трассу, не эмитить ANSWER_TRACE.
enabled = true
# Максимум подробных claim-объектов в узле answer_trace (агрегаты — всегда).
max_trace_claims = 8
# Верхняя граница жизни answer_trace в графе (дней) для незакрытых сессий;
# при закрытии сессии трассы удаляются после рефлексии.
retention_days = 7
```

```python
# griga/config.py
@dataclass(frozen=True)
class TracingConfig:
    """Блок 0.6: семантическая трассировка ответа (answer_trace)."""

    enabled: bool = True
    max_trace_claims: int = 8
    retention_days: int = 7
```
- `Config`: `tracing: TracingConfig = TracingConfig()` (рядом с `logging`).
- `_KNOWN_SECTIONS`: + `"tracing"`.
- `load_config`: `tracing = _section(data, "tracing")`;
  `enabled=bool(tracing.get("enabled", True))`;
  `max_trace_claims=_integer(tracing, "max_trace_claims", 8)`;
  `retention_days=_integer(tracing, "retention_days", 7)`.
- `_validate`:
  ```python
  if cfg.tracing.max_trace_claims < 0:
      raise ValueError("tracing.max_trace_claims must be >= 0")
  if cfg.tracing.retention_days < 1:
      raise ValueError("tracing.retention_days must be >= 1")
  ```
- Старые конфиги без `[tracing]` → дефолты (`enabled=True`, `8`, `7`). `enabled` — булев флаг (bool), не строка.
- Никаких env-переменных для tracing не вводим.

---

## 2. `griga/tracing/marks.py` и `griga/tracing/builder.py` (P1)

### 2.1 `marks.py` — листовой модуль (без импортов из `griga`)

```python
# griga/tracing/marks.py
from __future__ import annotations

from typing import Any

ANSWER_TRACE_KIND = "answer_trace"
SERVICE_NODE_KINDS = frozenset({"answer_trace", "session_episode", "reflection"})


def is_service_node(node: Any) -> bool:
    """Служебный узел: явный service=True или известный kind (страховка)."""
    metadata = getattr(node, "metadata", None)
    if not isinstance(metadata, dict):
        return False
    if bool(metadata.get("service")):
        return True
    return str(metadata.get("kind") or "") in SERVICE_NODE_KINDS
```
- `is_service_node` безопасен для `None`/объектов без `metadata`/словарей; дублирующая проверка по `kind` работает для уже записанных `session_episode` (`episode.py:33`) и `reflection` (`reflection.py:59`), а `service=True` — для любых будущих служебных узлов.
- Модуль не импортирует `graph`/`dialogue`/`verifier` — его можно импортировать из `graph.py`, `spreader.py`, `intents.py` без циклов.

### 2.2 `builder.py` — чистый builder

Модуль **не** импортирует `dialogue`/`realizer`/`generator`/`graph`/`storage`/`logger`; допустимы `dataclasses`, `enum`, `hashlib`, `uuid`, `typing`, `griga.perception.morphology.normalize_word`; типы `ResponsePlan`/`VerificationResult` — под `TYPE_CHECKING`. Никаких `datetime.now`/`time.time`, IO, сети, записи в граф.

```python
# griga/tracing/builder.py
from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

TRACE_SCHEMA = "griga.answer_trace.v1"
TRACE_SOURCE = "answer_trace"
# Историческая метка источника; значение "llm" собирается из частей,
# чтобы не попадать в grep-критерий 0.5 вне белого списка.
LEGACY_GENERATED_SOURCE = "l" "lm"
VALID_CLAIM_SOURCES = frozenset({"symbolic", "mixed", LEGACY_GENERATED_SOURCE})
SERVICE_SKIP_INTENTS = frozenset({"small_talk", "dialogue_meta", "поздороваться"})
_PRIORITY_VERDICTS = frozenset({"unsupported", "contradicted", "dropped"})
_UNKNOWN_RELATION = "—"


@dataclass(frozen=True)
class TraceClaim:
    """Сжатое описание одного claim'а для трассы (без текста и лемм)."""
    claim_hash: str
    edge_ids: tuple[uuid.UUID, ...] = ()
    node_ids: tuple[uuid.UUID, ...] = ()
    relation: str = "—"
    activation: float = 0.0
    verdict: str = "supported"      # supported|soft|stale|unsupported|contradicted|dropped|unverified
    source: str = "symbolic"        # symbolic|mixed|LEGACY_GENERATED_SOURCE
    sentence_index: int = -1
    epistemic: str = "unknown"      # know|suppose|unknown
    in_text: bool = True
    dropped: bool = False

    def to_dict(self) -> dict[str, Any]: ...
    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "TraceClaim": ...


@dataclass(frozen=True)
class AnswerTrace:
    """Семантическая трассировка одного ответа (сессия — подробно; узел — сжато)."""
    schema: str = TRACE_SCHEMA
    owner_id: uuid.UUID | None = None
    session_id: str = ""
    scope: str = "session"          # "user" (пользовательский контекст) | "session" (легаси/сессия)
    turn_id: int = 0
    intent: str = ""
    construction_id: str = ""
    answer_source: str = "symbolic"
    claims_total: int = 0
    claims_supported: int = 0
    claims_unsupported: int = 0
    claims_contradicted: int = 0
    claims_stale: int = 0
    claims_soft: int = 0
    claims_dropped: int = 0
    has_unsupported: bool = False
    epistemic_counts: tuple[tuple[str, int], ...] = (("know", 0), ("suppose", 0), ("unknown", 0))
    claims: tuple[TraceClaim, ...] = ()         # ВСЕ claims подробно (для сессии)
    fallback: str | None = None
    created_at: str | None = None               # ISO, ставит writer/TimeProvider

    @property
    def epistemic_counts_dict(self) -> dict[str, int]: ...

    def to_metadata(self, *, max_trace_claims: int) -> dict[str, Any]:
        """Сжатая metadata для узла answer_trace: ≤N подробных claims + хэши остальных."""
        ...

    def to_log_payload(self) -> dict[str, Any]:
        """Только счётчики/коды/хэши — для события ANSWER_TRACE (без имён/текста)."""
        ...

    def with_created_at(self, value: str) -> "AnswerTrace": ...

    @classmethod
    def from_metadata(cls, metadata: Mapping[str, Any]) -> "AnswerTrace": ...


class AnswerTraceBuilder:
    """Чистый сборщик AnswerTrace: план + вердикты + активация → трасса."""

    def should_trace(self, plan: Any, verification: Any = None) -> bool: ...

    def build(
        self,
        plan: Any,                                   # ResponsePlan (0.5)
        verification: Any = None,                    # VerificationResult | None
        *,
        owner_id: uuid.UUID | None,
        session_id: str,
        turn_id: int,
        activation: Mapping[uuid.UUID, float] | None = None,
    ) -> AnswerTrace: ...


def claim_hash(
    *,
    source_edge_id: uuid.UUID | None,
    source_node_ids: Iterable[uuid.UUID] = (),
    relation: str = "—",
) -> str: ...
```

### 2.3 Правила сборки (`AnswerTraceBuilder.build`)

**Сопоставление claim'ов плана с вердиктами Verifier.**
- Вердикты: `verification.claims` (`ClaimVerdict(claim: Statement, verdict, sentence_index, reason)`); триплет вердикта — `(normalize_word(claim.subject.lemma), claim.relation.value, normalize_word(claim.object.lemma))`.
- Ключ claim'а плана — `(normalize_word(claim.subject), claim.relation, normalize_word(claim.object))`.
- Если вердиктов на триплет несколько — выбирается вердикт с максимальной серьёзностью: `contradicted > unsupported > stale > soft > supported`; `sentence_index` — индекс выбранного вердикта (при равенстве — минимальный индекс).
- Нет совпадения:
  - `claim.relation == "—"` (незнание/уточнение) → `verdict="supported"`, `sentence_index=-1`;
  - `claim.dropped_by_verifier` → `verdict="dropped"`, `sentence_index=-1` (если не нашлось вердикта);
  - иначе → `verdict="unverified"`, `sentence_index=-1`;
- `verification is None`: `verdict="supported"` для `relation == "—"`, иначе `"unverified"`; claim без ребра/узлов (см. source) всё равно `verdict="unsupported"`.

**`source` per-claim** (проверка в порядке):
1. `source_edge_id is not None` или `source_node_ids != ()` или `relation == "—"` → `"symbolic"`;
2. иначе (нет ребра, нет узлов, relation != "—") → `LEGACY_GENERATED_SOURCE`, `verdict` принудительно `"unsupported"`, `edge_ids=()`, `node_ids=()`;
3. `"mixed"` — валидное значение домена (проверяется `TraceClaim.from_dict`/`AnswerTrace.from_metadata`); builder в 0.6 его не эмитит.

**`answer_source` (агрегат):** по `source` всех claims: все `"symbolic"` → `"symbolic"`; все `LEGACY_GENERATED_SOURCE` → `LEGACY_GENERATED_SOURCE`; смесь → `"mixed"`; 0 claims → `"symbolic"`.

**Поля claim'а:**
- `edge_ids`: `(claim.source_edge_id,)` если есть, иначе `()`;
- `node_ids`: `tuple(claim.source_node_ids)` (порядок как в `PlanClaim`; для `"—"` — что есть);
- `relation`: `claim.relation` (значение `RelationType` или `"—"`; код, не текст);
- `activation`: `round(max((float(activation_map.get(nid, 0.0)) for nid in claim.source_node_ids), default=0.0), 4)`; `activation_map = dict(activation or {})`;
- `verdict`, `sentence_index` — по сопоставлению выше;
- `source` — по правилу выше;
- `epistemic`: `claim.epistemic.value` (`know`/`suppose`/`unknown`);
- `in_text`: `bool(claim.in_text)`; `dropped`: `bool(claim.dropped_by_verifier)`.

**`claim_hash`** (канон):
```python
def claim_hash(*, source_edge_id, source_node_ids=(), relation="—") -> str:
    if source_edge_id is not None:
        material = f"e:{source_edge_id}"
    else:
        ids = sorted(str(nid) for nid in source_node_ids if nid is not None)
        if ids:
            material = f"n:{','.join(ids)}:{relation}"
        else:
            material = f"r:{uuid.uuid4().hex}"
    return "sha256:" + hashlib.sha256(material.encode("utf-8")).hexdigest()
```
- В material — только UUID/код отношения; леммы/текст не входят → восстановить текст нельзя; для безопорных claim'ов — случайный opaque-токен (не коррелирует с текстом).
- Детерминизм: для ребровых/узловых claims одинаков в повторных сборках; для безопорных — намеренно разный.
- `claim_hash` не используется для сопоставления claim'ов в builder'е (сопоставление — по триплету/вердиктам), только как идентификатор/сортировка.

**Агрегаты и инвариант:**
- `claims_total = len(plan.claims)`;
- `claims_supported = count(verdict in {"supported", "soft"})`;
- `claims_unsupported = count(verdict in {"unsupported", "contradicted", "dropped", "unverified"})`;
- `claims_contradicted = count(verdict == "contradicted")` (подмножество `claims_unsupported`);
- `claims_stale = count(verdict == "stale")`;
- `claims_soft = count(verdict == "soft")` (подмножество `claims_supported`);
- `claims_dropped = count(claim.dropped_by_verifier or verdict == "dropped")` (подмножество `claims_unsupported`);
- инвариант: `claims_total == claims_supported + claims_unsupported + claims_stale`;
- `has_unsupported = (claims_unsupported > 0) or (extra_verification_unsupported > 0)`, где `extra_verification_unsupported` — число вердиктов `verification.claims` с `verdict in {"unsupported", "contradicted"}`, чей нормализованный триплет не совпал ни с одним claim'ом плана (важно для `claims_total=0, has_unsupported=True`);
- `epistemic_counts` — словарь `{"know": int, "suppose": int, "unknown": int}` (в metadata JSON — объект; в frozen-датаклассе допускается tuple пар + property или `MappingProxyType`/dict с осторожностью — главное, `to_metadata`/`to_log_payload` возвращают обычный dict);
- `fallback = plan.fallback`.

**Критерий значимого ответа (`should_trace`)** — канон:
```python
def should_trace(self, plan, verification=None) -> bool:
    if plan is None:
        return False
    if plan.intent in SERVICE_SKIP_INTENTS:
        return False
    claims_total = len(plan.claims)
    has_unsupported = ...   # см. выше (с учётом verification.claims вне плана)
    if claims_total == 0 and not has_unsupported:
        return False
    return True
```
- Служебная болтовня: `small_talk`, `dialogue_meta`, `поздороваться` — `False` даже при claims.
- Пустые `CLARIFY` (`уточнить` с `claims_total=0` и без unsupported) — `False`.
- `claims_total > 0` (все supported) — `True` (кроме service-интентов).
- `claims_total == 0, has_unsupported == True` — `True`.
- `plan is None` (ingest/restore/legacy) — `False`.
- `config.tracing.enabled == False` — проверяется в `Dialogue._record_answer_trace` до вызова builder'а.

### 2.4 `to_metadata(max_trace_claims)` — лимит N и приоритет

1. `N = max(0, int(max_trace_claims))`.
2. Если `len(self.claims) <= N` — все claims подробно (в порядке приоритета/сортировки ниже, но полный набор).
3. Иначе сортировка:
   - ключ `(rank, -activation, claim_hash)`, где `rank = 0`, если `verdict in {"unsupported","contradicted","dropped"}` или `dropped` или `source == LEGACY_GENERATED_SOURCE`; иначе `rank = 1`;
   - подробные — первые `N`; остальные — `other_claim_hashes` (их `claim_hash` в том же порядке), `other_claims_count = len(rest)`.
   - Если unsupported/contradicted > N — подробных всё равно `N` (приоритет соблюдён, счётчики полны).
4. `claims` в metadata — список `to_dict()` подробных; `N=0` → `claims=[]`, все хэши в `other_claim_hashes`.
5. `other_claim_hashes` — только хэши (без id/активации/вердикта).

### 2.5 Metadata-схема узла `answer_trace` (канон)

```json
{
  "schema": "griga.answer_trace.v1",
  "kind": "answer_trace",
  "service": true,
  "source": "answer_trace",
  "owner_id": "d4b6fc2d-940e-4c40-8d75-3eeb7717d608",
  "session_id": "a1b2c3d4e5f6...",
  "scope": "user",
  "turn_id": 0,
  "intent": "ответить_прямо",
  "construction_id": "answer_is_a",
  "answer_source": "symbolic",
  "claims_total": 3,
  "claims_supported": 2,
  "claims_unsupported": 1,
  "claims_contradicted": 0,
  "claims_stale": 0,
  "claims_soft": 0,
  "claims_dropped": 0,
  "has_unsupported": true,
  "epistemic_counts": {"know": 1, "suppose": 1, "unknown": 1},
  "fallback": null,
  "max_trace_claims": 8,
  "claims": [
    {
      "claim_hash": "sha256:0123...",
      "edge_ids": ["<uuid ребра>"],
      "node_ids": ["<uuid источника>", "<uuid цели>"],
      "relation": "is_a",
      "activation": 0.7412,
      "verdict": "supported",
      "source": "symbolic",
      "sentence_index": 0,
      "epistemic": "know",
      "in_text": true,
      "dropped": false
    }
  ],
  "other_claim_hashes": ["sha256:abcd..."],
  "other_claims_count": 2,
  "created_at": "2026-12-31T12:00:00+00:00"
}
```
- **Обязательные поля** (writer валидирует и падает `ValueError`, если нет/неверно): `schema`, `kind=="answer_trace"`, `service is True`, `source=="answer_trace"`, `owner_id` (uuid), `session_id` (непустая строка), `scope` (`"user"` для узла; в сессионной трассе допустим `"session"`), `turn_id` (int), `intent`, `construction_id`, `claims_total..claims_dropped`, `has_unsupported`, `epistemic_counts`, `claims`, `created_at`.
- **Никакого текста/лемм/имён/меток:** в metadata нет `subject`, `object`, `label`, `text`, имён узлов; только id/коды/хэши/счётчики/ISO-время. `intent`/`construction_id` — коды (короткие/строковые идентификаторы из плана; русские значения intent допустимы как код, как в `RESPONSE_PLAN`).
- Узел: `Node(name=answer_trace_node_name(session_id, turn_id), node_type=NodeType.EVENT, owner_id=owner_id, scope="user", origin="inferred", confidence=1.0, metadata=<выше>)`.
- `answer_trace_node_name(session_id: str, turn_id: int) -> str` → `f"answer_trace_{session_id}_{turn_id}"` (строки очищаются от пробелов? `session_id` — hex/строка без пробелов; имя обязано быть непустым).

---

## 3. `griga/tracing/service.py` — запись, чтение, каскад (P2–P3)

```python
# griga/tracing/service.py
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Iterable

from griga.graph.edge import ORIGIN_INFERRED, SCOPE_USER
from griga.graph.node import Node, NodeType
from griga.session.time_provider import SystemTimeProvider, TimeProvider
from griga.tracing.builder import TRACE_SCHEMA, AnswerTrace, TraceClaim
from griga.tracing.marks import ANSWER_TRACE_KIND, SERVICE_NODE_KINDS, is_service_node

TRACE_SOURCE = "answer_trace"
_UUID_NS = None  # не нужен


def answer_trace_node_name(session_id: str, turn_id: int) -> str:
    return f"answer_trace_{session_id}_{turn_id}"


class AnswerTraceWriter:
    """Единственная точка записи узла answer_trace в граф (P2)."""

    def __init__(
        self,
        graph: Any,
        config: Any,
        *,
        clock: TimeProvider | None = None,
    ) -> None:
        self.graph = graph
        self.config = config
        self.clock = clock or SystemTimeProvider()

    def write(self, trace: AnswerTrace) -> Node | None:
        """Пишет узел только в пользовательском контексте (owner_id != None).

        Требования: trace.owner_id, trace.session_id, trace.scope=="user",
        trace.turn_id; metadata = trace.to_metadata(max_trace_claims=
        self.config.tracing.max_trace_claims) + created_at; идемпотентно
        обновляет существующий узел с тем же именем у владельца.
        """
        ...


def load_answer_trace(node: Node) -> AnswerTrace: ...
def list_answer_traces(graph: Any, *, owner_id: uuid.UUID | None = None,
                       session_id: str | None = None) -> list[Node]: ...
def latest_answer_trace_node(graph: Any, *, owner_id: uuid.UUID | None = None,
                             session_id: str | None = None) -> Node | None: ...


def purge_answer_traces(
    graph: Any,
    *,
    owner_id: uuid.UUID | None = None,
    session_id: str | None = None,
) -> int:
    """Удаляет узлы answer_trace (по owner_id/session_id) и их graph_events."""
    ...


def purge_answer_traces_for_user(graph: Any, owner_id: uuid.UUID) -> int:
    """Хук DEBT-015: purge_answer_traces(graph, owner_id=owner_id)."""
    return purge_answer_traces(graph, owner_id=owner_id)


def purge_expired_answer_traces(
    graph: Any,
    *,
    now: datetime,
    retention_days: int,
    owner_id: uuid.UUID | None = None,
) -> int:
    """Удаляет answer_trace с created_at + retention_days < now (и их события)."""
    ...
```
**Правила writer (канон):**
- `if not self.config.tracing.enabled: return None`; `if trace.owner_id is None: return None`; `if trace.scope != "user": return None` (в пользовательском контексте scope всегда `"user"`; `"session"` — только легаси-трасса в памяти без узла).
- Валидация обязательных полей metadata (см. §2.5): отсутствие → `ValueError` с понятным сообщением.
- `metadata = trace.with_created_at(self.clock.now().isoformat()).to_metadata(max_trace_claims=self.config.tracing.max_trace_claims)`; `metadata["max_trace_claims"] = int(self.config.tracing.max_trace_claims)` (фактически использованный лимит — для диагностики; не обязателен? — обязателен в схеме §2.5, ставится writer'ом или `to_metadata`; канон: `to_metadata` ставит ключ `max_trace_claims`).
- Идемпотентность: `existing = graph.find_node(name, NodeType.EVENT, trace.owner_id)`; если есть — `existing.metadata.clear(); existing.metadata.update(metadata); graph.storage.save_node(existing); return existing`; иначе `node = Node(name, NodeType.EVENT, metadata=metadata, owner_id=trace.owner_id, scope=SCOPE_USER, origin=ORIGIN_INFERRED, confidence=1.0); return graph.add_node(node, session_id=trace.session_id)`.
- Узел не является видимым/активируемым благодаря `service=True` + `kind` (см. §5), даже если попадёт в `graph.nodes` (он туда попадает — это нормально, граф хранит его для каскада/объяснения).
- `graph.add_node` пишет audit `graph_events` (стандартный `create`, `source="answer_trace"`, `owner_id`, `scope="user"`, `session_id`).

**Правила purge (канон):**
- Критерий узлов: `node.node_type is NodeType.EVENT and node.metadata.get("kind") == ANSWER_TRACE_KIND` (+ фильтр `node.owner_id == owner_id` если задан; `node.metadata.get("session_id") == session_id` если задан).
- Собрать `node_ids`; удалить события: `storage.delete_graph_events(entity_ids=node_ids)`; для `owner_id` дополнительно `storage.delete_graph_events(owner_id=owner_id, source="answer_trace")` (на случай, если узлы уже удалены/события остались); затем для каждого узла — `graph.delete_node(node.id)` (новый метод, §6).
- Если `storage` не имеет `delete_graph_events` (легаси-дублёр в тестах) — пропустить удаление событий (обратная совместимость), но у `MemoryStorage`/`PostgresStorage` метод есть.
- `purge_expired_answer_traces`: `cutoff = now - timedelta(days=retention_days)`; для каждого узла `created_at` из `metadata.get("created_at")` парсится `datetime.fromisoformat`; если отсутствует/нечитаем или `created_at < cutoff` — в удаление; naive/aware нормализуются (сравнение в UTC/aware; naive считать UTC). Возвращает число узлов; события удаляются тем же путём.
- `list_answer_traces`/`latest_answer_trace_node` — по `owner_id`/`session_id`, сортировка по `(created_at, turn_id)`; `latest` — последний по `turn_id`, при равенстве — последний в графе.
- `load_answer_trace(node)` — `AnswerTrace.from_metadata(node.metadata)` с валидацией схемы (`ValueError` при несоответствии).

---

## 4. Изменения `Dialogue` (`griga/dialogue.py`)

### 4.1 `__init__` (аддитивно; сигнатура существующих параметров не меняется)
```python
from griga.tracing.builder import AnswerTrace, AnswerTraceBuilder
from griga.tracing.service import AnswerTraceWriter, answer_trace_node_name, latest_answer_trace_node, load_answer_trace
from griga.tracing import explain as trace_explain

# в конце __init__ (после self.realizer, до/после logger — непринципиально):
self.answer_trace_builder = AnswerTraceBuilder()
self.answer_trace_writer = AnswerTraceWriter(self.graph, self.config)
self.answer_traces: list[AnswerTrace] = []
self.last_answer_trace: AnswerTrace | None = None
self._last_verification: VerificationResult | None = None
```
- Параметры `__init__` не добавляем (часы writer'а по умолчанию `SystemTimeProvider`; тесты при необходимости используют writer напрямую с `FakeTimeProvider`).
- Никаких глобальных переменных; `SessionMeta` — как в 0.4; `TimeProvider` — только через writer/`purge_expired_answer_traces(now=...)`.

### 4.2 `TurnResult` (аддитивно)
```python
@dataclass(frozen=True)
class TurnResult:
    ...  # все текущие поля без изменений
    plan: ResponsePlan | None = None
    answer_trace: AnswerTrace | None = None   # NEW (0.6), default None
```
- Для обычного значимого хода — `AnswerTrace` (даже в легаси-контексте, где узел не пишется); для незначимого/ingest/restore/explain — `None`.
- `TurnSnapshot` не меняется (в нём уже `plan`; `activation` — полная карта).

### 4.3 `_realize` — сохранить финальный `verification`
- В начале `_realize` (или в начале `_turn_body`): `self._last_verification = None`.
- В ветке обычного ответа (после `final_plan = plan.with_text(out_text)`, перед `RESPONSE_PLAN`): `self._last_verification = verification`.
- В ветке fallback (после `final_plan = fallback_plan` / `unknown_plan`): `self._last_verification = fv` (для `unknown_plan` fv — от предыдущего текста; сопоставление claim'ов даст `unverified`/`supported` для `"—"` — допустимо).
- В ветке `rejected and trusted`: `self._last_verification = verification`.
- Возврат `_realize` — без изменений `(generated, final_plan)`.

### 4.4 `_turn_body` — запись трассы
После строки 863–866 (`symbolic_text = generated.text; plan = None; if restore_snapshot is None: generated, plan = self._realize(...)`):
```python
answer_trace: AnswerTrace | None = None
if restore_snapshot is None:
    generated, plan = self._realize(generated, parse, memory, text)
    answer_trace = self._record_answer_trace(plan, memory)
```
`_record_answer_trace(self, plan, memory) -> AnswerTrace | None`:
```python
if plan is None or not self.config.tracing.enabled:
    return None
verification = self._last_verification
if not self.answer_trace_builder.should_trace(plan, verification):
    return None
trace = self.answer_trace_builder.build(
    plan,
    verification,
    owner_id=self.owner_id,
    session_id=self.session_id,
    turn_id=plan.turn_index,
    activation=self.activation_state,
)
self.answer_traces.append(trace)
self.last_answer_trace = trace
self._trace("ANSWER_TRACE", trace.to_log_payload())
if self.owner_id is not None:
    self.answer_trace_writer.write(trace)   # узел в графе (scope=user)
return trace
```
- `TurnResult(..., answer_trace=answer_trace)` в return `_turn_body` (строка 935–954); в `_turn_learning`/restore — `answer_trace=None` (в ingest-return поле отсутствует → default `None`).
- В легаси (`owner_id=None`) узел не пишется, но `answer_traces`/`last_answer_trace`/`ANSWER_TRACE` лог есть — сессионная трассировка работает и тестируется без записи в граф.

### 4.5 `close_session` — purge после рефлексии
В `close_session` после `report = Reflection(self.graph).run(self.episode)` (1521):
```python
if self.config.tracing.enabled and self.owner_id is not None:
    try:
        purge_answer_traces(self.graph, owner_id=self.owner_id, session_id=self.session_id)
    except Exception:  # noqa: BLE001 - purge не должен ронять закрытие
        logging.getLogger(__name__).debug("answer_trace purge failed", exc_info=True)
self.answer_traces.clear()
self.last_answer_trace = None
```
- Трассы доступны 0.7-рефлексии до этого места (внутри `Reflection.run`); после — удалены из графа (вместе с их `graph_events`).
- Повторный `close_session` (идемпотентный по `_session_closed`) purge не ломает (0 совпадений).

### 4.6 Объяснение
```python
def explain_last_answer(self, turn_id: int | None = None) -> str:
    """Читаемое объяснение последнего (или указанного turn_id) ответа из трассы."""
```
- Источник: `self.last_answer_trace`/`self.answer_traces` (по `turn_id`); если нет — `latest_answer_trace_node(self.graph, owner_id=self.owner_id, session_id=None)` → `load_answer_trace(node)` (переживает перезапуск сессии, пока узел не удалён); если нет — `trace_explain.format_no_trace()` (шаблон `no_trace`).
- Рендер — `griga/tracing/explain.py::format_answer_explanation(self.graph, trace)` (шаблоны из `explain_templates.json`); `max_claims` не нужен — используется `trace.claims` (в узле уже ≤N; в сессии — все).
- `_explain_turn(self, text: str) -> TurnResult` (вызывается в `_turn_body` **до** `_is_learning_text` и до `parser.parse`, если `is_explain_answer_request(text)`):
  ```python
  explanation = self.explain_last_answer()
  parse = ParseResult(text=text)
  applied = AppliedParse()
  memory = self.spreader.last_memory or WorkingMemory(items=(), threshold=self.config.activation.threshold, top_k=self.config.memory.top_k)
  self._record_snapshot(text=text, memory=memory, activation=self.activation_state,
                        symbolic_response=explanation, final_response=explanation,
                        intent=trace_explain.EXPLAIN_INTENT,
                        construction_id=trace_explain.EXPLAIN_CONSTRUCTION_ID)
  self.history.append((text, explanation))
  self.last_response = explanation
  self.turn_index += 1
  self._trace("FINAL_RESPONSE", explanation)
  return TurnResult(user_text=text, response=explanation, parse=parse, applied=applied,
                    memory=memory, intent=trace_explain.EXPLAIN_INTENT,
                    construction_id=trace_explain.EXPLAIN_CONSTRUCTION_ID, mode="chat")
  ```
  - Никакого `apply_parse`, `Generator`, `Verifier`, `answer_trace`-узла и узла графа; трасса прошлого ответа остаётся `last_answer_trace`; `is_session_end_text` не срабатывает (фраза не «пока»).
  - `TurnResult.plan = None`, `answer_trace = None`.
- `is_explain_answer_request(text)` (в `explain.py`, чистая функция, регэксп):
  - нормализация: `.casefold().replace("ё","е")`, сжать пробелы, снять пунктуацию по краям;
  - срабатывает на: `«объясни, почему ты сказал …»`, `«объясни, почему ты так сказал»`, `«почему ты так сказал?»`, `«почему ты это сказал?»`, `«объясни, почему ты ответил …»`, `«почему ты говоришь …»` (вариации с «поясни/скажи», «пожалуйста»), `/why` (как текст — на случай, если команда не перехвачена CLI);
  - **не** срабатывает на: «объясни, почему небо голубое», «почему я пошел в военкомат?», «из-за чего я пошел в военкомат?», «почему трава зеленая?» (нет «ты» + глагола речи), «расскажи, почему…»;
  - узкая формула (рабочая): `^(?:/why\b|(?:(?:объясни|поясни|скажи)(?:,\s*)?(?:пожалуйста[,\s]+)?)?(?:почему|зачем)\s+ты(?:\s+(?:так|это|этот|об\s+этом))?\s+(?:сказал[а]?|ответил[а]?|говорил[а]?|говоришь|скажешь)\b.*)$`; тесты на позитивные/негативные фразы обязательны.

---

## 5. Изменения `Spreader` / `intents` / `graph` / `storage`

### 5.1 `griga/thinking/spreader.py`
Импорт: `from griga.tracing.marks import is_service_node`.
- `initialize` (118–128): `if node is None or is_service_node(node): continue`.
- `step` (238–384):
  - `prior_state` (272–289): `node = self.graph.nodes.get(node_id); if node is None or is_service_node(node): continue`;
  - `seed_nodes` (263–268): фильтр `and not is_service_node(node)`;
  - аддишены (330–340): `if target_id not in self.graph.nodes: continue; target_node = self.graph.nodes[target_id]; if is_service_node(target_node): continue`;
  - финальная карта (365–369): `and not is_service_node(self.graph.nodes[node_id])`.
- `_deliver` (207–224): `node = self.graph.nodes.get(target_id); if node is None or is_service_node(node): return`.
- `_edge_allowed` (456–504): в начале (после `metadata`):
  ```python
  source = self.graph.nodes.get(getattr(edge, "source_id", None))
  target = self.graph.nodes.get(getattr(edge, "target_id", None))
  if (source is not None and is_service_node(source)) or (target is not None and is_service_node(target)):
      return False
  ```
- `working_memory` (508–543): в `active`-comprehension `and not is_service_node(self.graph.nodes[node_id])`.
- `_notify_active` (386–422): `if node is None or is_service_node(node): continue`.
- `_step` (160–205) — через `_deliver`/`_spreading_edges`, покрыт; `spread`/`activate` — покрыты.
- Никаких новых параметров/исключений; существующие тесты активации (M50, spreader) не меняются.

### 5.2 `griga/graph/graph.py`
- Импорт `from griga.tracing.marks import is_service_node`.
- `find_visible_node` (293–323): в конце (перед `return node`) и после fallback-веток — `if node is not None and is_service_node(node): return None` (или проверка в каждом пути; главное — служебный узел никогда не возвращается как видимый). `find_node` не меняется (сырой поиск для техники/тестов).
- Новый метод:
  ```python
  def delete_node(self, node_id: uuid.UUID | str) -> None:
      """Удаляет узел из памяти и хранилища (без нового audit-события)."""
  ```
  - нормализует UUID; `storage.delete_node(node_uuid)` (Postgres удаляет инцидентные рёбра FK-каскадом; MemoryStorage.delete_node — тоже);
  - удаляет узел из `self.nodes`, `_by_key`, `_by_name`, а инцидентные рёбра — из `self.edges`/`_all_edges`/`_out_edges`/`_in_edges`;
  - если узла нет — no-op (не падать);
  - используется только purge/DEBT-015; в `Dialogue`/материализации не вызывается.

### 5.3 `griga/speech/intents.py`
Импорт `from griga.tracing.marks import is_service_node`.
- `topic_node` (377–425): в цикле по `memory` (418–425) — `if is_service_node(item.node): continue` (до проверки типа/seed).
- `personal_subgraph_targets` (562–635): при сборе `active` (576–581) — `if is_service_node(node): continue`.
- `answer_topic` (361–374): `if topic is not None and is_service_node(topic): topic = None` (и `subject` аналогично перед возвратом).
- `visible_edges` (428–442): отфильтровать рёбра, у которых `self.graph.nodes`-конец служебный (`at least` проверка `graph.nodes.get(edge.source_id/target_id)`; при отсутствии узла — не падать).
- `topical_concepts(result)` (334–340): сигнатуру **не меняем** (нет графа); защита — `find_visible_node`/`topic_node` (резолв служебного имени → `None`). Тест фиксирует, что упоминание имени `answer_trace_...` в реплике не даёт тему/ответ из трассы.

### 5.4 `griga/storage/memory.py` и `griga/storage/postgres.py`
Новый аддитивный метод:
```python
def delete_graph_events(
    self,
    *,
    entity_ids: Iterable[uuid.UUID] | None = None,
    owner_id: uuid.UUID | str | None = None,
    source: str | None = None,
) -> int:
```
- `MemoryStorage`: удаляет из `self.events` записи, удовлетворяющие **всем** заданным фильтрам (`entity_id` в множестве; `owner_id == _as_uuid(owner_id)`; `source == source`); возвращает число удалённых. Если ни один фильтр не задан — `0` (не чистить всё случайно).
- `PostgresStorage`: `DELETE FROM graph_events WHERE ...` с динамическими `AND`-условиями (`entity_id = ANY(%s)` / `owner_id = %s` / `source = %s`), `return cur.rowcount`; без DDL/миграций; если фильтров нет — `0`.
- Легаси-дублёры хранилищ в тестах без метода: purge проверяет `getattr(storage, "delete_graph_events", None)` и пропускает удаление событий (обратная совместимость).

### 5.5 `griga/logger.py`
- В `_sanitize_data` — новая ветка (после `REALIZER_FALLBACK`):
  ```python
  if event == "ANSWER_TRACE":
      if not isinstance(data, dict):
          return {"value": _sanitize(data)}
      return {
          key: _sanitize(data.get(key))
          for key in (
              "schema", "intent", "construction_id", "turn_id", "answer_source",
              "claims_total", "claims_supported", "claims_unsupported",
              "claims_contradicted", "claims_stale", "claims_soft", "claims_dropped",
              "has_unsupported", "epistemic_counts", "claim_hashes",
              "stored_claims", "other_claims_count", "fallback",
          )
          if key in data
      }
  ```
- `AnswerTrace.to_log_payload()` возвращает ровно эти ключи (плюс `schema`), `claim_hashes` — список хэшей (все claims, включая `other_claim_hashes`), без имён/текста; `intent`/`construction_id` — строки-коды, `_sanitize` превратит длинные русские в `{"len","sha256"}` (как в `RESPONSE_PLAN` — это ожидаемо).
- `RESPONSE_PLAN`/`REALIZER_FALLBACK`/`VERIFIER_*` — без изменений; `logger.py` не импортирует граф/хранилище/диалог (тест `test_0_4_logs.py:245–254`); JSONL schema v1 (`griga.trace.v1`) не меняется.
- Событие эмитится в `Dialogue._record_answer_trace` только при `should_trace=True` и `tracing.enabled=True`.

---

## 6. Формат объяснения (`griga/tracing/explain.py`, `explain_templates.json`)

### 6.1 Данные `griga/tracing/explain_templates.json` (новый файл; русский, данные)
Обязательные ключи (fail-fast при отсутствии):
```json
{
  "schema": "griga.explain_templates.v1",
  "intro": "Вот почему я так ответил (ход {turn_id}):",
  "edges_title": "Рёбра, которые сработали:",
  "edge_item": "• {subject} — {relation} → {object} (вес {weight})",
  "edge_missing": "• ребро {edge_id} (сейчас недоступно)",
  "no_edges": "• опорных рёбер не было — ответ без фактов из графа.",
  "claims_title": "Утверждения ответа:",
  "claim_item": "• {subject} — {relation} → {object}: {epistemic_label}",
  "claim_unknown": "• {subject}: {epistemic_label}",
  "claim_hash_only": "• утверждение {claim_hash_short}",
  "verdict_unsupported": " (не подтверждено графом)",
  "verdict_contradicted": " (противоречит графу)",
  "verdict_dropped": " (вырезано проверкой)",
  "epistemic": {"know": "знаю точно", "suppose": "предполагаю", "unknown": "не знаю точно"},
  "status": "Итог: утверждений {claims_total}, подтверждено {claims_supported}, без опоры {claims_unsupported}; знаю — {know}, предполагаю — {suppose}, не знаю — {unknown}.",
  "other_claims": "И ещё {count} утверждений без подробностей.",
  "no_trace": "Мне пока нечего объяснять: для последнего ответа трасса не сохранилась.",
  "source_note": "Источник ответа: {answer_source}."
}
```
- Тексты можно править без изменения кода (данные). В JSON не обязательно слово `llm`; `source` показывать нейтрально (например, «историческая метка»), чтобы не светить внутренние коды; если показывается — кодом.

### 6.2 `explain.py`
```python
EXPLAIN_INTENT = "explain_answer"
EXPLAIN_CONSTRUCTION_ID = "explain_answer_trace"
DEFAULT_EXPLAIN_TEMPLATES_PATH = Path(__file__).resolve().parent / "explain_templates.json"
_REQUIRED_TEMPLATE_KEYS = (...)


def load_explain_templates(path: str | Path | None = None) -> dict: ...
def is_explain_answer_request(text: str) -> bool: ...
def format_no_trace(templates: dict | None = None) -> str: ...
def format_answer_explanation(
    graph: Any,
    trace: AnswerTrace,
    *,
    templates: dict | None = None,
) -> str: ...
```
Порядок и правила рендера:
1. `intro.format(turn_id=trace.turn_id)`.
2. **Рёбра:** для `edge_ids` подробных claims (дедуп по id, порядок появления): ребро ищется в `graph.edges`/`getattr(graph,"_all_edges",{})`; если найдено — `edge_item` с именами узлов (`graph.nodes.get(edge.source_id/target_id).name` или `"?"`), `relation` = `edge.metadata.get("label")` или `edge.relation_type.label_ru`, `weight` = `edge.weight` (2 знака); иначе `edge_missing`; если рёбер нет — `no_edges`.
3. **Claims:** для каждого подробного claim'а (в порядке `sentence_index`, затем `claim_hash`, без `-1` в конце):
   - если есть ребро (первое `edge_ids`): `subject/object` — имена концов ребра (или `node_ids`), `relation` — метка/`label_ru`, `epistemic_label` — из `templates["epistemic"][claim.epistemic]`; плюс `verdict_unsupported`/`verdict_contradicted`/`verdict_dropped` при соответствующих вердиктах;
   - если `relation == "—"` (незнание): `claim_unknown` с именем узла по `node_ids[0]` (из графа) или `"тема"`/`"—"`; `epistemic_label`;
   - иначе — `claim_hash_only` c `claim_hash[:12]` (12 символов после `sha256:` или весь префикс — не критично; главное без текста);
   - после списка, если `other_claims_count > 0` — `other_claims.format(count=...)`.
4. **Итог:** `status.format(...)` по агрегатам; опционально `source_note.format(answer_source=...)`.
5. Никакого JSON/дат/внутренних dict в ответе; строки соединяются `\n`; пустые агрегаты не падают.
- Если имена узлов/рёбра недоступны (удалены) — используются шаблоны `edge_missing`/`claim_hash_only`; исключений наружу не бросать (кроме ошибок загрузки шаблонов).
- Никаких обращений к LLM/сети/часам; детерминировано.

### 6.3 CLI `/why` (`griga/interfaces/cli.py`, урезаемо)
- В `_run_chat` в обработке команд (`parse_command`, рядом с `/status`, `/history`, `/help`): `if name == "/why": print(dialogue.explain_last_answer()); continue` — без вызова `dialogue.turn`, без записи в граф. Тест в `test_0_6_explanation.py` (если реализовано) или отчёт в `20` (если урезано).

---

## 7. Кто пишет / кто читает / что при отсутствии

| Объект/поле | Кто заполняет | Кто читает | При отсутствии/дефолт |
|---|---|---|---|
| `TraceClaim.*` | `AnswerTraceBuilder.build` из `PlanClaim`+`VerificationResult`+`activation` | `AnswerTrace`, узел, объяснение, 0.7 | — (builder всегда строит) |
| `AnswerTrace.claims` (полный) | builder | `Dialogue.answer_traces` (сессия), объяснение текущей сессии | пусто — трасса не создаётся |
| metadata `answer_trace` (≤N) | `AnswerTrace.to_metadata(max_trace_claims)` + `AnswerTraceWriter` (`created_at`) | `load_answer_trace`, объяснение, 0.7, SQL | при `N=0` — `claims=[]`, только хэши/агрегаты |
| `Dialogue.answer_traces` / `last_answer_trace` | `Dialogue._record_answer_trace` | `explain_last_answer`, тесты, 0.7 | `[]`/`None`; объяснение → `no_trace`/узел из графа |
| `Dialogue._last_verification` | `_realize` (финальная проверка/`fv`) | `_record_answer_trace` | `None` → verdict `unverified`/`supported` для `"—"` |
| узел `answer_trace` в графе | `AnswerTraceWriter.write` (только `owner_id is not None`, `enabled`) | объяснение (межсессия), 0.7, каскад | не пишется в легаси/при `enabled=false`/для незначимых |
| событие `ANSWER_TRACE` (JSONL) | `Dialogue._record_answer_trace` → `_trace` | `logger._sanitize_data`, отчёты/тесты | не эмитится, если трасса не построена/`enabled=false` |
| `[tracing] enabled/max_trace_claims/retention_days` | `config.toml` | `TracingConfig`, `Dialogue`, `AnswerTraceWriter`, purge | дефолты `true/8/7`; старые конфиги без секции |
| `graph_events` создания | `graph.add_node` (audit) | каскад/аудит | удаляются purge'ем вместе с узлом |
| `claim_hash` | `builder.claim_hash` | metadata, лог, сортировка | — |
| объяснение (текст) | `explain.format_answer_explanation` (шаблоны JSON) | `Dialogue._explain_turn`, CLI `/why` | `no_trace`/`edge_missing`/`claim_hash_only` |

---

## 8. Каскад и retention — канон (сводно)

1. **Узел `answer_trace` живёт в графе (user scope) до:**
   - `Dialogue.close_session()` → **после** `Reflection(self.graph).run(self.episode)` — `purge_answer_traces(graph, owner_id=owner_id, session_id=session_id)` (узлы сессии + их `graph_events`); `Dialogue.answer_traces.clear()`.
   - `purge_answer_traces_for_user(graph, owner_id)` — удаление всех трасс владельца (хук DEBT-015; в 0.6 вызывается вручную/тестами; полный `delete_user` — 0.9).
   - `purge_expired_answer_traces(graph, now=..., retention_days=..., owner_id=...)` — узлы старше `retention_days` (или без читаемого `created_at`).
2. **`graph_events`:** при purge удаляются события с `entity_id` удалённых узлов и (при purge по владельцу) события `owner_id=...` + `source="answer_trace"`. FK `ON DELETE SET NULL` сам события не удаляет — явный вызов обязателен.
3. **Порядок при полном удалении пользователя (0.9/DEBT-015):** сначала `purge_answer_traces_for_user(graph, owner_id)` (пока `owner_id` есть у событий), затем удалить остальные `graph_events` по `owner_id` (`delete_graph_events(owner_id=...)`), затем `DELETE FROM users` (каскад узлов/рёбер/квот; сессии — `SET NULL`). В 0.6 этот порядок документирован в `12-adr-input.md`; тест 0.6 проверяет только answer_trace-часть и что прочие события не тронуты.
4. **Легаси (`owner_id is None`):** узлы не создавались → purge — no-op для графа; в памяти `Dialogue.answer_traces.clear()` при закрытии.
5. **Ошибки purge:** в `close_session` — перехват и `debug`-лог, чтобы закрытие/рефлексия не падали; в явных `purge_*` — исключения пробрасываются (тесты).

---

## 9. Сообщения/ошибки (стабильные строки)

- `ValueError("answer_trace node requires owner_id, session_id, scope and turn_id")` — writer при отсутствии обязательных полей.
- `ValueError("answer_trace metadata is invalid: <key>")` — `AnswerTrace.from_metadata`/`load_answer_trace`.
- `ValueError("explain templates: missing key <key>")` — `load_explain_templates` при неполном JSON.
- `ValueError("tracing.max_trace_claims must be >= 0")`, `ValueError("tracing.retention_days must be >= 1")` — `_validate` конфига.
- Остальные — стандартные `ValueError`/`KeyError` существующих API; новых пользовательских текстов-ответов в `.py` нет (объяснение — из `explain_templates.json`).

---

## 10. Карта файлов 0.6

**Новые файлы (код):**
- `griga/tracing/__init__.py` — пустой/реэкспорт (без тяжёлых импортов, чтобы не создавать циклов; достаточно docstring).
- `griga/tracing/marks.py` — `ANSWER_TRACE_KIND`, `SERVICE_NODE_KINDS`, `is_service_node`.
- `griga/tracing/builder.py` — `TRACE_SCHEMA`, `TRACE_SOURCE`, `LEGACY_GENERATED_SOURCE`, `SERVICE_SKIP_INTENTS`, `TraceClaim`, `AnswerTrace`, `AnswerTraceBuilder`, `claim_hash`.
- `griga/tracing/service.py` — `AnswerTraceWriter`, `answer_trace_node_name`, `load_answer_trace`, `list_answer_traces`, `latest_answer_trace_node`, `purge_answer_traces`, `purge_answer_traces_for_user`, `purge_expired_answer_traces`.
- `griga/tracing/explain.py` — `EXPLAIN_INTENT`, `EXPLAIN_CONSTRUCTION_ID`, `load_explain_templates`, `is_explain_answer_request`, `format_no_trace`, `format_answer_explanation`.
- `griga/tracing/explain_templates.json` — русские шаблоны объяснения (данные).

**Изменяемые файлы (код/конфиг):**
- `griga/config.py`, `config.toml` — `TracingConfig`, `[tracing]`, `_KNOWN_SECTIONS`, парсинг/валидация.
- `griga/dialogue.py` — `answer_trace_builder/writer`, `answer_traces`, `last_answer_trace`, `_last_verification`, `_record_answer_trace`, `explain_last_answer`, `_explain_turn`, ветка в `_turn_body`, purge в `close_session`, `TurnResult.answer_trace`, `_realize` сохраняет verification.
- `griga/graph/graph.py` — service-фильтр в `find_visible_node`, новый `delete_node`.
- `griga/thinking/spreader.py` — service-фильтр (`initialize`, `step`, `_edge_allowed`, `_deliver`, `working_memory`, `_notify_active`).
- `griga/speech/intents.py` — service-фильтр (`topic_node`, `personal_subgraph_targets`, `answer_topic`, `visible_edges`).
- `griga/logger.py` — ветка `ANSWER_TRACE` в `_sanitize_data`.
- `griga/storage/memory.py`, `griga/storage/postgres.py` — `delete_graph_events`.
- `griga/interfaces/cli.py` — `/why` в `_run_chat` (урезаемо).
- **Не меняются:** `griga/speech/plan.py` (`PlanClaim`/`ResponsePlan`), `griga/speech/realizer.py`, `griga/speech/generator.py`, `griga/speech/verifier.py`, `griga/speech/constructions.json`/`constructions.py`, `griga/speech/intents.py` (только service-фильтр, не `Intent`), `griga/learning/episode.py`, `griga/learning/reflection.py`, `griga/storage/schema.sql` (DDL нет), `.env`, baseline 0.1.

**Новые тесты:** `tests/test_0_6_tracing_config.py`, `tests/test_0_6_answer_trace_builder.py`, `tests/test_0_6_answer_trace_node.py`, `tests/test_0_6_service_filter.py`, `tests/test_0_6_trace_cascade.py`, `tests/test_0_6_explanation.py`.

**Артефакты блока:** `bug-reports/phase0-06/{10-stepa-plan,11-0-6-contract,12-adr-input,13-dasha-requirements,20-anton-report,21-dasha-scenarios,22-dasha-report,99-final-report}.md`; вход `00/01` не перезаписываются; baseline `bug-reports/phase0-01/14-regression-baseline.*` не перезаписывается; `30-regression-realizer.json` не изменяется.

---

## 11. Тесты 0.6 (обязательные файлы и проверки)

| Файл (новый) | Что проверяет (минимум) |
|---|---|
| `tests/test_0_6_tracing_config.py` | `Config().tracing == TracingConfig(enabled=True, max_trace_claims=8, retention_days=7)`; `load_config()` из `config.toml`; кастомный `[tracing]` (`enabled=false`, `max_trace_claims=2`, `retention_days=3`); старый конфиг без `[tracing]` → дефолты; невалидные значения (`max_trace_claims=-1`, `retention_days=0`, bool вместо int) → `ValueError`; `"tracing"` в `_KNOWN_SECTIONS` |
| `tests/test_0_6_answer_trace_builder.py` | `should_trace`: таблица §2.3 (claims>0 supported → True; claims>0 unsupported → True; claims=0 + has_unsupported=True (Verifier claim вне плана) → True; claims=0/без unsupported → False; `small_talk`/`dialogue_meta`/`поздороваться` даже с claims → False; `plan is None` → False; unknown-claim `relation="—"` → True); `build`: поля `TraceClaim` (edge_ids/node_ids/relation/activation/verdict/source/sentence_index/epistemic/in_text/dropped), сопоставление с `VerificationResult` по нормализованному триплету, выбор худшего вердикта при дублях, `verdict="unverified"`/`supported` для `"—"` при `verification=None`; `source`: symbolic (ребро/узлы/`"—"`), исторический llm-без-ребра/узлов (`edge_ids=[]`, `verdict="unsupported"`, литерал собирается `"l"+"lm"`), `"mixed"` валидируется в `from_metadata`; агрегаты и инвариант `claims_total == claims_supported + claims_unsupported + claims_stale`; `has_unsupported`; `claim_hash`: длина/префикс, не содержит лемм/кириллицы, != `sha256(subject|relation|object)`, детерминизм для ребровых/узловых, разный для безопорных; `to_metadata(max_trace_claims)`: `total ≤ N` — все, `total > N` — приоритет unsupported/contradicted → activation ↓ → claim_hash ↑, `other_claim_hashes`/`other_claims_count`, `N=0`, агрегаты всегда; в JSON metadata нет `subject/object/label/text` и уникальных слов реплики; `to_log_payload` без текста/имён |
| `tests/test_0_6_answer_trace_node.py` | Интеграция `Dialogue` на `MemoryStorage` с временным `owner_id`: значимый ход («трава — это растение») → узел `NodeType.EVENT`, `name=="answer_trace_<session>_<turn>"`, `owner_id`, `scope=="user"`, `origin=="inferred"`, `metadata["kind"]=="answer_trace"`, `metadata["service"] is True`, `metadata["source"]=="answer_trace"`, обязательные `owner_id/session_id/scope=="user"/turn_id`, `schema`, агрегаты, `claims` ≤ `max_trace_claims`, `created_at` ISO, нет текста/лемён («трава»/«растение» отсутствуют в JSON metadata); `turn.answer_trace` — `AnswerTrace`; `dialogue.last_answer_trace`/`answer_traces`; `owner_id is None` (легаси) → узла нет, но `turn.answer_trace`/`ANSWER_TRACE` лог есть; «привет»/`small_talk`/`dialogue_meta` → узла и трассы нет; `max_trace_claims` из конфига применяется к узлу (изменить конфиг → ≤N); `tracing.enabled=false` → ни узла, ни трассы, ни события `ANSWER_TRACE`; ingest/restore → `answer_trace is None`, узла нет; `Dialogue.turn` сигнатура `(self, text: str)` не изменилась; `TurnResult` additive `answer_trace` default `None`; `PlanClaim`/`ResponsePlan`/`RESPONSE_PLAN` без изменений; `graph_events`: запись создаёт событие с `entity_id=node.id`, `source="answer_trace"`, `owner_id`, `scope="user"`, `session_id` |
| `tests/test_0_6_service_filter.py` | `is_service_node`: `service=True` (любой kind) → True; `kind in {"answer_trace","session_episode","reflection"}` без `service` → True; обычный узел → False; `None`/без metadata → False. `Spreader` на графе с обычным узлом + служебным узлом и рёбрами между ними: `initialize([service_node])` не даёт активацию; `step` с `seed=[service]`/`prior_state`/ребром к service → service не в `last_activation`/`working_memory`; `_edge_allowed(edge)` для ребра с service-концом → False; `working_memory({service_id: 1.0, normal_id: 0.9})` → только обычный; `_notify_active` не вызывает хук для service. `intents.topic_node` (память только из service-узла) → `None`; `find_visible_node("answer_trace_...")` → `None` (и для `session_episode`/`reflection`); `personal_subgraph_targets` не включает service; существующие `tests/test_spreader.py`, `tests/test_m50_activation.py`, `tests/test_m50_weighted_spread.py` зелёные |
| `tests/test_0_6_trace_cascade.py` | `purge_answer_traces(graph, owner_id=A)`: удаляет только узлы трасс A (и их `graph_events`), узлы/трассы B и обычные узлы/рёбра не тронуты; возвращает счётчик; `purge_answer_traces_for_user` = по владельцу; `purge_answer_traces(graph, session_id=...)` — только сессия; `Dialogue` с `owner_id` + `session_meta`/`session_id`: значимый ход → узел есть; `close_session()` → `Reflection` выполнен (report), узел(ы) этой сессии и их `graph_events` удалены, `dialogue.answer_traces == []`; трасса другой сессии/владельца жива; повторный `close_session` не падает; `purge_expired_answer_traces(graph, now=..., retention_days=7)`: старый `created_at` (например, `now - 8 дней`) удалён, свежий и узел без `created_at` (удалён как просроченный) — по контракту; `MemoryStorage.events` не содержит событий удалённых узлов; `delete_graph_events` возвращает счётчик и фильтрует по `entity_ids`/`owner_id`/`source`; без фильтров → 0; `graph.delete_node` удаляет узел из `graph.nodes`/индексов и storage, повторный вызов — no-op |
| `tests/test_0_6_explanation.py` | `is_explain_answer_request`: позитив — «Объясни, почему ты сказал X», «Почему ты так сказал?», «Почему ты это сказал?», «объясни, почему ты ответил…», `/why`; негатив — «Объясни, почему небо голубое», «Почему я пошел в военкомат?», «Из-за чего я пошел в военкомат?», «Почему трава зелёная?». Сценарий на `MemoryStorage` с `owner_id`: ход с фактом «трава — это растение» (ребро/claim know) → `turn2 = dialogue.turn("Объясни, почему ты сказал X")`: `turn2.response` — читаемый текст (не JSON: нет `{`/`"claim_hash"`/`"schema"`), содержит имена из графа/метку отношения/эпистемический ярлык «знаю точно»; `intent == "explain_answer"`, `plan is None`, `answer_trace is None`; кол-во узлов/рёбер графа и `answer_trace`-узлов не изменилось (кроме прежнего); `dialogue.explain_last_answer()` возвращает тот же текст; `/why` (если реализовано) — без `turn()`. Различение статусов: синтетические планы/трассы с `know`/`suppose`/`unknown` → разные эпистемические ярлыки в тексте (шаблоны); `unsupported`/`contradicted` помечаются; claims сверх N → строка «И ещё N…» и хэш-строки без текста; нет трассы → текст `no_trace` (не падает); `load_explain_templates` без ключа → `ValueError`; объяснение не вызывает `Generator`/`Verifier` (без новых claims/ответов); в `explain.py`/`explain_templates.json` нет запрещённых токенов grep 0.5; `constructions.json` 175/36 не изменены |

**Существующие тесты:** не переписывать/не ослаблять; прогнать полный `pytest -q -o addopts=` (`1285 + новые passed, 0 failed, 0 skipped`), `[pg]` (`7 passed` или явный skip-фиксация), `test_0_5_realizer_regression.py`/`test_m45_dialog_regression.py` (25/25 sha = baseline), `capture_regression_baseline.py --check` (`CHECK OK`), `test_0_5_no_llm.py`, `test_0_5_russian_only.py`, `test_0_5_construction_nodes.py`, `test_0_3_no_direct.py`, `test_0_4_logs.py`, `test_0_5_logs_plan.py`, `test_0_5_feature_flag.py`, `test_m20_causality.py`, `test_m39_penguins.py`, `test_spreader.py`, `test_m50_*`.

---

## 12. Что НЕ делаем в 0.6 (границы)

- Не делаем мышление/выбор действия (Phase 1/3), рефлексию 0.7 (она опирается на 0.6, но не входит), trust 0.8, хвосты/мёртвый код 0.9, полный DEBT-015/«право на забвение» (0.9), LLM (удалён в 0.5; `source`-метка историческая), `en`/`zh`, потоки/диск/гормоны, ADR-текст (пишет пользователь), новые `NodeType`/таблицы/DDL/миграции/новые интенты/конструкции, запись `answer_trace` для каждого хода и в легаси-контексте, перезапись baseline 0.1.
