# 0.2 — Отчёт Антона о фиксах блокеров приёмки (D-01…D-03, item 7)

- **Дата:** 29.12.2026. **Ветка:** `foundation`, HEAD `02f5e75` (WIP-коммит). **Коммитов/пуша нет** (коммит `feat(0.2)` и пуш — лид после приёмки Даши).
- **Среда:** `H:\GRISHA\griga-v01`, `.\.venv\Scripts\python.exe`, PostgreSQL `griga_v01` (DSN через `.env`, значения не читались/не цитировались).
- **Вход:** `04-brief-anton-fixes.md`, `22-dasha-report.md` (D-01…D-05), `10-stepa-plan.md` (§4, §5 P7, DoD §8), `12-acl-input.md`.

---

## 1. D-01 (P1) — DEBT-260 минимальная часть

**Что сделано:**
- `griga/speech/generator.py::_reflection_topic` (фактическое место M21-рефлексии о диалоге; `griga/dialogue.py` собирает `recent_events`/`recent_facts`): при наличии событий в контексте факты того же диалога больше не отбрасываются. Счётчики событий и фактов учитываются вместе; тема, попавшая и в событие, и в факт одного хода, не удваивается (`max` по источникам), поэтому `reflect_topic`/`reflect_single` сохраняют прежний смысл.
- `tests/test_0_2_debt_260.py` — строгие unit-тесты:
  - `test_debt_260_reflection_keeps_same_dialogue_facts_with_events`: «я люблю кофе» ×2 + событие «я поел суп» → «Что ты думаешь о нашем разговоре?» отвечает про кофе (`reflect_topic`, «кофе» есть, «суп» нет), а не только про событие;
  - `test_debt_260_same_turn_event_and_fact_not_double_counted`: один ход «я поел суп» → `reflect_single`, тема «суп» (без двойного счёта).
- Вторая часть DEBT-260 («тон беседы не сохраняется») — вне 0.2, открытый вопрос лиду (как в плане Стёпы).

## 2. D-02 (P2) — перевод `reflection.py` и `materialize.py` на `EdgeService`

- `griga/learning/reflection.py`:
  - добавлен импорт `EdgeService` (стр. 49), в `Reflection.__init__` создаётся `self.edge_service = EdgeService(self.kg)` (стр. 123);
  - `repeat`: `self.edge_service.update_weight` (стр. 319);
  - `_mark_conflict`: `self.edge_service.update_weight` (стр. 456) и `self.edge_service.save_edge(edge)` вместо `kg.storage.save_edge` (стр. 462);
  - `reaction`: `self.edge_service.update_weight` (стр. 522);
  - `_create_inferred_edge`: `self.edge_service.add_edge(edge)` (стр. 697).
- `griga/graph/edge_service.py`: добавлен публичный `save_edge(edge)` (стр. 270–272), сохраняющий существующее ребро после правки метаданных через сервис (без обхода storage).
- `griga/perception/materialize.py`: `apply_parse(..., service=None)` (стр. 858) и `_apply_statement(..., service=None)` (стр. 428); оба `graph.add_edge` (повтор и новое ребро, строки 517–521 и 537–541) идут через `service.add_edge(..., session_id=session_id)`, если сервис передан, иначе прежний путь (легаси-тесты/68 прямых вызовов `apply_parse`).
- `griga/dialogue.py`: обычный ход передаёт `service=self.edge_service` при `self.owner_id is not None` (стр. 816–826), ingest (`owner_id=None`) сохраняет прежний легаси-путь (см. D-05 в `14-known-limitations.md`).
- Дополнительно (для проверки профиля «Даша», item 7): `griga/graph/graph.py::find_visible_node` — fallback `find_user_node(owner_id)` для канонического `"пользователь"` (NodeType.USER), т.к. профильный узел называется `пользователь Даша`; `griga/speech/generator.py::_slot_from_node` — `is_user` учитывает `NodeType.USER`. Без этого «Кто я?»/«Как меня зовут?» в именованном профиле отвечали «не понял».

## 3. D-03 (P2) — `tests/test_0_2_canon_mirror.py`

Добавлено 8 тестов:
- канон в слое владельца, не зеркало (`canonical_edge_id == id`, `is_mirror=False`);
- `ensure_mirror`: `mirror_of == str(canon.id)`, `is_mirror`, `canonical_edge_id`, идемпотентность (то же зеркало, 2 строки в storage, канонических фактов 1);
- `ensure_mirror(scope="shared")` → `quarantine`, `owner_id=None`;
- `sync_batch` upsert идемпотентен (повторный батч: те же applied, дублей нет);
- ошибка элемента → `failed` + `retry`, остальные элементы применяются;
- `stop_on_error=True` прекращает пакет после первой ошибки;
- `reconcile_mirrors`: подтягивает вес/статус зеркала к канону, повторно — 0 изменений;
- `reconcile_mirrors` игнорирует зеркало без канона.
- `tests/test_0_2_debt_260.py` — 2 теста (см. §1). Итого +10 новых тестов.

## 4. Известные ограничения (записаны, не чинились)

Создан `bug-reports/phase0-02/14-known-limitations.md`:
- **D-04 (P3):** нет новых `[pg]`-тестов 0.2 на CHECK/фильтры (проверка на `MemoryStorage` + существующие `[pg]`-тесты и `migrate_0_2.py`); бэкап — JSON-fallback (`json_tables`) без автоматического restore. План закрытия: `0.4` (`[pg]`-тесты CHECK/фильтров/ACL) и `0.9` (авто-restore/`pg_dump`).
- **D-05 (P3):** ACL-запрет не активен в легаси-контексте (`owner_id=None`) — осознанная митигация; риск: до `0.5`/`0.9` легаси-путь может писать в general в обход карантина. План закрытия: `0.5`/`0.9`.
- Там же примечание о профильном USER-узле `пользователь Даша` и точечных правках `find_visible_node`/`_slot_from_node`.

## 5. Правила (зафиксированы в `12-acl-input.md`, §5)

Добавлен раздел 5 (не ADR; ADR по ACL пишет пользователь):
- **(a)** постоянные факты о пользователе (имя, профессия, город) → `scope=user`, а не `session` (задача 1.4 / правило видимости ACL; в новой сессии постоянный факт видим);
- **(b)** «Даша общается только через свой граф»: тестовый пользователь «Даша» (`id=d4b6fc2d-940e-4c40-8d75-3eeb7717d608`) — только `owner_id=Даша`, без общих узлов и без записи в чужие подграфы; сценарии — через её профиль; изоляционные тесты — `MemoryStorage`/временные пользователи.

## 6. Миграция рёбер Даши (item 7, PostgreSQL)

**Наблюдение до миграции:** фактическое состояние БД отличалось от `22-dasha-report.md` (там `14 узлов / 4 ребра`): в графе Даши было **18 узлов / 4 ребра** — после миграции остались 4 сиротских audit-узла `эпизод_*`/`рефлексия_*` (owner_id=Даша, `type='event'`, `scope/origin IS NULL`, created_at 18:05:53/18:06:07) от пост-миграционных сессий; они же давали `--check` FAIL «nodes have NULL scope/origin». Рёбер они не имеют (проверено: 0 ссылок); удалены точечно (4 записи) в одной транзакции с миграцией рёбер.

**Точечная миграция 3 рёбер (транзакция):** `scope='session' → 'user'`, `metadata.scope='user'`, `metadata.session_id=null`; веса и остальные поля не менялись. Снимок до/после: `C:\Users\vai-w\AppData\Local\Temp\gigatool\dasha-migration-before-after.json`.

| Ребро (id) | До | После |
|---|---|---|
| `related_to`, `пользователь Даша → даша`, label `имя` (`247715a7-c5db-4357-8718-c65ff6334893`) | `scope=session`, origin `legacy`, metadata.scope=session, session_id=`diag-dasha-2` | `scope=user`, origin `legacy`, metadata.scope=user, session_id=null |
| `works_as`, `пользователь Даша → тестировщик`, label `работает` (`47d6e6dd-2e60-4ee1-90c0-9de587647502`) | `scope=session`, metadata.scope=session, session_id=`dasha-subgraph-check` | `scope=user`, metadata.scope=user, session_id=null |
| `related_to`, `пользователь Даша → тестировщик`, label `работать` (`36e0d575-b6bd-4730-a1cd-7bbd342f2891`) | `scope=session`, metadata.scope=session, session_id=`dasha-subgraph-check` | `scope=user`, metadata.scope=user, session_id=null |
| `related_to`, `пользователь Даша → яблоко`, label `любить` (`862f9e68-71df-43a6-aa40-6fb350f94ae1`) | `scope=user`, `legacy` | не менялось |

Число записей: **до 18 узлов / 4 ребра** (из них 4 сиротских audit-узла) → **после 14 узлов / 4 ребра**; всего в БД 995 узлов / 1091 ребро (не менялось), `users=3`.

**Проверка через профиль Даши** (`Dialogue` с `PostgresStorage`, `owner_id=d4b6fc2d-…`, сессия без `close_session`, счётчики до/после совпали — 14/4, 995/1091, events 2910):
- «Кто я?» → `Ты — Даша.` (intent `answer_identity`, `answer_identity_who`);
- «Как меня зовут?» → `Тебя зовут Даша.` (intent `ответить_прямо`, `answer_name`).
- `python -m griga users` → три профиля: `a4a19732… пользователь`, `9ed291b6… Саша`, `d4b6fc2d… Даша`.

## 7. Результаты проверок

- `pytest -q -o addopts=` → **1223 passed, 6 skipped, 0 failed** (до правок: 1213 passed, 6 skipped; +10 новых тестов: 2 DEBT-260 + 8 canon/mirror).
- `pytest tests/test_m45_dialog_regression.py -o addopts= -q` → **9 passed**.
- `capture_regression_baseline.py --check` → **CHECK OK**: `total=25 allowed=25 failed=0`, `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f` (baseline не перезаписывался).
- `pyflakes griga scripts` → только известные: `forgetting.Edge`, `constructions.lru_cache`, `generator.GraphPattern`, `scripts/demo_validation.RelationType`; новых ошибок нет.
- `scripts/migrate_0_2.py --dry-run` → **DRY-RUN OK**: users=3, nodes=995, edges=1091, graph_events=2910; `edges_* = 0`, `events_backfilled = 0`, `dasha=14/4`, `warnings=[]`, `duplicates=0`; артефакт `bug-reports/phase0-02/11-migration-dryrun.json` обновлён этим прогоном.
- `scripts/migrate_0_2.py --check` → **CHECK OK**, violations=[], `dasha=14/4`; `events_without_owner=2403`, `events_without_scope=2848` (NULL = «до миграции/неизвестно»).
- Гигиена git: коммитов/пуша нет; `git status` — 17 удалённых `bug-reports/*.md` не в индексе, личный untracked txt в `docs/` не в индексе; `.env` не читался/не цитировался; запрещённые `git add -A/.`, `commit -a`, `restore/stash/clean` не использовались.

## 8. Изменённые и новые файлы

Изменены:
- `griga/dialogue.py` — `service=self.edge_service` при `owner_id` (D-02).
- `griga/learning/reflection.py` — `EdgeService` для весов/статусов/сохранения/inferred (D-02).
- `griga/perception/materialize.py` — опциональный `service` в `apply_parse`/`_apply_statement` (D-02).
- `griga/graph/edge_service.py` — публичный `save_edge` (D-02).
- `griga/graph/graph.py` — fallback `find_visible_node("пользователь") → find_user_node` для профильного USER-узла.
- `griga/speech/generator.py` — DEBT-260 в `_reflection_topic`; `is_user` в `_slot_from_node`.
- `bug-reports/phase0-02/12-acl-input.md` — раздел 5 (правила a/b).
- `bug-reports/phase0-02/11-migration-dryrun.json` — обновлён прогоном `--dry-run`.

Новые:
- `tests/test_0_2_debt_260.py` (2 теста, D-01).
- `tests/test_0_2_canon_mirror.py` (8 тестов, D-03).
- `bug-reports/phase0-02/14-known-limitations.md` (D-04, D-05).
- `bug-reports/phase0-02/23-anton-fix-report.md` (этот отчёт).

## 9. План финального коммита `feat(0.2)` (для лида после приёмки Даши)

Один итоговый коммит (или серия точечных коммитов с явными путями, без `git add -A`):

`feat(0.2): scope/origin, ACL quarantine, EdgeService canon+mirror, self-path and Dasha fix`

Содержание коммита (явные пути):
- `griga/config.py`, `config.toml`, `griga/storage/schema.sql`, `griga/storage/postgres.py`, `griga/storage/memory.py`, `griga/graph/edge.py`, `griga/graph/node.py`, `griga/graph/graph.py`, `griga/graph/edge_service.py`, `griga/graph/self_view.py`;
- `griga/thinking/spreader.py`, `griga/perception/materialize.py`, `griga/learning/hebb.py`, `griga/learning/forgetting.py`, `griga/learning/supervised.py`, `griga/learning/reflection.py`;
- `griga/dialogue.py`, `griga/speech/verifier.py`, `griga/speech/generator.py`, `griga/interfaces/cli.py`;
- `scripts/migrate_0_2.py`;
- `tests/test_0_2_acl.py`, `tests/test_0_2_scope_origin.py`, `tests/test_0_2_promotion.py`, `tests/test_0_2_migration.py`, `tests/test_0_2_self_path.py`, `tests/test_0_2_debt_260.py`, `tests/test_0_2_canon_mirror.py`, `tests/test_m21_functional.py`;
- `bug-reports/phase0-02/*` (00…14, 20…23, 91, 99; `11-migration-*.json`), **кроме** 17 удалённых `bug-reports/*.md` (не стейджить, не восстанавливать) и личного untracked txt в `docs/` (не стейджить).

После коммита — повторная приёмка Даши (ТС-02/ТС-10, полный pytest, 25 реплик, baseline check, dry-run/check, Даша 14/4) и пуш `foundation` лидом.
