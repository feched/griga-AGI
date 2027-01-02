# ADR-058: Доверие (минимум): trust, TrustManager, промоушен, миграция (блок 0.8)

**Статус:** accepted
**Дата:** 02.01.2027
**Связанные:** ADR-014, ADR-052, ADR-053, ADR-056, ADR-057, ADR-059;
блок 0.8 — `bug-reports/phase0-08/12-adr-input.md`, `11-0-8-contract.md`, `99-final-report.md`;
код — `griga/graph/trust.py`, `griga/graph/edge_service.py`, `griga/learning/reflection.py`, `griga/perception/materialize.py`, `griga/speech/verifier.py`, `griga/config.py`, `config.toml`, `griga/storage/{schema.sql,memory.py,postgres.py}`, `scripts/migrate_0_8.py`;
тесты — `tests/test_0_8_{trust_config,trust_manager,promotion,migration,reporters}.py`

## Контекст

В блоке 0.2 уже были введены `scope`/`origin`, ACL/карантин, `EdgeService` с каноном и зеркалом, `promote`/`unpromote` и анонимизацией, а также секции `[trust]` и `[promotion]`: `TrustPolicy(trust_threshold=0.7, min_distinct_owners=2, distinct_owner_weight=0.5, conflict_penalty=0.5)`, `PromotionConfig(auto_promote=True, require_manual_confirm=False, system_sources=("self_model","azbuka","synonyms","seed"))`. В `EdgeService` уже жили `compute_trust` (`trust = min(1, 0.5*owners)`, конфликт `*0.5`, запись `metadata["trust"]`), `distinct_owners`, `has_conflict`, `_maybe_auto_promote`, ручной `promote`/`unpromote` и whitelist промоушена, включающий `trust`.

Однако:

- не было живой числовой переменной `trust`: она пересчитывалась точечно при промоушене/тесте, не инициализировалась при создании ребра и не жила во времени;
- не было начальных значений по `origin` (`system`, `user`, `legacy`, `promoted`, `inferred`) и миграции существующих рёбер;
- не было агрегата надёжности источника;
- понижение при конфликте было разрозненным (`EdgeService`, `materialize`, M51), не было единого `TrustManager` и формализации «Reflection/materialize только сообщают, Verifier read-only»;
- повышение при независимом подтверждении не было формализовано (кто владелец, что с сессиями/повторами/зеркалами);
- промоушен не проверял живой trust, активный конфликт/ретракцию и согласие владельца; `promote` ставил расчётный `trust=1.0`, а не 0.8; `unpromote` не сбрасывал trust;
- не было аудита изменения trust (`trust_change`) и миграции/бэкапа/`dry-run` по `origin`.

Блок 0.8 реализует **минимум доверия**: живую переменную, детерминированные формулы и промоушен; полная trust-модель — Phase 2.

## Решение

### 1. Где живёт trust: ребро + `trust_sources`, не узел пользователя

- **На ребре:** `edges.metadata["trust"]` — число в `[0,1]` (`round(..., 6)`), JSONB. Новая колонка `edges` не вводится; `Edge.weight`, `to_row`/`from_row`, уникальные индексы не меняются. В metadata также могут лежать `distinct_owners`, `conflict`, `validation` (существующий) и входное поле `consent`.
- **Агрегат источника:** новая аддитивная таблица `trust_sources` — **8-я таблица** схемы (`schema.sql`, только `CREATE TABLE IF NOT EXISTS trust_sources`): `source_key TEXT PRIMARY KEY`, `trust REAL CHECK 0..1`, `confirmation_count`, `conflict_count`, `updated_at TIMESTAMPTZ`. Ключи: `origin:<origin>` (5 классов) и `user:<uuid>`. В `MemoryStorage`/`PostgresStorage` — `load_trust_source`, `load_trust_sources`, `save_trust_source`, `ensure_trust_source`, обновлённый `truncate_all`.
- **Не в USER-узле:** узел пользователя (`NodeType.USER`, `find_user_node`) не создаётся и не меняется trust-операциями; в `nodes.metadata` ключа `trust` нет.
- **Зеркала (`mirror_of`)** — проекция канона: trust синхронизируется с каноном, владельцев/источники не добавляют, вес не трогают; подтверждение по зеркалу — no-op.

### 2. Начальные значения по `origin`

Конфиг `[trust]` (`TrustPolicy` в `griga/config.py`): сохранены `trust_threshold=0.7` (он же `min_trust`), `min_distinct_owners=2` (валидатор `< 2` запрещает), `distinct_owner_weight=0.5`, `conflict_penalty=0.5`; добавлены `initial_system=1.0`, `initial_user=0.5`, `initial_legacy=0.5`, `initial_promoted=0.8`, `initial_inferred=0.5` с валидацией `[0,1]`. Старые конфиги без `initial_*` грузятся с дефолтами; `[promotion]` не менялся.

- `inferred = 0.5` — нейтральный старт «вывод без независимого подтверждения»: не 1.0 (не проверено) и не ниже 0.5 (не протаскиваем «скептичность по умолчанию» — она Phase 2). `trust_origin` трактует `origin="inferred"` **или** `metadata["inferred"] is True` как `inferred` (M51 ставит метку `inferred`, но не `origin`).
- Новый пользователь: `user:<uuid> = 0.5` (`initial_user`); его рёбра стартуют с `initial_user=0.5` — это стартовый дефолт, который живёт и меняется, а не «особый» trust.
- Инициализация: `EdgeService.add_edge` → `TrustManager.on_edge_created`; `ensure_mirror` копирует; `promote` → 0.8; `unpromote` → 0.5; `migrate_0_8.py --apply` → `initial_trust(trust_origin)` для всех рёбер; `trust_of` даёт ленивый fallback без записи.
- Легаси-граф без владельца (`owner_id=None`, `service=None`) trust и `trust_change` не пишет.

### 3. Единый `TrustManager` в `EdgeService`

Новый модуль `griga/graph/trust.py`: `TrustManager` (`trust_origin`, `initial_trust`, `trust_of`, `ensure_edge_trust`, `ensure_source`, `source_trust`, `source_keys_for`, `on_edge_created`, `on_confirmation`, `report_conflict`, `compute_trust`, `evaluate_promotion`, `has_consent`, `is_conflict`), а также `TrustChange`, `PromotionDecision`.

- `EdgeService.__init__` создаёт `self.trust_manager`; `EdgeService.compute_trust` делегирует ему, сохраняя возвраты 0.2; `add_edge` инициализирует trust и сообщает о новом `owner_id`; `_maybe_auto_promote`/`promote`/`unpromote` используют TrustManager.
- Единственный рантайм-писатель `metadata["trust"]` — `TrustManager` (плюс разрешённые пути `EdgeService.promote`/`unpromote` через `initial_trust` и SQL миграции). `Reflection`/`materialize` только сообщают:
  - `Reflection` M51: `conflict_triple` → `report_conflict(edge, reason="conflict_triple", ...)`; `conflict_slot` trust **не** штрафует (вытеснение значения слота, не конфликт истинности); `repeat` и повтор того же владельца trust не повышают; `is_a_closure`/`inferred` инициализируются по `trust_origin` (0.5);
  - `materialize`: при переданном `service` validator-конфликт, `negate`, `retract` вызывают `report_conflict` с причинами `validation_conflict`, `negated`, `retracted`; при `service=None`/легаси — no-op;
  - `Verifier` read-only: не изменялся, trust не трогает; `answer_trace` на trust в 0.8 не влияет; `griga/reflection/*` (гештальты/сон/фон/агрегаты), `episode.py`, `tracing/*`, `session/*`, `environment/*` не меняются.

### 4. Формулы, подтверждение и агрегат источника

- **`compute_trust`:** `base = min(1.0, distinct_owner_weight * distinct_owners)` (0 владельцев → начальное по `origin`); `system=1.0` неизменен; `promoted=0.8`; конфликт — **умножение** `round(base * conflict_penalty, 6)` идемпотентно на активный конфликт (`metadata["conflict"] is True`/`has_conflict`/`validation="conflict"`), без повторного умножения. Возвраты 0.2 сохранены: 1 владелец → `(0.5, 1, False)`, 2 → `(1.0, 2, False)`, 2+конфликт → `(0.5, 2, True)`, 1+конфликт → `(0.25, 1, True)`; `promoted` при конфликте → 0.4. Восстановление trust после снятия конфликта — Phase 2.
- **`on_confirmation`:** повышение только по новому валидному `owner_id` (UUID пользователя) для того же канонического триплета. Не считаются подтверждением: сессии одного владельца, повторы, `assertion_count` без нового UUID, NULL-владельцы в `graph_events`, зеркала. `distinct_owners` = `contributors` ∪ `graph_events` с `action` `assert`/`quarantine_add` и не-NULL `owner_id`. `min_distinct_owners=2` — жёсткий минимум; высокий trust/агрегат одного владельца не снижает порог до одного (исключение — ручной `promote`). Первый владелец ребра не поднимает агрегат источника.
- **Агрегат источника `trust_sources`:** подтверждение `t' = min(1.0, round(t + distinct_owner_weight*(1-t), 6))` (`0.5→0.75`, далее 0.875…); конфликт `t' = round(t * conflict_penalty, 6)` (`0.5→0.25`); ведутся `confirmation_count`/`conflict_count`; `system` всегда 1.0. В 0.8 агрегат — наблюдаемый/живой показатель надёжности, он **не** является дополнительным гейтом промоушена и не заменяет начальный trust нового ребра; его использование в весах/скептичности — Phase 2.

### 5. `trust ≠ weight`

`weight` — `Edge.weight` (Hebb/forgetting/supervised, M51 `repeat`/`reaction`/`conflict_triple` `*0.95`, сон-реплей), изменения через `update_edge_weight`/`update_weight`. `trust` — `metadata["trust"]` и `trust_sources` (надёжность, допуск к промоушену). `TrustManager`/`promote`/`unpromote` не вызывают `update_weight`, не пишут `edge.weight` и `metadata["weight"]`; тест фиксирует «weight до/после равен» (в том числе при monkeypatch, бросающем исключение на `update_weight`). M51-вес (`conflict_penalty=0.95`) и trust-`conflict_penalty=0.5` разделены.

### 6. Промоушен: политика 0.2 + живой trust + согласие

**Авто (`_maybe_auto_promote`):** только `quarantine`; системные (`origin='system'`/`_is_system_edge`) пропускаются (trust 1.0, вне промоушена); `auto_promote=true` и `require_manual_confirm=false`; нет активного конфликта/ретракции/неактивности; `distinct_owners >= min_distinct_owners`; `trust >= trust_threshold (0.7)`; согласие `has_consent`; концы не персональные; анонимизация по whitelist 0.2. При конфликте по-прежнему пишется `trust_penalty` (совместимость 0.2) и промоушен не выполняется.

**Согласие — tri-state `metadata["consent"]`:**

- `True` — согласие (`consent_source="metadata"`);
- `False` — отказ (`consent_denied`; авто и ручной `promote` без `admin` блокируются; `admin=True`/`--admin` обходит как локальная админка 0.2);
- отсутствует/не bool — для совместимости 0.2 согласием считаются явные утверждения ≥ `min_distinct_owners` различных владельцев (`contributors`/`graph_events`, `consent_source="contributors"`), иначе `no_consent`. Строгий запрет «только явный `consent=True`» — Phase 2.

`consent` не входит в whitelist промоушенного ребра — остаётся в аудите `promote`. `system_sources` — прежний список; `layers.py` (дублирующий frozenset) не менялся.

**Ручной `promote`:** `origin="promoted"`, `scope="global"`, `owner_id=None`, `metadata["trust"]=0.8` (а не старый расчёт 1.0), `promoted_from/promoted_by/promoted_at`, анонимизация (`source`/`session_id`/`contributors` удаляются, `anonymized=True`), события `promote` (`after.trust=0.8`, `consent`, `consent_source`) и `trust_change` (before→0.8). Ручной промоушен доступен контрибьютору или `admin`; конфликт/низкий trust/один владелец не блокируют ручное решение (исключение DoD); системное/личное — отказ с сообщениями 0.2 (`system edge cannot be promoted`); добавляется отказ `consent denied`. **`unpromote`:** `quarantine`/`legacy`, `metadata["trust"]=0.5`, события `unpromote` и `trust_change`; права/ошибки 0.2 сохранены (contributor/`promoted_by`/`admin`; повторный `unpromote` — `ValueError`).

### 7. Аудит `trust_change`

`graph_events` с `action="trust_change"`: `entity_type="edge"`, `entity_id=edge.id`, `before {trust, conflict, distinct_owners}`, `after {trust, origin, reason, source, distinct_owners, conflict, source_keys, source_before, source_after}`, `source="trust_manager:<reason>"` или код отчётчика, `session_id`, `owner_id`, `scope=edge.effective_scope`; без сырых текстов и имён. Сохраняются прежние события `promote`, `unpromote`, `trust_penalty`, `create`, `update_weight`, `confirm`, `negate`, `retract`, `restore`, `set_status`. Пишется только при реальном изменении (не на no-op и первичную инициализацию); миграция `graph_events` не пишет. Причины: `confirmation`, `conflict`, `conflict_triple`, `validation_conflict`, `negated`, `retracted`, `promote`, `unpromote`.

### 8. Миграция существующих рёбер

`scripts/migrate_0_8.py`:

- `--backup` — pg_dump или JSON-fallback в `%TEMP%\griga\backup-0.8\` (`manifest.json` с sha256, вне git);
- `--dry-run` (режим по умолчанию) — только SELECT и счётчики по `origin`/пользователям/«Даше»; `--apply` требует бэкап (`--backup-file` с проверкой sha256);
- `--apply` — `init_schema`; `UPDATE edges SET metadata = jsonb_set(...,'{trust}', initial_<origin>)`; `INSERT INTO trust_sources ... ON CONFLICT DO NOTHING` для 5 `origin:*` и всех пользователей (`user:<uuid> = 0.5`); идемпотентно;
- `--check` — `violations=[]`, 8 таблиц, trust у всех рёбер, ключи origin/user, «Даша» 18/6; `migrate_0_2.py --check` проверяется отдельно и не менялся.

Миграция меняет **только** `edges.metadata->'trust'` и строки `trust_sources`: не меняет количество узлов/рёбер, `weight`/`status`/`scope`/`origin`, `graph_events`, `nodes`, `sessions`, `user_quotas`, `resource_pool`, `answer_trace`, подграфы «Даши» (18/6) и «пользователя» (203/258 с оговоркой), pre-existing сессию `d9bc30c6…`. Ленивый `trust_of` без записи страхует старые фикстуры/`MemoryStorage`; массовая миграция обязательна для рабочей БД.

### 9. Конфиг и границы

Конфиг `[trust]`: `trust_threshold=0.7`, `min_distinct_owners=2`, `distinct_owner_weight=0.5`, `conflict_penalty=0.5`, `initial_system=1.0`, `initial_user=0.5`, `initial_legacy=0.5`, `initial_promoted=0.8`, `initial_inferred=0.5`. `[promotion]` без изменений.

Вне 0.8: Phase 2 (полная trust-модель: история конфликтов, автоматическое восстановление trust после снятия конфликта/`restore_edge`, кросс-пользовательские конфликты, «скептичность по умолчанию», гормоны, воспитание/отношения), Phase 1/3/4, 0.9/DEBT-015/`delete_user`/D-05/свип retention/живые доки, влияние `answer_trace`/Verifier на trust, изменение `weight`/ACL/карантина 0.2, админка/роли, en/zh, генеративная модель. Блоку 0.9 переданы: `metadata["trust"]`, таблица `trust_sources` (`delete_user` удаляет `user:<id>`), события `trust_change` с `owner_id`/`scope`.

## Альтернативы и почему отклонены

- **Хранить trust в узле пользователя.** Ломает профильный USER-узел/self-путь/ACL-тесты 0.2; один узел не выражает origin-классы; пользователя может не быть в контексте ребра.
- **Отдельная колонка `edges.trust REAL`.** DDL на горячей таблице и правки `to_row/from_row`/`save_edge`/`schema.sql` ради значения, которое уже живёт в `metadata["trust"]` и whitelist промоушена.
- **Агрегат источника в metadata рёбер/узлах-сервисах.** Дублирование/рассинхрон; узлы-сервисы потребовали бы правок service-фильтра 0.6 или засоряли бы граф; выбрана отдельная таблица `trust_sources`.
- **`TrustManager` вне `EdgeService`.** Разрозненное понижение/повышение (риск как в 0.2); выбран единый слой в `EdgeService`.
- **Писать trust в `Edge.weight` или считать weight доверием.** Нарушает `trust ≠ weight`, ломает Hebb/forgetting/рефлексию/регрессию 25; вес — активация, trust — надёжность/промоушен.
- **Вычитание при конфликте (`trust - penalty`).** Ломает 0.2-тест (при 2 владельцах ждём 0.5) и уводит ниже 0; умножение уже в 0.2, ограничено `[0,1]` и идемпотентно.
- **Накопительная формула повышения без distinct owner.** Нарушает «разные `owner_id`, не сессии/один владелец» и предсказуемость; формула от `distinct_owners` детерминирована.
- **`inferred = 0.0/0.2` или `1.0`.** 1.0 — необоснованное доверие выводу; <0.5 — протаскивание скептичности Phase 2; выбраны нейтральные 0.5.
- **Авто-промоушен без согласия или требовать `consent=True` всегда.** Без согласия — риск публикации личного; строгий `consent=True` ломает 51 тест 0.2; tri-state сохраняет совместимость и даёт явный отказ.
- **Промоушен системных `origin=system`.** Уже запрещён в 0.2 (ACL-08); system вне промоушена, trust 1.0.
- **`promote` оставляет trust 1.0.** DoD и именованный тест требуют `trust=0.8` у promoted; старые тесты 0.2 trust после promote не проверяют.
- **Хранить trust в `answer_trace`/Verifier.** 0.6 — наблюдатель ответа, не источник факта; в 0.8 на trust не влияет (связь — Phase 2).
- **Ленивая миграция без скрипта/бэкапа.** DoD требует миграцию по origin + бэкап + dry-run/check; ленивый fallback оставлен только для чтения.
- **Писать тысячи `graph_events` при миграции.** Изменило бы `graph_events_total` и ожидания снимков; факт миграции — в отчёте/бэкапе.
- **Обход ACL для глобальных агрегатов/trust.** ACL 0.2 не ослабляется.

## Последствия и ограничения

- Полная trust-модель не реализована: нет истории конфликтов по ребру/источнику, автоматического восстановления trust после снятия конфликта/`restore_edge` (trust остаётся пониженным), кросс-пользовательских конфликтов и «скептичности по умолчанию» — Phase 2.
- `trust_sources` в 0.8 — наблюдаемый/живой показатель (старт/подтверждение/конфликт), не дополнительный гейт промоушена и не замена начальных значений нового ребра; использование агрегата — Phase 2.
- `consent` без значения трактуется как согласие через утверждения ≥ `min_distinct_owners` владельцев (совместимость 0.2); явный отказ `consent=False` уже блокирует (кроме `admin`); строгий `consent=True` — Phase 2.
- `conflict_slot` M51 trust не штрафует; штраф trust идёт от `conflict_triple`, validator-конфликта, `negate`/`retract`. `Verifier`/`answer_trace`/0.7-гештальты и сон на trust не влияют.
- `inferred`-рёбра M51 могут иметь `origin="user"` из-за `_normalize_layer`; `trust_origin` трактует `metadata["inferred"]=True` как inferred (0.5); явный `origin="inferred"` в `_create_inferred_edge` не обязателен.
- `trust_sources` — 8-я таблица схемы; `migrate_0_2.py --check` не проверяет число таблиц и остаётся OK; ожидания в чек-листах обновлены на 8 таблиц.
- Миграция `--apply` нормализует trust всех существующих рёбер по `origin` (включая перезапись старых 0.2-значений, например promoted 1.0 → 0.8); повторный apply на неизменённой БД идемпотентен, но после живых изменений не рекомендуется.
- `layers.py` по-прежнему дублирует frozenset `system_sources` (0.4, не трогали); системность определяется через `EdgeService._is_system_edge`/`origin`.
- Новых `[pg]`-тестов 0.8 нет; существующие 7 `[pg]` остаются, при недоступности БД — явный skip, не PASS.
- Рабочая PostgreSQL после миграции осознанно изменилась только в `edges.metadata.trust` и `trust_sources`; количество узлов/рёбер/событий/сессий/квот/подграфов не изменилось; pre-existing сессия `d9bc30c6…` не тронута.
- Для 0.9/DEBT-015: `delete_user` удаляет `trust_sources user:<id>` и события `trust_change` владельца; ключи `origin:*` общие, без ПДн, остаются; 0.8 не реализует `delete_user` и таблицу не чистит (кроме тестов).

## Проверка

- Новые 5 файлов `tests/test_0_8_*.py` — **59 passed**; три именованных теста в `tests/test_0_8_promotion.py`: `test_0_8_untrusted_source_not_in_general`, `test_0_8_trusted_source_promoted_to_global`, `test_0_8_new_user_starts_trust_05_and_changes` — все PASS.
- Полный прогон на приёмке 0.8 — **1466 passed, 0 failed, 0 skipped** (1407 + 59); блоки 0.2 — 51, 0.6 — 48, 0.7 — 74 passed; `[pg]` — **7 passed**, skip нет.
- Регрессия 25 — **12 passed**, `allowed=25`, `failed=0`; `capture_regression_baseline.py --check` — `CHECK OK` (`09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`); baseline-файлы `2A0E43EA…`, `AAE9B2BC…`, `AB63E059…` не перезаписаны.
- Миграция: бэкап `%TEMP%\griga\backup-0.8\manifest.json`, файл `3175388` байт sha256 `0008e50a0c8552fd6fa7833d403bebfe7e0bc8e6ee1ec7e06536e7e7d7689373`; dry-run до apply: `edges_by_origin {system:120, user:3, legacy:971, promoted:0, inferred:0}`, `edges_missing_trust=1093`, `edges_with_existing_trust=1`, `trust_sources_to_create=8`; apply: `edges_trust=1093`, `trust_sources=8` (`origin=5`, `user=3`); после: `edges_missing_trust=0`, `tables_count=8`, `trust_change=0`.
- Рабочая БД после миграции: trust рёбер `system=1.0 ×120`, `legacy=0.5 ×971`, `user=0.5 ×3` (1094 всего, `missing=0`, `invalid=0`); `trust_sources=8`; 8 таблиц; «Даша» 18/6; «пользователь» 203/258 с оговоркой о pre-existing сессии `d9bc30c6…` (3 `answer_trace`, `sessions=1`, `user_quotas=1`, пул 1/16; не изменялась); третий профиль 5/4; `NULL scope/origin` 0/0; `temp_users=0`; `migrate_0_2.py --check` — `CHECK OK`.
- Приёмка Даши: ТС-01…ТС-14 — **14/14 PASS**, FAIL 0; `pyflakes griga scripts` — 4 известных предупреждения; LLM-скан — 3 whitelist-строки / 0 вне (`files_scanned=268`); `test_0_3_no_direct.py` зелёный, allowlist не расширялся; `test_0_5_no_llm.py` зелёный.
