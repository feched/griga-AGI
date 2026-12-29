# 0.2 — Требования к сценариям Даши (ТС-01…ТС-10)

Источник: Стёпа, архитектор. Даша оформляет формальные тест-кейсы в `bug-reports/phase0-02/21-dasha-scenarios.md` и фактические результаты в `bug-reports/phase0-02/22-dasha-report.md` (см. `03-brief-dasha.md`). Этот файл — что именно должно быть проверено, на каких данных, с какими ожиданиями и доказательствами.

**Правила приёмки (общие):**
- Профиль «Даша» (`id = d4b6fc2d-940e-4c40-8d75-3eeb7717d608`, 14 узлов, 4 ребра) **не засоряется** тестовыми фактами; сценарии изоляции/промоушена/карантина выполняются на **временных пользователях и временных хранилищах** (`MemoryStorage` и/или отдельные временные пользователи в Postgres с последующей проверкой, что подграф «Даша» = 14/4).
- Запуск: PowerShell `-Encoding utf8`, `.\.venv\Scripts\python.exe`, из корня `H:\GRISHA\griga-v01`; ветка `foundation`; `main`/`origin/main` не трогаются; `.env` не читается/не цитируется; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не трогаются.
- В `21-dasha-scenarios.md` на каждый ТС: цель, предусловия, данные, шаги, ожидаемый результат, способ доказательства (команда + вывод/файл/скрин текста), критерий PASS/FAIL. В `22-dasha-report.md`: таблица `ТС | PASS/FAIL | факт | доказательство`, ссылки на артефакты `phase0-02`, найденные дефекты с шагами воспроизведения (Антону, самой не чинить).
- «Зелёный» ТС: ожидания выполнены полностью, доказательство воспроизводимо; частичное выполнение = FAIL с указанием, что именно не проверено (не «условный PASS»).

---

## ТС-01. Self-слой

**Проверить:**
1. self-core (узел «Гриша» `NodeType.SELF` + seed-рёбра `seed="self_model"`: `is_a сущность`, `is_a ии-собеседник`, `has_property` разговорчивый/дружелюбный/русскоязычный, `can` запоминать факты/отвечать по графу/искать причины, `cannot` писать код/ходить) — `scope='global'`, `origin='system'`, видны в обычной пользовательской сессии (`include_self=False`).
2. Динамические self-рёбра (не `seed="self_model"`, касающиеся узла `NodeType.SELF`) — `scope='self'`; в обычном срезе не видны; видны только при `include_self=True`/в self-пути.
3. В обычной пользовательской сессии вопросы о себе (`answer_self`, `tell_about_self`, ADR-043) работают — используют self-core (например, «что ты умеешь?» отвечает по `CAN`/`CANNOT` без `include_self=True`).
4. DEBT-257 закрыт по сути: self-факты не смешаны с general (сам self-узел не выводится как мир; `seed="self_model"` не участвует в активации).
5. (DEBT-259, если реализовано Антоном) `answer_self` перечисляет все `CAN`/`CANNOT`, а не только первые.

**Доказательство:** SQL/память: список self-рёбер с `scope`,`origin`,`metadata.seed`; вывод `pytest tests/test_0_2_self_path.py`; диалог с временным пользователем (2–3 реплики self-вопроса), ответы без утечки self как world-факта.

---

## ТС-02. Канон + зеркало

**Проверить:**
1. Канон ребра создаётся в слое владельца субъекта: `source.owner_id` задан → `scope='user'`/владелец субъекта; глобальный субъект → `scope='global'`.
2. `mirror_of` ставит **только** `EdgeService` (`ensure_mirror`/`sync_batch`/`promote`): вручную через `KnowledgeGraph.add_edge` поле не появляется; зеркало имеет `metadata["mirror_of"] = str(canonical.id)`, свой `id`, тот же триплет, целевой слой.
3. `sync_batch` идемпотентен: повторный вызов не создаёт дублей; при искусственной ошибке на элементе возвращает `failed` и повторяет безопасно (транзакций нет — DEBT-101).
4. Hebb/Reflection/ретракция/negate/restore идут через `EdgeService` (проверить, что вызовы `graph.update_edge_weight`/`add_edge` из `learning/` и `materialize.py` заменены/обёрнуты; в `graph_events` записи есть).
5. Рефлексия и дедупликация не считают зеркало отдельным фактом: число канонических фактов не меняется, дубль не создаётся, trust от зеркала не растёт.

**Доказательство:** вывод теста `tests/test_0_2_canon_mirror.py`; дамп созданных рёбер (id/canonical/mirror_of/scope/owner) на временном пользователе; сравнение `canonical_edge_id` до/после.

---

## ТС-03. `shared` и `origin`

**Проверить:**
1. Миграция `shared`: без происхождения → `scope='quarantine'`; с известным происхождением (`source`/`asserted_by`/`seed`/`azbuka`/`origin`) → `scope='global'`; `origin`: системный признак → `system`, иначе `legacy`.
2. `origin` проставлен у новых записей: пользовательский факт → `user`; рефлексия/вывод → `inferred`; промоушен → `promoted`; self-core/азбука/синонимы → `system`; ingest/неизвестно → `legacy`.
3. Существующие `global` без origin: `seed="self_model"`/метка `azbuka`/`source in system_sources` → `system`; остальные → `legacy`. Проверить, что факт из азбуки/синонимов без `seed` получает `system` (по метке `azbuka`/`source`).
4. Новые `SCOPE_SHARED` не пишутся: через парсер/`EdgeService`/прямой `save_edge` (в БД CHECK отвергает `[pg]`); `SCOPE_SHARED` остаётся только для чтения старых фикстур.
5. `origin='legacy'` не запускает авто-промоушен.

**Доказательство:** `11-migration-dryrun.json`/`11-migration-apply.json` (счётчики `edges_shared_to_global`, `edges_shared_to_quarantine`, `origin_system`, `origin_legacy`); запросы к БД по распределению scope/origin (без имён/фраз в отчёте); `pytest tests/test_0_2_scope_origin.py`; проверка ACL-07.

---

## ТС-04. `graph_events` и индексы

**Проверить:**
1. В `graph_events` есть колонки `owner_id UUID` (FK `ON DELETE SET NULL`) и `scope TEXT`; `log_event` их принимает и пишет; существующие записи не потеряны.
2. Миграция аддитивна (`ADD COLUMN IF NOT EXISTS`), повторный `init_schema()` безопасен; частичный backfill: заполнено только то, где owner/scope однозначны; NULL остаются и трактуются как «до миграции/неизвестно» (не владелец, не глобальный); строка с NULL не участвует в подсчёте owners/trust и не видна в выборке владельца.
3. Колонка `scope` с CHECK на `nodes` и `edges` (проверить попытку вставить недопустимое значение `[pg]` — ошибка); колонка `origin` с CHECK.
4. Композитные индексы существуют: `(owner_id, type)` на nodes, `(owner_id, scope)` на nodes/edges, `(owner_id, relation_type)` на edges; индексы `graph_events` по `owner_id`/`scope`; `ux_edges_triple` удалён, частичные уникальные по слоям есть.
5. JSONB-индекс в 0.2 не создавался (зафиксировать отсутствие как решение, не дефект).

**Доказательство:** `\d+ graph_events` / `\d+ nodes` / `\d+ edges` (или SQL по `information_schema`/`pg_indexes`) в `22-dasha-report.md`; счётчики из `11-migration-apply.json`; `pytest tests/test_0_2_migration.py` (+ `[pg]`).

---

## ТС-05. Карантин + trust + промоушен

**Проверить на временных пользователях/хранилище:**
1. Мировое утверждение из пользовательской сессии (субъект не пользователь) → `scope='quarantine'`, `owner_id=NULL`; в обычном срезе автора и других не видно; видно только через `quarantine_candidates`/CLI/`include_quarantine=True`.
2. Trust считается по различным `owner_id` (не по сессиям/повторным подтверждениям); дефолты `config.toml`: `trust_threshold=0.7`, `min_distinct_owners=2`, `distinct_owner_weight=0.5`, `conflict_penalty=0.5`. Один владелец → trust 0.5, авто-промоушен **не** срабатывает; два различных владельца → trust 1.0 ≥ 0.7, авто-промоушен срабатывает (без конфликта).
3. Системные источники (`origin='system'`) вне промоушена: `promote`/авто-промоушен для них — отказ, состояние не меняется.
4. Конфликт: активное global-ребро с тем же subject+relation и другим объектом (или negated/retracted) → trust понижается (`* conflict_penalty`), авто-промоушен не выполняется, событие `trust_penalty` (если предусмотрено).
5. Ручной CLI `promote <edge_id>`: профиль-контрибьютор → успех (`scope='global'`, `origin='promoted'`, metadata `promoted_from/promoted_by/promoted_at/session_id`), событие `graph_events action='promote'` с `owner_id`/`scope`; профиль не-контрибьютор → отказ (rc=2, понятное сообщение, без события promote).
6. `unpromote`: возвращает ребро в `quarantine` (scope), событие `action='unpromote'`; `unpromote` системного/непромоушенного — отказ.
7. Анонимизация: личное ребро (личные узлы/owner) не промоутится автоматически; ручной промоушен личного опыта — только при глобальных концах, из metadata удалены `source` (фраза), `session_id`, `asserted_by`, `user_id`, `owner_id`; `anonymized=True`; личные фразы не попали в `global`/отчёт.
8. Политика в конфиге, не в коде: изменить `[trust]`/`[promotion]` в тестовом конфиге и убедиться, что поведение меняется без правки модулей (например, `min_distinct_owners=3`).

**Доказательство:** `pytest tests/test_0_2_promotion.py`; JSON-выгрузка `graph_events` (action/owner_id/scope/source) по временному сценарию; вывод CLI `promote`/`unpromote` (rc, текст); проверка отсутствия ПДн в metadata промоушенного ребра.

---

## ТС-06. Матрица ACL (вход)

**Проверить:**
1. `bug-reports/phase0-02/12-acl-input.md` заполнен и согласован с фактическим поведением: таблица §2 (актор × слой × read/write) соответствует коду (`materialize._apply_scope`, `graph._is_edge_visible`, `spreader._edge_allowed`, `edge_service`, `verifier`).
2. Отказные тесты ACL-01…ACL-12 (`12-acl-input.md` §3) зелёные (pytest + сценарии Даши).
3. ADR по ACL пишет пользователь — в `21-dasha-scenarios.md`/`22-dasha-report.md` не подменять ADR текстом архитектора; зафиксировать, что вход готов и передан.

**Доказательство:** ссылка на `12-acl-input.md`; вывод `pytest tests/test_0_2_acl.py`; таблица соответствия «правило из 12-acl-input → тест → PASS».

---

## ТС-07. Верификатор self-путь

**Проверить:**
1. Реализован провайдер `SelfFactsProvider` (`griga/graph/self_view.py`): в обычном ходе не вызывается/не загружает self; в self-интенте отдаёт факты `scope='self'` (+ self-core).
2. `include_self=True` используется **только** в self-сессии/self-интенте; в обычной пользовательской сессии граф загружается с `include_self=False`, и вердикт верификатора не принимает claim, опирающийся на self-факт вне self-ветки.
3. `answer_self`/ADR-043 в обычной сессии работают через self-core (global/system), без смешения с миром.
4. Realizer/генератор не выводит self-узел/self-ребро как факт о мире; в self-ответе — может.
5. Память/производительность: второй полный `KnowledgeGraph` не создаётся постоянно (проверка по коду/тесту, что `SelfFactsProvider` не дублирует весь граф).

**Доказательство:** `pytest tests/test_0_2_self_path.py`; фрагменты кода/теста, подтверждающие вызов провайдера только в self-ветке; диалог: обычный вопрос vs self-вопрос с временным пользователем/памятью.

---

## ТС-08. Миграция

**Проверить:**
1. Бэкап выполнен до изменений: `manifest.json` (путь `%TEMP%\griga\backup-0.2\...`, размер, sha256, totals); файл не пуст; в git бэкапа нет.
2. `--dry-run` до apply: `11-migration-dryrun.json` с заполненными `planned`/`warnings`/`duplicates`; БД не изменена (счётчики до/после dry-run совпадают).
3. `--apply` идемпотентен: повторный запуск не меняет строки; `11-migration-apply.json` с счётчиками до=после по total (users/nodes/edges/graph_events); `--check` → `CHECK OK`.
4. Правила применены: self-model → self-core `scope='global' origin='system'`, динамические self → `scope='self'`; shared → global/quarantine; origin по seed/системным меткам → system, остальные → legacy.
5. Регрессия 25 реплик не хуже baseline `14-regression-baseline.json`: `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → 9 passed; `allowed=True` ×25; контрольные утверждения; `capture_regression_baseline.py --check` → `CHECK OK`; baseline не перегенерирован.
6. Подграф «Даша»: 14 узлов, 4 ребра — до и после; состав (типы/имена без личных фраз в отчёт) не изменился; тестовые пользователи очищены/не задели «Дашу».

**Доказательство:** `11-migration-dryrun.json`, `11-migration-apply.json`, `manifest.json` (сводка), вывод `--check`, выводы pytest/baseline, SQL-сверка «Даша» 14/4.

---

## ТС-09. Тесты на отказы (5 обязательных + дополнительные)

**Проверить:**
- **ACL-01** «A не видит B» — временный пользователь A пишет личное, срез B пуст.
- **ACL-02** «активация не тянет из `user:{other}`» — `Spreader`/`_edge_allowed` в контексте B отсекает рёбра A.
- **ACL-03** «прямая запись в general запрещена» — `ScopeViolationError` для пользовательского графа; парсер уводит мировое в `quarantine`.
- **ACL-04** «self-узел не выводится как факт о мире» — `seed=self_model` не активируется/не проходит в world-ответ; self-core доступен только в self-ответах.
- **ACL-05** «`mirror_of` не считается отдельным фактом» — канон+зеркало: 1 факт, рефлексия/trust/ответы не дублируют.
- Дополнительно: **ACL-06** карантин не виден в обычном срезе; **ACL-07** новый shared не пишется; **ACL-08** системное не промоутится/не откатывается; **ACL-09** чужая сессия не читается; **ACL-10** промоушен без права/при одном владельце/конфликте/личном ребре запрещён или анонимизирован; **ACL-12** NULL в `graph_events` не владелец.

**Доказательство:** `pytest tests/test_0_2_acl.py -v` (все PASS, в т.ч. `[pg]` если БД доступна), сопоставление ID → имя теста → PASS; при недоступности Postgres — `[pg]` помечены skip и это отражено в отчёте (не PASS по умолчанию).

---

## ТС-10. Регрессия и гигиена

**Проверить:**
1. Полный `pytest -q -o addopts=` → 0 failed; зафиксировать фактические passed/skipped (базово 1172 passed, 6 skipped + новые тесты). Если какие-то старые тесты изменены/удалены — отдельно перечислить с обоснованием.
2. 25 реплик: `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → 9 passed; `capture_regression_baseline.py --check` → `CHECK OK`.
3. `pyflakes griga` (и `scripts`, если запускалось) — без новых ошибок; допускаются только известные 3 `imported but unused` (`forgetting.py Edge`, `constructions.py lru_cache`, `generator.py GraphPattern`).
4. Все `--check` скриптов 0.1: `map_llm_traces.py --check`, `triage_debt.py --check`, `collect_dead_code.py --check`, `capture_regression_baseline.py --check` — OK.
5. Гигиена репозитория: `git status --porcelain` / `git diff --stat` — только утверждённые изменения 0.2 (плюс артефакты `bug-reports/phase0-02/`); `main` и `origin/main` = `985463a`; 17 удалённых `bug-reports/*.md` остаются удалёнными (не восстановлены/не в индексе); личный untracked txt в `docs/` не в индексе; `.env` не читался/не цитировался; БД-бэкапы не в git; коммитов/пушей Антон не делал (если делал — это блокер приёмки).
6. Отчёты: `20-anton-report.md` заполнен и содержит путь/размер/sha256 бэкапа, dry-run/apply/check, результаты проверок, план коммитов; `21-dasha-scenarios.md` и `22-dasha-report.md` заполнены.

**Доказательство:** выводы команд, `git status --porcelain`/`git diff --stat`, `git rev-parse main origin/main`, список файлов в `bug-reports/phase0-02/`.
