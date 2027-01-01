# 13-dasha-requirements.md — Требования приёмки блока 0.8 «Доверие (минимум)» (Даша)

- **Дата:** 01.01.2027. **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `146a859` = `origin/foundation` (0.7 закоммичен и запушен); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.
- **Вход:** `11-0-8-contract.md` (канон), `10-stepa-plan.md` (решения), `12-adr-input.md`, `00-source-plan-0.8.md`, `01-brief-stepa.md`; артефакт исполнителя `20-anton-report.md`.
- **Что делает Даша:** формальные сценарии `21-dasha-scenarios.md`, факты/команды/выводы — `22-dasha-report.md`, статус по каждому ТС (`PASS`/`FAIL`), фиксация ограничений; дефекты — без правки кода Дашей (фиксирует и передаёт Антону/Стёпе). Требования архитектора не переписывает; `00/01/10/11/12/13` не перезаписывает.
- **Ограничения для Даши:** не править код/тесты/конфиги/`docs/`; не коммитить/не пушить; не трогать `main`, тег, 17 удалённых `bug-reports/*.md`, личный txt в `docs/`, `.env`, baseline 0.1 и `30-regression-realizer.json`; не перезаписывать `00/01/10/11/12/13`; писать только `bug-reports/phase0-08/21-dasha-scenarios.md` и `22-dasha-report.md`. Новые тестовые сценарии/пользователи/рёбра — **только** `MemoryStorage` и временные `uuid4()`; временные пользователи в рабочей PostgreSQL **не создаются**. Рабочая БД — только read-only SQL-сверка (миграцию `migrate_0_8.py --apply` с бэкапом выполняет Антон до приёмки; Даша проверяет backup-манифест и фактические значения). Если выполняется безопасный CLI-прогон — только команды без ходов (`/status`, `/history`, `/exit`) с последующей фиксацией до/после; содержимое `logs/session_*` не цитировать.
- **Формат сценария:** для каждого ТС — цель, шаги (команда/код/скрипт), ожидаемый результат, факт, вывод (`PASS`/`FAIL` + ограничение). Сырые личные тексты из БД/логов не цитировать; только счётчики/хэши/имена kind/структуры/строки кода. `FAIL` — если ожидание не выполнено буквально; частичное выполнение не выдавать за `PASS`.
- **Ключевые даты/эталоны:** до новых тестов 0.8 — `1407 passed, 0 failed, 0 skipped` (0.7), 0.2 — 51, 0.7 — 74, 0.6 — 48, `[pg]` — 7 passed; регрессия 25 — `12 passed`/25/25 baseline `09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; baseline-файлы SHA-256: `bug-reports/phase0-01/14-regression-baseline.json` — `2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139`, `14-regression-baseline.md` — `AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9`, `bug-reports/phase0-05/30-regression-realizer.json` — `AB63E05901437BA714EA7E53C6AA558B9C6E9C1C1340088427FC4A103F735D39`.

---

## ТС-01. Trust — живая переменная: ребро + агрегат источника, не узел пользователя; начальные значения по origin

**Цель:** trust хранится на ребре (`edges.metadata["trust"]`) и в агрегате источника (`trust_sources`), не в USER-узле и не константа; начальные значения по origin; живёт и меняется.
**Шаги/проверки (на `MemoryStorage`, временные `owner_id=uuid4()`):**
1. Создать рёбра с `origin` `system`, `user`, `legacy`, `promoted`, `inferred` (через `EdgeService.add_edge`/`TrustManager.on_edge_created`/`ensure_edge_trust`) → `metadata["trust"]` соответственно `1.0`, `0.5`, `0.5`, `0.8`, `0.5`; `TrustManager.initial_trust`/`trust_origin` согласованы с `[trust] initial_*`.
2. `trust_sources`: есть строки `origin:system=1.0`, `origin:user=0.5`, `origin:legacy=0.5`, `origin:promoted=0.8`, `origin:inferred=0.5`; для временного пользователя `user:<uuid>=0.5`.
3. **Не в узле пользователя:** USER-узел (`find_user_node`/`NodeType.USER`) не создаётся/не изменяется trust-операциями; в `nodes.metadata` нет ключа `trust`; trust ребра и агрегат источника читаются из `edges.metadata`/`trust_sources`.
4. Живое изменение: подтверждение новым `owner_id`/конфликт меняют `metadata["trust"]` и значения `trust_sources` (не только возврат функции); после повторного чтения значения сохраняются в `MemoryStorage`.
5. `Edge.weight` до/после trust-операций не изменился.
6. `griga/graph/trust.py` существует; `EdgeService.trust_manager` — экземпляр `TrustManager`; в коде нет второго места, пишущего `metadata["trust"]` (кроме `TrustManager` и миграции `migrate_0_8.py`).
**Ожидаемо:** PASS; нарушение хранения в узле пользователя/константы/отсутствие живого изменения — FAIL.

---

## ТС-02. Именованный тест «новый пользователь trust=0.5 — стартовый дефолт, живёт и меняется»

**Цель:** зафиксировать ровно то, что требует пользователь: новый пользователь получает `user=0.5` (стартовый дефолт), это не «особый» trust и не «скептичность по умолчанию» (Phase 2), значение живёт и меняется.
**Шаги/проверки:**
1. Запустить `pytest tests/test_0_8_promotion.py -k test_0_8_new_user_starts_trust_05_and_changes -q -o addopts=` → тест найден и **passed** (именно это имя).
2. Сценарий вручную/кодом на `MemoryStorage`: новый временный пользователь `u=uuid4()` → `TrustManager.ensure_source(f"user:{u}")`/`source_trust` = `0.5`; ребро этого пользователя (origin=`user`) → `trust=0.5`; это обычный `initial_user`, не отдельная ветка «новый пользователь = 0».
3. Живость: конфликт на ребре пользователя (`report_conflict`) → `trust`/источник уменьшились (`0.5→0.25` по формуле `*0.5`; источник `user:<u>` `0.5→0.25`); затем подтверждение новым `owner_id`/событие → значения изменились вверх по формуле (`0.5→0.75` для источника, trust ребра по distinct owners); повтор того же `owner_id` не меняет.
4. Значение не константа в коде: `initial_user` берётся из `config.toml`/`TrustPolicy`; при тестовом конфиге с другим `initial_user` (например, 0.6) новый пользователь получает 0.6 (проверить через `Config(trust=TrustPolicy(initial_user=0.6))`/`load_config` с временным toml — без правки `config.toml`).
5. Убедиться, что нет формулировок/поведения «скептичность по умолчанию»/особый trust нового пользователя в 0.8 (только дефолт + общие формулы; будущее — Phase 2).
**Ожидаемо:** PASS; тест с точным именем зелёный; `user=0.5` и живые изменения подтверждены.

---

## ТС-03. TrustManager в EdgeService: единый компонент, формулы, аудит

**Цель:** единый `TrustManager` в `EdgeService`; формулы `conflict_penalty=0.5` (умножение) и `distinct_owner_weight=0.5`; аудит `trust_change`; trust≠weight.
**Шаги/проверки:**
1. `EdgeService(graph, config, session_id=...).trust_manager` — `TrustManager`; `compute_trust(edge)` делегирует и возвращает 0.2-совместимые значения: 1 владелец → `(0.5, 1, False)`, 2 владельца → `(1.0, 2, False)`, 2 владельца+конфликт → `(0.5, 2, True)`, 1 владелец+конфликт → `(0.25, 1, True)`; `metadata["trust"]` обновляется.
2. Формула конфликта — умножение: `report_conflict` на ребре с `trust=0.5` → `0.25`; на `1.0` → `0.5`; promoted `0.8` → `0.4`; повторный `report_conflict` на уже конфликтном ребре — **no-op** (без второго умножения, trust не меняется).
3. Формула подтверждения: `distinct_owner_weight=0.5`; 1 владелец 0.5; новый `owner_id` → 2 владельца 1.0; 3-й не выше 1.0; источник `user:<uuid>`: `0.5→0.75`; конфликт источника `0.5→0.25`.
4. `system` trust=1.0 неизменен (конфликт/подтверждение/`report_conflict` — no-op); `promoted` без конфликта=0.8; `compute_trust` на promoted не перетирает 0.8; `unpromote` → 0.5.
5. Аудит: после конфликта/подтверждения/промоушена/`unpromote` в `storage.load_events()` есть `action="trust_change"` с `entity_type="edge"`, `entity_id=edge.id`, `before`/`after` (trust, origin, reason, source/distinct_owners/conflict/source_*), `scope`; нет сырых текстов/имён; при конфликте в `_maybe_auto_promote` сохраняется `trust_penalty` (0.2). Повторный конфликт/повтор владельца новых `trust_change` не плодит.
6. **`trust ≠ weight`:** до/после `on_confirmation`/`report_conflict`/`promote`/`unpromote` `edge.weight` и `metadata["weight"]` не изменились; `TrustManager`/`EdgeService` не вызывали `update_weight` (можно проверить monkeypatch/spy); M51-вес `conflict_penalty=0.95` не путать.
7. `griga/learning/reflection.py` (`conflict_triple`), `materialize.py` (validator/negate/retract), `verifier.py` не вычисляют и не пишут `metadata["trust"]` напрямую (grep по `metadata["trust"]`/`\[.trust.\]` вне `trust.py`/`migrate_0_8.py`/`edge_service.py`-делегирования; в `edge_service.py` — только через `trust_manager`/promote/unpromote).
**Ожидаемо:** PASS.

---

## ТС-04. Понижение при конфликте: единое через TrustManager; Reflection/materialize/Verifier только сообщают

**Цель:** конфликт фиксируют M51/materialize, понижает единый TrustManager; Reflection/materialize/Verifier trust не считают; `conflict_slot` не штрафует; легаси no-op.
**Шаги/проверки:**
1. `Reflection` M51 (`tests`/сценарий на `MemoryStorage`, `owner_id=uuid4()`): `conflict_triple` (новое ребро в занятом слоте/негативное) → `metadata["validation"]=="conflict"`, вес штрафуется как в M51 (0.95), **и** `metadata["trust"]` понижен через `TrustManager` (`trust_change` с `reason="conflict_triple"`, `source="reflection:conflict_triple"`); повторный прогон не удваивает trust-штраф.
2. `conflict_slot` (вытеснение значения функционального слота, старый → `stale`, новый → `asserted`) → trust старого/нового **не** штрафуется TrustManager (без `trust_change` от conflict_slot); вес/статусы как в M51.
3. `materialize` (через `apply_parse(..., service=edge_service)` на временном пользователе):
   - validator-конфликт (`metadata["validation"]=="conflict"`) → trust созданного/помеченного ребра понижен (`0.5→0.25`), `trust_change` (`validation_conflict`);
   - `negate` («трава не синяя») → после `negate_edge` trust ребра понижен через `report_conflict` (`reason="negated"`), вес — как в 0.2 (MIN_WEIGHT), `trust_change` есть;
   - `retract` («я не X») → trust понижен (`reason="retracted"`), событие есть;
   - `service=None`/`owner_id=None` (легаси) → trust/`trust_sources`/`trust_change` не пишутся, поведение 0.2/0.7 не меняется.
4. `Verifier`: вызов `verify(...)`/проверка claim не меняет `edges.metadata["trust"]`, `trust_sources`, `graph_events`; в `verifier.py` нет вызовов `trust_manager`/записи trust.
5. `answer_trace` (0.6) не влияет на trust: наличие `contradicted/unsupported` claim в трассе не понижает trust само по себе (в 0.8); `close_session` порядок/0.6 purge/0.7 не изменены.
6. `griga/reflection/*` (гештальты/сон/фон/агрегаты) не изменялись; 0.7-тесты 74 passed; 0.6 — 48 passed; 0.7-узлы/счётчики не сломаны.
**Ожидаемо:** PASS.

---

## ТС-05. Повышение при независимом подтверждении: разные `owner_id`, не сессии/повтор/зеркала

**Цель:** trust растёт детерминированно только при подтверждении разными `owner_id`; `min_distinct_owners=2`; высокий trust одного не разрешает авто-промоушен одним владельцем; зеркала не добавляют владельцев.
**Шаги/проверки (на `MemoryStorage`, временные `owner_id`):**
1. 1 владелец: ребро-карантин `origin=user` → `trust=0.5`, `distinct_owners=1`; тот же `owner_id` в разных сессиях (`session_id="s1"/"s2"`)/повторное утверждение/`assertion_count` без нового UUID → `distinct_owners` не растёт, trust 0.5; авто-промоушен не срабатывает.
2. 2 разных `owner_id`: второй UUID в `contributors`/событии `assert`/`quarantine_add` (owner_id не NULL) → `distinct_owners=2`, `trust` по `compute_trust`/`on_confirmation` = 1.0 (≥0.7); `trust_sources` `user:<new>` вырос (0.5→0.75), `confirmation_count=1`; 3-й UUID → trust ≤1.0, счётчик/источник меняются.
3. NULL `owner_id` в `graph_events` не считается владельцем (`test_acl_12`/сценарий) — trust/distinct не растут.
4. Зеркало (`ensure_mirror`, `mirror_of`) не добавляет владельца/не повышает trust канона; `compute_trust` канона считать по канону.
5. `min_distinct_owners=2` — жёсткий минимум: ребро с одним владельцем (даже если source-агрегат высокий) не промоутится автоматически; `min_distinct_owners=3` в тестовом `Config` блокирует 2 владельцев (0.2-тест сохранён); ручной `promote` contributor'ом — исключение (разрешён как в 0.2).
6. Повторный `on_confirmation` тем же владельцем — no-op (без событий/изменений).
**Ожидаемо:** PASS.

---

## ТС-06. Промоушен: 3 именованных теста + политика, согласие, `auto_promote`/`system_sources`, ручной 0.2

**Цель:** промоушен по политике `trust>=min_trust(0.7)` + `min_distinct_owners` + нет активного конфликта/ретракции + согласие; 3 именованных теста дополнений пользователя; `system` вне промоушена; ручной `promote`/`unpromote` 0.2 + аудит не сломаны.
**Шаги/проверки:**
1. **Именованный тест «недоверенный источник не попадает в general»:** `pytest tests/test_0_8_promotion.py -k test_0_8_untrusted_source_not_in_general -q -o addopts=` → **passed**. Сценарий: карантинное ребро с 1 владельцем (`trust=0.5<0.7`, `distinct=1<2`) → после `add_edge`/`_maybe_auto_promote` остаётся `scope="quarantine"`, `origin="user"`, `promote` в `graph_events` нет; подкейсы: trust ниже порога / один `owner_id` / активный конфликт → не промоутится.
2. **Именованный тест «доверенный попадает»:** `pytest ... -k test_0_8_trusted_source_promoted_to_global` → **passed**. Сценарий: 2 разных `owner_id` + `trust>=0.7` + нет конфликта + `metadata["consent"]=True` → `scope="global"`, `origin="promoted"`, `metadata["trust"]==0.8`, `promoted_from=="quarantine"`, события `promote` и `trust_change`; анонимизация/whitelist 0.2 сохранены (личные ключи удалены, `trust` сохранён).
3. **Именованный тест «новый пользователь trust=0.5»:** см. ТС-02 (`test_0_8_new_user_starts_trust_05_and_changes` — passed).
4. Дополнительные гейты: `auto_promote=false`/`require_manual_confirm=true` → авто не срабатывает (ручной работает); `min_distinct_owners=3` (тестовый `Config`) с 2 владельцами → не срабатывает; низкий trust/конфликт/неактивное ребро → не срабатывает; `consent=False` → авто и ручной без `admin` отказ (`consent denied`), с `admin=True`/`--admin` — по 0.2-админке; `consent` отсутствует + 2 contributors → авто срабатывает (совместимость 0.2, `consent_source="contributors"`).
5. Системные: `origin="system"`/`_is_system_edge` (self_model/azbuka/system_sources) не промоутятся: `promote`/`unpromote` бросают `ValueError` как в 0.2, `_maybe_auto_promote` не меняет ребро, `trust=1.0`; `system_sources` в `config.toml` — прежний список; `origin=system` вне промоушена.
6. Ручной `promote`/`unpromote` 0.2 (CLI/`EdgeService`): contributor/alice промоутит (origin promoted, trust 0.8, `promote` event с owner_id/scope/source), не-контрибьютор → `PermissionError`/rc=2, системное/личное → отказ, unpromote contributor/promoted_by/admin → quarantine/legacy + trust 0.5 + `unpromote` event; повторный unpromote → `ValueError`; анонимизация как 0.2.
7. `_maybe_auto_promote` при конфликте пишет `trust_penalty` (0.2-тест) и не промоутит; `auto_promote`/`require_manual_confirm` 0.2-тесты зелёные.
**Ожидаемо:** PASS (все три именованных теста с точными именами зелёные; ручной 0.2 не сломан).

---

## ТС-07. Миграция по origin: backup + dry-run + apply + check, идемпотентность, только разрешённые изменения

**Цель:** существующие рёбра получают trust по origin; миграция с бэкапом/dry-run/check; не ломает 0.2/0.7/рабочую БД/подграфы.
**Шаги/проверки:**
1. `scripts/migrate_0_8.py` существует; режимы `--backup`, `--dry-run`, `--apply`, `--check`, `--backup-file`; `--apply` без бэкапа отказывает (rc=2) — проверить на тестовом/Memory/чистых функциях или по отчёту Антона (не запускать apply повторно на рабочей БД без необходимости).
2. Бэкап до apply: манифест в `%TEMP%\griga\backup-0.8\manifest.json` (путь/размер/sha256/format/totals/dasha counts); файл не пуст; в git бэкапа нет; sha256 проверяется при `--backup-file`.
3. `--dry-run` до apply: только SELECT; счётчики `planned` (edges_by_origin, edges_to_set_trust, trust_sources_to_create, nodes/edges/graph_events/users/sessions, dasha_nodes/edges) без ПДн; БД не изменена (счётчики до/после dry-run совпадают).
4. `--apply` (выполнял Антон): после — у всех `edges` `metadata["trust"]` в `[0,1]` и равен `initial_<trust_origin>` (system 1.0/user 0.5/legacy 0.5/promoted 0.8/inferred 0.5; `metadata["inferred"]=true` → inferred 0.5); `trust_sources` содержит 5 `origin:*` и `user:<uuid>` для всех существующих пользователей (0.5); `graph_events` не вырос (миграция не пишет); `nodes/edges` totals не изменились; `weight/status/scope/origin` не изменились; `sessions/user_quotas/resource_pool`/`answer_trace` не изменились.
5. `--check` → `ok: true`, `violations: []` (или exit 0), info: Даша 18/6, пользователь 203/258 с оговоркой, 8 таблиц; `scripts/migrate_0_2.py --check` → `CHECK OK` (`violations: []`, `dasha: 18/6`).
6. Идемпотентность: повторный `--dry-run` показывает `edges_to_set_trust=0` (при неизменённой БД)/`trust_sources_to_create=0`; повторный `--apply` не меняет значения (или задокументировано, что apply — однократный; проверить на временной БД/чистых функциях). `migrate_0_8.py` не меняет `migrate_0_2.py`.
7. Чистые тесты `tests/test_0_8_migration.py` зелёные: `_plan_edges_0_8` по origin (включая inferred), `_plan_sources` (5 origin + users), idempotent, без ПДн; backup-обязательность.
**Ожидаемо:** PASS; ограничение (apply выполнен Антоном, повторно не запускался) зафиксировано в `22-dasha-report.md`.

---

## ТС-08. Тесты, статический анализ, конфиг, миграция 0.2

**Цель:** новые тесты 0.8 на месте и зелёные; полный прогон `1407 + новые passed, 0 failed, 0 skipped`; 0.2/0.7/0.6 не сломаны; статические проверки/конфиг.
**Шаги/проверки:**
1. Новые файлы на месте: `tests/test_0_8_trust_config.py`, `test_0_8_trust_manager.py`, `test_0_8_promotion.py`, `test_0_8_migration.py`, `test_0_8_reporters.py`; их test-функции зелёные.
2. Полный `pytest -q -o addopts=` → `1407 + новые passed, 0 failed, 0 skipped` (зафиксировать точное число новых test-функций/пунктов; 0 skipped); `pytest tests/test_0_2_*.py -q -o addopts=` → **51 passed**; `pytest tests/test_0_7_*.py -q -o addopts=` → **74 passed**; `pytest tests/test_0_6_*.py -q -o addopts=` → **48 passed**.
3. `pytest -q -o addopts= -m pg` → **7 passed** (новых pg-тестов 0.8 нет по умолчанию; если добавлены — явно указать; при недоступности БД — явный skip с фиксацией, не PASS).
4. Конфиг: `[trust]` содержит `trust_threshold=0.7, min_distinct_owners=2, distinct_owner_weight=0.5, conflict_penalty=0.5, initial_system=1.0, initial_user=0.5, initial_legacy=0.5, initial_promoted=0.8, initial_inferred=0.5`; `[promotion]` без изменений (`auto_promote=true, require_manual_confirm=false, system_sources=["self_model","azbuka","synonyms","seed"]`); старый конфиг без `initial_*` грузится с дефолтами; валидация `initial_*` `[0,1]`, `min_distinct_owners>=2` сохранена.
5. `pyflakes griga scripts` → ровно 4 известных предупреждения (`griga/learning/forgetting.py:14`, `griga/speech/constructions.py:13`, `griga/speech/generator.py:39`, `scripts/demo_validation.py:14`), новых нет.
6. `scripts/migrate_0_2.py --check` → `CHECK OK` (`violations: []`, `dasha: 18/6`).
7. `test_0_5_no_llm.py` (3 строки белого списка, 0 вне), `test_0_5_russian_only.py`, `test_0_5_construction_nodes.py` (175/36), `test_0_3_no_direct.py` (allowlist не расширен; в `trust.py`/новых правках нет `datetime.now(`/`time.time(`), `test_0_4_logs.py`, `test_0_5_logs_plan.py`, `test_0_4_scope_origin.py` — зелёные.
8. `griga/storage/schema.sql` изменён только аддитивным `CREATE TABLE IF NOT EXISTS trust_sources`; 8 таблиц; `init_schema` идемпотентна; существующие таблицы/колонки/индексы не изменены.
**Ожидаемо:** PASS.

---

## ТС-09. Регрессия 25 и baseline (не перезаписывать)

**Цель:** легаси/регрессия 25 не хуже baseline; trust не влияет на легаси-ответы; baseline-файлы не перезаписаны.
**Шаги/проверки:**
1. `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=` → `12 passed`; 25/25 `allowed=True`, `failed=0`, `response_sha256` 25/25 = baseline, `construction_id != "fallback"`, `turn.plan is not None`; в легаси (`owner_id=None`, `service=None`) нет `trust_change`/trust-записей/новых узлов/событий.
2. `capture_regression_baseline.py --check` → `CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`.
3. SHA-256 baseline-файлов до/после совпадают: `14-regression-baseline.json` — `2A0E43EA…`, `14-regression-baseline.md` — `AAE9B2BC…`, `30-regression-realizer.json` — `AB63E059…`. Любая перезапись — **FAIL**.
**Ожидаемо:** PASS.

---

## ТС-10. Рабочая БД: Даша 18/6, «Пользователь» 203/258 с оговоркой, pre-existing сессия `d9bc30c6…` не тронута

**Цель:** миграция/тесты 0.8 не меняют подграфы и pre-existing сессию; зафиксированы эталонные значения и оговорка.
**Шаги/проверки (read-only SQL до/после; без временных пользователей в PostgreSQL):**
1. **Даша** (`d4b6fc2d-940e-4c40-8d75-3eeb7717d608`): **18 узлов / 6 рёбер**; слои узлов `[('user','legacy',18)]`; слои рёбер `[('session','user',1), ('user','legacy',4), ('user','user',1)]` (5 user / 1 session; 4 legacy + 2 user origin); trust у её рёбер инициализирован по origin (`legacy→0.5`, `user→0.5`), новых узлов/рёбер/событий `trust_change` от миграции нет; `answer_trace=0`, `gestalt=0`, `dream_replay=0`, `reflection_aggregate=0`, `general_reflection=0`.
2. **«Пользователь»** (`a4a19732-…`): **203 узла / 258 рёбер** — **с оговоркой**: pre-existing живая открытая CLI-сессия `d9bc30c63080479cac86887c267fddfa` (started `2026-12-31T21:54:32+03:00`, status `open`), из-за неё `answer_trace_total=3`, `sessions_total=1`, `user_quotas_count=1`, пул `1/16`, 10 `graph_events` (id 2973–2982); эталон **200/258** и `answer_trace=0`/`sessions=0` — только по отдельной команде лида, **не достигнут и не должен достигаться в 0.8**; сессия **не удалялась/не закрывалась/не изменялась** (проверить `status`, `last_activity_at`, счётчики).
3. Узлы/рёбра «пользователя» 203/258 и их слои `[('global','system',1), ('user','legacy',199)]` / рёбра `global/legacy 15, global/system 10, self/legacy 7, session/legacy 1, user/legacy 225` (как в 0.7) не изменились по количеству/слоям; trust рёбер инициализирован по origin (`system→1.0`, `legacy→0.5` и т.д.), `weight/status/scope/origin` не изменились.
4. NULL `scope`/`origin` узлов/рёбер: 0/0; три профиля (`пользователь`, `Саша`, `Даша`); `construction_nodes=0/0/0`; `temp_users=0`; `nodes_total=1002`, `edges_total=1094`, `graph_events_total=2960` (без изменений от миграции, т.к. она не пишет события; если Антон фиксировал иные totals — сверить с его отчётом и объяснить) ; **8 таблиц** (`edges, graph_events, nodes, resource_pool, sessions, trust_sources, user_quotas, users`); `trust_sources` содержит 5 origin-строк и `user:<uuid>` для существующих пользователей; новые kind = 0.
5. Тесты 0.8 не оставили следов в рабочей БД (только `MemoryStorage`/временные `uuid4()`); при безопасном CLI-прогоне (0 ходов) созданные сессия/квота удалены/зафиксированы до/после; `logs/session_*` в `.gitignore`, содержимое не цитируется.
6. **Запрещено:** чистить/закрывать/менять pre-existing сессию `d9bc30c6…`, запускать очистку 200/258, удалять `answer_trace`/квоту/пул/события 2973–2982. Любое изменение этих значений — **FAIL** (кроме ожидаемых `edges.metadata.trust`/`trust_sources` от миграции).
**Ожидаемо:** PASS с зафиксированной оговоркой о 203/258.

---

## ТС-11. `MemoryStorage`/временные пользователи; `[pg]`/skip

**Цель:** новые тесты/сценарии изолированы; рабочая PostgreSQL не засоряется; `[pg]`-правила соблюдены.
**Шаги/проверки:**
1. Все новые тесты 0.8 (`tests/test_0_8_*.py`) используют только `MemoryStorage` и временные `owner_id=uuid4()`; в рабочей PostgreSQL временные пользователи/узлы/рёбра/события не создаются; `temp_users=0`; `trust_sources` не содержит временных `user:<uuid>`.
2. `[pg]`-тесты: `pytest -q -o addopts= -m pg` → `7 passed` (новых pg-тестов 0.8 нет по умолчанию; если Антон добавил — перечислить и показать pass); при недоступности БД — явный `skipped` с фиксацией, не `PASS`; рабочая PostgreSQL — только read-only SQL-сверка Дашей (миграцию/бэкап выполняет Антон).
3. SQL-снимок рабочей БД до/после проверок Даши совпадает (кроме уже выполненной Антоном миграции, зафиксированной в `20-anton-report.md`); `trust_sources`/`edges.metadata.trust` не меняются от действий Даши; `answer_trace`/сессии не трогаются.
4. Если какой-то тест/сценарий требует Postgres — он помечается `pg` и не выполняется как обязательный в отсутствие БД; skip фиксируется в `22-dasha-report.md` и не выдаётся за PASS.
**Ожидаемо:** PASS.

---

## ТС-12. Отчётность и ограничения (Антон/Даша)

**Цель:** документация блока полна и честна; ограничения не спрятаны.
**Шаги/проверки:**
1. `20-anton-report.md` заполнен: изменённые/новые файлы; API TrustManager/формулы; список тестов и точные результаты (`1407 + новые passed, 0 failed, 0 skipped`, 0.2 51, 0.7 74, 0.6 48, `[pg]` 7); backup-манифест (путь/размер/sha256/format), dry-run/apply/check счётчики; `Даша 18/6`, `пользователь 203/258` с оговоркой, 8 таблиц, `graph_events_total`, `migrate_0_2 --check` OK; git-статус; ограничения (если есть).
2. `21-dasha-scenarios.md` и `22-dasha-report.md` заполнены по каждому ТС: цель/шаги/ожидание/факт/доказательство/`PASS`/`FAIL`/ограничения; сырые личные тексты не цитируются.
3. Ограничения 0.8 зафиксированы: полная trust-модель/восстановление/скептичность — Phase 2; source-агрегат не гейт промоушена; `conflict_slot` trust не штрафует; `answer_trace`/Verifier на trust не влияют; `consent` absent+contributors — совместимость 0.2; миграция меняет только `edges.metadata.trust` + `trust_sources`; pre-existing сессия `d9bc30c6…` не тронута; новые `[pg]`-тесты не обязательны.
4. Документы 0.8: `00-source-plan-0.8.md`, `01-brief-stepa.md` (не перезаписаны), `10-stepa-plan.md`, `11-0-8-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md` (этот файл); позже `20-anton-report.md`, `21/22`, `99-final-report.md` (архитектор).
**Ожидаемо:** PASS.

---

## ТС-13. Синхронизация 0.6/0.7/0.2 и границы (не делать Phase 2/0.9)

**Цель:** 0.8 не задевает 0.6/0.7/0.2 и не выполняет запрещённое.
**Шаги/проверки:**
1. `griga/reflection/*` (гештальты/сон/фон/агрегаты) не изменялись; `griga/learning/episode.py`, `griga/tracing/*`, `griga/speech/verifier.py`, `griga/session/*`, `griga/environment/*`, `griga/graph/graph.py`/`edge.py`/`layers.py`, `griga/interfaces/cli.py`, `scripts/migrate_0_2.py` — без изменений (сверить `git diff --name-only`; допускаются только файлы из карты §12 контракта).
2. 0.6: 48 tests passed; `[tracing]`/`retention_days=7`/purge/каскад/`test_0_6_trace_cascade.py` зелёные; `answer_trace` на trust не влияет (тест/сценарий).
3. 0.7: 74 пункта passed; `close_session` порядок M51 → 0.7 → purge; 0.7-узлы/счётчики не изменились; `griga/reflection/*` без диффа.
4. 0.2: 51 тест passed; ACL/карантин/`promote`/`unpromote`/анонимизация/`scope`/`origin` не сломаны; `_check_acl_write` не менялся.
5. Границы: нет Phase 2 (полная trust-модель/восстановление/скептичность/гормоны/воспитание), нет Phase 1/3/4, нет 0.9/DEBT-015/`delete_user`/D-05/свипа retention/живых доков; нет влияния `answer_trace`/Verifier на trust; нет en/zh; нет генеративной модели; `weight`/ACL/карантин 0.2 не тронуты; `main`/тег/baseline/17 удалённых/личный txt/`.env` не тронуты; ADR 0.2–0.8 — за пользователем (0.8 не блокируется).
**Ожидаемо:** PASS.

---

## ТС-14. Git-гигиена и артефакты 0.8

**Шаги/проверки:**
1. В `bug-reports/phase0-08/`: `00-source-plan-0.8.md`, `01-brief-stepa.md` (не перезаписаны, содержимое/хэши прежние), `10-stepa-plan.md`, `11-0-8-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md`; позже `20-anton-report.md`, `21-dasha-scenarios.md`, `22-dasha-report.md`, `99-final-report.md`.
2. `foundation`; `HEAD` на старте 0.8 — `146a859` (новый коммит 0.8 — только по команде лида; архитектор/Даша коммитов не делают); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c` — не тронуты.
3. `git diff --cached --name-only` пуст; 17 удалённых `bug-reports/*.md` — только ` D` в рабочем дереве, не в индексе; личный untracked txt в `docs/` не в индексе; `.env` не читался и не изменялся; `logs/`/`*.jsonl` в `.gitignore`; baseline-файлы и `30-regression-realizer.json` не изменены; код/тесты/конфиги/`docs/` не правились Дашей; `bug-reports/phase0-08/00/01/10/11/12/13` не перезаписывались Дашей.
4. `20-anton-report.md` не содержит ПДн/сырых фраз/паролей/DSN с паролем; backup-файлы — только в `%TEMP%\griga\backup-0.8\`, не в git; в отчётах — счётчики/хэши/структуры.
**Ожидаемо:** PASS.

---

## Сводная таблица приёмки (заполняет Даша)

| ТС | Название | Статус (PASS/FAIL) | Сценарий/команда | Факт | Ограничения |
|---|---|---|---|---|---|
| ТС-01 | Trust: ребро+источник, не USER-узел, значения по origin | | | | |
| ТС-02 | Именованный тест «новый пользователь trust=0.5 — живёт» | | | | |
| ТС-03 | TrustManager/формулы/аудит/trust≠weight | | | | |
| ТС-04 | Понижение: Reflection/materialize только сообщают; Verifier read-only | | | | |
| ТС-05 | Повышение по независимым `owner_id`; зеркала/сессии/повтор | | | | |
| ТС-06 | Промоушен + 3 именованных теста + ручной 0.2 | | | | |
| ТС-07 | Миграция по origin: backup/dry-run/apply/check | | | | |
| ТС-08 | Тесты/`pyflakes`/`migrate_0_2 --check`/конфиг/статика | | | | |
| ТС-09 | Регрессия 25/baseline не перезаписан | | | | |
| ТС-10 | Даша 18/6, пользователь 203/258 (оговорка), `d9bc30c6…` не тронута | | | | |
| ТС-11 | MemoryStorage/временные пользователи, `[pg]`/skip | | | | |
| ТС-12 | Отчётность и ограничения | | | | |
| ТС-13 | Синхронизация 0.6/0.7/0.2 и границы | | | | |
| ТС-14 | Документы и git-гигиена | | | | |

**Критерий приёмки:** ТС-01…ТС-14 — **PASS (14 из 14), FAIL — 0**; 3 именованных теста найдены по точным именам и passed; ограничения зафиксированы в `22-dasha-report.md` и не являются FAIL, если не нарушают DoD `10-stepa-plan.md`/`11-0-8-contract.md`. При FAIL — описание воспроизведения, шаг, ожидание/факт, передача Антону/Стёпе; без правки кода Дашей. Обязательная оговорка в отчёте: «Пользователь» 203/258 из-за pre-existing живой CLI-сессии `d9bc30c6…` (`answer_trace=3`, `sessions=1`, `user_quotas_count=1`, пул 1/16) — не результат 0.8 и не удалялась; эталон 200/258 — только по отдельной команде лида.
