# 12-adr-input.md — Вход/проект ADR блока 0.8 «Доверие (минимум): живой trust, TrustManager, промоушен, миграция по origin»

**Дата:** 01.01.2027. **Ветка:** `foundation`, HEAD `146a859` (= `origin/foundation`; 0.7 закоммичен и запушен); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`. **Блок:** 0.8. **Статус входа:** готов.

**Кто пишет ADR:** по общему правилу фазы текст ADR (0.2–0.7) пишет **пользователь**; этот файл — вход/проект, не ADR. Реализация 0.8 и приёмка Даши идут по `11-0-8-contract.md` и `13-dasha-requirements.md` и **не блокируются** отсутствием текста ADR 0.8 (как и ADR 0.2–0.7).
**Рекомендуемый номер:** следующий свободный после `0051` (`docs/adr/0051-reflection-v0.md` — последний на HEAD; ADR 0.6/0.7 пользователем ещё не созданы). Если пользователь займёт `0052`/`0053` под 0.6/0.7, для 0.8 взять следующий свободный — **доуточнить при записи**, не конфликтовать с ADR 0.5/0.6/0.7. Формат: один ADR на блок 0.8 (рекомендуется), либо два коротких: (1) trust и формулы/TrustManager; (2) промоушен/согласие/миграция.

---

## 1. Контекст

- **Что было до 0.8.** В 0.2 (`bug-reports/phase0-02/`) введены `scope`/`origin` (колонки + CHECK), ACL/карантин `quarantine → global`, `EdgeService` (канон+зеркало, `promote`/`unpromote`, анонимизация, аудит), `[trust]` и `[promotion]` в `config.toml`/`griga/config.py`: `TrustPolicy(trust_threshold=0.7, min_distinct_owners=2, distinct_owner_weight=0.5, conflict_penalty=0.5)`, `PromotionConfig(auto_promote=True, require_manual_confirm=False, system_sources=("self_model","azbuka","synonyms","seed"))`. В `EdgeService` уже есть `compute_trust` (`edge_service.py:511–523`: `trust = min(1, 0.5*owners)`, конфликт `*0.5`, пишет `metadata["trust"]`), `distinct_owners` (contributors + `graph_events`), `has_conflict`, `_maybe_auto_promote`, ручной `promote`/`unpromote` (CLI 0.2, аудит `promote`/`unpromote`/`trust_penalty`), `_PROMOTED_METADATA_WHITELIST` уже содержит `"trust"`.
- **Что появилось в 0.3–0.7, что связано с 0.8.** 0.3 — `SessionMeta`/`SessionRegistry` (сессии не должны считаться владельцами); 0.6 — `answer_trace`/`Verifier` (в 0.8 **не** влияет на trust), purge/retention не меняются; 0.7 — `Reflection` M51 (`griga/learning/reflection.py`: `conflict_triple` ставит `validation="conflict"` и штрафует **вес** `*0.95`, `conflict_slot` вытесняет слот в `stale`; trust не трогает) и пакет `griga/reflection/*` (гештальты/сон/агрегаты, `origin="inferred"`, trust не трогают). `griga/learning/reflection.py:126` уже создаёт `EdgeService(self.kg)` — единая точка мутаций; `materialize.py` передаёт `service` в `_apply_statement` (`dialogue.py:774–785`), но validator/negate/retract пока trust не сообщают; `Verifier` read-only.
- **Проблемы, которые закрывает 0.8:**
  - нет **живой числовой переменной trust**: `compute_trust` вызывается точечно (при `_maybe_auto_promote`/ручном тесте/`promote`) и каждый раз пересчитывает заново; trust не инициализируется при создании ребра и не живёт во времени;
  - нет **начальных значений по `origin`** (`system=1.0`, `user=0.5`, `legacy=0.5`, `promoted=0.8`, `inferred` — не решено) и миграции существующих рёбер;
  - нет **агрегата источника** (надёжность `origin`/пользователя), и trust легко смешать с `weight`;
  - понижение при конфликте разрознено: `has_conflict`/`compute_trust` в EdgeService, `materialize` пишет `validation="conflict"`, M51 `conflict_triple`/`conflict_slot` меняют вес/статус, но единого TrustManager нет; `Reflection`/`materialize`/`Verifier` не формализованы как «только сообщающие»;
  - повышение при независимом подтверждении не формализовано (кто считается владельцем, что с сессиями/повторами/зеркалами);
  - промоушен 0.2 не проверяет живой trust, активный конфликт/ретракцию (`validation="conflict"`), **согласие** владельца; `promote` ставит `trust` расчётный (1.0), а не 0.8; `unpromote` не сбрасывает trust;
  - нет аудита изменения trust (`trust_change`), нет миграции/бэкапа/`dry-run` по origin для trust.
- **Состояние на входе (0.7 принят):** HEAD `146a859` = `origin/foundation`; полный pytest **1407 passed, 0 failed, 0 skipped**; 0.2 — 51 тест, 0.7 — 74 пункта; `[pg]` — 7 passed; регрессия 25 — `12 passed` / 25/25 = baseline (`09b0c2a9…`), baseline-файлы `2A0E43EA…`/`AAE9B2BC…`/`AB63E059…` не перезаписаны; рабочая PostgreSQL: 7 таблиц, Даша **18/6**, «Пользователь» **203/258** (оговорка: pre-existing живая сессия `d9bc30c6…`, `answer_trace_total=3`, `sessions_total=1`, `user_quotas_count=1`, пул 1/16), `nodes_total=1002`, `edges_total=1094`, `graph_events_total=2960`; `main`/`origin/main` = `985463a`, тег `v0.10.1` → `518569c`.
- **Ограничения фазы:** не сносить — надстраивать; без нового хардкода (начальные значения/формулы/порог — конфиг `[trust]`, существующие ключи `[promotion]` не менять); `TimeProvider` — не прямые часы (`test_0_3_no_direct.py`); без запрещённых токенов grep 0.5 (`test_0_5_no_llm.py`); `SessionMeta` — параметр; логи не в граф (DEBT-104; аудит — существующая `graph_events`); 8 GB VRAM / 32 GB RAM; только `foundation`, русский MVP; `main`/тег/17 удалённых/личный txt/`.env`/baseline не трогать; без генеративной модели; Phase 2 (полная trust-модель, восстановление, «скептичность по умолчанию», гормоны, воспитание), Phase 1/3/4, 0.9 (DEBT-015/`delete_user`/D-05/свип retention/живые доки), влияние `answer_trace` на trust, en/zh — вне блока.
- **Порядок:** P1 (`[trust]` initial-* + `TrustPolicy`) → P2 (`trust_sources` DDL + хранилища) → P3 (`TrustManager` + `EdgeService` + промоушен + 3 именованных теста) → P4 (отчётчики M51/materialize/Verifier) → P5 (`migrate_0_8.py` + прогон + отчёт) → P6 (проверки/отчёт). Срок 1–2 дня.

---

## 2. Решения (что фиксировать в ADR)

1. **Trust живёт на ребре (`edges.metadata["trust"]`) и как агрегат источника (`trust_sources`), не в узле пользователя.**
   - `edges.metadata["trust"]` — число `[0,1]`, JSONB, без новой колонки `edges` (0.2 уже пишет туда trust; `trust` в whitelist промоушена; `save_edge`/`to_row`/`from_row` не меняются; DDL горячей таблицы не нужен).
   - `trust_sources` — новая аддитивная таблица (`source_key TEXT PRIMARY KEY`, `trust REAL CHECK 0..1`, `confirmation_count`, `conflict_count`, `updated_at TIMESTAMPTZ`) + паритет в `MemoryStorage`; ключи `origin:<origin>` (5 классов) и `user:<uuid>` (пользователь); `truncate_all` обновлён.
   - **Не в USER-узле:** узел пользователя (`find_user_node`/`NodeType.USER`) не трогаем; `nodes.metadata` для trust не используется.
   - Зеркала (`mirror_of`) — проекция канона; владельцев/источников не добавляют; trust на зеркале не считается отдельно.
   - В БД становится **8 таблиц** (7 существующих + `trust_sources`); `migrate_0_2.py --check` не затрагивается.
2. **Начальные значения по `origin` — в конфиге, живые, инициализируются при создании и миграцией.**
   - `[trust]`: `initial_system=1.0`, `initial_user=0.5`, `initial_legacy=0.5`, `initial_promoted=0.8`, `initial_inferred=0.5`; `TrustPolicy` — пять новых полей с валидацией `[0,1]`; старые конфиги без ключей → дефолты; `trust_threshold=0.7` — он же `min_trust` (отдельного ключа не вводим).
   - **`inferred = 0.5`** — нейтральный старт «вывод без независимого подтверждения»; не 1.0 (не проверено) и не ниже 0.5 (не протаскиваем «скептичность по умолчанию», она Phase 2); `trust_origin` учитывает `metadata["inferred"] is True` (M51 ставит метку `inferred`, но не `origin`; иначе `EdgeService._normalize_layer` дал бы `origin="user"`).
   - Новый пользователь: `user:<uuid>` = `initial_user=0.5`; его рёбра — `initial_user=0.5` (стартовый дефолт, не «особый» trust; живёт и меняется).
   - Инициализация: `EdgeService.add_edge` → `TrustManager.on_edge_created`; `ensure_mirror` копирует; `promote` → 0.8; `unpromote` → 0.5; `migrate_0_8.py --apply` → по `trust_origin` для всех рёбер; `trust_of` даёт ленивый fallback без записи.
3. **Единый `TrustManager` в `EdgeService`; `Reflection`/`materialize`/`Verifier` только сообщают.**
   - Новый `griga/graph/trust.py`: `TrustManager` (`trust_origin`, `initial_trust`, `trust_of`, `ensure_edge_trust`, `ensure_source`, `source_trust`, `source_keys_for`, `on_edge_created`, `on_confirmation`, `report_conflict`, `compute_trust`, `evaluate_promotion`, `has_consent`, `is_conflict`), `TrustChange`, `PromotionDecision`.
   - `EdgeService.__init__` создаёт `self.trust_manager`; `compute_trust` делегирует (возвраты 0.2 сохранены); `add_edge` инициализирует trust и сообщает о новом `owner_id`; `_maybe_auto_promote`/`promote`/`unpromote` используют TrustManager.
   - `Reflection` M51: `conflict_triple` → `report_conflict(reason="conflict_triple")`; `conflict_slot` trust не штрафует; `repeat`/тот же владелец trust не повышают. `materialize`: validator-конфликт/negate/retract → `report_conflict` (при переданном `service`; легаси `service=None` — no-op). `Verifier` — read-only, trust не трогает; `answer_trace` в 0.8 на trust не влияет; `griga/reflection/*`/`episode.py`/`tracing/*`/`verifier.py` не меняются.
   - Единственный писатель `metadata["trust"]` в рантайме — `TrustManager`; `weight` не трогает.
4. **Формулы детерминированные, без генеративной модели.**
   - `compute_trust`: `base = min(1.0, distinct_owner_weight * distinct_owners)` (0 владельцев → начальное по origin), `system` → 1.0, `promoted` → 0.8; конфликт — **умножение** `round(base * conflict_penalty, 6)` (1 владелец → 0.25; 2 → 0.5; promoted → 0.4); идемпотентно на активный конфликт (`metadata["conflict"] is True`/`has_conflict`/`validation="conflict"`), без повторного умножения; восстановление trust — Phase 2.
   - `on_confirmation`: только новый валидный `owner_id` (UUID пользователя; не сессии/не повторы/не зеркала/не NULL); тот же канонический триплет; `distinct_owners` = contributors ∪ `graph_events assert/quarantine_add`; `min_distinct_owners=2` — жёсткий минимум; `distinct_owner_weight=0.5` задаёт вклад владельца/прирост source-агрегата; высокий trust одного не снижает порог до 1 (кроме ручного `promote`).
   - Агрегат источника: подтверждение `t' = min(1.0, round(t + w*(1-t), 6))`; конфликт `t' = round(t*p, 6)`; `system` всегда 1.0; в 0.8 агрегат не гейт промоушена и не заменяет начальный trust нового ребра (DoD), а отражает надёжность источника.
5. **`trust ≠ weight`.**
   - `weight` — `Edge.weight` (Hebb/forgetting/supervised/M51 `repeat/reaction/conflict_triple` `*0.95`/`dream`), `update_edge_weight`/`update_weight`; `trust` — `metadata["trust"]`/`trust_sources` (надёжность, допуск к промоушену).
   - TrustManager/`promote`/`unpromote` не вызывают `update_weight`, не пишут `edge.weight`/`metadata["weight"]`; тест «weight до/после равен»; M51-вес не путать с trust-`conflict_penalty=0.5`.
6. **Промоушен: политика 0.2 + живой trust + согласие + конфликт/ретракция; `auto_promote`/`system_sources` без новых ключей.**
   - Авто (`_maybe_auto_promote`): `quarantine`; не системное (`origin=system`/`_is_system_edge` — skip, trust=1.0, вне промоушена); `auto_promote=true` и `require_manual_confirm=false`; нет активного конфликта/ретракции (`has_conflict`/`validation="conflict"`/`conflict`/неактивное); `distinct_owners >= min_distinct_owners`; `trust >= trust_threshold` (`min_trust=0.7`); согласие `has_consent`; концы не персональные; анонимизация по whitelist 0.2.
   - **Согласие (tri-state `metadata["consent"]`):** `True` — да (`consent_source="metadata"`); `False` — отказ (`consent_denied`; ручной `promote` без `admin` тоже отказ; `admin`/`--admin` обходит как админка 0.2); отсутствует/не bool — для совместимости 0.2 согласием считаются явные утверждения ≥ `min_distinct_owners` различных владельцев (`contributors`/`graph_events`; `consent_source="contributors"`), иначе `no_consent`. `consent` в whitelist промоушена не входит — остаётся в аудите `promote`.
   - `system_sources` — прежний список `[promotion]` и предикат `_is_system_edge` (0.2); новых источников нет; `layers.py`/`migrate_0_2.py` не меняются (известное дублирование frozenset в `layers.py:20` не трогаем).
   - `promote`: `origin="promoted"`, `scope="global"`, `owner_id=None`, `metadata["trust"]=0.8` (а не старый расчёт 1.0), `promoted_from/promoted_by/promoted_at`, аудит `promote` + `trust_change`; ручной — `promoter` contributor или `admin`, конфликт/низкий trust/один владелец не блокируют (исключение DoD), системное/личное — отказ как 0.2; сообщения/исключения 0.2 сохраняются (добавляется `consent denied`).
   - `unpromote`: `quarantine`/`legacy`, `metadata["trust"]=0.5`, аудит `unpromote` + `trust_change`; права/ошибки 0.2 без изменений.
   - `_maybe_auto_promote` при конфликте по-прежнему пишет `trust_penalty` (0.2-тест); `auto_promote=false`/`require_manual_confirm=true` блокируют авто (0.2-тест).
7. **Аудит — `graph_events action="trust_change"` (состояние — в metadata, история — в событиях).**
   - `entity_type="edge"`, `entity_id=edge.id`, `before` (trust/conflict/distinct_owners), `after` (trust/origin/reason/source/distinct_owners/conflict/source_keys/source_before/source_after), `source="trust_manager:<reason>"` или код отчётчика, `session_id`, `owner_id`, `scope=edge.effective_scope`; без сырых текстов/имён; UUID допустимы как в 0.2.
   - Сохраняются `promote`, `unpromote`, `trust_penalty`, `create`, `update_weight`, `confirm`, `negate`, `retract`, `restore`, `set_status`. Пишется только при реальном изменении (не на no-op/первичную инициализацию); миграция `graph_events` не пишет (как backfill 0.2).
8. **Миграция существующих рёбер — массовая (`scripts/migrate_0_8.py`) + ленивый fallback чтения.**
   - `--backup` (pg_dump/JSON-fallback в `%TEMP%\griga\backup-0.8\`, manifest sha256, вне git), `--dry-run` (по умолчанию, только SELECT, счётчики по origin/пользователям/Даше/пользователю), `--apply` (требует backup; `init_schema`; `UPDATE edges SET metadata = jsonb_set(...,'{trust}', initial_<origin>)`; `INSERT trust_sources ... ON CONFLICT DO NOTHING` для 5 origin + всех users 0.5; идемпотентно), `--check` (violations; 8 таблиц; trust у всех рёбер; origin/user-ключи; Даша 18/6; info по sessions/answer_trace/пользователю; `migrate_0_2 --check` отдельно).
   - **Меняет только** `edges.metadata->'trust'` и строки `trust_sources`; не меняет nodes/edges counts, `weight`/`status`/`scope`/`origin`, `graph_events`, `nodes`, `sessions`, `user_quotas`, `resource_pool`, `answer_trace`, подграфы Даши (18/6) и пользователя (203/258 с оговоркой), сессию `d9bc30c6…`.
   - Ленивый `trust_of` (без записи) страхует старые фикстуры/`MemoryStorage`; массовая миграция обязательна для рабочей БД (DoD).
9. **Границы блока и синхронизация.**
   - Не делаем: Phase 2 (полная trust-модель: история конфликтов, восстановление trust, кросс-пользовательские конфликты, «скептичность по умолчанию», гормоны, воспитание/отношения), Phase 1/3/4, 0.9/DEBT-015/`delete_user`/D-05/свип retention/живые доки, влияние `answer_trace` на trust, `weight`/ACL/карантин 0.2, `main`/тег/baseline/17 удалённых/личный txt/`.env`, en/zh, генеративную модель, админку/роли.
   - 0.8 даёт 0.9: `metadata["trust"]`, таблицу `trust_sources` (в `delete_user` удалять `user:<id>`), `trust_change` с `owner_id`/`scope`; 0.8 не блокирует 0.9; 0.9 независима.
   - 0.7 не ломаем: `griga/reflection/*` не меняем; `Reflection` M51 — только `report_conflict` в `conflict_triple`; `conflict_slot` trust не штрафует; 74 теста 0.7 зелёные; `answer_trace`/`tracing/*`/purge/retention 0.6 не меняются.
   - Легаси (`owner_id=None`, регрессия 25): `service=None` → trust не пишется, новых событий/узлов нет, baseline не перезаписывается.
10. **Тесты и инварианты.**
    - Новые файлы: `tests/test_0_8_trust_config.py`, `test_0_8_trust_manager.py`, `test_0_8_promotion.py`, `test_0_8_migration.py`, `test_0_8_reporters.py`.
    - **3 именованных теста:** `test_0_8_untrusted_source_not_in_general` («недоверенный источник не попадает в general»), `test_0_8_trusted_source_promoted_to_global` («доверенный попадает → global/promoted/trust 0.8»), `test_0_8_new_user_starts_trust_05_and_changes` («новый пользователь trust=0.5 — стартовый дефолт, живёт и меняется»).
    - Инварианты: полный `1407 + новые passed, 0 failed, 0 skipped`; 0.2 — 51; 0.7 — 74; 0.6 — 48; `[pg]` — 7 passed (skip не PASS); регрессия 25 — `12 passed`/25/25 baseline `09b0c2a9…`; baseline-файлы SHA-256 не изменились; `pyflakes griga scripts` — 4 известных; `migrate_0_2 --check` OK; `test_0_3_no_direct`/`test_0_5_no_llm/russian_only/construction_nodes` зелёные; рабочая БД — Даша 18/6, пользователь 203/258 с оговоркой (`answer_trace=3`, `sessions=1`, `quota=1`, пул 1/16, сессия `d9bc30c6…` не тронута), 8 таблиц, `temp_users=0`.

---

## 3. Альтернативы и почему отклонены

| Альтернатива | Почему отклонена |
|---|---|
| Хранить trust в узле пользователя (`USER.metadata["trust"]` / узел-счётчик) | Ломает профильный USER-узел/self-путь/ACL-тесты 0.2; один узел не выражает origin-классы; пользователь может отсутствовать в контексте ребра; DoD прямо запрещает «в узле пользователя» |
| Отдельная колонка `edges.trust REAL` | DDL на горячей таблице + правки `to_row/from_row`/`save_edge`/`schema.sql` ради значения, которое уже живёт в `metadata["trust"]` и whitelist промоушена; миграция/бэкап всё равно нужны только из-за `trust_sources`; metadata дешевле и 0.2-совместимо |
| Хранить агрегат источника в metadata рёбер/узлов-сервисов | Дублирование/рассинхрон по рёбрам; узлы-сервисы потребовали бы правок `marks.py`/service-фильтра 0.6 (нельзя) или засоряли бы граф; таблица `trust_sources` — отдельно от графа, не узел пользователя, легко проверяется SQL |
| TrustManager вне EdgeService (в `Dialogue`/Reflection/materialize/Verifier) | Разрозненное понижение/повышение (риск 0.2/0.8); DoD требует единый TrustManager в EdgeService — тот же слой, что канон+зеркало/карантин; отчётчики только сообщают |
| TrustManager пишет в `Edge.weight` или использует `weight` как trust | Прямое нарушение trust ≠ weight; сломает Hebb/forgetting/reflection/регрессию 25; вес — активация, trust — надёжность/промоушен |
| Формула конфликта вычитанием (`trust - penalty`) | Ломает 0.2-тест (`conflict` при 2 владельцах ждёт 0.5), уходит ниже 0; умножение уже в 0.2 (`edge_service.py:518`), ограничено `[0,1]`, идемпотентно |
| Нелинейная/накопительная формула повышения (`+0.5` за каждое подтверждение без distinct owner) | Нарушает «разные owner_id, не сессии/один владелец», 0.2-тесты и предсказуемость; формула от `distinct_owners` детерминирована и проверяема |
| `inferred = 0.0/0.2` или `1.0` | 1.0 — необоснованное доверие выводу; <0.5 — протаскивание «скептичности по умолчанию» (Phase 2) и скрытое отличие от user; нейтральные 0.5 и общая политика промоушена |
| Авто-промоушен без согласия / требовать `consent=True` всегда | Без согласия — нарушение DoD и риск публикации личного; строгий `consent=True` всегда ломает 51 тест 0.2 (`test_auto_promotion_requires_two_distinct_owners`, `test_acl_11`); tri-state сохраняет 0.2 и даёт явный отказ/согласие |
| Промоушен системных `origin=system`/`system_sources` | 0.2 уже запрещает (`system edge cannot be promoted`); DoD «system вне промоушена, trust=1.0»; AC L-08 |
| `promote` оставляет trust расчётным 1.0 | DoD/именованный тест требуют `trust=0.8` у promoted (каноническое начальное значение origin=promoted); старые тесты 0.2 trust после promote не проверяют |
| Хранить trust в `answer_trace`/Verifier | 0.6 — наблюдатель ответа, не источник факта; DoD/вопрос 18 — в 0.8 не влияет; связь вердиктов с trust — Phase 2 |
| Ленивая миграция без скрипта/бэкапа | DoD требует миграцию по origin + бэкап + dry-run/check; без неё нельзя проверить/откатить изменения рабочей БД; ленивый fallback оставляем только как страховку чтения |
| Писать тысячи `graph_events` при миграции | Меняет `graph_events_total`, ломает ожидания Даши/0.7-снимков; 0.2-backfill событий не писал; факт миграции — в отчёте/бэкапе |
| Писать глобальные агрегаты/trust через обход ACL | ACL 0.2 не ослабляем; trust-записи идут только по разрешённым путям рёбер (quarantine/global/user/promoted); системные записи не создаются |

---

## 4. Последствия и ограничения (честно)

- **Ограничения 0.8:**
  - Полная trust-модель не реализована: нет истории конфликтов по ребру/источнику, нет автоматического восстановления trust после снятия конфликта/`restore_edge` (trust остаётся пониженным), нет кросс-пользовательских конфликтов, нет «скептичности по умолчанию» — Phase 2. В 0.8 trust — минимальная живая переменная + детерминированные формулы + промоушен.
  - Агрегат источника `trust_sources` в 0.8 — наблюдаемый/живой показатель (старт/подтверждение/конфликт), он **не** является дополнительным гейтом промоушена и не заменяет начальный trust нового ребра по origin (иначе нарушились бы фиксированные начальные значения DoD). Его использование в весах/скептичности — Phase 2.
  - `consent` без значения трактуется как согласие через утверждения ≥ `min_distinct_owners` владельцев (совместимость 0.2); строгий запрет «только явный `consent=True`» отложен до Phase 2/миграции новых ребер, иначе ломаются 51 тест 0.2. Явный отказ `consent=False` уже блокирует (кроме `admin`).
  - `conflict_slot` M51 не штрафует trust (вытеснение значения слота, не конфликт истинности); штраф trust идёт от `conflict_triple`, validator-конфликта, negate/retract. Это осознанное ограничение 0.8.
  - `Verifier`/`answer_trace`/0.7-гештальты и сон не влияют на trust в 0.8; их вердикты остаются наблюдателями. Влияние — Phase 2.
  - `inferred`-рёбра M51 могут иметь `origin="user"` из-за `_normalize_layer`; `trust_origin` трактует `metadata["inferred"]=True` как inferred (0.5), что совпадает с user=0.5; явный `origin="inferred"` в `_create_inferred_edge` рекомендуется, но не обязателен.
  - Новая таблица `trust_sources` — 8-я в схеме; `migrate_0_2.py --check` не проверяет число таблиц и остаётся OK; ожидания «7 таблиц» в приёмочных чек-листах обновляются на «8 таблиц (7 + trust_sources)» в 0.8.
  - Миграция `--apply` нормализует trust всех существующих рёбер по `origin` (включая перезапись старых 0.2-значений, например promoted 1.0 → 0.8); запускать один раз с бэкапом; повторный apply на неизменённой БД идемпотентен, но после живых изменений 0.8 повторный apply не запускать (сбросит живые значения к начальным).
  - `system_sources` в `layers.py:20` дублируется frozenset и не читает конфиг (0.4, не трогаем в 0.8); в 0.8 системность для trust/промоушена определяется через `EdgeService._is_system_edge`/`origin`.
  - `MemoryStorage`/`PostgresStorage` получают новые методы, но новых `[pg]`-тестов 0.8 не требуется; существующие 7 `[pg]` остаются, при недоступности БД — явный skip, не PASS.
  - Рабочая PostgreSQL после миграции осознанно меняется: `edges.metadata.trust` у всех рёбер и 8-я таблица `trust_sources`; количество узлов/рёбер/событий/сессий/квот/подграфов не меняется; pre-existing сессия `d9bc30c6…` не трогается (203/258, `answer_trace=3`, `sessions=1`, `quota=1`, пул 1/16).
  - P5 (миграция) и часть тестов могут быть упрощены при затягивании (см. `10-stepa-plan.md` §4), но DoD-ядро, 3 именованных теста, backup+dry-run+check и baseline не урезаются.
- **Последствия для 0.9/Phase 2:**
  - 0.9/DEBT-015/`delete_user`: удалять/учитывать `trust_sources` (`user:<id>` — персональный ключ; `origin:*` — общий без ПДн) и `trust_change` события владельца; 0.8 не реализует delete_user и таблицу не чистит (кроме тестов).
  - Phase 2: восстановление trust, история конфликтов, скептичность по умолчанию, использование source-агрегата в весах/промоушене, влияние `answer_trace`/Verifier, кросс-пользовательские конфликты, полная админка/роли.
  - 0.9 не блокируется 0.8; 0.8 не меняет API 0.9, кроме аддитивных `metadata["trust"]`/`trust_sources`/`trust_change`.

---

## 5. Каркас ADR (заполняет пользователь)

```markdown
# ADR-00XX: Доверие (минимум) — живой trust, TrustManager, промоушен и миграция по origin

- Статус: proposed / accepted
- Дата: ...
- Контекст: Phase 0, блок 0.8; 0.2 ACL/карантин/`[trust]`/`[promotion]`/`EdgeService`/`promote`/`unpromote`; 0.6 `answer_trace`/`Verifier` (на trust в 0.8 не влияет); 0.7 `Reflection` M51 (`conflict_triple`/`conflict_slot`) и `griga/reflection/*` (гештальты/сон/агрегаты); `weight` — отдельная величина.
- Решение:
  1) trust на ребре — `edges.metadata["trust"]` (JSONB, без колонки), агрегат источника — таблица `trust_sources` (`origin:<origin>`, `user:<uuid>`, trust/confirmation_count/conflict_count/updated_at), не в USER-узле; 8-я таблица; зеркала — проекция канона;
  2) начальные значения — конфиг `[trust]`: system=1.0, user=0.5, legacy=0.5, promoted=0.8, inferred=0.5; новый пользователь 0.5; инициализация при создании и миграцией; живые;
  3) единый `TrustManager` (`griga/graph/trust.py`) в `EdgeService`; Reflection/materialize только сообщают `report_conflict`, Verifier read-only; `answer_trace` в 0.8 на trust не влияет;
  4) формулы: `base=min(1, distinct_owner_weight*distinct_owners)`; конфликт — умножение `*conflict_penalty` (идемпотентно на активный конфликт); повышение — только новый валидный `owner_id` (не сессии/повторы/зеркала), `min_distinct_owners=2` — жёсткий минимум; `system`=1.0, `promoted`=0.8; source-агрегат: подтверждение `t+w(1-t)`, конфликт `t*p`, не гейт промоушена;
  5) `trust ≠ weight`: TrustManager не трогает `Edge.weight`/`update_weight`; M51-вес отдельно;
  6) промоушен: `trust>=trust_threshold` (min_trust=0.7) + `min_distinct_owners` + нет конфликта/ретракции + согласие (`consent` tri-state; отсутствие+утверждения ≥2 владельцев = совместимость 0.2); `auto_promote`/`require_manual_confirm`/`system_sources` 0.2 без новых ключей; `system` вне промоушена (trust 1.0); ручной `promote`/`unpromote` 0.2 + аудит; promoted trust=0.8, unpromote trust=0.5;
  7) аудит — `graph_events action="trust_change"` (before/after trust/distinct/conflict/source_*), сохраняются `promote`/`unpromote`/`trust_penalty`; миграция событий не пишет;
  8) миграция — `scripts/migrate_0_8.py` (`--backup` pg_dump/JSON в `%TEMP%\griga\backup-0.8\`, `--dry-run`, `--apply` только с backup, `--check`, идемпотентно); меняет только `edges.metadata.trust` + `trust_sources`; не трогает nodes/sessions/quota/pool/answer_trace/Дашу 18/6/пользователя 203/258 (оговорка);
  9) границы: Phase 2 (полная trust-модель, восстановление, скептичность, гормоны), 0.9/DEBT-015/delete_user, answer_trace→trust, weight/ACL/карантин 0.2, main/тег/baseline, en/zh, генеративная модель — вне 0.8;
  10) тесты/инварианты: 3 именованных теста (`test_0_8_untrusted_source_not_in_general`, `test_0_8_trusted_source_promoted_to_global`, `test_0_8_new_user_starts_trust_05_and_changes`), `1407 + новые passed, 0 failed, 0 skipped`, 0.2 51, 0.7 74, 0.6 48, `[pg]` 7, регрессия 25 baseline `09b0c2a9…`, baseline не перезаписан.
- Альтернативы: см. §3 12-adr-input.md (trust в USER-узле, колонка edges.trust, агрегат в metadata/узлах, TrustManager вне EdgeService, вычитание конфликта, накопительная формула, inferred=0/1, промоушен без согласия/строгий consent, промоушен system, promoted trust=1.0, trust в answer_trace/Verifier, ленивая миграция без backup, аудит миграции в graph_events, обход ACL).
- Последствия/ограничения: см. §4 12-adr-input.md.
- Ссылки: 00-source-plan-0.8.md, 10-stepa-plan.md, 11-0-8-contract.md, 13-dasha-requirements.md; код: griga/graph/{edge_service,edge,graph}.py, griga/config.py, griga/learning/reflection.py, griga/perception/materialize.py, griga/speech/verifier.py, griga/storage/{memory,postgres,schema.sql}, scripts/migrate_0_2.py; 0.2/0.7 артефакты.
```

**Таблица «кто пишет / кто читает»:**

| Объект | Кто пишет | Кто читает |
|---|---|---|
| `edges.metadata["trust"]` | `TrustManager` (`on_edge_created`/`on_confirmation`/`report_conflict`/`promote`/`unpromote`) + миграция `migrate_0_8.py --apply` | `TrustManager.trust_of`/`compute_trust`, EdgeService, CLI/отчёты, 0.9/Phase 2, тесты |
| `trust_sources` (`origin:*`, `user:*`) | `TrustManager._touch_sources`/`ensure_source` + миграция | `TrustManager.source_trust`, отчёты/проверки, 0.9 (delete_user), Phase 2 |
| `metadata["consent"]` (вход) | вызывающий/пользователь (метаданные ребра), тесты | `TrustManager.has_consent`, `promote`/`_maybe_auto_promote`; в промоушенный факт не копируется (в аудите `promote`) |
| `graph_events` `trust_change` | `TrustManager._audit_trust_change` | отчёты/проверки/CLI `history`, 0.9, тесты |
| `graph_events` `promote`/`unpromote`/`trust_penalty` | `EdgeService` (0.2 + 0.8 дополнения) | тесты 0.2/0.8, CLI, отчёты |
| `[trust]` в `config.toml` | пользователь/лид | `TrustPolicy`, `TrustManager`, `EdgeService`, тесты |
| `[promotion]` (`auto_promote`/`require_manual_confirm`/`system_sources`) | пользователь/лид (без изменений 0.8) | `EdgeService._maybe_auto_promote`/`_is_system_edge`, `TrustManager` |
| `Verifier`/`answer_trace` (0.6) | 0.6 | 0.7/0.8 читают/сообщают, но в 0.8 trust не меняют |
| `griga/reflection/*` (0.7) | 0.7 | 0.8 не меняет и trust не использует |
| `scripts/migrate_0_8.py` | Антон (P5) | Антон/Даша (dry-run/check/отчёт), пользователь/лид (команда apply/бэкап) |

---

## 6. Итог для пользователя (кратко)

0.8 — это минимум доверия: **живой trust** на ребре (`metadata["trust"]`) и **агрегат источника** (`trust_sources`: `origin:*`/`user:*`, не в узле пользователя), **начальные значения** system=1.0 / user=0.5 / legacy=0.5 / promoted=0.8 / inferred=0.5 (новый пользователь 0.5 — стартовый дефолт, живёт и меняется), **единый TrustManager** в EdgeService (Reflection/materialize только сообщают; Verifier read-only; `answer_trace` на trust не влияет), **формулы** `distinct_owner_weight=0.5` и `conflict_penalty=0.5` (умножение, идемпотентно), **`trust ≠ weight`** (weight не трогаем), **промоушен** `trust>=min_trust(0.7)` + `min_distinct_owners(2)` + нет конфликта/ретракции + согласие (`consent` tri-state), `auto_promote`/`require_manual_confirm`/`system_sources` 0.2 без новых ключей, system вне промоушена, ручной `promote`/`unpromote` 0.2 не сломан, promoted trust=0.8/unpromote 0.5, **аудит** `trust_change`, **миграция** `migrate_0_8.py` (backup+dry-run+apply+check, только `edges.metadata.trust` + `trust_sources`; Даша 18/6 и «пользователь» 203/258 с оговоркой о pre-existing сессии `d9bc30c6…`, которую не трогаем). Вне 0.8: Phase 2/полная trust-модель/скептичность, 0.9/DEBT-015/delete_user, answer_trace→trust, weight/ACL/карантин 0.2, main/тег/baseline, en/zh, генеративная модель. ADR 0.8 — за пользователем; этот файл — готовый вход.
