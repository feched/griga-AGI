# 11-0-8-contract.md — Канонический контракт блока 0.8 «Доверие (минимум)»

- **Дата:** 01.01.2027. **Ветка:** `foundation`, HEAD `146a859` (`146a859fdd536f04ec2ffb9ec1bff1da295551f0`) = `origin/foundation` (0.7 закоммичен и запушен); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`. **Блок:** 0.8.
- **Источник:** `10-stepa-plan.md` (решения), `00-source-plan-0.8.md` (требования и дополнения пользователя). При расхождении действуют этот файл и `10-stepa-plan.md`.
- **Объём:** хранение trust на ребре и агрегата источника (не узел пользователя), начальные значения и `inferred`, единый `TrustManager` в `EdgeService`, формулы, повышение по независимым `owner_id`, промоушен (`trust>=min_trust` + `min_distinct_owners` + нет конфликта + согласие), `auto_promote`/`system_sources`, ручной `promote`/`unpromote` 0.2, аудит, миграция по origin (бэкап+dry-run), тесты (включая 3 именованных), карта файлов, конфиг.
- **Порядок реализации:** P1 (`[trust]` initial-* + `TrustPolicy`) → P2 (`trust_sources` DDL + хранилища) → P3 (`TrustManager` + `EdgeService` + промоушен + 3 именованных теста) → P4 (отчётчики M51/materialize/Verifier) → P5 (`migrate_0_8.py` + прогон на рабочей БД + `20-anton-report.md`) → P6 (полные проверки/отчёт). Приёмка Даши — после P6; P5-детали можно упростить, но backup+dry-run+check обязательны.
- **Не изменять:** `main`/тег; 17 удалённых `bug-reports/*.md`; личный untracked txt в `docs/`; `.env`; baseline 0.1 (`14-regression-baseline.{json,md}`) и `bug-reports/phase0-05/30-regression-realizer.json`; `docs/`; `griga/reflection/*` (гештальты/сон/фон/агрегаты); `griga/learning/episode.py`; `griga/tracing/*`; `griga/speech/*` (кроме проверки read-only, без правок); `griga/session/*`; `griga/environment/*`; `griga/storage/schema.sql` — только аддитивный `CREATE TABLE IF NOT EXISTS trust_sources`, другие таблицы/колонки/индексы не менять; `scripts/migrate_0_2.py` не менять; ACL/карантин 0.2 не ослаблять; `Edge.weight` не трогать.
- **Важно (grep 0.5):** `tests/test_0_5_no_llm.py` сканирует `griga/ scripts/ interfaces/ tests/ config.toml requirements.txt pyproject.toml` на токены `llm`/`stylist|ollama|saiga|qwen|model_router|…`. В новом коде/тестах/конфиге не писать эти литералы даже в комментариях; использовать «без генеративной модели», «детерминированно».
- **Важно (часы 0.3):** `tests/test_0_3_no_direct.py` запрещает `datetime.now(`/`time.time(`/`date.today(`/`time.monotonic(` в `griga/**/*.py` вне allowlist. `griga/graph/trust.py`, правки `edge_service.py`/`materialize.py`/`reflection.py` используют только `TimeProvider`/`clock`/`now`; allowlist **не расширять**.
- **Важно (0.2/0.7 не сломать):** 51 тест 0.2 и 74 пункта 0.7 остаются зелёными; `compute_trust` сохраняет возвраты 0.2; `_maybe_auto_promote` сохраняет `trust_penalty`; `promote`/`unpromote` сохраняют права/ошибки/анонимизацию/аудит; M51 не меняет операции/вес кроме добавления вызова `report_conflict`; 0.7-метаданные и `close_session`-порядок не меняются.

---

## 1. Термины и инварианты

- **`min_trust`** — синоним `TrustPolicy.trust_threshold` (дефолт `0.7`). Отдельный ключ `min_trust` в конфиге **не вводится**.
- **Каноническое ребро** — ребро без `mirror_of`; для зеркала канон = `_find_edge(edge.canonical_edge_id)` (`edge.py:140–149`). Зеркала не считаются отдельными владельцами/источниками; trust зеркала — проекция канона.
- **Независимый владелец (`owner_id`)** — валидный UUID пользователя (не None, не строка сессии). Сессии одного владельца, повторы тем же владельцем, `assertion_count` без нового UUID и зеркала **не** увеличивают `distinct_owners`.
- **`trust` ≠ `weight`.** `weight` — `Edge.weight` (активация/забывание/рефлексия); `trust` — `edges.metadata["trust"]` + `trust_sources` (надёжность/допуск к промоушену). `TrustManager` не вызывает `update_weight`, `graph.update_edge_weight`, не пишет `edge.weight`/`metadata["weight"]`, не меняет `_sync_mirror_weights`/`reconcile_mirrors`.
- **Единственный писатель trust в рантайме** — `TrustManager` (`griga/graph/trust.py`). `EdgeService` делегирует; `Reflection`, `materialize`, `Verifier` trust не вычисляют и в `metadata["trust"]` не пишут — только сообщают (`report_conflict`), Verifier в 0.8 read-only и trust не меняет.
- **Не в узле пользователя:** USER-узел (`NodeType.USER`, `KnowledgeGraph.find_user_node`, `graph.py:336–364`) не изменяется; `nodes.metadata` для trust не используется. Агрегат источника — таблица `trust_sources`, ключи `origin:<origin>` и `user:<uuid>`.
- **ACL/карантин 0.2 не ослабляются:** `_check_acl_write` (`graph.py:399–415`) без изменений; trust пишется только в существующие разрешённые пути рёбер; `promote`/`unpromote` по-прежнему только `quarantine ↔ global`; системные рёбра вне промоушена.
- **Значения** — `float` в `[0.0, 1.0]`, `round(x, 6)`; нечисло/NaN/вне диапазона в `metadata["trust"]` считается отсутствующим и заменяется начальным по origin при чтении/мутации (ленивый fallback).
- **Время** — `TimeProvider`/`clock` (по умолчанию `SystemTimeProvider`), без прямых часов; `source.updated_at` в PostgreSQL — `now()`.
- **Логи/ПДн** — аудит только в `graph_events` (существующая таблица), без сырых текстов/имён/лемм; UUID пользователей допустимы (как contributors 0.2).

---

## 2. Хранение trust

### 2.1. На ребре — `edges.metadata["trust"]`
- Поле JSONB `metadata->>'trust'` (число) на ребре; **новая колонка `edges` не вводится**, `Edge.to_row/from_row`/`weights`/`scope`/`origin`/уникальные индексы не меняются.
- Дополнительные ключи metadata (существующие/новые):
  - `trust` — число `[0,1]`;
  - `distinct_owners` — int (как в 0.2 `compute_trust`);
  - `conflict` — bool (как в 0.2; активный конфликт);
  - `validation` — существующий (`"conflict"` от M51/materialize; не перезаписывать без причины);
  - `consent` — вход промоушена: `bool` (tri-state: `True`/`False`/отсутствует; не-bool трактуется как отсутствие); в whitelist промоушена **не входит** (остаётся в аудите `promote`);
  - `trust_reason`/`trust_conflict_reason` — опционально короткий код причины последнего изменения (без текста); допустимо не писать, если аудит достаточен.
- `origin="system"` → `trust=1.0` неизменно (подтверждения/конфликты на системном ребре — no-op для trust).
- `origin="promoted"` → `trust=0.8` при промоушене и при `compute_trust` без конфликта; при конфликте `0.8*0.5=0.4`.
- Зеркало (`mirror_of`) копирует metadata канона при `ensure_mirror`; отдельный trust не начисляется; `TrustManager.source_keys_for`/`on_confirmation`/`report_conflict` для зеркала разрешают канон (или no-op для подтверждений; trust — проекция).
- `Edge.weight` не меняется ни при каких trust-операциях.

### 2.2. Агрегат источника — таблица `trust_sources`

**DDL (аддитивно, идемпотентно; в `griga/storage/schema.sql`):**
```sql
CREATE TABLE IF NOT EXISTS trust_sources (
    source_key TEXT PRIMARY KEY,
    trust REAL NOT NULL CHECK (trust >= 0.0 AND trust <= 1.0),
    confirmation_count INTEGER NOT NULL DEFAULT 0 CHECK (confirmation_count >= 0),
    conflict_count INTEGER NOT NULL DEFAULT 0 CHECK (conflict_count >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```
- **Ключи:** `origin:<origin>` для `origin ∈ {"system","user","legacy","promoted","inferred"}`; `user:<uuid>` для валидного UUID пользователя. Иных форматов нет.
- **Начальные строки:** 5 origin-строк со значениями `initial_<origin>`; каждая `user:<uuid>` — `initial_user=0.5` (создаётся лениво при первом обращении/ребре; миграция создаёт строки для всех существующих `users`).
- **Источники ребра (`source_keys_for(edge)`):**
  `{f"origin:{trust_origin(edge)}"} ∪ {f"user:{edge.owner_id}" если owner_id} ∪ {f"user:{c}" для каждого валидного UUID из edge.metadata["contributors"]}` (дедуп, порядок стабильный: origin, owner, contributors по первому появлению). Для `origin="system"` допускается только `origin:system` (пользовательские ключи не добавляются); для зеркала — источники канона.
- **`PostgresStorage` (новые методы, существующие не менять):**
```python
def load_trust_source(self, source_key: str) -> dict[str, Any] | None: ...
def load_trust_sources(self) -> list[dict[str, Any]]: ...
def save_trust_source(self, source_key: str, *, trust: float,
                      confirmation_count: int | None = None,
                      conflict_count: int | None = None) -> dict[str, Any]: ...
def ensure_trust_source(self, source_key: str, trust: float) -> dict[str, Any]: ...
```
`ensure_trust_source` — `INSERT ... ON CONFLICT (source_key) DO NOTHING`, затем `load_trust_source` (не перетирает живое значение). `save_trust_source` — upsert с `updated_at = now()`. `truncate_all` дополняется `trust_sources` в `TRUNCATE`.
- **`MemoryStorage`:** `self.trust_sources: dict[str, dict[str, Any]] = {}` (поля `trust`, `confirmation_count`, `conflict_count`, `updated_at` — `datetime` из `TimeProvider` или None); те же 4 метода; `truncate_all` очищает `trust_sources`.
- **Схема в БД:** 8 таблиц (7 существующих + `trust_sources`); `init_schema` идемпотентна; новые узлы/рёбра не создаются; `migrate_0_2.py --check` не затрагивается.

---

## 3. Конфиг `[trust]` и начальные значения

### 3.1. `config.toml` (канон; `[promotion]` без изменений)
```toml
[trust]
# Блок 0.2/0.8: доверительная политика промоушена и начальные значения trust.
trust_threshold = 0.7            # min_trust в DoD/контракте
min_distinct_owners = 2
distinct_owner_weight = 0.5
conflict_penalty = 0.5
# Блок 0.8: начальные значения trust по origin (живые, меняются событиями).
initial_system = 1.0
initial_user = 0.5
initial_legacy = 0.5
initial_promoted = 0.8
initial_inferred = 0.5

[promotion]
auto_promote = true
require_manual_confirm = false
system_sources = ["self_model", "azbuka", "synonyms", "seed"]
```
### 3.2. `griga/config.py`
```python
@dataclass(frozen=True)
class TrustPolicy:
    trust_threshold: float = 0.7
    min_distinct_owners: int = 2
    distinct_owner_weight: float = 0.5
    conflict_penalty: float = 0.5
    initial_system: float = 1.0
    initial_user: float = 0.5
    initial_legacy: float = 0.5
    initial_promoted: float = 0.8
    initial_inferred: float = 0.5
```
- **Валидация (в `TrustPolicy.__post_init__`, сохранить существующие сообщения/условия):**
  `0 < distinct_owner_weight <= 1`; `0 < conflict_penalty <= 1`; `0 <= trust_threshold <= 1`; `min_distinct_owners >= 2` («min_distinct_owners must be >= 2: one owner cannot promote»); для каждого `initial_*`: `0.0 <= value <= 1.0` (иначе `ValueError("trust.<name> must be in [0, 1]")`).
- `load_config`: читает новые ключи `initial_*` через `_number(trust, "initial_...", default)`; старые конфиги без ключей → дефолты; `[promotion]` парсинг/валидация не меняются; `Config.trust`/`promotion` поля прежние.
- `_KNOWN_SECTIONS` не меняется (новых секций нет); `system_sources` — существующий ключ, новых ключей `auto_promote`/`system_sources` не вводим.
- `PromotionConfig` и `DEFAULT_SYSTEM_SOURCES` не меняются.

### 3.3. Начальные значения (канон)
| Объект | Значение | Правило |
|---|---|---|
| `system` | `initial_system = 1.0` | `trust_origin == "system"`; неизменно |
| `user` | `initial_user = 0.5` | `trust_origin == "user"`; новый пользователь/его ребро |
| `legacy` | `initial_legacy = 0.5` | `trust_origin == "legacy"` (в т.ч. unpromote) |
| `promoted` | `initial_promoted = 0.8` | `origin="promoted"` (promote/`compute_trust` без конфликта) |
| `inferred` | `initial_inferred = 0.5` | `origin="inferred"` **или** `metadata["inferred"] is True` |
| `user:<uuid>` (агрегат) | `initial_user = 0.5` | стартовый дефолт нового пользователя; живёт и меняется |
| `origin:<origin>` (агрегат) | `initial_<origin>` | 1.0/0.5/0.5/0.8/0.5 |

**`trust_origin(edge)`:**
```python
if edge.origin == ORIGIN_INFERRED or (edge.metadata or {}).get("inferred") is True:
    return ORIGIN_INFERRED
if edge.origin in VALID_ORIGINS:
    return edge.origin
return ORIGIN_LEGACY
```
**Инициализация:**
1. `EdgeService.add_edge` → после `_normalize_layer`/`graph.add_edge`/`_contribute`/сохранения: `trust_manager.on_edge_created(saved)` (ставит `metadata["trust"]` по origin, если отсутствует/невалиден; ensure origin-source и user-source`(ы)`; при `metadata["validation"]=="conflict"`/`conflict is True` — однократный `report_conflict(reason="validation_conflict")`).
2. `EdgeService.ensure_mirror` — копирует metadata канона (trust), ensure не создаёт новых владельцев.
3. `TrustManager.trust_of(edge)` — чтение: валидное число из `metadata["trust"]` → вернуть; иначе `initial_trust(trust_origin(edge))` **без записи**.
4. `TrustManager.ensure_edge_trust(edge)` — запись: если нет/невалидно — поставить `initial_trust(origin)` (в `ensure_mirror`/`promote`/`unpromote`/`on_edge_created`/`ensure_source` при необходимости); возвращает значение.
5. `promote` → `0.8`; `unpromote` → `0.5`; миграция `--apply` → всем рёбрам `initial_trust(trust_origin(edge))` + строки `trust_sources`.

---

## 4. API `TrustManager`

**Модуль:** `griga/graph/trust.py` (не импортирует `edge_service.py`/`dialogue.py`/`speech`/`reflection`; допустимы `graph.edge`, `graph.graph` только через `Any`/`storage`, `config`, `session.time_provider`).
```python
from __future__ import annotations
import uuid
from dataclasses import dataclass, field
from typing import Any

@dataclass(frozen=True)
class TrustChange:
    edge_id: uuid.UUID
    before: float
    after: float
    reason: str
    origin: str
    source_keys: tuple[str, ...] = ()
    source_before: tuple[tuple[str, float], ...] = ()
    source_after: tuple[tuple[str, float], ...] = ()
    distinct_owners: int = 0
    conflict: bool = False

@dataclass(frozen=True)
class PromotionDecision:
    allowed: bool
    reason: str
    trust: float
    distinct_owners: int
    conflict: bool
    consent_source: str | None = None

class TrustManager:
    def __init__(
        self,
        graph: Any,
        config: Any | None = None,
        *,
        session_id: str | None = None,
        edge_service: Any | None = None,
        clock: Any | None = None,
    ) -> None: ...

    # --- значения / источники ---
    def trust_origin(self, edge: Any) -> str: ...
    def initial_trust(self, origin: str | None) -> float: ...
    def trust_of(self, edge: Any) -> float: ...
    def ensure_edge_trust(self, edge: Any) -> float: ...
    def source_keys_for(self, edge: Any) -> tuple[str, ...]: ...
    def ensure_source(self, source_key: str, *, origin: str | None = None) -> float: ...
    def source_trust(self, source_key: str) -> float: ...

    # --- жизненный цикл ---
    def on_edge_created(self, edge: Any) -> Any: ...
    def on_confirmation(self, edge: Any, owner_id: Any, *,
                        source: str = "edge_service:add") -> TrustChange | None: ...
    def report_conflict(self, edge: Any, *, reason: str,
                        source: str | None = None,
                        actor_id: Any = None) -> TrustChange | None: ...

    # --- политика ---
    def compute_trust(self, edge: Any) -> tuple[float, int, bool]: ...
    def evaluate_promotion(self, edge: Any) -> PromotionDecision: ...
    def has_consent(self, edge: Any, distinct_owners: int) -> tuple[bool, str | None]: ...
    def is_conflict(self, edge: Any) -> bool: ...
```
**`EdgeService` (изменения аддитивно/минимально):**
```python
class EdgeService:
    def __init__(...): ...
        # после self.storage = graph.storage:
        self.trust_manager = TrustManager(
            graph, self.config, session_id=self.session_id,
            edge_service=self, clock=None,
        )
```
- `EdgeService.compute_trust(edge) -> tuple[float, int, bool]` — делегирует `self.trust_manager.compute_trust(edge)`; возвраты 0.2 сохранены (см. §5).
- `EdgeService.add_edge`: после `_save_edge(saved)`:
  - зафиксировать `owner = getattr(self.graph, "owner_id", None)` **до** `_contribute` и `new_owner = owner is not None and str(owner) not in contributors_before`;
  - `self.trust_manager.on_edge_created(saved)`;
  - если `new_owner` — `self.trust_manager.on_confirmation(saved, owner, source="edge_service:add")` (если у ребра уже был этот owner в contributors — no-op);
  - затем `self._maybe_auto_promote(saved)` (как в 0.2).
- `EdgeService._maybe_auto_promote(edge)`: сохранить сигнатуру/поведение 0.2; внутри:
  - `if edge.effective_scope != SCOPE_QUARANTINE: return edge`;
  - `if _is_system_edge(edge, self.promotion): return edge` (системное вне промоушена; без trust-событий);
  - `if not self.promotion.auto_promote or self.promotion.require_manual_confirm: return edge`;
  - `decision = self.trust_manager.evaluate_promotion(edge)` (обновляет trust/distinct/conflict по формуле/живому значению; при конфликте — `self._audit_event(edge, "trust_penalty", owner_id=None, before=None)` и `return edge` — **сохранить событие 0.2**);
  - если `not decision.allowed` (причина `not_enough_owners`/`trust_below_threshold`/`consent_denied`/`no_consent`/`conflict`/`inactive`/`inferred?` — inferred не отдельная причина) → `return edge`;
  - `return self.promote(edge.id, promoter_id=None, source="auto:promote")` (как в 0.2; при `ValueError/PermissionError` вернуть edge).
- `TrustManager.evaluate_promotion` не мутирует edge; если нужно пересчитать trust (например, фикстура с contributors без trust) — вызвать `compute_trust(edge)` (как 0.2), затем проверить gates. Для ребра с уже живым trust и большим числом owners `compute_trust` даст то же значение (0.5/1.0; promoted 0.8; system 1.0).
- `promote`/`unpromote` (сигнатуры/исключения 0.2 сохранить):
  - `promote`: в проверках дополнительно `has_consent` при `promoter is None` (авто) и при `promoter is not None and not admin` (если `consent is False` → `ValueError("consent denied")`; `consent is True`/отсутствие — как 0.2); при конфликте `promoter is None` → `ValueError("conflict: auto-promotion blocked")` (как 0.2); `metadata["trust"] = initial_promoted = 0.8` после установки `origin=promoted`; ensure `origin:promoted` 0.8; аудит `promote` (`after.trust=0.8`, `after.consent`/`consent_source` при наличии) + `trust_change(reason="promote", before=old, after=0.8)`; whitelist metadata 0.2 **не расширять** (consent не сохраняется в metadata промоушенного ребра); `compute_trust` для promoted → 0.8 (см. §5).
  - `unpromote`: после `origin=legacy/scope=quarantine` `metadata["trust"] = initial_legacy = 0.5`; ensure `origin:legacy` 0.5; аудит `unpromote` (`after.trust=0.5`) + `trust_change(reason="unpromote", before, after=0.5)`; права/ошибки 0.2 без изменений.
- `EdgeService.save_edge` trust не пересчитывает (чтобы не перетирать живое значение); `update_weight`/`negate_edge`/`retract_edge`/`restore_edge`/`set_status` — поведение 0.2 без изменений; **trust-понижение при negate/retract выполняет вызывающий отчётчик** (`materialize`) через `report_conflict`; если `EdgeService.negate_edge`/`retract_edge` вызываются напрямую (не из materialize) — trust не меняется, если вызывающий явно не вызвал `report_conflict`; для согласованности допускается в `EdgeService.negate_edge`/`retract_edge` вызывать `self.trust_manager.report_conflict(..., reason="negated"/"retracted", source="edge_service:...")` — тесты 0.2 не проверяют trust при negate/retract, поведение добавочное; канон: **вызывать в EdgeService**, а materialize при использовании graph-примитивов тоже сообщает (идемпотентность по `metadata["conflict"]` защищает от двойного штрафа). Если negate/retract идут через `EdgeService`, повторный вызов materialize — no-op. `restore_edge` trust не восстанавливает (Phase 2).
- `Verifier`: без изменений; trust не читает/не пишет.

---

## 5. Формулы (канон)

Обозначения: `w = distinct_owner_weight` (0.5), `p = conflict_penalty` (0.5), `thr = trust_threshold` (0.7 = `min_trust`), `N = distinct_owners`.

### 5.1. `compute_trust(edge) -> (trust, N, conflict)`
1. `owners = distinct_owners(edge)` (0.2: contributors ∪ `graph_events assert/quarantine_add` с owner_id != NULL, дедуп UUID; зеркала игнорируются/канон); `N = len(owners)`.
2. `conflict = is_conflict(edge)` = `has_conflict(edge)` (0.2) **или** `metadata["validation"]=="conflict"` **или** `metadata["conflict"] is True` **или** `edge.status not in ACTIVE_STATUSES` (если edge active false — трактуем как конфликт/неактивность для trust; для `compute_trust` это `conflict=True`, штраф применяется). Для `origin=system`: `conflict=False` для trust-штрафа (system не понижается).
3. `origin = trust_origin(edge)`.
4. `base`:
   - `origin == "system"` → `initial_system = 1.0`;
   - `origin == "promoted"` → `initial_promoted = 0.8`;
   - `N > 0` → `min(1.0, w * N)` (1→0.5, 2→1.0, ≥3→1.0);
   - `N == 0` → `initial_trust(origin)` (0.5 для user/legacy/inferred; 1.0/0.8 для system/promoted; не обнулять).
5. если `conflict` и `origin != "system"`: `trust = round(base * p, 6)`; иначе `trust = round(base, 6)`.
6. записать `edge.metadata["trust"] = trust`, `edge.metadata["distinct_owners"] = N`; если `conflict` — `edge.metadata["conflict"] = True`; если `not conflict` — не удалять существующий `conflict` (снятие — Phase 2), но при пересчёте без конфликта trust = base (см. идемпотентность: `compute_trust` пересчитывает от базы, не умножает текущее повторно).
7. вернуть `(trust, N, conflict)`.

**Примеры (дефолты):**
| Ситуация | N | Конфликт | `trust` |
|---|---|---|---|
| `system` | 0 | нет | 1.0 |
| `promoted` | 2 | нет | 0.8 |
| `user` / `legacy` / `inferred`, 0 владельцев (чтение/начальное) | 0 | нет | 0.5 |
| 1 владелец | 1 | нет | 0.5 |
| 2 владельца | 2 | нет | 1.0 |
| 1 владелец + конфликт | 1 | да | 0.25 |
| 2 владельца + конфликт | 2 | да | 0.5 |
| `promoted` + конфликт | 2 | да | 0.4 |

### 5.2. `on_confirmation(edge, owner_id, source=...)`
1. Валидировать `owner_id` как UUID; если None/невалиден — `None`. Для зеркала — `None` (или канон, но подтверждение по зеркалу не учитывается).
2. Определить новый ли это владелец: `old_owners = distinct_owners(edge)` до/или `metadata["distinct_owners"]`; если `owner_id` уже в owners и `metadata["distinct_owners"] == len(owners)` — **no-op** (`return None`): повтор того же владельца/сессии не повышает.
3. Если владелец новый (или `distinct_owners` вырос): `before = trust_of(edge)`; `trust, N, conflict = compute_trust(edge)` (с учётом активного конфликта); для `system` — no-op (1.0); для `promoted` — trust = max(current/0.8) (compute даёт 0.8, не понижает).
4. Обновить агрегаты источников: для `user:<owner_id>` и `origin:<origin>` (кроме `origin == "system"`) применить `t' = min(1.0, round(t + w * (1.0 - t), 6))`; `confirmation_count += 1`; если `origin == "promoted"`/`legacy`/`inferred` — обновлять `origin:<origin>` тоже (агрегат живой); `user:<owner_id>` — всегда (если owner_id валиден).
5. Если `before != after` или `N` изменился/добавлен источник — записать ребро через `storage.save_edge(edge)`/`edge_service._save_edge` (осторожно: не рекурсивно в `add_edge`; использовать `_save_edge`) и аудит `trust_change` (`reason="confirmation"`, `source=...`, `after.trust`, `distinct_owners=N`, `source_*`); вернуть `TrustChange`; если изменений нет — `None`.
6. `weight` не трогать.

### 5.3. `report_conflict(edge, *, reason, source=None, actor_id=None)`
1. Разрешить канон (зеркало → канон, если найден; иначе само).
2. Если `trust_origin(edge) == "system"` — no-op (`return None`; системный trust всегда 1.0).
3. Если `metadata["conflict"] is True` и `reason` не требует нового штрафа — **no-op** (`return None`): идемпотентность активного конфликта; повторный `report_conflict` не умножает trust повторно. (Исключение: если `metadata["conflict"]` ещё не True — применяем.)
4. `before = trust_of(edge)`; `after = round(before * p, 6)`; clamp `[0,1]`; `edge.metadata["trust"] = after`; `edge.metadata["conflict"] = True`; `edge.metadata["distinct_owners"]` сохранить/пересчитать при необходимости.
5. Агрегаты источников: для каждого `key` из `source_keys_for(edge)`: `t' = round(t * p, 6)`; `conflict_count += 1` (кроме `origin:system`); сохранить `trust_sources`.
6. Сохранить ребро (`storage.save_edge`/`_save_edge`) и аудит `trust_change` (`reason`, `source`, `actor_id`→owner_id, `before`, `after`, `conflict=True`, `source_before/after`); вернуть `TrustChange`.
7. `weight` не трогать. `restore_edge`/снятие `conflict` trust не восстанавливают (Phase 2). Для negated/retracted reason передаёт вызывающий (`"negated"`, `"retracted"`, `"conflict_triple"`, `"validation_conflict"`, `"consent"` не сюда).

### 5.4. `trust_of` / `ensure_edge_trust`
- `trust_of(edge)`: взять `edge.metadata.get("trust")`; если это `int/float` (не bool), finite, `0.0 <= x <= 1.0` → `float(x)`; иначе `initial_trust(trust_origin(edge))` (без записи).
- `ensure_edge_trust(edge)`: если в metadata нет валидного trust — записать `initial_trust(trust_origin(edge))`; вернуть.

### 5.5. Агрегаты источника — примеры
| Событие | `user:<uuid>` | `origin:<origin>` |
|---|---|---|
| старт нового пользователя | 0.5 | — |
| подтверждение (новый owner) | `t + 0.5*(1-t)` (0.5→0.75) | `t + 0.5*(1-t)` (0.5→0.75) |
| конфликт | `t*0.5` (0.5→0.25) | `t*0.5` |
| повторное подтверждение тем же owner | без изменений | без изменений |
| повторный конфликт на том же ребре | без изменений (idempotent) | без изменений |
| `system` | — | 1.0 всегда |

---

## 6. Независимое подтверждение: правила

- **Считается:** тот же канонический триплет `(source_id, relation_type, target_id)`, **новый** валидный UUID `owner_id`, отсутствовавший в `distinct_owners` (contributors ∪ однозначные `graph_events` `assert`/`quarantine_add` с `owner_id != NULL`). Для разных сессий одного владельца — один owner_id → не повышает.
- **Не считается:** повтор того же владельца/сессии; `assertion_count` без нового UUID; `confirm_edge` тем же владельцем; зеркала; `answer_trace`/Verifier; инфо-события без owner_id (NULL не владелец, `test_acl_12`).
- **Порог:** `distinct_owners >= min_distinct_owners` (дефолт 2; `<2` запрещён валидатором). `distinct_owner_weight` влияет на trust (0.5 на владельца) и на прирост агрегата источника; высокий trust одного владельца/source **не** снижает `min_distinct_owners` ниже 2; авто-промоушен одним владельцем запрещён; ручной `promote` — исключение (contributor/admin).
- **Идемпотентность:** повторный вызов `on_confirmation` для уже учтённого owner_id — no-op без аудита/изменений; `compute_trust` всегда пересчитывает от `base` и не накапливает повышение бесконечно.

---

## 7. Промоушен

### 7.1. Условия (авто и ручной)
**Общие для авто (`_maybe_auto_promote`):**
1. `edge.effective_scope == "quarantine"`;
2. `not _is_system_edge(edge, self.promotion)` и `trust_origin(edge) != "system"` (системные вне промоушена; `origin=system` trust=1.0, не промоутится);
3. `promotion.auto_promote is True` и `promotion.require_manual_confirm is False`;
4. `not conflict` (`is_conflict` ложно: нет `has_conflict`, нет `validation=="conflict"`, `metadata["conflict"]` не True, `edge.is_active`);
5. `distinct_owners >= trust.min_distinct_owners` (≥2);
6. `trust >= trust.trust_threshold` (`min_trust=0.7`), где `trust` — живой/`compute_trust`;
7. **согласие владельца** `has_consent(edge, distinct_owners)`:
   - `metadata.get("consent") is True` → `(True, "metadata")`;
   - `metadata.get("consent") is False` → `(False, "consent_denied")`;
   - `consent` отсутствует (или не bool) → `(True, "contributors")`, если у ребра есть `>= min_distinct_owners` различных владельцев в contributors/`graph_events assert/quarantine_add` (совместимость 0.2; фактические утверждения владельцев); иначе `(False, "no_consent")`;
8. концы не персональные (`_endpoints_personal`, 0.2) — для `promote` проверяется как раньше (`ValueError("personal_edge_requires_anonymization: ...")`).
**Ручной `promote`:** те же ограничения системности/личных концов/слоя/прав (contributor или `admin`), плюс:
- `consent is False` и `not admin` → `ValueError("consent denied")`;
- конфликт/низкий trust/один владелец **не блокируют** ручной `promote` (исключение DoD «кроме ручного promote»; 0.2-семантика: `promoter is not None` пропускает проверки conflict/distinct/trust);
- результат: `origin="promoted"`, `trust=0.8`, аудит.
**`promote` для `promoter=None` (авто):** при конфликте `ValueError("conflict: auto-promotion blocked")`, при `distinct < min_distinct_owners` `ValueError("not enough distinct owners for promotion")`, при `trust < trust_threshold` `ValueError("trust below threshold")` (сообщения 0.2 сохранить); добавить `ValueError("consent denied")`/`ValueError("consent required")` при необходимости (новые строки не ломают 0.2-тесты).
**`unpromote`:** без изменений 0.2 (только `origin=promoted`+`global`; права contributor/`promoted_by`/admin; системное/непромоушенное — `ValueError`); trust → `0.5` (`initial_legacy`).

### 7.2. `auto_promote` и `system_sources`
- `auto_promote=true` (дефолт) — авто-промоушен разрешён политикой; `false` — только ручной `promote` (CLI 0.2).
- `require_manual_confirm=true` — авто-промоушен выключен (`_maybe_auto_promote` возвращает ребро сразу), даже если `auto_promote=true`.
- `system_sources` — существующий список `[promotion]` (`self_model`, `azbuka`, `synonyms`, `seed`), предикат `_is_system_edge` (`edge_service.py:88–100`) без изменений; системные рёбра `origin="system"`/по меткам получают trust=1.0 и вне промоушена; новых источников/ключей не добавляем; `layers.py`/`migrate_0_2.py` не меняем.
- `origin="promoted"` не системный; `origin="legacy"/"user"/"inferred"` — кандидаты только из `quarantine` (не из `user`/`global`).

### 7.3. События промоушена/уничтоожения
- `promote`: `graph_events` `action="promote"`, `owner_id=promoter`, `scope="global"`, `source` (cli:promote/auto:promote), `before`/`after` как 0.2 + `after["trust"]=0.8`, `after["consent"]`/`consent_source` (если есть); плюс `trust_change` (`reason="promote"`, before→0.8) если before != 0.8 (если before уже 0.8 — только `promote`).
- `unpromote`: `action="unpromote"` как 0.2 + `after["trust"]=0.5`, плюс `trust_change` (`reason="unpromote"`, before→0.5).
- Анонимизация: `_PROMOTED_METADATA_WHITELIST` (`edge_service.py:32–42`) без изменений (содержит `trust`); `consent` не сохраняется в metadata промоушенного ребра; личные ключи (`source/session_id/asserted_by/user_id/owner_id/retracted_by/negated_by/mirror_of`) удаляются как 0.2; `anonymized=True` логика без изменений.
- `trust_sources` при промоушене: ensure `origin:promoted` (0.8); пользовательские ключи промоушенного ребра не создаются/не меняются (если contributors удалены анонимизацией — источник ребра = origin:promoted).

---

## 8. Отчётчики: Reflection / materialize / Verifier

### 8.1. `griga/learning/reflection.py` (M51)
- В `_mark_conflict` после установки `metadata["validation"]="conflict"` и весового штрафа (как в 0.7/0.2):
```python
self.edge_service.trust_manager.report_conflict(
    edge, reason="conflict_triple", source="reflection:conflict_triple"
)
```
(вызов только если trust-режим доступен; `EdgeService(self.kg)` уже создан в `__init__`, строка 126; в легаси `owner_id=None` — trust-запись не должна ломать регрессию 25: `TrustManager.report_conflict` для ребра в легаси-графе допускает работу, но чтобы не менять хеши/события регрессии, при `getattr(self.kg, "owner_id", None) is None` допускается no-op — канон: **report_conflict не пишет trust/аудит в легаси-контексте без владельца**, если `edge.owner_id is None` и `graph.owner_id is None` и `edge.effective_scope == "global"` (система/легаси) — см. §8.4).
- `conflict_slot` (344–436): trust не штрафуется (только `stale`/`asserted`/вес как в M51); `repeat`/`confirm_edge` trust не повышают.
- `is_a_closure`/`_create_inferred_edge`: допустимо аддитивно выставить `origin=ORIGIN_INFERRED`/`metadata["origin"]="inferred"` (рекомендуется для консистентности; если не делаем — `trust_origin` всё равно вернёт `inferred` по `metadata["inferred"] is True`). Вес/статус/структура не меняются.
- `griga/reflection/*`, `episode.py` — **без изменений**.

### 8.2. `griga/perception/materialize.py`
- `apply_parse` уже принимает `service` (только при `owner_id is not None` передаётся `Dialogue.edge_service`, `dialogue.py:780–784`). В 0.8:
  - после `validator`-конфликта (`metadata_extra["validation"]="conflict"`): после создания/получения ребра через `service.add_edge` вызвать `service.trust_manager.report_conflict(created_edge, reason="validation_conflict", source="materialize:validator")` (если `service` не None; для существующего ребра — `existing`; только на ребро, которое материализовано/помечено конфликтом, не на эталонные существующие рёбра);
  - после `_negate_for_statement`/`_retract_for_statement`: для каждого погашенного/ретрактнутого ребра вызвать `service.trust_manager.report_conflict(edge, reason="negated"/"retracted", source="materialize:negate"/"materialize:retract")` (если `service` не None);
  - `materialize` не вычисляет trust и не пишет `metadata["trust"]`; при `service=None` (легаси) trust не меняется.
  - Примечание: `EdgeService.add_edge` для ребра с `metadata["validation"]=="conflict"` сам вызовет `report_conflict(reason="validation_conflict")` в `on_edge_created`; вызов из materialize идемпотентен по `metadata["conflict"]` (повторный — no-op).

### 8.3. `griga/speech/verifier.py`
- Без изменений. Read-only: не пишет trust/граф/хранилище; `VerificationResult`/`ClaimVerdict`/`answer_trace` 0.6 не влияют на trust в 0.8; тест проверяет, что после `verify` trust/`trust_sources`/`graph_events` не изменились.
- Влияние `answer_trace` verdict на trust — Phase 2, не 0.8.

### 8.4. Легаси/регрессия 25
- `Dialogue` при `owner_id=None` передаёт `service=None` (`dialogue.py:780–784`); `materialize` trust не трогает. `Reflection` в легаси-графе без владельца: `TrustManager` не пишет `trust_change`/trust для рёбер с `graph.owner_id is None` и `edge.owner_id is None` и `edge.effective_scope == "global"` (система/легаси), чтобы не изменить побочные эффекты 25 реплик; при наличии владельца (пользовательская сессия) — пишет. Тест регрессии 25: новых узлов/событий/`trust_change` в легаси нет, `response_sha256` = baseline.

---

## 9. Аудит

- **Новое событие:** `storage.log_event(entity_type="edge", entity_id=edge.id, action="trust_change", before=..., after=..., source=..., session_id=self.session_id, owner_id=actor_id_or_None, scope=edge.effective_scope)`.
- **`before`:** `{"trust": <old float>, "conflict": <old bool>, "distinct_owners": <old int>}`.
- **`after`:**
  `{"trust": <new>, "origin": <origin>, "reason": <reason>, "source": <source>, "distinct_owners": <N>, "conflict": <bool>, "source_keys": [...], "source_before": {...}, "source_after": {...}}` (словари source_* — только ключи/числа; без ПДн/текста).
- **`source`:** `"trust_manager:<reason>"` или переданный (`"reflection:conflict_triple"`, `"materialize:validator"`, `"materialize:negate"`, `"materialize:retract"`, `"edge_service:add"`, `"promotion:auto"` и т.п. — короткие коды).
- **Когда пишется:** только при реальном изменении trust/конфликта/состава источников (не на no-op повторах); `on_edge_created` при первичной инициализации с `before=initial`? — **не писать** отдельное `trust_change` на первичную инициализацию (чтобы не плодить события на каждое новое ребро и не ломать 0.7/0.2 ожидания); писать при подтверждении/конфликте/promote/unpromote/изменении значения. Если `on_edge_created` обнаружил `validation="conflict"` и применил штраф — писать `trust_change(reason="validation_conflict")`.
- **Сохраняемые действия:** `create`, `update_weight`, `confirm`, `negate`, `retract`, `restore`, `set_status`, `promote`, `unpromote`, **`trust_penalty`** (в `_maybe_auto_promote` при конфликте — 0.2-тест), `trust_change` (новое). `promote`/`unpromote` `after` дополняются `trust`.
- **Миграция:** `graph_events` не пишет; отчёт/манифест бэкапа — вне git.
- **`load_events`/`graph_events` схема:** без изменений (entity_id UUID; source_key — в JSON after, не в entity_id).

---

## 10. Миграция существующих рёбер (`scripts/migrate_0_8.py`)

**Файл:** новый `scripts/migrate_0_8.py` (не менять `migrate_0_2.py`). **Бэкап вне git:** `%TEMP%\griga\backup-0.8\`.

**Режимы:** `--backup` (pg_dump custom `.dump` при наличии `pg_dump`, иначе JSON-таблицы `users, nodes, edges, graph_events, sessions, user_quotas, resource_pool`; manifest.json: timestamp, format, db host/dbname без пароля, files name/path/bytes/sha256, totals, dasha counts, user counts — числа), `--dry-run` (по умолчанию; только SELECT), `--apply` (требует `--backup` или `--backup-file` с проверкой sha256; без бэкапа — rc=2), `--check` (инварианты, rc 0/1).

**Правила:**
1. `trust_origin(edge)` — как в §3.3 (`metadata.get("inferred") is True` → inferred; иначе `origin` из `VALID_ORIGINS`; иначе legacy).
2. `_plan_edges_0_8(edges)` — для каждого ребра ожидаемое `initial_<trust_origin>`; считает `edges_by_origin`, `edges_missing_trust`, `edges_with_existing_trust`, `edges_to_set_trust` (всегда все при первом apply; после apply — 0, идемпотентность); `before_trust` сохраняется в плане (для отчёта, только числа/счётчики).
3. `_plan_sources(users)` — 5 origin-строк (`initial_*`) + `user:<uuid>` для каждого существующего `users.id` (`initial_user=0.5`); считает `trust_sources_to_create`, `users_total`; без имён/ПДн.
4. `--apply`: `PostgresStorage(dsn).init_schema()` (создаёт `trust_sources`, идемпотентно); `UPDATE edges SET metadata = jsonb_set(COALESCE(metadata,'{}'::jsonb), '{trust}', to_jsonb(%s::double precision), true) WHERE id=%s` (значение `initial_<trust_origin>`); `INSERT INTO trust_sources(source_key, trust, confirmation_count, conflict_count) VALUES (%s,%s,0,0) ON CONFLICT (source_key) DO NOTHING`; `graph_events` не пишет; `updated_at` рёбер не меняет; `sessions`/`user_quotas`/`resource_pool`/`answer_trace`/`nodes` не трогает; счётчики applied/before→after — в отчёт и `20-anton-report.md`.
5. `--check` (violations, иначе exit 1): таблица `trust_sources` есть; у всех `edges` `metadata ? 'trust'` и число `0<=trust<=1`; в `trust_sources` есть 5 origin-ключей и ключ для каждого `users.id` (или минимум валидные строки; для существующих пользователей — все) с trust в `[0,1]` и неотрицательными счётчиками; `nodes`/`edges` totals не изменились относительно отчёта до/после (в `--check` сравнивать с ожидаемыми/сохранёнными? — канон: `--check` проверяет инварианты схемы/значений и печатает info `nodes_total/edges_total/users/dasha/...`, без требования знать до; сравнение до/после делает Антон/Даша); `scope/origin` NULL=0; `dasha.nodes==18 and dasha.edges==6`; `sessions_total`, `user_quotas_count`, `answer_trace_total` печатаются info-полями (ожидаемо 1/1/3 с pre-existing сессией; не violations, если совпадают с до-снимком); `migrate_0_2.py --check` запускается отдельно и остаётся OK.
6. **Что не меняется:** количество узлов/рёбер/users, `weight`, `status`, `scope`, `origin`, `contributors`, `nodes`, `sessions`, `user_quotas`, `resource_pool`, `answer_trace`-узлы, `graph_events`, подграфы Даши (18/6) и пользователя (203/258 с оговоркой), сессия `d9bc30c6…`. Меняются только `edges.metadata->'trust'` (JSONB) и строки `trust_sources`.
7. **Ленивый fallback:** `TrustManager.trust_of` возвращает начальное по origin, если trust отсутствует; `on_edge_created`/`ensure_edge_trust` пишут при создании/мутации; это не отменяет массовую миграцию рабочей БД.
8. **Отчёт:** `20-anton-report.md` — путь/размер/sha256 бэкап-манифеста, dry-run счётчики, apply счётчики, check результат, `Даша 18/6`, `пользователь 203/258` с оговоркой, `8 таблиц`, `graph_events_total` до/после, `migrate_0_2 --check` OK, ограничения.

---

## 11. Тесты блока 0.8

### 11.1. Новые файлы (обязательные)
| Файл | Что проверяет |
|---|---|
| `tests/test_0_8_trust_config.py` | дефолты `TrustPolicy` (initial_*), чтение `config.toml`, старый конфиг без ключей → дефолты, валидация `0<=initial<=1`, старые ключи/валидация/`[promotion]` без изменений |
| `tests/test_0_8_trust_manager.py` | `TrustManager`: значения по origin; живое изменение; `compute_trust` 0.2-совместимость (1→0.5, 2→1.0, conflict 0.25/0.5); идемпотентность конфликта; подтверждение новым `owner_id` (не сессии/не повтор); `min_distinct_owners=2`; system=1.0 неизменен; promoted=0.8; зеркала не владельцы; `trust_sources` (origin/user 1.0/0.5/0.5/0.8/0.5 и user 0.5; подтверждение `t+0.5(1-t)`, конфликт `t*0.5`; не USER-узел); аудит `trust_change`; `trust != weight`; легаси `owner_id=None` |
| `tests/test_0_8_promotion.py` | **3 именованных теста** + `auto_promote=false`/`require_manual_confirm=true`, `system_sources`/`origin=system` вне промоушена, `consent` tri-state (True/False/absent+2 contributors), личные концы/анонимизация 0.2, ручной `promote`/`unpromote` 0.2 (права/ошибки/аудит/promoted 0.8/unpromote 0.5), `min_distinct_owners=3`/низкий trust/конфликт блокируют авто |
| `tests/test_0_8_migration.py` | чистые `_plan_edges_0_8`/`_plan_sources`: значения по origin (включая `metadata["inferred"]`), idempotent, счётчики, строки origin/user; apply требует backup; check-правила; без ПДн; только числа |
| `tests/test_0_8_reporters.py` | materialize validator/negate/retract → `report_conflict`/trust вниз, weight не тронут; Reflection `conflict_triple` → trust вниз через TrustManager, `conflict_slot` trust не штрафует, `repeat` не повышает; Verifier read-only (trust/events не меняются); легаси `service=None`/`owner_id=None` no-op; 0.7-гештальты/отчётчики не затронуты |

### 11.2. Три именованных теста (точные имена, `tests/test_0_8_promotion.py`)
1. **`test_0_8_untrusted_source_not_in_general`** — «недоверенный источник не попадает в general»: ребро-карантин с 1 владельцем (`trust=0.5 < 0.7`, `distinct=1 < 2`) / без согласия / с конфликтом → после `add_edge`/`_maybe_auto_promote` остаётся `scope="quarantine"`, `origin="user"`, события `promote` нет; подкейсы: `trust < trust_threshold`, один `owner_id`, конфликт.
2. **`test_0_8_trusted_source_promoted_to_global`** — «доверенный попадает»: 2 различных `owner_id`, `trust >= 0.7`, нет конфликта, `metadata["consent"]=True` → `scope="global"`, `origin="promoted"`, `metadata["trust"] == 0.8`, `promoted_from == "quarantine"`, `promote` и `trust_change` в `graph_events`.
3. **`test_0_8_new_user_starts_trust_05_and_changes`** — «новый пользователь trust=0.5 — стартовый дефолт, живёт и меняется»: новый `user:<uuid>`/его ребро стартуют с `0.5` (не особый trust, не скептичность Phase 2); конфликт меняет trust/источник (0.5→0.25), подтверждение — вверх (`user` 0.5→0.75 и т.п.); повтор того же владельца не меняет; значение читается из `trust_sources`/`metadata`, не константа; `weight` не меняется.

### 11.3. Инварианты прогона
- Полный `pytest -q -o addopts=` → **`1407 + новые passed, 0 failed, 0 skipped`** (новая база 0.8 фиксируется числом в `20-anton-report.md`; до новых тестов — 1407 passed/0 skipped).
- `pytest tests/test_0_2_*.py -q -o addopts=` → **51 passed**.
- `pytest tests/test_0_7_*.py -q -o addopts=` → **74 passed**.
- `pytest tests/test_0_6_*.py -q -o addopts=` → **48 passed**.
- `pytest -q -o addopts= -m pg` → **7 passed** (если добавлялись новые `[pg]` — с явным учётом; при недоступности БД skip не выдавать за PASS).
- Регрессия 25: `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=` → `12 passed`; 25/25 `allowed=True`, `failed=0`, `response_sha256` = baseline; `capture_regression_baseline.py --check` → `CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; baseline-файлы SHA-256 не изменились (`2A0E43EA…`, `AAE9B2BC…`, `AB63E059…`).
- `pyflakes griga scripts` → ровно 4 известных предупреждения (`forgetting.py:14`, `constructions.py:13`, `generator.py:39`, `scripts/demo_validation.py:14`), новых нет.
- `scripts/migrate_0_2.py --check` → `CHECK OK` (`violations: []`, `dasha: 18/6`).
- `test_0_5_no_llm.py` (3 строки белого списка, 0 вне), `test_0_5_russian_only.py`, `test_0_5_construction_nodes.py` (175/36), `test_0_3_no_direct.py`, `test_0_4_logs.py`, `test_0_5_logs_plan.py`, `test_0_4_scope_origin.py` — зелёные.
- Рабочая БД: Даша 18/6; «Пользователь» 203/258 с оговоркой (`answer_trace_total=3`, `sessions_total=1`, `user_quotas_count=1`, пул 1/16, сессия `d9bc30c6…` не тронута); 8 таблиц (`... + trust_sources`); узлы/рёбра/`graph_events` totals не изменились миграцией (кроме отсутствия аудита миграции); `temp_users=0`.

---

## 12. Карта файлов

| Файл | Статус | Что меняется |
|---|---|---|
| `griga/config.py` | изменить | `TrustPolicy`: + `initial_system/user/legacy/promoted/inferred` (дефолты + валидация); `load_config`: чтение `initial_*`; `[promotion]` без изменений |
| `config.toml` | изменить | `[trust]`: + `initial_*` с комментариями; `[promotion]` без изменений |
| `griga/graph/trust.py` | **новый** | `TrustManager`, `TrustChange`, `PromotionDecision`, формулы, источники, аудит `trust_change`, `evaluate_promotion`/`has_consent`/`is_conflict` |
| `griga/graph/edge_service.py` | изменить | `self.trust_manager`; `add_edge` on_edge_created/on_confirmation; `_maybe_auto_promote` через TrustManager (+ `trust_penalty`), system skip; `promote` trust 0.8/consent/audit; `unpromote` trust 0.5/audit; `compute_trust` делегирует; при negate/retract — `report_conflict` (идемпотентно); `weight`/ACL/карантин не менять |
| `griga/storage/schema.sql` | изменить (аддитивно) | `CREATE TABLE IF NOT EXISTS trust_sources (...)`; существующие таблицы/колонки/индексы не менять |
| `griga/storage/postgres.py` | изменить (аддитивно) | `load_trust_source(s)`, `save_trust_source`, `ensure_trust_source`; `truncate_all` + `trust_sources` |
| `griga/storage/memory.py` | изменить (аддитивно) | `trust_sources` dict + 4 метода; `truncate_all` очищает |
| `griga/learning/reflection.py` | изменить (минимально) | `_mark_conflict`: `report_conflict(reason="conflict_triple")`; `conflict_slot` trust не штрафует; `repeat` не повышает; опционально `_create_inferred_edge` origin=inferred (или полагаться на `trust_origin`); `episode.py` не менять |
| `griga/perception/materialize.py` | изменить (минимально) | сообщать `report_conflict` после validator-конфликта/negate/retract при переданном `service`; trust не считать/не писать; легаси `service=None` no-op |
| `griga/speech/verifier.py` | **не менять** | read-only; trust не трогает; только тест |
| `scripts/migrate_0_8.py` | **новый** | backup/dry-run/apply/check, `_plan_edges_0_8`, `_plan_sources`; бэкап `%TEMP%\griga\backup-0.8\`; не пишет `graph_events`; не трогает nodes/sessions/quota/pool/answer_trace |
| `tests/test_0_8_trust_config.py` | **новый** | конфиг/дефолты/валидация |
| `tests/test_0_8_trust_manager.py` | **новый** | TrustManager/формулы/источники/аудит/trust≠weight |
| `tests/test_0_8_promotion.py` | **новый** | 3 именованных теста + промоушен/consent/system/ручной 0.2 |
| `tests/test_0_8_migration.py` | **новый** | чистые правила миграции/идемпотентность/без ПДн |
| `tests/test_0_8_reporters.py` | **новый** | Reflection/materialize/Verifier отчётчики, легаси no-op |
| `bug-reports/phase0-08/` | создать | `10-stepa-plan.md`, `11-0-8-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md` (архитектор); позже `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`, `99-final-report.md`; `00/01` не перезаписывать |
| `griga/reflection/*`, `griga/learning/episode.py`, `griga/tracing/*`, `griga/speech/*` (включая verifier), `griga/session/*`, `griga/environment/*`, `griga/graph/graph.py`/`edge.py`/`layers.py`, `griga/interfaces/cli.py`, `scripts/migrate_0_2.py`, `docs/`, baseline-файлы | **не менять** | 0.7/0.6/0.2/ACL/карантин/вес/baseline не трогаем; `cli.py` 0.2 работает без изменений |
| `bug-reports/phase0-01/14-regression-baseline.{json,md}`, `bug-reports/phase0-05/30-regression-realizer.json` | **не перезаписывать** | SHA-256 до/после совпадают |

---

## 13. Сводка конфига 0.8

- **Новые ключи `[trust]`:** `initial_system=1.0`, `initial_user=0.5`, `initial_legacy=0.5`, `initial_promoted=0.8`, `initial_inferred=0.5`; дефолты в `TrustPolicy`; старые конфиги без них работают.
- **Без изменений:** `trust_threshold=0.7` (он же `min_trust`), `min_distinct_owners=2` (валидатор `>=2`), `distinct_owner_weight=0.5`, `conflict_penalty=0.5`; `[promotion] auto_promote=true`, `require_manual_confirm=false`, `system_sources=["self_model","azbuka","synonyms","seed"]`.
- **Новые сущности:** таблица `trust_sources` (8-я таблица), `graph_events action="trust_change"`, модуль `griga/graph/trust.py`, скрипт `scripts/migrate_0_8.py`.
- **Не входит (границы):** полная trust-модель (история конфликтов, восстановление trust, кросс-пользовательские конфликты), «скептичность по умолчанию», гормоны, воспитание/отношения; мышление/воображение; агентность; 0.9/DEBT-015/`delete_user`/D-05/свип retention/живые доки; влияние `answer_trace` на trust; `weight`/ACL/карантин 0.2; `main`/тег/baseline/17 удалённых/личный txt/`.env`; en/zh; генеративная модель; админка/роли (CLI 0.2 достаточно); `docs/`.

---

## 14. Соответствие DoD (кратко)

- Живой trust на ребре (`metadata["trust"]`) + агрегат источника (`trust_sources`, `origin:*`/`user:*`), не в USER-узле — §2, §4, §5.
- Начальные значения `system=1.0/user=0.5/legacy=0.5/promoted=0.8/inferred=0.5`, новый пользователь 0.5 (живёт и меняется) — §3, §5.5, тест 3.
- Единый TrustManager в EdgeService; Reflection/materialize/Verifier только сообщают (Verifier read-only); формулы — §4–§8.
- Повышение по независимым `owner_id` (не сессии/один владелец/зеркала), `min_distinct_owners=2`, `distinct_owner_weight=0.5`, высокий trust не до 1 (кроме ручного promote) — §5.2, §6.
- `trust != weight`, weight не тронут — §1, §5, §11.
- Промоушен `trust>=min_trust` + `min_distinct_owners` + нет конфликта/ретракции + согласие; `auto_promote`/`system_sources`; system вне; ручной `promote`/`unpromote` 0.2 + аудит — §7.
- 3 именованных теста — §11.2; миграция backup+dry-run+check — §10; тесты/инварианты — §11.3; ADR — `12-adr-input.md`.
