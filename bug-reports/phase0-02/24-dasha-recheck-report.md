# 0.2 — Отчёт Даши о повторной приёмке (закрытие D-01…D-05, item 7)

- **Дата:** 29.12.2026. **Среда:** `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `02f5e75`; `main` = `origin/main` = `985463a`; PowerShell, `.\.venv\Scripts\python.exe`; `.env` не читался/не печатался.
- **Вход:** `22-dasha-report.md` (D-01…D-05), `23-anton-fix-report.md`, `04-brief-anton-fixes.md`, `14-known-limitations.md`, `12-acl-input.md` §5, `21-dasha-scenarios.md`.
- **Правила:** правки в `griga/`, `tests/`, `scripts/`, `docs/` не вносились; коммитов/пуша нет; 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/` не трогались; сценарии — на `MemoryStorage`/временных пользователях; профиль «Даша» (`d4b6fc2d-940e-4c40-8d75-3eeb7717d608`) проверялся только через её `owner_id`.

---

## 1. Закрытие блокеров и правил

| Пункт | Статус | Проверка и доказательство |
|---|---|---|
| **D-01** DEBT-260 минимальная часть | **PASS** | `griga/speech/generator.py::_reflection_topic` (строки ~1113–1160) при наличии событий больше не отбрасывает факты: события и факты считаются в отдельных корзинах, тема берётся как `max(event_counts, fact_counts)` по ключу (без двойного счёта одного хода); `recent_facts` учитываются всегда. `tests/test_0_2_debt_260.py` — **2 passed**. Тест не тавтологичен: в его сценарии событие «суп» присутствует (`recent_events=[суп]`), а факты — `[кофе, суп, кофе]`; старая логика «только события» выбрала бы «суп», тогда как ответ содержит «кофе» и не содержит «суп» (`intent=reflect_on_dialogue`, `construction=reflect_topic`). Второй тест проверяет `reflect_single` и отсутствие двойного счёта темы одного хода. |
| **D-02** `reflection.py` / `materialize.py` через `EdgeService` | **PASS** | По коду: `griga/learning/reflection.py` импортирует `EdgeService` (стр. 49), создаёт `self.edge_service = EdgeService(self.kg)` (стр. 123); `repeat` → `edge_service.update_weight` (стр. 319), `_mark_conflict` → `update_weight` (стр. 456) и `edge_service.save_edge` (стр. 462), `reaction` → `update_weight` (стр. 522), `_create_inferred_edge` → `edge_service.add_edge` (стр. 697). `grep` по `reflection.py` показывает только `self.edge_service.save_edge`/`add_edge`, прямых `self.kg.update_edge_weight/add_edge` и `self.kg.storage.save_edge` больше нет. `griga/graph/edge_service.py` получил публичный `save_edge(edge)` (стр. 270–272). `griga/perception/materialize.py`: `apply_parse(..., service=None)` (стр. 858), `_apply_statement(..., service=None)` (стр. 428); оба `add_edge` идут через `service.add_edge(..., session_id=session_id)` при переданном сервисе (стр. 517–520, 537–540), иначе сохранён прежний `graph.add_edge` (легаси-путь). `griga/dialogue.py` передаёт `service=self.edge_service` только при `owner_id is not None` (стр. 816–826). Тесты: полный прогон **1223 passed, 6 skipped**; все 68 прямых вызовов `apply_parse` без `service` в легаси-тестах зелёные; `tests/test_0_2_*.py` — **51 passed**. |
| **D-03** `tests/test_0_2_canon_mirror.py` | **PASS** | Файл создан, **8 passed**. Покрытие: канон в слое владельца и не зеркало (`canonical_edge_id == id`, `is_mirror=False`); `ensure_mirror`: `mirror_of == str(canon.id)`, `is_mirror`, идемпотентность (повтор возвращает то же зеркало, 2 строки в storage); `ensure_mirror(scope="shared")` → `quarantine`, `owner_id=None`; `sync_batch` upsert идемпотентен (повторный батч — те же `applied`, дублей нет); ошибка элемента → `failed` + `retry`, остальные применяются; `stop_on_error=True` останавливает пакет; `reconcile_mirrors` подтягивает вес/статус к канону и повторно даёт 0 изменений; зеркало без канона игнорируется. |
| **D-04** `[pg]`-тесты / JSON-бэкап | **PASS (записано, не чинилось)** | `bug-reports/phase0-02/14-known-limitations.md` §D-04: суть (проверки 0.2 на `MemoryStorage`, существующие `[pg]`-тесты + `migrate_0_2.py`; бэкап `json_tables` без авто-restore), риск и план закрытия **0.4** (`[pg]`-тесты CHECK/фильтров/ACL) и **0.9** (авто-restore/`pg_dump`). Требования починки не было. |
| **D-05** ACL в легаси-контексте | **PASS (записано, не чинилось)** | `14-known-limitations.md` §D-05: суть (`_is_user_context()` только при `owner_id`, легаси-путь `apply_parse` без сервиса), риск и план закрытия **0.5** / **0.9**. Требования починки не было. |
| **Правила `12-acl-input.md` §5** | **PASS** | §5 (а) постоянные факты о пользователе (имя, профессия, город) → `scope=user`, а не `session` (`metadata["scope"]="user"`, `session_id=None`), задача 1.4; §5 (b) «Даша общается только через свой граф»: только `owner_id=Даша`, без общих узлов и записи в чужие подграфы, изоляционные прогоны — `MemoryStorage`/временные пользователи. Оба правила присутствуют (стр. 86–87), ADR не подменён. |

---

## 2. Item 7 — PostgreSQL и профиль «Даша»

### 2.1. Состояние рёбер и профилей

- `python -m griga users` → три профиля: `a4a19732-3bb6-4cbf-89f4-c1ea03b1d2b1 пользователь`, `9ed291b6-4d77-4c88-b772-7765f3fae8d6 Саша`, `d4b6fc2d-940e-4c40-8d75-3eeb7717d608 Даша`.
- Подграф «Даша»: **14 узлов / 4 ребра**.
- Рёбра «Даши» (до проверочного диалога):

| Ребро | `scope` | `origin` | `metadata.scope` | `session_id` |
|---|---|---|---|---|
| `related_to`, `пользователь Даша → даша`, label `имя` (`247715a7-…`) | **user** | legacy | user | null |
| `works_as`, `пользователь Даша → тестировщик`, label `работает` (`47d6e6dd-…`) | **user** | legacy | user | null |
| `related_to`, `пользователь Даша → тестировщик`, label `работать` (`36e0d575-…`) | **user** | legacy | user | null |
| `related_to`, `пользователь Даша → яблоко`, label `любить` (`862f9e68-…`) | **user** | legacy | user | null |

Три ребра, ранее бывшие `session` (`имя`, `работает`/`works_as`, `работать`), и `любить` — все `scope=user`, `metadata.scope=user`, `session_id=null`; чужие подграфы не затронуты.

### 2.2. Проверка через профиль «Даша»

`Dialogue` с `PostgresStorage`, `KnowledgeGraph(storage, owner_id=Даша)`, `owner_id=Даша`, новая сессия, `trace=False`, без `close_session`:

- «Кто я?» → **«Ты — Даша.»** (`intent=answer_identity`, `construction_id=answer_identity_who`);
- «Как меня зовут?» → **«Тебя зовут Даша.»** (`intent=ответить_прямо`, `construction_id=answer_name`).

### 2.3. Счётчики до/после (до проверочного диалога → после)

| Счётчик | До | После |
|---|---|---|
| пользователи | 3 | 3 |
| узлы всего | 995 | 995 |
| рёбра всего | 1091 | 1091 |
| `graph_events` всего | 2910 | 2917 |
| граф «пользователь» (owner `a4a19732…`): узлы / рёбра | 200 / 258 | 200 / 258 |
| события «пользователь» | 465 | 465 |
| «Даша»: узлы / рёбра | 14 / 4 | 14 / 4 |
| события «Даша» | 34 | 41 (+7) |
| события «Саша» / NULL-owner | 8 / 2403 | 8 / 2403 |

**Важное наблюдение:** перед моим проверочным диалогом totals совпадали с отчётом Антона (`995 / 1091 / 2910`), граф основного пользователя не изменён (`200 / 258`, 465 событий; его `owner_id` не появлялся в новых событиях). Однако сам двухходовый диалог через профиль «Даша» ожидаемо вызвал Hebb-обновление весов её 4 рёбер (`0.958689→1.0` любить, `0.803554→0.896694` имя, `0.703446→0.803446` работает, `0.661572→0.761572` работать) и добавил **7 записей `graph_events`** (`action=update_weight`, `owner_id=Даша`, `session_id=4a42d91b…`, `scope=NULL`); поэтому общий счётчик `graph_events` после проверки стал **2917**, а `--check` показывает `events_without_scope=2855` (было 2848) при `events_without_owner=2403` без изменений. Число узлов/рёбер «Даши» осталось 14/4, граф «пользователь» не изменился. Это побочный эффект самого прогона диалога, а не миграции/дефект D-01…D-05; отмечаю для лида, чтобы состояние БД (`events=2917`) было известно.

`scripts/migrate_0_2.py --check` до и после диалога → **CHECK OK**, `violations=[]`, `dasha 14/4`.

---

## 3. Результаты прогонов

| Команда | Результат |
|---|---|
| `pytest -q -o addopts=` | **1223 passed, 6 skipped**, 0 failed (76.99s; 6 skipped — старые регрессии m46/m47_2/m48 без локальных логов) |
| 0.2-тесты явным списком (7 файлов: acl, scope_origin, promotion, migration, self_path, debt_260, canon_mirror) | **51 passed** (12+6+8+9+6+2+8) |
| `pytest tests/test_m45_dialog_regression.py -o addopts= -q` | **9 passed** |
| `bug-reports/phase0-01/tools/capture_regression_baseline.py --check` | **CHECK OK**: `total=25 allowed=25 failed=0`, `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f` (baseline не перезаписывался) |
| `pyflakes griga scripts` | только известные: `forgetting.Edge`, `constructions.lru_cache`, `generator.GraphPattern`, `scripts/demo_validation.RelationType`; новых нет |
| `scripts/migrate_0_2.py --dry-run` | **DRY-RUN OK**: users=3, nodes=995, edges=1091, events=2910; `edges_*=0`, `events_backfilled=0`, `events_left_null=2390`; `dasha=14/4`; `warnings=[]`, `duplicates=0` |
| `scripts/migrate_0_2.py --check` | **CHECK OK**: `violations=[]`, `dasha=14/4`; `events_without_owner=2403`, `events_without_scope=2848` (до диалога; после — 2855 из-за 7 новых `update_weight` без scope) |

---

## 4. Гигиена

- `git log --oneline -2`: `02f5e75 wip(0.2): implementation in progress, blockers D-01/D-02` / `e2c248b docs(phase0.1): pre0.2 architect decisions, reports and notes`.
- `HEAD = 02f5e75…`; `main = origin/main = 985463a…`; `git diff --cached --name-only` пуст; коммитов/пуша нет.
- `git status`: 17 удалённых `bug-reports/*.md` — в рабочей копии (` D`, не в индексе); личный untracked txt в `docs/` — `??` (не в индексе); изменения 0.2 (6 файлов `griga/`), `12-acl-input.md`, `11-migration-dryrun.json` (обновлён прогоном `--dry-run`, был изменён и до проверки), новые `04`/`14`/`23` и тесты `test_0_2_debt_260.py`/`test_0_2_canon_mirror.py` — как в отчёте Антона.
- Мной добавлен только `bug-reports/phase0-02/24-dasha-recheck-report.md`. `.env` не читался.

---

## 5. Итог

| Пункт | Вердикт |
|---|---|
| D-01 | **PASS** |
| D-02 | **PASS** |
| D-03 | **PASS** |
| D-04 | **PASS** (записано в `14-known-limitations.md`, план 0.4/0.9) |
| D-05 | **PASS** (записано в `14-known-limitations.md`, план 0.5/0.9) |
| Правила `12-acl-input.md` §5 (a)/(b) | **PASS** |
| Item 7 | **PASS** (с замечанием: проверочный диалог добавил 7 `update_weight`-событий и изменил веса рёбер «Даши»; счётчики 14/4 и граф «пользователь» не изменились) |

### Вердикт: **0.2 ПРИНЯТ**

Оставшихся блокирующих дефектов нет. D-04 и D-05 остаются осознанными ограничениями 0.2 с зафиксированным планом закрытия (0.4/0.9 и 0.5/0.9), как и разрешено брифом.

**Отдельно:**
- **Подграф «Даша»:** количественно **14 узлов / 4 ребра** — не изменился; все 4 ребра имеют `scope=user`; после моего проверочного диалога изменились только веса 4 рёбер и добавились 7 audit-событий `update_weight` (owner=Даша, scope NULL). Никаких новых узлов/рёбер/чужих записей нет.
- **Граф «пользователь»:** не изменился — 200 узлов / 258 рёбер и 465 событий до и после; общие счётчики 995/1091 не сдвинулись; `users=3`.
- **Артефакты проверки:** временные скрипты — `C:\Users\vai-w\AppData\Local\Temp\gigatool\recheck_dasha.py`, `recheck_events.py` (вне git); отчёт — `bug-reports/phase0-02/24-dasha-recheck-report.md`.
