# 21-dasha-scenarios.md — Сценарии приёмки блока 0.8 «Доверие (минимум)» (Даша)

- **Дата:** 01.01.2027. **Роль:** Даша, тестировщик Griga AGI.
- **Репозиторий:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `146a859` (`146a859fdd536f04ec2ffb9ec1bff1da295551f0`) = `origin/foundation`; `main`/`origin/main` = `985463a` (`985463ae54930f37b4c214bc2c44ab7726e57c85`); тег `v0.10.1` → `518569c` (`518569cc948eecb2db712810f4904e64ea9c5aee`).
- **Вход:** `03-brief-dasha.md`, `13-dasha-requirements.md` (ТС-01…ТС-14), `00-source-plan-0.8.md`, `10-stepa-plan.md`, `11-0-8-contract.md`, `12-adr-input.md`, `20-anton-report.md`; код/тесты 0.8 на HEAD `146a859` + рабочие изменения.
- **Изоляция:** только `MemoryStorage` + временные `owner_id=uuid4()` для новых сценариев; рабочая PostgreSQL — только read-only SELECT-сверка; миграция `--apply` повторно не запускалась; в профиле «Даша» (`d4b6fc2d-940e-4c40-8d75-3eeb7717d608`) — только чтение/учёт, ходов нет; живая сессия `d9bc30c6…` и подграфы «пользователя»/третьего профиля не изменялись.
- **Окружение:** Windows PowerShell 5.1, `-Encoding utf8`, `.\.venv\Scripts\python.exe` (Python 3.10.11), запуск из корня `H:\GRISHA\griga-v01`.
- **Общие предохранители:** `.env` не читался и не изменялся вручную; секреты/DSN с паролем не выводились; сырые личные тексты из БД/логов не копировались (только счётчики/хэши/идентификаторы/структуры); временные скрипты и SQL-снимки — вне репозитория (`%TEMP%\gigatool\`); в репозитории создаются только `21-dasha-scenarios.md` и `22-dasha-report.md`.

## Общие предусловия

1. Ветка `foundation`, HEAD `146a859`; `git diff --cached --name-only` пуст; 17 удалённых `bug-reports/*.md` — только ` D` в рабочем дереве, не в индексе.
2. Рабочая PostgreSQL `griga_v01` (`127.0.0.1`) уже мигрирована Антоном (8 таблиц, `edges_missing_trust=0`, `trust_sources_count=8`); `[pg]`-тесты используют отдельную `GRIGA_TEST_DATABASE_URL` = `griga_v01_test`.
3. Эталоны до проверок: до новых тестов 0.8 — `1407 passed, 0 failed, 0 skipped`; 0.2 — 51; 0.7 — 74; 0.6 — 48; `[pg]` — 7 passed; регрессия 25 — `12 passed` / 25/25 baseline `09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`; baseline-файлы SHA-256 `2A0E43EA…`, `AAE9B2BC…`, `AB63E059…`.
4. Профили: Даша 18/6; «пользователь» 203/258 с оговоркой о pre-existing сессии `d9bc30c6…` (`answer_trace=3`, `sessions=1`, `user_quotas=1`, пул 1/16); третий профиль 5/4; NULL scope/origin 0/0; `temp_users=0`.

---

## ТС-01. Trust — живая переменная: ребро + агрегат источника, не узел пользователя; начальные значения по origin

- **Цель:** trust хранится в `edges.metadata["trust"]` и агрегате `trust_sources`, не в USER-узле и не константа; начальные значения по `origin`; живёт и меняется; `Edge.weight` не тронут.
- **Предусловия:** `MemoryStorage`, временные `owner_id=uuid4()`; `KnowledgeGraph(..., include_quarantine=True)`; `EdgeService(graph, load_config(), session_id="s1")`.
- **Шаги:**
  1. Проверить наличие `griga/graph/trust.py` и `isinstance(EdgeService.trust_manager, TrustManager)`; сверить `trust_manager.initial_trust(origin)` с `config.toml [trust] initial_*` (`system=1.0`, `user=0.5`, `legacy=0.5`, `promoted=0.8`, `inferred=0.5`).
  2. Создать рёбра: `system` (global) и `user` (scope user, owner u1) через `EdgeService.add_edge`; `legacy`, `promoted`, `inferred` — через `storage.save_edge` + `trust_manager.on_edge_created`; отдельно проверить `metadata["inferred"] is True` при `origin="user"` → `trust_origin == "inferred"`, `ensure_edge_trust == 0.5`.
  3. Проверить `trust_sources`: `origin:system=1.0`, `origin:user=0.5`, `origin:legacy=0.5`, `origin:promoted=0.8`, `origin:inferred=0.5`, `user:<u1>=0.5` (через `source_trust` и `storage.trust_sources`).
  4. Проверить USER-узел: `graph.find_user_node(u1) is None`; среди `storage.nodes` нет узлов `NodeType.USER`; ни у одного узла нет ключа `trust` в `metadata`.
  5. Живое изменение: `report_conflict(user_edge, reason="test")` → `metadata["trust"]` 0.5→0.25, `user:<u1>` 0.5→0.25, `origin:user` 0.5→0.25; повторное чтение из `storage.edges`/нового `TrustManager` сохраняет 0.25; затем `on_confirmation(user_edge, u2)` → trust 0.25→0.5 (2 владельца, конфликт), `user:u2` 0.5→0.75, `origin:user` 0.25→0.625; повторное чтение подтверждает.
  6. Зафиксировать `Edge.weight` всех рёбер до/после trust-операций; проверить отсутствие `metadata["weight"]`.
  7. Grep писателей `metadata["trust"]` по `griga/**/*.py`, `scripts/*.py`: ожидаются только `griga/graph/trust.py` (TrustManager), разрешённые контрактом §4 пути `promote`/`unpromote` в `edge_service.py` (через `TrustManager.initial_trust`) и SQL-миграция `scripts/migrate_0_8.py`; в `reflection.py`/`materialize.py`/`verifier.py` прямой записи нет.
- **Ожидаемый результат:** все значения и переходы совпадают; USER-узел не создаётся/не меняется; `nodes.metadata` без `trust`; `weight` неизменен; живые изменения сохраняются в `MemoryStorage`.
- **Факт:** проверено скриптом `%TEMP%\gigatool\dasha_08_scen_a.py` (все проверки `ok=true`): значения `1.0/0.5/0.5/0.8/0.5`; `trust_sources` все 6 ключей; `find_user_node=None`, `user_nodes=0`, `nodes_with_trust=0`; conflict 0.5→0.25, persisted 0.25; confirm → trust 0.5, `distinct_owners=2`, `user2_src=0.75`, `origin_user=0.625`, persisted 0.5; веса всех 5 рёбер 0.5 до/после; `metadata["weight"]` отсутствует. Grep: `trust.py:206,461,543,640,720`; `edge_service.py:704` (`promote`, `promoted_trust`), `:810` (`unpromote`, `legacy_trust`); `migrate_0_8.py` — SQL `jsonb_set`; `reflection.py`/`materialize.py`/`verifier.py` — только `report_conflict`/нет.
- **Вывод:** **PASS**. Ограничение: прямые установки trust в `EdgeService.promote`/`unpromote` разрешены контрактом §4 и ТС-03 п.7 (через `trust_manager.initial_trust`), второго независимого писателя формул нет.

---

## ТС-02. Именованный тест «новый пользователь trust=0.5 — стартовый дефолт, живёт и меняется»

- **Цель:** новый пользователь получает `user=0.5` (стартовый дефолт, не особый trust и не «скептичность» Phase 2), значение живёт и меняется; тест с точным именем зелёный.
- **Предусловия:** `MemoryStorage`, временные `owner_id=uuid4()`; `config.toml` не изменяется.
- **Шаги:**
  1. Запустить `pytest tests/test_0_8_promotion.py -k test_0_8_new_user_starts_trust_05_and_changes -q -o addopts=` → тест найден и `passed`.
  2. Новый временный пользователь `u=uuid4()`: `trust_manager.ensure_source(f"user:{u}") == 0.5`, `source_trust == 0.5`; ребро `origin=user` через `EdgeService.add_edge(weight=0.4)` → `metadata["trust"] == 0.5`, вес 0.4.
  3. Конфликт `report_conflict` → trust 0.5→0.25, `user:<u>` 0.25, `origin:user` 0.25; повторный конфликт/подтверждение тем же владельцем — no-op; подтверждение новым `owner_id` → trust 0.25→0.5, `user:<new>` 0.5→0.75, `origin:user` 0.25→0.625; повтор нового владельца — no-op без новых событий; вес 0.4 не изменился.
  4. Не константа: `EdgeService(..., Config(trust=TrustPolicy(initial_user=0.6)))` → источник и ребро нового пользователя 0.6; временная копия `config.toml` с `initial_user=0.6` → `load_config(tmp) == 0.6`, ребро 0.6 (рабочий `config.toml` не менялся).
  5. Проверить отсутствие формулировок/поведения «скептичность по умолчанию»: grep `скептич|skeptic` по `griga/`, `scripts/`, `tests/test_0_8_*` — 0 совпадений; начальное значение равно общему `initial_user`.
- **Ожидаемый результат:** именованный тест `passed`; `user:<uuid>` и ребро 0.5; живые изменения вверх/вниз по формулам; повтор того же владельца не меняет; при `initial_user=0.6` значения 0.6.
- **Факт:** `3 passed, 6 deselected in 0.10s` (включая этот тест); сценарий `dasha_08_scen_a.py`: все проверки `ok=true` (`new user source 0.5`, `edge 0.5`, conflict `0.25`, new owner `0.5`, `new owner source 0.75`, `origin_user 0.625`, weight 0.4, `custom Config/Temp toml 0.6`); grep «скептич/skeptic» — пусто.
- **Вывод:** **PASS**. Ограничение: полноценное «Гриша сам выставляет» и «скептичность по умолчанию» — Phase 2, в 0.8 только стартовый дефолт из конфига.

---

## ТС-03. TrustManager в EdgeService: единый компонент, формулы, аудит, trust≠weight

- **Цель:** единый `TrustManager`; формулы `base=min(1, w*N)`, конфликт `*0.5` идемпотентно, повышение по новым владельцам, `system=1.0`, `promoted=0.8`, unpromote 0.5; аудит `trust_change`; trust≠weight.
- **Предусловия:** `MemoryStorage`, временные UUID; отдельные чистые setup для system/promoted (учитывая дедупликацию `graph.add_edge` 0.2).
- **Шаги:**
  1. Проверить `isinstance(service.trust_manager, TrustManager)`; `compute_trust` 0.2-совместимость: 1 владелец `(0.5,1,False)`, 2 владельца `(1.0,2,False)`, 2+конфликт `(0.5,2,True)`, 1+конфликт `(0.25,1,True)`; `metadata["trust"]`/`distinct_owners` обновляются.
  2. Умножение конфликта: 0.5→0.25; 1.0→0.5; promoted 0.8→0.4; повторный `report_conflict` — `None`, trust и число событий не меняются.
  3. Подтверждение: 1 владелец 0.5; новый `owner_id` → 2 владельца 1.0; 3-й — cap 1.0; источник `user:<new>` 0.5→0.75, `origin:user` 0.5→0.75, `confirmation_count=1`; конфликт источника `t*0.5`.
  4. `system` (чистый setup): trust 1.0; `report_conflict`/`on_confirmation` → `None`, trust 1.0. `promoted`: `compute_trust == 0.8`; промоушен ставит `origin=promoted`, trust 0.8, аудит; `unpromote` → `origin=legacy`, trust 0.5.
  5. Аудит: в `storage.load_events()` после конфликта/подтверждения/promote/unpromote есть `action="trust_change"` с `entity_type="edge"`, `entity_id`, `before{trust,conflict,distinct_owners}`, `after{trust,origin,reason,source,distinct_owners,conflict,source_keys,source_before,source_after}`, `scope`; причины покрывают `confirmation/conflict/promote/unpromote`; повторные no-op не плодят события; в событиях `trust_change`/`promote`/`unpromote` нет сырого личного текста (маркер проверен); при конфликте в `_maybe_auto_promote` есть `trust_penalty` и нет `promote`.
  6. `trust ≠ weight`: weight до/после trust-операций равен; `metadata["weight"]` отсутствует; при monkeypatch `service.update_weight`/`graph.update_edge_weight`, бросающих исключение, `on_confirmation`/`report_conflict` не вызывают их; M51-вес `conflict_penalty=0.95` отдельно (см. ТС-04: weight 0.475 vs trust 0.25).
  7. Grep: `reflection.py`/`materialize.py`/`verifier.py` не вычисляют и не пишут `metadata["trust"]` напрямую; `edge_service.py` — только делегирование/`promote`/`unpromote`.
- **Ожидаемый результат:** все формулы и идемпотентность совпадают; аудит полный без сырых текстов; `trust_change` не плодится на no-op; weight не изменяется и `update_weight` не вызывается.
- **Факт:** `dasha_08_scen_a.py` — все проверки `ok=true`: `compute_trust` `(0.5,1,False)/(1.0,2,False)/(0.5,2,True)/(0.25,1,True)`; conflict `0.5→0.25`, `1.0→0.5`, `0.8→0.4`, повтор `second=None events_delta=0`; confirmation `0.5→1.0`, source `0.75`, count 1, 3-й cap 1.0; system conflict/confirm `change=None trust=1.0`; promote trust 0.8, compute 0.8, unpromote trust 0.5; `trust_change` 7 событий (reasons confirmation/conflict/conflict2/conflict3/promote/unpromote), shape `bad=[]`; сырой маркер в trust-аудите `False`; `trust_penalty` в конфликте, scope quarantine; `update_weight` не вызван, weight 0.7, `meta_keys` без weight.
- **Вывод:** **PASS**. Ограничение: снятие конфликта/восстановление trust — Phase 2; в 0.8 после конфликта trust остаётся пониженным.

---

## ТС-04. Понижение при конфликте: единое через TrustManager; Reflection/materialize/Verifier только сообщают

- **Цель:** конфликт фиксируют M51/materialize, понижает единый TrustManager; Reflection/materialize/Verifier trust не считают; `conflict_slot` не штрафует; легаси no-op; Verifier/answer_trace read-only.
- **Предусловия:** `MemoryStorage`, временные владельцы; сценарии из `tests/test_0_8_reporters.py` + независимый прогон.
- **Шаги:**
  1. `Reflection` M51: два user-ребра `source→t1/t2` (RELATED_TO), эпизод с `created_edge_ids=[e2.id]`, `Reflection(graph).run(episode)` → `conflict_triple >= 1`, `e2.metadata["validation"]=="conflict"`, trust e2 и e1 0.5→0.25, вес e2 ≠ 0.25 (M51 0.95), один `trust_change` с `reason="conflict_triple"`, `source="reflection:conflict_triple"`; повторный `_mark_conflict` не удваивает trust/событие.
  2. `conflict_slot`: user-узел + IS_A рёбра «инженер»/«врач», эпизод с новым ребром → `conflict_slot >= 1`, старый `status=stale`, новый `asserted`, trust обоих 0.5, новых `trust_change` нет.
  3. `materialize` через `apply_parse(..., owner_id=owner, service=edge_service)`:
     - validator-конфликт (существующее system PART_OF на другой объект) → `conflicting_edges=1`, созданное ребро `validation=conflict`, trust 0.25, weight 0.15, у существующего trust нет; ровно один `trust_change(reason="validation_conflict")` с `source ∈ {trust_manager:validation_conflict, materialize:validator}`;
     - `negate` («трава не синяя») → статус `negated`, weight `Edge.MIN_WEIGHT=0.05`, trust 0.5→0.25, `trust_change(reason="negated", source="materialize:negate")`;
     - `retract` («я не преподаватель», `retraction=True`) → статус `retracted`, weight 0.05, trust 0.25, `trust_change(reason="retracted", source="materialize:retract")`;
     - легаси `owner_id=None, service=None` → рёбер с trust нет, `trust_sources == {}`, `trust_change` нет.
  4. `Verifier`: `verify_facts("Трава — не растение. Трава — это камень.", allowed)` → вердикты `['contradicted','unsupported']`; trust ребра 0.5 не изменился, `trust_sources` равны, число событий то же; в `verifier.py` нет `trust_manager`, `metadata["trust"]`, `trust_sources`.
  5. `answer_trace`/0.6: наличие contradicted/unsupported в результате проверки не понижает trust; `close_session`/purge 0.6 и 0.7 не менялись (диффы `griga/tracing/*`, `griga/session/*`, `griga/reflection/*` отсутствуют; тесты 48/74 зелёные).
  6. `griga/reflection/*`, `episode.py` без изменений (`git diff --name-only`).
- **Ожидаемый результат:** trust понижается только через TrustManager; `conflict_slot`/повтор/легаси/Verifier/answer_trace trust не штрафуют; вес M51 и статусы как в 0.7/0.2.
- **Факт:** `python tests/test_0_8_reporters.py` в составе 59 passed; независимый прогон `dasha_08_scen_b.py` — все 23 проверки `ok=true`: ops `conflict_triple=2`, validation=conflict, trust 0.25/0.25, weight 0.475 vs trust 0.25, trust_change count 1 reason/source совпали, повтор без удвоения; `conflict_slot` ops=2, stale/asserted, trust 0.5/0.5, delta=0; materialize validator trust 0.25 weight 0.15, source `trust_manager:validation_conflict`; negate/retract weight 0.05 trust 0.25, события materialize:negate/retract; legacy edges=1 trust_sources=0 trust_change=0; verifier verdicts contradicted/unsupported, trust 0.5, sources_equal=True, events_delta=0, в verifier.py токенов trust нет.
- **Вывод:** **PASS**. Ограничение: `conflict_slot` trust не штрафует (вытеснение слота — не конфликт истинности); `answer_trace`/Verifier на trust в 0.8 не влияют (Phase 2); `restore_edge` trust не восстанавливает.

---

## ТС-05. Повышение при независимом подтверждении: разные `owner_id`, не сессии/повтор/зеркала

- **Цель:** trust растёт только по новым валидным `owner_id`; `min_distinct_owners=2` — жёсткий минимум; сессии/повторы/`assertion_count`/NULL/зеркала не добавляют владельцев; ручной `promote` — исключение.
- **Предусловия:** `MemoryStorage`, временные UUID.
- **Шаги:**
  1. Ребро-карантин `origin=user` с 1 владельцем и `consent=True`: trust 0.5, `distinct_owners=1`, в `graph_events` нет `promote`.
  2. Тот же `owner_id` в другой сессии (`KnowledgeGraph(..., session_id="s2")` + `EdgeService(...)`), повторное утверждение/`assertion_count` → `distinct_owners` остаётся 1, trust 0.5, `promote` нет.
  3. Второй UUID через `on_confirmation` → `distinct_owners=2`, trust 1.0, `user:<new>=0.75`, `confirmation_count=1`; третий UUID → trust ≤1.0, `distinct_owners=3`, источник меняется (`user:third=0.75`, `origin:user=0.875`).
  4. NULL `owner_id` в `graph_events action="assert"` не считается владельцем: `distinct_owners=1`, trust 0.5.
  5. Зеркало: `ensure_mirror(canonical, scope=session, owner_id=owner)` → `mirror.is_mirror`; `trust_of(mirror)==0.5`; `on_confirmation(mirror, other)` → `None`; trust канона 0.5, `distinct_owners=1`, `user:<other>=0.5`.
  6. `min_distinct_owners=2`: при 1 владельце и высоком агрегате источника (`user:<owner> = 0.95`) авто-промоушена нет; при `Config(trust=TrustPolicy(min_distinct_owners=3))` 2 владельца не промоутятся; ручной `promote` контрибьютором при 1 владельце разрешён (origin promoted, trust 0.8).
  7. Повторный `on_confirmation` тем же владельцем — `None`, без новых событий.
- **Ожидаемый результат:** все условия независимости и жёсткий минимум выполнены; ручной promote разрешён; счётчики/источники меняются по формулам.
- **Факт:** `dasha_08_scen_c.py` — все 11 проверок ТС-05 `ok=true`: `1 owner trust 0.5 distinct 1 quarantine`; same owner other session distinct 1 trust 0.5 contributors 1 assertion_count 2; repeat `None`; 2nd owner before 0.5 after 1.0 distinct 2; source 0.75 count 1; 3rd owner distinct 3 trust 1.0 third_src 0.75 origin_src 0.875; NULL owner distinct 1 trust 0.5; mirror True confirm None canon 0.5 distinct 1 other_src 0.5; 1 owner high source 0.95 scope quarantine trust 0.5; min_distinct_owners=3 scope quarantine trust 1.0; manual promote origin promoted trust 0.8.
- **Вывод:** **PASS**. Ограничение: `assertion_count` без нового UUID владельца не учитывается; источник-агрегат в 0.8 не гейт промоушена.

---

## ТС-06. Промоушен: 3 именованных теста + политика, согласие, `auto_promote`/`system_sources`, ручной 0.2

- **Цель:** промоушен по `trust>=0.7` + `min_distinct_owners` + нет конфликта/ретракции + согласие; 3 именованных теста дополнений DoD; `auto_promote`/`require_manual_confirm`/`system_sources`; system вне; ручной promote/unpromote 0.2 и аудит сохранены.
- **Предусловия:** `MemoryStorage`, временные UUID; рабочая БД не используется.
- **Шаги:**
  1. Именованные тесты (точные имена): `pytest tests/test_0_8_promotion.py -k "test_0_8_untrusted_source_not_in_general or test_0_8_trusted_source_promoted_to_global or test_0_8_new_user_starts_trust_05_and_changes" -q -o addopts=` → 3 `passed`.
  2. Недоверенный: `test_0_8_untrusted_source_not_in_general` — подкейсы 1 владелец (trust 0.5<0.7, distinct 1<2), низкий trust при 2 владельцах (`distinct_owner_weight=0.2` → 0.4), активный конфликт (`trust_penalty`, trust 0.5) — во всех ребро остаётся `quarantine`, `origin=user`, события `promote` нет.
  3. Доверенный: `test_0_8_trusted_source_promoted_to_global` — 2 владельца, trust 1.0, нет конфликта, `consent=True` → `scope=global`, `origin=promoted`, `metadata["trust"]==0.8`, `promoted_from="quarantine"`, личные ключи (`source`, `session_id`, `contributors`) удалены, `anonymized=True`, есть `promote` (`after.trust=0.8`, `consent=True`, `consent_source="metadata"`) и `trust_change` (`before 1.0 → after 0.8`).
  4. Новый пользователь: `test_0_8_new_user_starts_trust_05_and_changes` — см. ТС-02.
  5. Дополнительные гейты: `auto_promote=false` и `require_manual_confirm=true` — авто нет, ручной promote работает (trust 0.8); `min_distinct_owners=3` с 2 владельцами — не промоутится; `consent=False` — авто нет, ручной без `admin` `ValueError("consent denied")`, с `admin=True` промоутится (trust 0.8); `consent` отсутствует + 2 contributors — авто срабатывает (`consent_source="contributors"`), совместимость 0.2.
  6. Системные: `origin=system`/`metadata={"seed":"self_model"}` в quarantine — trust 1.0, `_maybe_auto_promote` не меняет (нет `promote`/`trust_penalty`), `promote`/`unpromote` → `ValueError("system edge cannot be promoted"/"...unpromoted")`; `config.toml [promotion]` = `auto_promote=true, require_manual_confirm=false, system_sources=["self_model","azbuka","synonyms","seed"]` без изменений.
  7. Ручной 0.2: не-контрибьютор `promote` → `PermissionError`; контрибьютор `promote` → `global/promoted/trust 0.8/promoted_from=quarantine/promoted_by=<owner>`, анонимизация (`source`, `session_id`, `contributors` удалены), событие `promote` с `owner_id/scope=global/source=cli:promote/after.trust=0.8`; `unpromote` → `quarantine/legacy/trust 0.5`, события `unpromote` и `trust_change(reason=unpromote)`, повторный `unpromote` → `ValueError("only promoted global edge can be unpromoted")`; сырой личный текст в `trust_change/promote/unpromote` событиях отсутствует.
  8. `_maybe_auto_promote` при конфликте пишет `trust_penalty` и не промоутит (проверено в ТС-03); тесты 0.2 (включая `test_auto_promotion_requires_two_distinct_owners`, `test_config_policy_controls_promotion`, `test_acl_08/10/11`) зелёные.
- **Ожидаемый результат:** три именованных теста с точными именами `passed`; все гейты и ручной 0.2 работают; системные вне промоушена; аудит корректен.
- **Факт:** именованные `3 passed, 6 deselected in 0.10s`; `tests/test_0_8_promotion.py` — 9 passed в составе 59; `dasha_08_scen_c.py` — все проверки ТС-06 `ok=true`: gates `no_auto=True manual_origin=promoted trust=0.8` (оба); consent denied/admin bypass; consent absent+2 → global/promoted/0.8 consent_source=contributors; system trust 1.0 quarantine actions `['create','create']`, ошибки system; config значения совпали; non-contributor `promoter is not a contributor of this edge`; manual promote/unpromote и анонимизация; repeat unpromote ValueError; raw marker в trust-аудите `False`.
- **Вывод:** **PASS**. Ограничение: `consent` отсутствует + утверждения ≥2 владельцев трактуется как согласие (совместимость 0.2); строгий `consent=True` — Phase 2/миграция.

---

## ТС-07. Миграция по origin: backup + dry-run + apply + check, идемпотентность, только разрешённые изменения

- **Цель:** существующие рёбра получают trust по origin; миграция с бэкапом/dry-run/check; не ломает 0.2/0.7/рабочую БД/подграфы.
- **Предусловия:** рабочая PostgreSQL уже мигрирована Антоном (`20-anton-report.md`); Даша `--apply` повторно не запускает; бэкап в `%TEMP%\griga\backup-0.8\`.
- **Шаги:**
  1. Проверить `scripts/migrate_0_8.py`: режимы `--backup`, `--dry-run` (по умолчанию), `--apply`, `--check`, `--backup-file`; отказ `--apply` без бэкапа (rc=2) — unit-тест `test_apply_requires_backup_returns_2` (mock-подключение) и код `main` (проверка до записи, строки 702–708); на рабочей БД `--apply` не запускался.
  2. Проверить backup-манифест `%TEMP%\griga\backup-0.8\manifest.json`: путь/размер/sha256/format/totals/dasha/user_profile; файл не пуст; sha256 файла = манифесту; в git бэкапа нет; таблицы бэкапа (7 без `trust_sources`, созданной при apply).
  3. `--dry-run`: только SELECT (скрипт использует `SELECT`; read-only); зафиксировать `totals`, `planned` (`edges_by_origin`, `edges_missing_trust`, `edges_with_existing_trust`, `edges_to_set_trust`, `trust_sources_to_create`), `tables_count`, `trust_sources_count`, `dasha`, `user_profile`, `warnings`; без ПДн.
  4. Сверить фактические значения после apply (выполнен Антоном) с бэкапом, не меняя БД: все 1094 ребра имеют trust в [0,1] и равный `initial_<trust_origin>` (system 1.0 ×120, legacy 0.5 ×971, user 0.5 ×3; inferred-флаг → 0.5); `trust_sources` = 5 origin-строк + `user:<uuid>` для 3 пользователей, все 0.5/значения initial, счётчики 0/0; `weight/status/scope/origin` и metadata без trust не изменились; `graph_events` не вырос; `nodes/edges/sessions/user_quotas/resource_pool/answer_trace` не изменились.
  5. `scripts/migrate_0_8.py --check` → `ok: true`, `violations: []`, `CHECK OK`, rc=0; `scripts/migrate_0_2.py --check` → `CHECK OK`, `violations: []`, `dasha: 18/6`, rc=0.
  6. Идемпотентность: повторный `--dry-run` показывает `edges_to_set_trust=0`, `trust_sources_to_create=0`; повторный apply на рабочей БД не запускался (задокументировано); чистые тесты `_plan_edges_0_8`/`_plan_sources` идемпотентны; `migrate_0_2.py` не изменён (`git diff --name-only`).
  7. `pytest tests/test_0_8_migration.py -q -o addopts=` → 7 passed (значения по origin включая `metadata["inferred"]`, невалидный/json metadata, `_plan_sources` 5 origin + users без ПДн, идемпотентность, обязательность backup rc=2, публичный отчёт без приватных ключей).
- **Ожидаемый результат:** `--check` ok; dry-run идемпотентен и только SELECT; бэкап целостен; изменения только `edges.metadata.trust` и `trust_sources`; 8 таблиц; 0.2/0.7 не сломаны.
- **Факт:** манифест: `format=json_tables`, `created_at=2027-01-01T19:17:54.883047+00:00`, файл `0.8-20270101T191754Z.json`, `3175388` байт, sha256 `0008e50a0c8552fd6fa7833d403bebfe7e0bc8e6ee1ec7e06536e7e7d7689373` — совпал с файлом и отчётом Антона; `--dry-run`: `users=3, nodes=1002, edges=1094, graph_events=2960, sessions=1, user_quotas=1, resource_pool=1, answer_trace=3`; `edges_by_origin {system:120,user:3,legacy:971,promoted:0,inferred:0}`, `edges_missing_trust=0`, `edges_with_existing_trust=1094`, `edges_to_set_trust=0`, `trust_sources_to_create=0`, `tables_count=8`, `trust_sources_count=8`, `dasha 18/6`, `user_profile 203/258`, `warnings=[]`; `--check` `ok=true`, `violations=[]`; `migrate_0_2 --check` OK; сверка с бэкапом: edges 1094/1094 `same_id_set=true`, `changed_outside_trust=0`, `trust_present_before=1`, `trust_missing_before=1093`; nodes 1002/1002 `changed=0`; graph_events 2960/2960 `same_ids=true`, max_id 2982, `actions_equal=true`; users/sessions/user_quotas/resource_pool `equal=true`; 7 test_0_8_migration passed.
- **Вывод:** **PASS**. Ограничение: `--apply` выполнял Антон до приёмки; Дашей повторно не запускался (только `--check`/`--dry-run` и read-only сверка); повторный apply после живых изменений 0.8 не рекомендуется (сбросит живые значения).

---

## ТС-08. Тесты, статический анализ, конфиг, миграция 0.2

- **Цель:** новые тесты 0.8 на месте и зелёные; полный прогон `1407 + новые passed, 0 failed, 0 skipped`; 0.2/0.7/0.6 не сломаны; статика/конфиг/схема.
- **Предусловия:** `.venv` Python 3.10.11; запуск из корня репозитория.
- **Шаги:**
  1. Проверить наличие `tests/test_0_8_trust_config.py`, `test_0_8_trust_manager.py`, `test_0_8_promotion.py`, `test_0_8_migration.py`, `test_0_8_reporters.py`; запустить их: `pytest tests/test_0_8_trust_config.py tests/test_0_8_trust_manager.py tests/test_0_8_promotion.py tests/test_0_8_migration.py tests/test_0_8_reporters.py -q -o addopts=`.
  2. Полный прогон: `pytest -q -o addopts=`; отдельно 0.2 (`$f=(Get-ChildItem tests\test_0_2_*.py).FullName; pytest $f -q -o addopts=`), 0.7, 0.6.
  3. `pytest -q -o addopts= -m pg`.
  4. Конфиг: `[trust]` содержит `trust_threshold=0.7, min_distinct_owners=2, distinct_owner_weight=0.5, conflict_penalty=0.5, initial_system=1.0, initial_user=0.5, initial_legacy=0.5, initial_promoted=0.8, initial_inferred=0.5`; `[promotion]` без изменений; старый конфиг без `initial_*` → дефолты; валидация `initial_*` `[0,1]` и `min_distinct_owners>=2` — тестами `test_0_8_trust_config.py`.
  5. `pyflakes griga scripts` — ровно 4 известных предупреждения, новых нет.
  6. `scripts/migrate_0_2.py --check`; `scripts/migrate_0_8.py --check`; все `--check` 0.1 (`capture_regression_baseline.py --check`, `collect_dead_code.py --check`, `map_llm_traces.py --check`, `triage_debt.py --check`).
  7. Статические/граничные тесты: `test_0_5_no_llm.py` (3 строки whitelist, 0 вне), `test_0_5_russian_only.py`, `test_0_5_construction_nodes.py` (175/36), `test_0_3_no_direct.py` (allowlist не расширен; в `trust.py` нет прямых часов), `test_0_4_logs.py`, `test_0_5_logs_plan.py`, `test_0_4_scope_origin.py`; grep LLM-токенов.
  8. `griga/storage/schema.sql`: `git diff --numstat` — только добавление `CREATE TABLE IF NOT EXISTS trust_sources`; всего 8 `CREATE TABLE IF NOT EXISTS`; `init_schema` идемпотентна (pg-тесты/миграция).
- **Ожидаемый результат:** 1466 passed / 0 failed / 0 skipped; 59 новых; 51/74/48; `[pg]` 7 passed; конфиг и валидация; 4 известных pyflakes; `--check` OK; 46 статических passed; LLM 3/0; схема 8 таблиц.
- **Факт:** 0.8 — `59 passed, 12 warnings in 3.23s`; полный — `1466 passed, 11892 warnings in 113.75s` (0 failed, 0 skipped); 0.2 — `51 passed`; 0.7 — `74 passed`; 0.6 — `48 passed`; `[pg]` — `7 passed, 1459 deselected in 1.70s`; 7 статических/граничных файлов — `46 passed`; pyflakes — 4 строки (`forgetting.py:14`, `constructions.py:13`, `generator.py:39`, `scripts/demo_validation.py:14`); `migrate_0_2 --check` `CHECK OK` (`ok:true`, `violations:[]`, `dasha 18/6`); `migrate_0_8 --check` `CHECK OK` (8 таблиц, `edges_missing_trust=0`, `trust_sources_count=8`); 0.1 `--check`: baseline OK, dead_code `items=90 candidates=27 json_sha256=61af5bc2…`, map_llm_traces `csv_rows=1661 md_rows=1661 sha256=713d7956…`, triage_debt `rows=130 sha256=688285b2…`; LLM-скан: `whitelisted_lines=3 outside_whitelist=0 files_scanned=268`; схема `+15/-0`, таблиц 8.
- **Вывод:** **PASS**.

---

## ТС-09. Регрессия 25 и baseline (не перезаписывать)

- **Цель:** легаси/регрессия 25 не хуже baseline; trust не влияет на легаси-ответы; baseline-файлы не перезаписаны.
- **Шаги:**
  1. `pytest tests/test_0_5_realizer_regression.py tests/test_m45_dialog_regression.py -q -o addopts=` → `12 passed`; проверить, что легаси (`owner_id=None`, `service=None`) не пишет trust/`trust_change`/новые узлы/события (сценарий ТС-04 + тесты).
  2. `bug-reports\phase0-01\tools\capture_regression_baseline.py --check` → `CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a9…`.
  3. SHA-256 baseline-файлов до/после: `14-regression-baseline.json`, `14-regression-baseline.md`, `bug-reports/phase0-05/30-regression-realizer.json`; сверить с эталонами.
- **Ожидаемый результат:** 12 passed, 25/25 baseline hash совпал, SHA-256 файлов не изменились, легаси без trust-следов.
- **Факт:** `12 passed, 84 warnings in 5.56s`; `capture_regression_baseline.py --check`: `CHECK OK: total=25 allowed=25 failed=0 json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f` (rc=0); SHA-256: `2A0E43EA6E83E2BBE6F49B943AFB49CC2A94766A4CB379CC50425932B7A31139` (`14-regression-baseline.json`), `AAE9B2BCA2601E984C69D444AD10AE305207469779F3C43AEEC7C56256DB0EF9` (`14-regression-baseline.md`), `AB63E05901437BA714EA7E53C6AA558B9C6E9C1C1340088427FC4A103F735D39` (`30-regression-realizer.json`) — совпали с эталоном; легаси `service=None` — `edges=1, trust_sources=0, trust_change=0`, trust отсутствует.
- **Вывод:** **PASS**.

---

## ТС-10. Рабочая БД: Даша 18/6, «Пользователь» 203/258 с оговоркой, pre-existing сессия `d9bc30c6…` не тронута

- **Цель:** миграция/тесты 0.8 не меняют подграфы и pre-existing сессию; эталонные значения и оговорка зафиксированы.
- **Предусловия:** только read-only SELECT (подключение `GRIGA_DATABASE_URL` через `load_dotenv` приложения; соединение `readonly=True`); временные пользователи в PostgreSQL не создаются.
- **Шаги:**
  1. Снять SQL-снимок рабочей БД до/после проверок Даши (скрипт `%TEMP%\gigatool\dasha_08_sql_check.py`, только SELECT): 8 таблиц; totals; профили; слои узлов/рёбер; trust рёбер и `trust_sources`; `graph_events`; сессия; квоты; пул; `answer_trace`; NULL scope/origin; construction nodes; 0.7-схемы.
  2. Проверить Дашу (`d4b6fc2d-940e-4c40-8d75-3eeb7717d608`): 18/6; слои; trust рёбер; 0.7-схемы/answer_trace; USER-узел без trust.
  3. Проверить «пользователя» (`a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1`): 203/258; слои рёбер; слои узлов; trust; `answer_trace=3`; сессию `d9bc30c63080479cac86887c267fddfa` (status, started_at, last_activity_at); `sessions=1`, `user_quotas=1`, пул 1/16; 10 событий 2973–2982.
  4. Проверить три профиля (5/4, 203/258, 18/6), `temp_users=0`, NULL 0/0, `construction_nodes=0` у профилей, 8 таблиц, `trust_sources` 8 (5 origin + 3 user), `edges_missing_trust=0`, `trust_change=0` в `graph_events`, totals `nodes=1002, edges=1094, graph_events=2960`.
  5. Сравнить текущую БД с backup-JSON: ids/поля/metadata без trust/таблицы сессий/квот/пула/users/events.
  6. Сравнить ключевые поля снимка до (после прогона pytest/pg) и после всех сценариев Даши.
- **Ожидаемый результат:** эталоны совпадают; сессия и подграфы не изменены; изменения относительно бэкапа только `edges.metadata.trust`; снимок до/после совпадает; `temp_users=0`.
- **Факт:** totals: `users=3, nodes=1002, edges=1094, graph_events=2960, sessions=1, user_quotas=1, resource_pool=1, trust_sources=8, answer_trace=3`; профили: `9ed291b6… 5/4`, `a4a19732… 203/258`, `d4b6fc2d… 18/6`; Даша: узлы `user/legacy 18`, рёбра `session/user 1, user/legacy 4, user/user 1`, trust 0.5 ×6 (legacy 4, user 2), `nodes_with_trust_key=0`, `user_nodes_with_trust=0`, `construction_nodes=0`, `answer_trace=0`, 0.7-схем нет, `user:d4b6fc2d…=0.5`; «пользователь»: узлы `global/system 1, user/legacy 199, user/inferred 3` (203 = 200 базовых + 3 answer_trace-узла pre-existing сессии), рёбра `global/legacy 15, global/system 10, self/legacy 7, session/legacy 1, user/legacy 225`, trust `legacy=0.5 ×248, system=1.0 ×10`, `nodes_with_trust_key=0`, `construction_nodes=0`, `answer_trace=3`, `user:a4a19732…=0.5`; сессия `d9bc30c6…` `status=open`, `started_at=2026-12-31T21:54:32.429196+03:00`, `last_activity_at=2026-12-31T21:55:29.224043+03:00`; квота `slots 1/4`, пул `1/16` (slots_limit 16, used 1; disk 4096/0.0); события: total 2960, min 1, max 2982, `trust_change=0`, `promote=0`, `unpromote=0`, `trust_penalty=0`, range 2973–2982 — 10 (min 2973, max 2982); NULL 0/0; `trust_sources` 8: origin 1.0/0.5/0.5/0.8/0.5, user×3 0.5, счётчики 0/0, `unknown_keys=[]`, `missing_user_keys=[]`, `temp_user_keys=0`; edges trust missing 0/invalid 0/mismatch 0; сверка с бэкапом: changed_outside_trust 0, nodes changed 0, events same_ids/actions, users/sessions/quotas/pool equal=true; финальный core_sha256 `d729ca388a3cc38ffd0a292936767d098ac89d35d86c49b047bdf5296c485f69`; ключевые поля снимка до/после совпали.
- **Вывод:** **PASS** (с обязательной оговоркой о 203/258).

---

## ТС-11. `MemoryStorage`/временные пользователи; `[pg]`/skip

- **Цель:** новые тесты/сценарии изолированы; рабочая PostgreSQL не засоряется; `[pg]`-правила соблюдены.
- **Шаги:**
  1. Grep по `tests/test_0_8_*.py` на `PostgresStorage|psycopg|GRIGA_DATABASE_URL|GRIGA_TEST`: убедиться, что нет реальных подключений к БД; новые сценарии — только `MemoryStorage` + `uuid4()`.
  2. Проверить env-имена БД без вывода паролей: `GRIGA_TEST_DATABASE_URL` host/dbname vs `GRIGA_DATABASE_URL` host/dbname.
  3. `pytest -q -o addopts= -m pg` — убедиться в `7 passed` (не skip), новые pg-тесты 0.8 отсутствуют.
  4. Read-only SQL: `temp_users=0`, `trust_sources` без временных `user:<uuid>`, `sessions`/`user_quotas`/`resource_pool`/`answer_trace` не изменились; снимок до/после совпал.
- **Ожидаемый результат:** изоляция подтверждена; `[pg]` 7 passed; временных пользователей/ключей в рабочей БД нет.
- **Факт:** grep: единственное совпадение — `tests/test_0_8_migration.py:152` (monkeypatch `GRIGA_DATABASE_URL` на строку `postgresql://user:pass@host/db` + `DummyConn`, без подключения); env: `GRIGA_TEST_DATABASE_URL → 127.0.0.1/griga_v01_test`, `GRIGA_DATABASE_URL → 127.0.0.1/griga_v01`; `[pg]` — `7 passed, 1459 deselected in 1.70s` (0 skipped); SQL: `users=3` (три профиля), `temp_user_keys=0`, `temp_users=0`, снимок до/после совпал; рабочая БД изменялась только миграцией Антона (зафиксировано).
- **Вывод:** **PASS**. Ограничение: новых `[pg]`-тестов 0.8 не добавлялось (по контракту не обязательны; сохранены 7 существующих passed).

---

## ТС-12. Отчётность и ограничения (Антон/Даша)

- **Цель:** документация блока полна и честна; ограничения не спрятаны.
- **Шаги:**
  1. Прочитать `20-anton-report.md`: проверить разделы (изменённые/новые файлы, API/формулы, список тестов и числа, backup-манифест, dry-run/apply/check счётчики, Даша 18/6, пользователь 203/258 с оговоркой, 8 таблиц, `graph_events_total`, `migrate_0_2 --check`, git-статус, ограничения); grep на ПДн/сырые фразы/пароли/DSN с паролем.
  2. Создать `21-dasha-scenarios.md` и `22-dasha-report.md` по каждому ТС (цель/шаги/ожидание/факт/доказательство/вывод/ограничения); проверить отсутствие сырых личных текстов/ПДн.
  3. Сверить ограничения 0.8 (§6) с `12-adr-input.md`/`13-dasha-requirements.md`.
  4. Проверить состав документов `bug-reports/phase0-08/`: `00/01/10/11/12/13` не перезаписаны; `20` на месте; `21/22` созданы; `99-final-report.md` — за архитектором.
- **Ожидаемый результат:** 20 заполнен и без ПДн; 21/22 заполнены; ограничения зафиксированы; входные документы не перезаписаны.
- **Факт:** `20-anton-report.md` (20097 байт) прочитан полностью, разделы заполнены, grep `postgresql://|password|PGPASSWORD|секрет|длинные base64` — 0 совпадений; `21`/`22` созданы; ограничения перечислены в §6 отчёта 22; размеры/mtime `00/01/10/11/12/13` не изменились (`16051/6078/99202/63563/41517/41048`, 01.01.2027 21:41–21:56).
- **Вывод:** **PASS**.

---

## ТС-13. Синхронизация 0.6/0.7/0.2 и границы (не делать Phase 2/0.9)

- **Цель:** 0.8 не задевает 0.6/0.7/0.2 и не выполняет запрещённое.
- **Шаги:**
  1. `git diff --name-only` и `git status --porcelain`: сверить изменённые/новые файлы с картой §12 контракта; убедиться, что `griga/reflection/*`, `episode.py`, `tracing/*`, `speech/verifier.py`, `session/*`, `environment/*`, `graph.py`/`edge.py`/`layers.py`, `cli.py`, `scripts/migrate_0_2.py` без изменений.
  2. Прогнать 0.6 (48), 0.7 (74), 0.2 (51); проверить `[tracing]`/`retention_days=7`/purge/каскад (в 0.6-тестах), `close_session` порядок (session/* без диффа, 0.7-тесты), `answer_trace` на trust не влияет (ТС-04).
  3. Проверить границы: отсутствие Phase 2 (полная trust-модель/восстановление/скептичность/гормоны/воспитание), Phase 1/3/4, 0.9/DEBT-015/`delete_user`/D-05/свипа retention/живых доков/en/zh/генеративной модели; `weight`/ACL/карантин 0.2 не изменены; `main`/тег/baseline/17 удалённых/личный txt/`.env` не тронуты; ADR 0.2–0.8 не писались Дашей (за пользователем).
- **Ожидаемый результат:** изменены только файлы карты §12; 0.6/0.7/0.2 зелёные; запрещённых изменений нет.
- **Факт:** `git diff --name-only` (кроме 17 удалённых `bug-reports/*.md`): `config.toml`, `griga/config.py`, `griga/graph/edge_service.py`, `griga/learning/reflection.py`, `griga/perception/materialize.py`, `griga/storage/memory.py`, `griga/storage/postgres.py`, `griga/storage/schema.sql`; новые untracked: `griga/graph/trust.py`, `scripts/migrate_0_8.py`, 5 `tests/test_0_8_*.py` — соответствует карте §12; перечисленные запрещённые к правке файлы отсутствуют в диффе; 0.6 `48 passed`, 0.7 `74 passed`, 0.2 `51 passed`; `answer_trace`/Verifier trust не меняют (ТС-04: verdicts contradicted/unsupported, trust 0.5, sources_equal=True, events_delta=0); `griga/reflection/*` без диффа; `main`/тег/17 удалённых/личный txt не тронуты (§4.8); «скептич/skeptic» — 0; Phase 2/0.9-кода нет.
- **Вывод:** **PASS**.

---

## ТС-14. Git-гигиена и артефакты 0.8

- **Шаги:**
  1. Проверить `git rev-parse HEAD`, `origin/foundation`, `main`, `origin/main`, `v0.10.1`; `git diff --cached --name-only` пуст; `git status --porcelain` — 17 удалённых только ` D`, не `D ` в индексе; личный untracked txt в `docs/` не в индексе; `.env` не читался/не изменялся; `logs/` и `*.jsonl` в `.gitignore`; baseline-файлы SHA-256 совпадают; `git diff --name-only` по коду/тестам/конфигу/`docs/` — только файлы 0.8 Антона, Дашей ничего не правилось; `00/01/10/11/12/13` не перезаписывались; `20-anton-report.md` без ПДн/DSN; backup-файлы только в `%TEMP%\griga\backup-0.8\`, не в git; коммитов/пуша/стейджа нет.
  2. После создания 21/22: `git status --porcelain` — новые только `?? bug-reports/phase0-08/21-dasha-scenarios.md` и `?? bug-reports/phase0-08/22-dasha-report.md`; staged пуст.
- **Ожидаемый результат:** гигиена соблюдена; артефакты на месте; коммиты/стейдж отсутствуют.
- **Факт:** HEAD `146a859fdd536f04ec2ffb9ec1bff1da295551f0` = `origin/foundation`; `main` = `origin/main` = `985463ae54930f37b4c214bc2c44ab7726e57c85`; `v0.10.1` = `518569cc948eecb2db712810f4904e64ea9c5aee`; ветка `foundation`; staged `[]`; 17 удалённых — ` D` (0 в индексе); личный txt `docs/то что должно получиться в итоге.txt` — untracked, не в индексе; `.gitignore`: `logs/` (строка 42), `*.jsonl` (39); `BACKUP_IN_GIT=0`; baseline-хэши совпали; в `bug-reports/phase0-08/` присутствуют `00,01,02,03,10,11,12,13,20` + созданные `21,22`; `99-final-report.md` — будет создан архитектором.
- **Вывод:** **PASS**. Ограничение: `99-final-report.md` в зону Даши не входит; коммит 0.8 — только по команде лида.

