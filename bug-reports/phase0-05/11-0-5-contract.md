# 11-0-5-contract.md — Канонический контракт блока 0.5 «Генератор без LLM»

- **Дата:** 31.12.2026. **Ветка:** `foundation`, HEAD `8aceef9`. **Блок:** 0.5.
- **Источник:** `10-stepa-plan.md` (решения), `00-source-plan-0.5.md` (требования). При расхождении действует этот файл и `10-stepa-plan.md`.
- **Объём:** канонические сигнатуры/структуры, план ответа и epistemic status, `construction`-узлы, feature-flag, fallback, изменения `Dialogue`/`Verifier`/логов, список удаляемого LLM-кода, grep-критерий, конфиг, тесты, карта файлов.
- **Порядок реализации:** P1 realizer core → P2 fallback/Verifier/epistemic → P3 feature-flag + регрессия 25 (гейт) → P4 удаление LLM + чистка/тесты. **Не менять местами.** До P4 LLM-код остаётся; после P4 — удаляется.
- **Контракт `Dialogue.turn`:** `turn(self, text: str) -> TurnResult` — сигнатура и существующие поля/семантика **не меняются**; новые поля только аддитивные с дефолтами. `Dialogue.__init__` расширяется аддитивно (`generator_backend`), в P4 LLM-параметры удаляются.
- **`Spoken`:** в коде на HEAD `8aceef9` такого класса/модуля **нет** (grep `Spoken|spoken` по `*.py` — 0). В постановке «изменения `Dialogue`/`Verifier`/`Spoken`/логов» трактуем «Spoken» как слой порождения текста: `Generator` (рендер) + новый `ResponsePlan`/`Realizer`; если пользователь имел в виду иной модуль — «доуточнить».

---

## 1. Данные: план ответа и epistemic status (`griga/speech/plan.py`, новый файл)

Модуль без тяжёлых импортов: только `dataclasses`, `enum`, `typing`, `uuid`, `griga.perception.models.Statement`/`Mention` (для `to_statement`), `griga.graph.relations.RelationType`; **не импортирует** `dialogue`/`realizer`/`generator` (без циклов).

```python
# griga/speech/plan.py
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterable

from griga.graph.relations import RelationType
from griga.perception.models import Mention, Statement


PLAN_SCHEMA = "griga.response_plan.v1"


class EpistemicStatus(str, Enum):
    """Эпистемический статус утверждения в плане ответа (0.5)."""
    KNOW = "know"
    SUPPOSE = "suppose"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class PlanClaim:
    """Одно утверждение плана ответа.

    ``subject``/``object`` — леммы (как в Statement/графе); ``relation`` —
    значение RelationType либо "—" для не-графового/незнание-claim'а.
    """
    subject: str
    relation: str
    object: str
    label: str = ""
    epistemic: EpistemicStatus = EpistemicStatus.UNKNOWN
    status: str = "none"          # asserted|confirmed|none (статус опорного ребра)
    origin: str | None = None     # system|legacy|user|promoted|inferred|None
    scope: str | None = None      # global|user|session|...
    confidence: float = 0.0       # edge.weight или statement.confidence
    source_edge_id: uuid.UUID | None = None
    source_node_ids: tuple[uuid.UUID, ...] = ()
    in_text: bool = True          # утверждение отражено в plan.text
    dropped_by_verifier: bool = False

    def to_statement(self) -> Statement:
        """Statement для белого списка Verifier.verify(allowed_facts=...).

        Для relation="—" (незнание/уточнение) не вызывается: unknown-claim'ы
        в белый список не входят (см. ResponsePlan.allowed_statements()).
        """
        return Statement(
            subject=Mention(self.subject, self.subject, "NOUN"),
            relation=RelationType(self.relation),
            object=Mention(self.object, self.object, "NOUN"),
            label=self.label or RelationType(self.relation).label_ru,
            confidence=self.confidence,
            metadata={"status": self.status},
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "subject": self.subject,
            "relation": self.relation,
            "object": self.object,
            "label": self.label,
            "epistemic": self.epistemic.value,
            "status": self.status,
            "origin": self.origin,
            "scope": self.scope,
            "confidence": round(float(self.confidence), 4),
            "source_edge_id": str(self.source_edge_id) if self.source_edge_id else None,
            "source_node_ids": [str(item) for item in self.source_node_ids],
            "in_text": self.in_text,
            "dropped_by_verifier": self.dropped_by_verifier,
        }


@dataclass(frozen=True)
class ResponsePlan:
    """План ответа realizer'а — фундамент 0.6 (answer_trace)."""
    schema: str = PLAN_SCHEMA
    turn_index: int = 0
    intent: str = ""
    construction_id: str = ""
    backend: str = "realizer"          # realizer | llm (llm только до P4)
    text: str = ""
    claims: tuple[PlanClaim, ...] = ()
    tone: str | None = None            # резерв 0.6/Phase 2: parse.markers.emotion или None
    effort: int = 1                    # резерв: attempts/число шагов построения (>= 1)
    fallback: str | None = None        # None | "node_template" | "unknown"

    @property
    def epistemic_counts(self) -> dict[str, int]:
        counts = {"know": 0, "suppose": 0, "unknown": 0}
        for claim in self.claims:
            counts[claim.epistemic.value] += 1
        return counts

    @property
    def in_text_count(self) -> int:
        return sum(1 for claim in self.claims if claim.in_text)

    @property
    def dropped_count(self) -> int:
        return sum(1 for claim in self.claims if claim.dropped_by_verifier)

    def allowed_statements(self) -> tuple[Statement, ...]:
        """Белый список Verifier'а: claims кроме unknown и relation="—"."""
        return tuple(
            claim.to_statement()
            for claim in self.claims
            if claim.epistemic is not EpistemicStatus.UNKNOWN
            and claim.relation != "—"
            and not claim.dropped_by_verifier
        )

    def with_claims(self, claims: Iterable[PlanClaim]) -> "ResponsePlan":
        from dataclasses import replace
        return replace(self, claims=tuple(claims))

    def with_text(self, text: str) -> "ResponsePlan":
        from dataclasses import replace
        return replace(self, text=text)

    def to_log_payload(self, *, include_text: bool = False) -> dict[str, Any]:
        payload = {
            "schema": self.schema,
            "intent": self.intent,
            "construction_id": self.construction_id,
            "backend": self.backend,
            "fallback": self.fallback,
            "claims_count": len(self.claims),
            "epistemic_counts": self.epistemic_counts,
            "in_text_count": self.in_text_count,
            "dropped_count": self.dropped_count,
            "tone": self.tone,
            "effort": self.effort,
        }
        if include_text:
            payload["text"] = self.text
            payload["claims"] = [claim.to_dict() for claim in self.claims]
        return payload
```

**Правила:**
- `ResponsePlan.schema` — ровно `"griga.response_plan.v1"`.
- `fallback` — `None` (обычный ответ) | `"node_template"` (ребро графа → конструкция) | `"unknown"` (конструкция «не знаю» из банка).
- `tone`/`effort` — резерв 0.6/Phase 2; в 0.5: `tone = parse.markers.emotion or None`, `effort = max(1, generated.attempts)`; на текст не влияют.
- `allowed_statements()` используется только для `Verifier.verify(..., allowed_facts=...)`; `unknown` и `—` туда не попадают.
- Иммутабельность: `frozen=True`; изменения — через `with_claims`/`with_text`/`dataclasses.replace`.

---

## 2. `construction`-узлы (`griga/speech/construction_nodes.py`, новый файл)

### 2.1 Решение по размещению
- `NodeType.CONSTRUCTION` уже есть (`griga/graph/node.py:17`), но не использовался.
- Банк конструкций (`griga/speech/constructions.json`: 175 конструкций, 36 интентов — факт; см. `23-stepa-def-05-01-decision.md`) загружается в **отдельный системный in-memory граф** (`KnowledgeGraph(MemoryStorage())`), узлы: `Node(name=<construction.id>, node_type=NodeType.CONSTRUCTION, owner_id=None, scope="global", origin="system", confidence=1.0, metadata={...})`.
- **В пользовательский граф/PostgreSQL construction-узлы не пишутся** (иначе «пользователь 200/258» и проверки 0.4/Даши изменятся; в графе пользователя их нет). Опциональная выгрузка в отдельную БД/схему — вне 0.5 («доуточнить»).
- `NodeType.CONSTRUCTION`-узлы в системном графе — единственный источник конструкций для realizer'а (`Generator` получает `constructions=load_constructions_from_graph(...)`).

### 2.2 Сигнатуры и метаданные
```python
# griga/speech/construction_nodes.py
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.speech.constructions import Construction, DEFAULT_CONSTRUCTIONS_PATH, load_constructions
from griga.storage.memory import MemoryStorage


CONSTRUCTION_BANK_VERSION = "constructions.v1"
CONSTRUCTION_SOURCE = "constructions.json"
CONSTRUCTION_METADATA_KEYS = (
    "intent", "template", "graph_pattern", "slots", "weight",
    "emotion", "yes_no", "label", "user_only", "greeting",
    "bank_version", "source",
)


@dataclass(frozen=True)
class ConstructionSyncReport:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    total: int = 0


def construction_to_metadata(construction: Construction) -> dict:
    """Construction → metadata construction-узла (JSON-совместимо)."""
    ...

def construction_from_node(node: Node) -> Construction:
    """Node(NodeType.CONSTRUCTION) → Construction; ValueError при невалидных данных.

    Валидация та же, что constructions._load_cached: id, intent, template,
    placeholders = slots ∪ {VERB_PRES, PREP, EMOTION_ADV}, слоты/кейсы/pos,
    relation/direction, weight и т.д.
    """
    ...

def load_construction_graph(path: str | Path | None = None) -> KnowledgeGraph:
    """Отдельный системный граф конструкций (in-memory, без БД/сети).

    Создаёт KnowledgeGraph(MemoryStorage()), синхронизирует узлы из JSON
    (``path`` или DEFAULT_CONSTRUCTIONS_PATH) через sync_construction_nodes.
    Ничего не пишет в пользовательские графы/PostgreSQL.
    """
    ...

def load_constructions_from_graph(graph: KnowledgeGraph) -> tuple[Construction, ...]:
    """Читает NodeType.CONSTRUCTION-узлы (scope=global, origin=system) → Construction.

    Порядок — как в JSON (metadata["order"] или sorted по id? — сохраняем
    поле metadata["order"], чтобы tuple совпадал с load_constructions()).
    Пустой/невалидный банк → ValueError.
    """
    ...

def sync_construction_nodes(
    graph: KnowledgeGraph, path: str | Path | None = None
) -> ConstructionSyncReport:
    """Идемпотентно приводит construction-узлы графа к JSON-банку (create/update).

    Не удаляет лишние узлы других типов; для узлов NodeType.CONSTRUCTION,
    отсутствующих в JSON, — не трогает (или помечает stale — вне 0.5).
    """
    ...
```
**Metadata construction-узла (канон):**
```json
{
  "intent": "поздороваться",
  "template": "Привет! Я Гриша. Что расскажешь?",
  "graph_pattern": {"relation": null, "direction": "forward"},
  "slots": {},
  "weight": 1.0,
  "emotion": null,
  "yes_no": false,
  "label": null,
  "user_only": false,
  "greeting": false,
  "bank_version": "constructions.v1",
  "source": "constructions.json",
  "order": 0
}
```
- `node.name = construction.id` (уникален в банке).
- `scope="global"`, `origin="system"`, `owner_id=None`, `metadata["source"]="constructions.json"` (не `"llm"`).
- `sync_construction_nodes` — через `graph.add_node` (ACL пропускает `origin=system` в global; в системном in-memory графе `owner_id=None` ACL не применяется — D-05); существующие узлы обновляются in-place только при изменении metadata (идемпотентность: повторный вызов → `created=0, updated=0`).
- Инвариант: `load_constructions_from_graph(load_construction_graph()) == load_constructions()` (равенство frozen-датаклассов `Construction`, включая `slots`/`graph_pattern`; порядок сохраняется через `metadata["order"]`).
- **Изоляция:** `load_construction_graph()` не принимает пользовательский `graph`; `sync_construction_nodes(graph)` вызывается только явно (тесты/админ-скрипт), не из `Dialogue`.

---

## 3. Realizer (`griga/speech/realizer.py`, новый файл)

```python
# griga/speech/realizer.py
from __future__ import annotations

import uuid

from griga.config import Config, EpistemicConfig
from griga.graph.edge import ACTIVE_STATUSES
from griga.graph.graph import KnowledgeGraph
from griga.speech.constructions import Construction
from griga.speech.generator import Generator, GeneratedResponse, SlotValue, TurnContext
from griga.speech.plan import EpistemicStatus, PlanClaim, ResponsePlan
from griga.thinking.spreader import WorkingMemory
from griga.perception.models import ParseResult, Statement


class Realizer:
    def __init__(
        self,
        graph: KnowledgeGraph,
        config: Config,
        *,
        generator: Generator | None = None,
        construction_graph: KnowledgeGraph | None = None,
        constructions: tuple[Construction, ...] | None = None,
    ) -> None: ...

    def realize(
        self,
        result: ParseResult,
        memory: WorkingMemory,
        context: TurnContext | None = None,
        *,
        owner_id: uuid.UUID | None = None,
        turn_index: int = 0,
    ) -> ResponsePlan: ...

    def fallback(
        self,
        result: ParseResult,
        memory: WorkingMemory,
        generated: GeneratedResponse,
        *,
        owner_id: uuid.UUID | None = None,
        topic_node_id: uuid.UUID | None = None,
        reason: str = "generator_fallback",
    ) -> ResponsePlan: ...

    def build_claims(
        self,
        result: ParseResult,
        memory: WorkingMemory,
        text: str,
        *,
        owner_id: uuid.UUID | None = None,
        topic_node_id: uuid.UUID | None = None,
        intent: str | None = None,
    ) -> tuple[PlanClaim, ...]: ...
```

### 3.1 Поведение `realize`
1. Получает банк: `self.constructions = constructions or load_constructions_from_graph(construction_graph or self._default_graph)`; `self.generator = generator or Generator(graph, config, constructions=self.constructions)`.
2. `generated = self.generator.generate(result, memory, context, owner_id=owner_id)` — тот же символический рендер (тексты = baseline 0.1; **никаких LLM-вызовов**).
3. `claims = self.build_claims(result, memory, generated.text, owner_id=owner_id, topic_node_id=generated.topic_node_id, intent=generated.intent.value)`.
4. Если `generated.construction_id == "fallback"` → `return self.fallback(...)`.
5. Возвращает `ResponsePlan(turn_index=turn_index, intent=generated.intent.value, construction_id=generated.construction_id, backend="realizer", text=generated.text, claims=claims, tone=..., effort=max(1, generated.attempts), fallback=None)`.

### 3.2 `build_claims` — источники claim'ов
Только активные/видимые данные (без LoRA/LLM-контекста):
1. **Факты текущей реплики:** `result.statements`, где `statement.is_fact` и `statement_is_active(self.graph, statement, owner_id)`; ребро — `statement_edge(self.graph, statement, owner_id)`; отфильтровать `weak`/`retracted`/`strange` (как в `_llm_context`): `metadata.weak/retracted/status in {retracted, negated, stale, strange}`, `statement.retraction`, `statement.weak`.
2. **Активные рёбра между активными узлами:** `active_ids = set(memory.node_ids())`; для `edge in graph.edges.values()`: `edge.source_id in active_ids and edge.target_id in active_ids and edge.is_active` (и `edge.effective_scope` не `quarantine`, `self` — только при `graph.include_self`); исключить weak/retracted/strange; `statements`-формы (subject/object `Mention` из `graph.nodes`, relation `edge.relation_type`, label `edge.metadata.get("label") or edge.relation_type.label_ru`, confidence `edge.weight`, metadata `edge.metadata | {"status": edge.status}`).
3. **Использованные слоты:** рёбра/факты, инцидентные `generated.used_node_ids` (в т.ч. определения `IS_A` для активных/использованных узлов — как M46.3), чтобы слоты плана были покрыты claim'ами.
4. **Итог:** дедупликация по `(subject_norm, relation, object_norm)`; `in_text` = леммы `subject` и `object` встречаются в нормализованном `text` (та же функция нормализации, что `fact_coverage`: `_coverage_words`/`_lemma_in_text`, перенести в `plan.py` как `claim_in_text(subject, obj, text)` или в `realizer.py`; функция из `dialogue.py` вызывается до её удаления в P4 — в P1–P3 можно импортировать; после P4 `fact_coverage` удаляется, а нормализация остаётся в `realizer.py`/`plan.py` как приватный helper без LLM-имени).
5. **Незнание/уточнение/fallback:** если intent ∈ `{признать_незнание, объяснить_непонимание, уточнить, small_talk?}` или `generated.construction_id == "fallback"`, и нет ни одного claim'а, поддержанного ребром → один `PlanClaim(subject=<тема или "">, relation="—", object=<термин или "">, label="незнание", epistemic=UNKNOWN, status="none", origin=None, scope=None, confidence=0.0, in_text=True)`.
6. `tone`/`effort` — в `realize` (не в claims).

### 3.3 Правило epistemic (канон)
```python
def epistemic_for(
    *,
    status: str,
    origin: str | None,
    confidence: float,
    source: str | None,
    cfg: EpistemicConfig,
    has_edge: bool = True,
) -> EpistemicStatus:
    if not has_edge or confidence < cfg.suppose_threshold:
        return EpistemicStatus.UNKNOWN
    if status == "confirmed":
        return EpistemicStatus.KNOW
    if origin in {"system", "promoted"}:
        return EpistemicStatus.KNOW
    if (
        status == "asserted"
        and origin in {"user", "legacy", None}
        and source != "llm"
        and confidence >= cfg.know_threshold
    ):
        return EpistemicStatus.KNOW
    return EpistemicStatus.SUPPOSE
```
- `confidence = edge.weight` (если ребро есть) иначе `statement.confidence`.
- `status` — `edge.status` (метаданные или `asserted` по умолчанию); `origin` — `edge.origin` или `edge.metadata.get("origin")`; `source` — `edge.metadata.get("source")` / `statement.metadata.get("source")`.
- Активные статусы — `ACTIVE_STATUSES = {asserted, confirmed}` (`griga/graph/edge.py:63`); прочие claim'ы не строятся.
- `origin=inferred` → `SUPPOSE`; `source=="llm"` → не `KNOW` (в текущей формуле `asserted`+`source=="llm"` уходит в `SUPPOSE`).
- Таблица приоритетов — `10-stepa-plan.md` §2.1. Пороги — `[epistemic]` (см. §7).

### 3.4 Fallback (`fallback`)
1. Тема: `topic_node_id` → если None, последний узел `memory.items`, чьё имя/лемма есть в `result` (упоминания `result.nodes` / слова текста), иначе `used_node_ids[0]` (если узел есть в `graph.nodes`).
2. Кандидаты рёбер темы: `graph.get_out_edges(topic.id)` + `graph.get_in_edges(topic.id)`, фильтр: `edge.is_active`, статус активный (`ACTIVE_STATUSES`), не `strange`/`retracted`/`weak`, `edge.effective_scope` не `quarantine`/`self` (вне self-сессии), не azbuka-служебное (если есть не-azbuka — предпочесть; azbuka `IS_A`/`INCLUDES` допустимы, если других нет); для out — `direction="forward"`, in — `"reverse"`, `source=graph.nodes.get(edge.source_id)`, `target=graph.nodes.get(edge.target_id)`.
3. Подбор `Construction` из `self.constructions`: `c.graph_pattern.relation == edge.relation_type`, `c.graph_pattern.direction == direction`, слоты `c.slot_names ⊆ {"X", "Y"}` и покрываются `SlotValue` узлов (`X` = source/target по направлению, `Y` = другой; `SlotValue(lemma=node.name, node_type=node.node_type, node_id=node.id, pos=str(node.metadata.get("pos") or "NOUN"), is_user=(node.node_type is NodeType.USER), proper=..., text=node.name)`), при нескольких — max `weight`, при равенстве — порядок банка. Рендер: `self.generator.render_slots(construction, values)` (см. §4). `fallback="node_template"`, claim с `epistemic_for` по ребру (status/origin/confidence/source), `in_text=True`.
4. Нет ребра/конструкции → construction-узел интента `признать_незнание`: если тема есть — слот `X` (`unknown_topic`: «Я пока не знаю, что такое {X}. Расскажешь?»); иначе slotless `unknown_generic` («Я пока не понял, о чём ты. Расскажешь подробнее?»); выбор — из `self.constructions` (weight/наличие слота), не из констант. `fallback="unknown"`, claim `UNKNOWN` (`label="незнание"`, `relation="—"`).
5. Банк пуст/невалиден → `load_construction_graph`/`load_constructions_from_graph` бросает `ValueError` (fail-fast); в рантайме `unknown_generic` гарантирован (тест банка).
6. `realizer.py` **не содержит** строк-шаблонов ответов/списков конструкций (кроме имён служебных интентов/идентификаторов fallback-узлов, которые проверяются тестом на отсутствие русских текстов-шаблонов).

---

## 4. Изменения `Generator` (`griga/speech/generator.py`, аддитивно, без смены текстов)

1. `GeneratedResponse` (132–139) — **аддитивное поле с дефолтом**:
   ```python
   @dataclass(frozen=True)
   class GeneratedResponse:
       text: str
       intent: Intent
       construction_id: str
       attempts: int = 1
       confidence: float = 1.0
       used_node_ids: tuple[uuid.UUID, ...] = ()
       topic_node_id: uuid.UUID | None = None   # NEW: decision.topic.id, если есть
   ```
   Заполняется в `Generator.generate`: в успешном `return GeneratedResponse(..., topic_node_id=decision.topic.id if decision.topic else None)` и в fallback-return.
2. Новый публичный метод (обёртка над `_Candidate`+`render`, без изменения `render`):
   ```python
   def render_slots(
       self,
       construction: Construction,
       values: dict[str, SlotValue],
       *,
       verb_lemma: str | None = None,
       preposition: str | None = None,
       emotion_adv: str | None = None,
       confidence: float = 1.0,
   ) -> str:
       """Публичный рендер конструкции с готовыми слотами (для realizer fallback)."""
       candidate = _Candidate(construction=construction, values=dict(values), verb_lemma=verb_lemma, preposition=preposition, emotion_adv=emotion_adv, confidence=confidence)
       return self.render(candidate)
   ```
3. Ничего в `_candidates`/`_monitor`/`generate` не менять по поведению (регрессия 25/старые тесты).
4. В P4: `_FALLBACK_TEXT` в `generator.py` можно оставить (это legacy-путь `Generator`, не LLM; realizer его не показывает — заменяет своим fallback'ом). Имя не содержит LLM — grep не задевает.

---

## 5. Изменения `Dialogue` (`griga/dialogue.py`)

### 5.1 `Dialogue.__init__` (аддитивно в P2/P3; P4 — удаление LLM-параметров)
```python
def __init__(
    self,
    graph: KnowledgeGraph,
    config: Config | None = None,
    *,
    owner_id: uuid.UUID | None = None,
    session_id: str | None = None,
    parser: PerceptionParser | None = None,
    generator: Generator | None = None,
    learning: bool = True,
    safety: SafetyShell | None = None,
    use_llm_stylist: bool | None = None,   # удаляется в P4
    stylist: LLMStylist | None = None,     # удаляется в P4
    verifier: Verifier | None = None,
    trace: bool = False,
    trace_logger: TraceLogger | None = None,
    deep_parser: DeepParser | None = None,
    language: str = DEFAULT_LANGUAGE,
    session_meta: SessionMeta | None = None,
    registry: object | None = None,
    resume_episode: SessionEpisode | None = None,
    generator_backend: str | None = None,  # NEW (P3)
) -> None:
```
- `self.generator_backend`: `generator_backend` (явно) → `config.generator.backend`; `.strip().lower()`; допустимо `{"llm", "realizer"}` (P3) / `{"realizer"}` (P4); иначе `ValueError("unknown generator backend: ...")`.
- `backend == "llm"`: **код 475–511 без изменений** (LLMStylist создаётся при `use_llm_stylist`; Verifier — как раньше).
- `backend == "realizer"`:
  - `self.stylist = None`; `self.use_llm_stylist = False` (если `use_llm_stylist=True` или `stylist` передан — `logging.WARNING` «LLM-стилист игнорируется: generator backend = realizer»; в P4 параметров нет);
  - `self.verifier` создаётся/донастраивается **всегда** (как в текущем блоке 493–508: `Verifier(parser=self.parser, graph=self.graph, language=self.language, self_provider=self.self_provider)`; при внешнем Verifier — заполнить `graph`/`self_provider`/`language`);
  - `self.realizer = Realizer(self.graph, self.config, generator=self.generator)` (если `generator` передан — используется он; `constructions` — из системного графа, не из пользовательского).
- `self.last_llm_text`/`self.last_llm_verification` — только `backend=="llm"` (P4 — удалить).

### 5.2 `TurnResult` и `TurnSnapshot` (аддитивно)
```python
@dataclass(frozen=True)
class TurnResult:
    ...  # все текущие поля без изменений
    plan: ResponsePlan | None = None       # NEW: план realizer'а; None в legacy/ingest/restore? (см. ниже)

@dataclass(frozen=True)
class TurnSnapshot:
    ...  # все текущие поля без изменений
    plan: ResponsePlan | None = None       # NEW
```
- `turn(self, text: str) -> TurnResult` — **без изменений**.
- `TurnResult` для `backend=="realizer"` всегда имеет `plan` (включая `restore_context`/ingest? ingest — `_turn_learning`: `plan=None` допустимо; restore — минимальный `ResponsePlan(intent="restore_context", construction_id="restore_context", backend=self.generator_backend, text=restored_text, claims=(), fallback=None)` или `None`; рабочее решение: `plan=None` для ingest и restore, тесты фиксируют `plan is None` там и `plan is not None` для обычного хода realizer'а).
- `TurnSnapshot.plan` — заполняется `_record_snapshot(..., plan=plan)`; `symbolic_response` = текст realizer'а/Generator до Verifier? В 0.5 для realizer'а: `symbolic_response = generated_before_verifier` (текст `Generator`/realizer до Verifier), `final_response = plan.text` (после Verifier/fallback) — семантика как у legacy (`symbolic_response` vs `final_response`).

### 5.3 `_turn_body` (изменения)
Было (1038–1040):
```python
symbolic_text = generated.text
if restore_snapshot is None:
    generated = self._stylize(generated, parse, memory, text)
```
Стало:
```python
symbolic_text = generated.text
plan: ResponsePlan | None = None
if restore_snapshot is None:
    if self.generator_backend == "realizer":
        generated, plan = self._realize(generated, parse, memory, text)
    else:
        generated = self._stylize(generated, parse, memory, text)
```
(`_stylize` в P4 удаляется вместе с LLM-веткой; остаётся только `_realize`.)

### 5.4 `Dialogue._realize` (новый метод)
```python
def _realize(
    self,
    generated: GeneratedResponse,
    parse: ParseResult,
    memory: WorkingMemory,
    text: str,
) -> tuple[GeneratedResponse, ResponsePlan]:
    """Realizer v0 → Verifier (строгий) → partial_drop/fallback → план ответа."""
    plan = self.realizer.realize(
        parse, memory,
        TurnContext(...как в 1019–1033...),
        owner_id=self.owner_id,
        turn_index=self.turn_index,
    )
    focus = next(
        (m.lemma for m in parse.nodes
         if m.node_type is NodeType.CONCEPT and m.lemma not in {SELF_LEMMA, USER_LEMMA}),
        None,
    )
    verification = self.verifier.verify(
        plan.text,
        allowed_facts=plan.allowed_statements(),
        intent=plan.intent,
        focus=focus,
        mode=None,
    )
    self._trace("VERIFIER_RESULT", {... как 1606–1614, без изменений полей ...})
    if verification.allowed and verification.partial:
        # пометить dropped claims (сопоставление dropped_sentences с claims по in_text/леммам)
        plan = self._apply_partial_drop(plan, verification)
        self._trace("VERIFIER_DROP", {... как 1689–1703 ...})
    if not verification.allowed or (verification.partial and not verification.text.strip()):
        fallback_plan = self.realizer.fallback(
            parse, memory, generated,
            owner_id=self.owner_id,
            topic_node_id=generated.topic_node_id,
            reason="verifier_reject",
        )
        fv = self.verifier.verify(
            fallback_plan.text,
            allowed_facts=fallback_plan.allowed_statements(),
            intent=fallback_plan.intent,
            focus=focus,
            mode=None,
        )
        if not fv.allowed or (fv.partial and not fv.text.strip()):
            # последний рубеж: текст unknown_generic из банка (уже проверен)
            fallback_plan = fallback_plan.with_claims(
                [c for c in fallback_plan.claims if c.epistemic is EpistemicStatus.UNKNOWN]
            )
        final_plan = fallback_plan
        out_text = final_plan.text
        self._trace("REALIZER_FALLBACK", {
            "reason": "verifier_reject",
            "has_topic": generated.topic_node_id is not None,
            "construction_id": final_plan.construction_id,
            "epistemic_counts": final_plan.epistemic_counts,
            "allowed": fv.allowed,
            "verifier_reason": fv.reason,
        })
    else:
        out_text = verification.text if verification.partial else plan.text
        final_plan = plan.with_text(out_text)
    if final_plan.fallback is not None:
        self._trace("REALIZER_FALLBACK", {
            "reason": final_plan.fallback,
            "has_topic": generated.topic_node_id is not None,
            "construction_id": final_plan.construction_id,
            "epistemic_counts": final_plan.epistemic_counts,
        })
    self._trace("RESPONSE_PLAN", final_plan.to_log_payload(
        include_text=self.config.logging.include_text,
    ))
    return replace(generated, text=final_plan.text), final_plan
```
- `_apply_partial_drop(plan, verification)`: claim помечается `dropped_by_verifier=True`, если его subject/object-леммы не встречаются в `verification.text` (та же нормализация) или claim не имеет `in_text`; `in_text` пересчитывается по `verification.text`. Формально: `in_text` = леммы в итоговом тексте; `dropped_by_verifier = was_in_text and not in_text_after`. Если `verification.text` пуст — fallback.
- `VERIFIER_RESULT`/`VERIFIER_DROP` payload — как в 0.4 (совместимо с `logger._sanitize_data`), без LLM-полей.
- `_trace("RESPONSE_PLAN", ...)` — всегда для realizer'а (включая fallback); в `logger._sanitize_data` — ветка `RESPONSE_PLAN` (см. §8).

### 5.5 Удаляемое в P4 (исчерпывающе)
Символы `griga/dialogue.py` (строки по HEAD `8aceef9`):
- импорт `from griga.speech.stylist import LLMStylist` (98);
- `SYMBOLIC_FIRST` (165–176), `_LLM_SKIP_INTENTS` (181), `_LLM_CONTEXT_MAX_FACTS` (186), `ZERO_COVERAGE_LLM_INTENTS` (192–198), `WEAK_ACK_PROPERTY_CONSTRUCTIONS` (203), `_WHY_HONEST_RE`/`_WHY_CAUSE_RE`/`_WHY_EMOTION_RE`/`_WHY_NEGATION_BEFORE_RE`/`_why_claims_cause_or_emotion` (284–323), `fact_coverage` (245–265), `_coverage_words` (214–230), `_lemma_in_text` (233–242);
- **остаются:** `_coverage_morphology` (208), `_emotion_markers` (268) — используются в `_is_learning_text` (1172);
- параметры `__init__`: `use_llm_stylist`, `stylist`; поля: `self.use_llm_stylist`, `self.stylist`, `self.last_llm_text`, `self.last_llm_verification`, `self._arbiter_allowed_facts`; блок 475–511 (LLM init) и `last_llm_*` (509–511); сбросы в `_turn_body` (854–855); ветка `else: self._stylize` (в P4 — только `_realize`);
- методы: `_intent_hint` (1395–1398), `_soft_mode` (1400–1453), `_unknown_words_for_prompt` (1455–1497), `_stylize` (1499–1718), `_choose_response` (1720–1825), `_is_weak_property_ack` (1827–1844), `_stale_facts` (1846–1892), `_stale_fallback` (1894–1924), `_llm_context` (1926–2116), `_fact_line` (2250–2272);
- ставшие неиспользуемыми импорты: `language_name`, `describe_markers`, `LLMStylist` (проверить pyflakes).
- **Не трогать:** `_resolve_correction_coreference`, `_remember_last_object`, `_record_snapshot` (расширить `plan`), `_seed_nodes`, `_turn_learning`, `_is_learning_text`, `close_session`, эпизод/рефлексию.

---

## 6. Verifier (`griga/speech/verifier.py`)

- **Логика не меняется** (P1–P3); API:
  ```python
  verify(text, allowed_facts=None, *, intent=None, focus=None, mode=None, stale_facts=()) -> VerificationResult
  ```
  Использование в `Dialogue._realize`: `allowed_facts=plan.allowed_statements()`, `intent=plan.intent`, `focus=<lemma темы>`, `mode=None`, `stale_facts=()`.
- **Что проверяется:** `Safety` → `Language` (`detect_language(text)` == `self.language`, `unknown` ок; для MVP язык сессии `ru`) → `verify_facts` (claims S-R-O из `parser.parse(text, source="llm")` против белого списка; `ACTIVE_STATUSES` фильтр; числа; stale/retracted; self-правила). Синонимы/родители/self-провайдер — как сейчас.
- **`partial_drop` — остаётся:** `_finalize_verification` (1517–1578) без изменений; `partial=True, reason="partial_drop", text=remaining, dropped_sentences`; `allowed=False` — только если hard-нарушения вырезали весь текст/одиночное нарушение без остатка.
- **`SOFT_MODES`/`mode`:** остаются как прямой API `Verifier` (существующие verifier-тесты); в потоке `Dialogue` для realizer'а не используются (`mode=None`). `_soft_mode` в `Dialogue` удаляется в P4 (см. §5.5).
- **P4-чистка:** `llm_text` → `candidate_text` (22 вхождения); комментарии/докстринги без «LLM» (кроме `source="llm"` — белый список); `self.parser.parse(text, source="llm")` (1750) — **оставить** (историческая метка perception-источника ADR-046).
- `VerificationResult`/`ClaimVerdict` — без изменений (0.4-совместимость).

---

## 7. Конфиг (`griga/config.py`, `config.toml`)

### 7.1 Новые секции (P2–P3)
```toml
[generator]
# Блок 0.5: backend ответа.
# "llm" — конвейер до 0.5 (Generator + опциональный LLM-стилист по [llm]); дефолт P1–P3.
# "realizer" — realizer v0 (план ответа + epistemic status + graph fallback), LLM не вызывается.
# После P4 допустимо только "realizer".
backend = "llm"

[epistemic]
# Блок 0.5: пороги эпистемического статуса claim'ов (доли уверенности ребра/утверждения).
know_threshold = 0.7
suppose_threshold = 0.3
```
```python
# griga/config.py
@dataclass(frozen=True)
class GeneratorConfig:
    """Блок 0.5: backend генератора ответа (llm — до P4, realizer — новый)."""
    backend: str = "llm"   # после P4: "realizer"

@dataclass(frozen=True)
class EpistemicConfig:
    """Блок 0.5: пороги know/suppose для плана ответа realizer'а."""
    know_threshold: float = 0.7
    suppose_threshold: float = 0.3
```
- `Config`: `generator: GeneratorConfig = GeneratorConfig()`, `epistemic: EpistemicConfig = EpistemicConfig()` (аддитивно; рядом с `generation`/`logging`).
- `load_config`: `_section(data, "generator")`, `_section(data, "epistemic")`; старые конфиги без секций → дефолты; `backend=str(generator.get("backend", "llm")).strip().lower()`; `_number(...)`.
- `_validate`:
  ```python
  if cfg.generator.backend not in {"llm", "realizer"}:   # после P4: {"realizer"}
      raise ValueError("generator.backend must be one of ['realizer', 'llm']")
  if not 0.0 <= cfg.epistemic.suppose_threshold <= cfg.epistemic.know_threshold <= 1.0:
      raise ValueError("epistemic thresholds must satisfy 0 <= suppose_threshold <= know_threshold <= 1")
  ```
- P4: `LLMConfig` (69–85), `Config.llm` (172), `_section(data, "llm")` (214), парсинг (286–295), валидация (380–389), `[llm]` в `config.toml` (51–65) — **удалить**; `GeneratorConfig.backend` дефолт `"realizer"`, допустимое множество `{"realizer"}`; `GenerationConfig.max_attempts` (44–46) остаётся.

### 7.2 Совместимость
- Старые конфиги без `[generator]`/`[epistemic]` → `backend="llm"` (до P4) / `"realizer"` (после P4), пороги по умолчанию.
- P4: конфиг с `[llm]` или `backend="llm"` → `ValueError` с понятным сообщением («LLM удалён в 0.5, используйте realizer»); `[llm]` без `[generator]` не игнорируется молча.
- Никаких env-переменных для backend не вводим (только конфиг + `Dialogue(generator_backend=)` + переходный CLI `--generator` в P3).

---

## 8. Логи (`griga/logger.py`)

- Схема JSONL v1 (`griga.trace.v1`, `logger.py:29,416–426`) **не меняется**; новые события аддитивны.
- Новая ветка `_sanitize_data` для `RESPONSE_PLAN`:
  ```python
  if event == "RESPONSE_PLAN":
      if not isinstance(data, dict):
          return {"value": _sanitize(data)}
      # include_text=false: только счётчики/коды (без имён и лемм)
      return {
          "schema": _sanitize(data.get("schema")),
          "intent": _sanitize(data.get("intent")),
          "construction_id": _sanitize(data.get("construction_id")),
          "backend": _sanitize(data.get("backend")),
          "fallback": _sanitize(data.get("fallback")),
          "claims_count": _sanitize(data.get("claims_count")),
          "epistemic_counts": _sanitize(data.get("epistemic_counts")),
          "in_text_count": _sanitize(data.get("in_text_count")),
          "dropped_count": _sanitize(data.get("dropped_count")),
          "tone": _sanitize(data.get("tone")),
          "effort": _sanitize(data.get("effort")),
      }
  ```
  **Важно:** при `include_text=false` `data` от `ResponsePlan.to_log_payload(include_text=False)` уже без текста/claim'ов; ветка санитайзера — дополнительный барьер (не пропустить `text`/`claims`, если пришли). При `include_text=true` `StructuredLogger._payload` возвращает `data` как есть (`_json_compatible`), т.е. полный план с текстом/claim'ами.
- Новая ветка `REALIZER_FALLBACK`:
  ```python
  if event == "REALIZER_FALLBACK":
      if not isinstance(data, dict):
          return {"value": _sanitize(data)}
      return {
          key: _sanitize(data.get(key))
          for key in ("reason", "has_topic", "construction_id", "epistemic_counts", "allowed", "verifier_reason")
          if key in data
      }
  ```
  (короткие строки-коды `reason`/`construction_id` безопасны; имена/леммы не пишутся).
- `VERIFIER_RESULT` (262–282), `VERIFIER_DROP` (301–311) — без изменений; используются и для realizer'а.
- **P4 — удалить ветки:** `LLM_PROMPT` (233–249), `LLM_MODEL` (250–261), `LLM_RETRY` (283–292), `LLM_REJECTED` (293–300), `ARBITER` (312–329); убрать `LLM_RAW_OUTPUT`/`LLM_RETRY_OUTPUT` из digest-множества (226–232), оставить `SYMBOLIC_RESPONSE`, `FINAL_RESPONSE`; обновить докстринг модуля (без Ollama/LLM). Старые события в исторических `logs/*.jsonl` читаются общим санитайзером (ветки не нужны).
- Приватность: по умолчанию `include_text=false` — в `RESPONSE_PLAN`/`REALIZER_FALLBACK` нет имён/лемм/текстов; `logs/`/`*.jsonl` в `.gitignore`; логи не в граф (DEBT-104).

---

## 9. Тесты 0.5 (обязательные файлы и проверки)

| Файл (новый) | Что проверяет (минимум) |
|---|---|
| `tests/test_0_5_construction_nodes.py` | `load_construction_graph()`: 175 узлов `NodeType.CONSTRUCTION`, `scope=global`, `origin=system`, `owner_id=None`, metadata-поля; `load_constructions_from_graph(...) == load_constructions()` (порядок/слоты/паттерны); `sync_construction_nodes` идемпотентен (`created=175`, повтор `created=0, updated=0`); невалидный JSON/битый узел → `ValueError`; пользовательский `KnowledgeGraph(MemoryStorage())` не получает construction-узлов от `Dialogue`; `NodeType.CONSTRUCTION`-узлы не попадают в счётчики «пользовательского» графа; `construction_from_node` ошибки (неизвестный интент/слот/плейсхолдер) |
| `tests/test_0_5_plan_epistemic.py` | `EpistemicStatus` значения; `PlanClaim.to_statement()`; `ResponsePlan.allowed_statements()` исключает `unknown`/`—`/dropped; `epistemic_counts`/`in_text_count`/`dropped_count`; правило: `confirmed`→know, `system`→know, `promoted`→know, `asserted`+`user`+0.8→know, `0.5`→suppose, `0.2`→unknown, `inferred`→suppose, `source="llm"`→suppose (никогда know), нет ребра→unknown; конфиг порогов и валидация (`suppose>know` → `ValueError`); `to_log_payload(include_text=False)` без лемм/текста |
| `tests/test_0_5_realizer.py` | `Realizer.realize` на `MemoryStorage`: план есть, `backend="realizer"`, `schema`, `text` непуст; слоты/`used_node_ids` из активных узлов; intent/construction_id совпадают с `Generator.generate`; тексты 25 реплик (или подвыборка) совпадают с legacy `Generator`; `fallback()`: тема с активным ребром → `fallback="node_template"`, текст из конструкции отношения (не «Я запутался»); нет ребра → `fallback="unknown"`, текст из `признать_незнание` (`unknown_topic`/`unknown_generic`), claim `unknown`; в `realizer.py` нет строк-шаблонов ответов/списка конструкций (сканер: нет русских фраз из `constructions.json`, нет `Я запутался`); LLM не вызывается (нет `stylist`, `requests.post` не вызывается) |
| `tests/test_0_5_verifier_realizer.py` | `_realize`: `Verifier.verify` вызван с `allowed_facts=plan.allowed_statements()`, `mode=None`; `allowed=True` → `plan.text == verification.text`; `partial_drop` (искусственный hard-claim в тексте) → `partial=True`, `VERIFIER_DROP`, claim помечен `dropped_by_verifier`, текст = surviving; `allowed=False`/пусто → `Realizer.fallback`, `REALIZER_FALLBACK`, текст из банка; safety/language-отказ → fallback; `Verifier` API/`VerificationResult` не изменены (старые `test_m45_verifier.py`, `test_m47_4_claim_verifier.py` зелёные) |
| `tests/test_0_5_feature_flag.py` | `config.toml`/`Config` `[generator] backend` (валидация; дефолт P3 `"llm"`, после P4 `"realizer"`; неизвестно → `ValueError`); `Dialogue(generator_backend="realizer")` → `realizer is not None`, `stylist is None`, LLM не вызывается; `Dialogue(generator_backend="llm")` → прежний путь (FakeStylist вызывается); `Dialogue(graph, cfg)` без аргумента — из конфига; `Dialogue.turn` сигнатура `inspect.signature` = `(self, text: str) -> TurnResult` (без новых обязательных параметров); `TurnResult.plan` (None для legacy, ResponsePlan для realizer); легаси `Dialogue` без меты/`--text` не сломан; `test_m45_dialog_regression.py` без стилиста зелёный; CLI/agent `--generator` (P3) |
| `tests/test_0_5_logs_plan.py` | `RESPONSE_PLAN` в JSONL (schema v1): `include_text=false` → только счётчики/`epistemic_counts`, нет имён/лемм/текста (проверка подстрок с уникальным именем/фразой); `include_text=true` → полный план; `REALIZER_FALLBACK` при fallback (счётчики); `VERIFIER_RESULT`/`VERIFIER_DROP` для realizer'а; новые логи не содержат `LLM_*`/`ARBITER`; `logs/` не в граф (дельта узлов/рёбер 0); `test_0_4_logs.py` и `test_m30_2_trace_logger.py` обновлены (без `_FakeStylist`/`LLM_PROMPT`) |
| `tests/test_0_5_realizer_regression.py` | 25 реплик `tests/test_m45_dialog_regression.py::TEXTS`, `Config(memory=MemoryConfig(top_k=8), generator=GeneratorConfig(backend="realizer"))`, `KnowledgeGraph(MemoryStorage())`, `learning=False`; для каждой: Verifier `allowed=True`, контрольные утверждения baseline PASS (импорт `check_assertions` из `bug-reports/phase0-01/tools/capture_regression_baseline.py` или дублирование в тесте), `response_sha256` == значению из `bug-reports/phase0-01/14-regression-baseline.json` (25/25); baseline-файлы не изменяются (sha256 json/md до/после); `allowed=25, failed=0`; `construction_id != "fallback"` для всех 25 |
| `tests/test_0_5_no_llm.py` | Скан `griga/ scripts/ interfaces/ tests/ config.toml requirements.txt pyproject.toml` регэкспом `(?i)(llm|stylist|ollama|saiga|qwen|model_router|сайга|ллм|стилист|модельный роутер|языковая модель)`; допустимые строки — белый список: только `source="llm"`/`source == "llm"` в `griga/perception/parser.py`, `griga/speech/verifier.py` и тесте perception-метки (≤6 строк, точные regex); `import griga.speech.stylist` → `ModuleNotFoundError`; `import requests` в `griga/` — 0; в `config.toml` нет `[llm]`, `backend="realizer"`; `Dialogue` без `stylist`/`use_llm_stylist`/`last_llm_*`; `--llm-stylist`/`--generator` отсутствуют в `--help` CLI/agent; `requirements.txt` без `requests`; полный pytest без Ollama/сети (проверяется в P4) |
| `tests/test_0_5_russian_only.py` | `constructions.json`: шаблоны только кириллица/цифры/пунктуация/пробелы (без латиницы/иероглифов в шаблонах; исключения для латинских имён в слотах — если есть, перечислить); `realizer.py`/`construction_nodes.py` без веток `"en"`/`"zh"`; `relative_time.py` без `_MONTHS_EN`/`if lang == "en"`; в `griga/speech/` нет en/zh-словарей ответов (кроме `language.py` — коды сессии/детектор); `language.py` `SUPPORTED_LANGUAGES` не расширен |

**Существующие тесты (P4):**
- **Удалить:** `test_m30_llm_stylist.py`, `test_m30_3_rich_context.py`, `test_m42_model_choice.py`, `test_bug_010_qwen_cjk.py`, `test_bug_011_honest_why_llm.py`, `test_m47_5_arbiter.py`, `test_bug_008_weak_ack_arbiter.py`.
- **Переписать:** `test_bug_004_za_chto_rad.py`, `test_bug_005_prichyom_ya.py`, `test_bug_012_speed.py`, `test_m41_language.py`, `test_m49_language_profile.py`, `test_m46_source_llm.py`, `test_m47_2_stale_reference.py`, `test_m47_2_identity.py`, `test_m47_preprocessor.py`, `test_m46_dialog_regression.py`, `test_m47_2_dialog_regression.py`, `test_m48_dialog_regression.py`, `test_m50_dialog_regression.py`, `test_m46_retrieval.py`, `test_m50_history.py`, `tests/integration/test_p0_session.py`, `test_0_4_logs.py`, `test_m30_2_trace_logger.py`, `test_bug_015_identity_negation.py`, `test_agent_cli.py`, `test_cli.py`.
- **Проверить/почистить:** `test_m39_penguins.py`, `test_m33_possession.py`, `test_m44_count.py`, `test_m44_intents.py`, `test_m46_routing.py`, `test_m46_ingest.py`, `test_m47_3_session.py`, `test_m48_type_check.py`, `test_m48_v062_fixes.py`, `test_m47_2_coreference.py`, `test_m40_verifier_v2.py`, `test_m31_deep_parser.py`, `test_m50_1_turn_router.py`, `test_m50_activation.py`, `test_m50_context_edges.py`, `test_m50_personal_subgraph.py`, `test_m50_shared_scope.py`, `test_0_2_self_path.py`, `test_bug_014_related_to.py`, `test_bug_020_default_creator.py`, `learning/test_reflection.py`, `integration/test_reflection_flow.py`, `test_m45_verifier.py`, `test_m47_4_claim_verifier.py` (при переименовании `llm_text`→`candidate_text` — обновить keyword-вызовы, если есть).
- **`[pg]`:** `pytest -q -o addopts= -m pg` → 7 passed, skip нет (если PostgreSQL доступна); при недоступной БД — явный skip в отчёте (не PASS). Новые 0.5-тесты `[pg]` не требуют (только `MemoryStorage`); PostgreSQL-графы не меняются.
- **Арифметика DoD:** база на входе (0.4) — `1347 passed, 6 skipped` (1353 собранных); после P4 — **`0 failed`, `0 skipped`**; 6 прежних skip-тестов были LLM log-replay в `test_m46_dialog_regression.py` (2), `test_m47_2_dialog_regression.py` (3), `test_m48_dialog_regression.py` (1) — все три файла входят в перечень переписываемых §9, после переписывания без локальных логов skip исчез; не-LLM skip нет; факт P4 — `1285 passed, 0 failed, 0 skipped` (арифметика `1353 − 125 − 46 + 21 + 83 − 1 = 1285`; `20` §5.1 / `22` §4; решение `DEF-05-01` — `23-stepa-def-05-01-decision.md`); в `20-anton-report.md` — точный перечень удалённых/добавленных тестов и итог.
- **Факт P4 (для сверки с `22`/`20`):** удалено 8 LLM-файлов (105 test-функций / 125 собранных кейсов; дополнительно к перечню «Удалить» — `tests/test_m46_source_llm.py`, заменён `tests/test_0_5_generated_source.py` — тест perception-метки `source="llm"` без LLM); переписанные тесты без LLM-ожиданий; ядро-проверки сохранены.

---

## 10. grep-критерий удаления LLM (P4)

**Команда (обязательная, из корня репозитория):**
```powershell
git grep -n -I -i -E "llm|stylist|ollama|saiga|qwen|model_router|сайга|ллм|стилист|модельный роутер|языковая модель" -- griga scripts interfaces tests config.toml requirements.txt pyproject.toml
```
**Ожидание:** 0 строк, кроме белого списка (точные места):
1. `griga/perception/parser.py` — строки со значением метки perception-источника `source == "llm"` / `"llm"` в допустимых значениях `source` (ADR-046, `user|llm|ingest`).
2. `griga/speech/verifier.py` — одна строка `self.parser.parse(text, source="llm")` (вызов разбора проверяемого текста).
3. Тест perception-метки (переписанный `tests/test_0_5_generated_source.py` или `tests/test_m46_source_llm.py`, если оставлено имя) — строки, где встречается только `source="llm"`/`source == "llm"`.

**Как проверить:**
1. После P4 выполнить команду; сохранить вывод в `bug-reports/phase0-05/20-anton-report.md` (если 0 строк — «0 matches»); каждая строка вне белого списка — дефект, P4 не принят.
2. `pytest tests/test_0_5_no_llm.py -q -o addopts=` — машинная проверка того же регэкспа + белый список (≤6 regex), отсутствие `requests` в `griga/`, `ModuleNotFoundError` на `griga.speech.stylist`, отсутствие `[llm]`/`--llm-stylist`.
3. Дополнительно (информационно, не гейт): та же команда по `*.md docs README.md CHANGELOG.md bug-reports` — перечень исторических/живых доков; живые доки не правятся в 0.5 (см. `10-stepa-plan.md` вопрос 16).
4. `git grep -n -I -i "requests" -- griga scripts` → 0; `requirements.txt` без `requests`.

**Почему `source="llm"` остаётся:** это метка perception-источника (M46/ADR-046), а не LLM-инфраструктура; `Verifier` разбирает проверяемый текст с этим источником, чтобы речь не становилась фактами. `origin="llm"` в схеме 0.2 не существует (CHECK: `system/legacy/user/promoted/inferred`).

---

## 11. Карта файлов 0.5

**Новые файлы (код):**
- `griga/speech/plan.py` — `EpistemicStatus`, `PlanClaim`, `ResponsePlan`, `PLAN_SCHEMA`.
- `griga/speech/construction_nodes.py` — `load_construction_graph`, `load_constructions_from_graph`, `construction_from_node`, `construction_to_metadata`, `sync_construction_nodes`, `ConstructionSyncReport`, `CONSTRUCTION_BANK_VERSION`, `CONSTRUCTION_SOURCE`.
- `griga/speech/realizer.py` — `Realizer`, `epistemic_for`.

**Изменяемые файлы (код):**
- `griga/speech/generator.py` — `GeneratedResponse.topic_node_id`, `Generator.render_slots` (аддитивно; тексты не меняются).
- `griga/dialogue.py` — `generator_backend`, `self.realizer`, `_realize`, `_apply_partial_drop`, `TurnResult.plan`, `TurnSnapshot.plan`, трассы `RESPONSE_PLAN`/`REALIZER_FALLBACK`; P4 — удаление LLM-кода (§5.5).
- `griga/config.py`, `config.toml` — `GeneratorConfig`, `EpistemicConfig`; P4 — удаление `LLMConfig`/`[llm]`.
- `griga/logger.py` — ветки `RESPONSE_PLAN`, `REALIZER_FALLBACK`; P4 — удаление LLM-веток.
- `griga/interfaces/cli.py`, `griga/interfaces/agent.py` — P3 `--generator {llm,realizer}`; P4 — удаление `--llm-stylist`/`--generator`, добавление/передача `generator_backend` (P3) и удаление LLM-параметров (P4).
- `griga/speech/verifier.py` — P4: `llm_text`→`candidate_text`, чистка комментариев (логика не меняется).
- `griga/perception/parser.py` — P4: переименование внутренних `_LLM_*` → `_GENERATED_*`, чистка комментариев; `source="llm"` остаётся.
- `griga/session/relative_time.py` — P4: удалить `_MONTHS_EN` и `en`-ветки `format_moment`/`_format_moment_parts` (только русский).
- `griga/speech/__init__.py` — P3/P4: экспорт новых `Realizer`/`ResponsePlan`/`EpistemicStatus` (по желанию), удаление `LLMStylist`/`DEFAULT_MODEL`/`REASONING_INTENTS`/`normalize_intent`.
- `griga/learning/episode.py`, `reflection.py`, `griga/perception/models.py`, `deep_parser.py`, `griga/speech/{intents,language,preprocessor}.py`, `griga/__init__.py`, `scripts/cleanup_graph_junk.py` — P4: только комментарии/докстринги (2–6 вхождений «LLM»).
- `scripts/` — новых LLM-скриптов нет; `scripts/cleanup_graph_junk.py` — комментарий.

**Удаляемые файлы (P4):**
- `griga/speech/stylist.py`.
- Тесты: `tests/test_m30_llm_stylist.py`, `tests/test_m30_3_rich_context.py`, `tests/test_m42_model_choice.py`, `tests/test_bug_010_qwen_cjk.py`, `tests/test_bug_011_honest_why_llm.py`, `tests/test_m47_5_arbiter.py`, `tests/test_bug_008_weak_ack_arbiter.py`.

**Новые тесты:** `tests/test_0_5_{construction_nodes,plan_epistemic,realizer,verifier_realizer,feature_flag,logs_plan,realizer_regression,no_llm,russian_only}.py`.

**Конфиг/зависимости:** `config.toml` (`[generator]`, `[epistemic]`; `[llm]` удалён в P4); `requirements.txt` (P4: `requests>=2.31.0` удалён); `pyproject.toml` — без изменений.

**Прочее (P4):** `interfaces/create-shortcuts.ps1`, `interfaces/start-cli.ps1`, `interfaces/README.md` — убрать LLM-упоминания; `CHANGELOG.md` — запись 0.5; `docs/DEBT.md` — `DEBT-326/327/329` closed; живые доки — не правятся (перечень в `20`); `.env.example` — без изменений (только БД); `.env` — не читается, ручная проверка пользователя до P4.

**Артефакты блока:** `bug-reports/phase0-05/{10-stepa-plan,11-0-5-contract,12-adr-input,13-dasha-requirements,20-anton-report,21-dasha-scenarios,22-dasha-report,99-final-report}.md`, `30-regression-realizer.json` (baseline 0.1 `bug-reports/phase0-01/14-regression-baseline.*` не перезаписывается).

**DDL:** новых таблиц/колонок/миграций **нет** (`nodes`/`edges`/`graph_events` 0.2–0.4 не меняются; construction-узлы — в in-memory системном графе; `migrate_0_2.py --check` OK).
