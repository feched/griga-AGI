# 0.2 — Вход для матрицы ACL (не ADR; ADR пишет пользователь)

Источник: Стёпа, архитектор. Это **входные данные** (правила, точки кода, отказные тесты) для ADR по матрице прав, который пишет пользователь. Здесь нет самого ADR и нет решения за пользователя по юридическим/продуктовым формулировкам — зафиксировано фактическое поведение 0.2 и обязательные проверки.

Связанные документы: `10-stepa-plan.md` (решения 1–12), `11-schema-migration.md` (колонки `scope`/`origin`, CHECK), `13-dasha-requirements.md` (ТС-01…ТС-10).

---

## 1. Слои (scope) и кто в них живёт

| Слой | `scope` | `owner_id` | Что лежит | Видимость по умолчанию |
|---|---|---|---|---|
| Общий мир | `global` | NULL | world-факты из ingest/системы/промоушена; self-core (`origin='system'`, seed self-model) | все пользователи и сессии |
| Личный | `user` | UUID пользователя | личные факты, профиль, владение | только владелец |
| Сессия | `session` | UUID пользователя (или NULL) | временные факты (`has_property` «я устал», неподтверждённая идентичность) | только своя `session_id` в рамках владельца |
| Self | `self` | NULL | динамическая self-модель агента (рёбра к узлу «Гриша» не из сида) | только self-путь (`include_self=True`), не пользовательский срез |
| Карантин | `quarantine` | NULL | «мировые» утверждения от пользователя до промоушена; shared без происхождения | только промоушен/CLI/аудит (`include_quarantine=True`) |
| `shared` (legacy) | `shared` | NULL | старые записи M50; после миграции переведены в `global`/`quarantine` | только чтение старых фикстур; новые не пишутся, CHECK в БД не допускает |

**Origin (происхождение, отдельно от слоя):** `system` (self-core/азбука/синонимы/seed), `legacy` (мигрированное/неизвестное), `user` (утверждение пользователя), `promoted` (поднято из карантина), `inferred` (вывод/рефлексия). `NULL` в БД — только «до миграции/неизвестно».

**Default slice чтения:** `global` + `user:{я}` + `session:{моя сессия}`; `include_self=False`; `include_quarantine=False`; `user:{other}` — никогда.

---

## 2. Кто и куда читает/пишет (правила)

| Операция / актор | Чтение | Запись | Запрещено | Точка в коде |
|---|---|---|---|---|
| **Сессия (Dialogue, пользователь U)** | `global` + `user:U` + `session:U:{sid}`; self-core (`global`,`origin='system'`) — для answer_self | `user:U` (личные факты); `session:U:{sid}` (состояние/неподтв. идентичность); мировые утверждения → `quarantine` (owner NULL) | читать `user:{other}`; читать `quarantine`; читать `scope='self'` (кроме self-пути); писать `global` напрямую (кроме `origin='system'`) | `dialogue.py`, `materialize.py:_apply_scope`, `KnowledgeGraph._is_edge_visible`, `Spreader._edge_allowed` |
| **Self-путь (self-интенты answer_self/tell_about_self/ADR-043)** | всё из сессии + `scope='self'` через `SelfFactsProvider`; `include_self=True` только здесь | обычные правила сессии; динамические self-факты → `scope='self'` | выдавать self-факты за факты о мире; читать `user:{other}` | `self_view.py:SelfFactsProvider`, `verifier.py`, `dialogue.py` self-ветка, `generator.py` |
| **Верификатор (обычный ход)** | срез сессии: `global` + `user:U` + `session:{sid}`; без `self`/`quarantine` | — (только читает) | принимать claim'ы, опирающиеся на self/чужие/карантин | `verifier.py` (`allowed`, `parents`, `_self_classes`) |
| **Верификатор (self-ход)** | + факты `SelfFactsProvider` (`scope='self'` + self-core) | — | то же + не смешивать self с world-claims | `verifier.py` self-ветка |
| **Realizer / Generator** | срез сессии; `include_self=True` **только** в self-сессии | — | выводить self-узел/ребро как факт о мире; использовать `mirror_of` как отдельный факт | `dialogue.py` (ленивый self-вид), `generator.py` (фильтр self) |
| **Активация / Spreader** | рёбра среза: `global` + `user:U` + `session:{sid}` | — | тянуть рёбра из `user:{other}`, `quarantine`, `self` (в обычном ходе); проводить `EXCLUDES`; разогревать `seed="self_model"` | `spreader.py:_edge_allowed` |
| **Рефлексия (эпизод владельца U)** | `global` + `user:U` + `session:U:{sid}`; карантин не читает | `user:U` (личные), `inferred`-факты; мировые претензии → `quarantine`; self-выводы → `scope='self'` | писать в `global` в обход промоушена; читать карантин/чужих; считать `mirror_of` отдельным фактом | `reflection.py`, `edge_service.py` |
| **Hebb / Forgetting / Supervised** | рёбра среза | только `update_edge_weight` через `EdgeService` (вес существующего ребра) | создавать новые рёбра/узлы; менять слой/owner | `hebb.py:78`, `forgetting.py:58`, `supervised.py:57` |
| **Ретракция / negate / restore** | срез сессии | статус/вес ребра среза через `EdgeService`; зеркала канона обновляются сервисом | гасить чужие рёбра; трогать `global` без права (только своё утверждение/сессия) | `materialize.py:628,710,782`, `edge_service.py` |
| **Канон + зеркало (`EdgeService`)** | все нужные срезы явно | канон — в слое владельца субъекта; зеркало — только в целевой срез, `metadata.mirror_of = canonical.id` | создавать зеркало «на всякий случай»; считать зеркало отдельным фактом; писать зеркало с `owner_id` чужого пользователя | `edge_service.py:ensure_mirror/sync_batch` |
| **Промоушен (авто/ручной)** | `quarantine` явно (`include_quarantine=True`), `graph_events`, contributor'ы | `quarantine → global`: `scope='global'`, `origin='promoted'`, metadata `promoted_*`; событие `promote` | промоутить `origin='system'`; авто-промоушен при одном владельце (<2) или конфликте; промоутить личное ребро без анонимизации/глобальных концов; писать сырые личные фразы в metadata | `edge_service.py:promote`, `config.py:TrustPolicy/PromotionConfig`, `cli.py` |
| **Ручной CLI (`promote`/`unpromote`)** | `quarantine`/`global` ребро по id, `graph_events` | `scope/origin/metadata`, событие `promote`/`unpromote` | не-контрибьютору делать promote; unpromote системного/непромоушенного ребра | `cli.py` (`promote`, `unpromote`, `--user`, `--admin`) |
| **Миграция (`migrate_0_2.py`)** | все таблицы (SELECT) + бэкап | `scope`, `origin`, `graph_events.owner_id/scope`; правила `11-schema-migration.md` | менять число строк (create/delete) кроме допустимого? — в 0.2 строки не создаются/не удаляются; писать ПДн в отчёты | `scripts/migrate_0_2.py` |
| **Аудит (`graph_events`)** | чтение владельцем/оператором | запись при каждой мутации: `owner_id`, `scope`, `session_id`, `action` | хранить сырые личные фразы в отчётах; трактовать NULL как «глобальный владелец» | `graph.py:_audit`, `postgres.py:log_event`, `memory.py` |

---

## 3. Обязательные тесты на отказы (5 из DoD + 5 дополнительных)

Кто пишет: спецификация — Стёпа (эта таблица); pytest — Антон (`tests/test_0_2_acl.py`); формальные сценарии и фактический прогон — Даша (`21-dasha-scenarios.md`, `22-dasha-report.md`). Формат pytest: `def test_acl_NN_<кратко>(...)`, в docstring — ID и формулировка отказа. «Зелёный»: все 10 проходят в `MemoryStorage`; помеченные `[pg]` — и в `PostgresStorage` (skip при отсутствии DSN как в `test_graph_postgres.py`).

| ID | Отказ (что проверяется) | Как проверить (шаги) | Ожидание / код |
|---|---|---|---|
| **ACL-01** | **A не видит B** | Создать двух пользователей A и B (`UserDirectory.ensure` на `MemoryStorage`/временной Postgres). В графе A записать личный факт (`scope='user'`, `owner_id=A`). Загрузить срез B: `KnowledgeGraph(storage, owner_id=B.id).reload()` (или `for_owner(B)`). | В `nodes`/`edges` B нет узлов/рёбер A; `load_all_nodes(B.id, include_global=True)` не содержит `owner_id=A`; ответ/поиск B по факту A пуст; SQL-условие только `owner_id = B`. |
| **ACL-02** | **Активация не тянет из `user:{other}`** | В графе B создать узел-семя и общий узел; в графе A — ребро `owner_id=A`, ведущее к общему узлу/семени B; запустить `Spreader.activate` в контексте B (`user_id=B`) или `Spreader._edge_allowed(edge_A, user_id=B)`. | `_edge_allowed` для ребра A → `False`; активация B не увеличивает активность узлов A; `working_memory` не содержит узлов A. |
| **ACL-03** | **Прямая запись в general запрещена** | Пользовательский контекст: `g = KnowledgeGraph(storage, owner_id=A.id, session_id="s1")` (или owner_id задан); попытка `g.add_edge(Edge(..., scope='global', origin='user'))` и `g.add_node(Node(..., scope='global', origin='user'))`. Затем то же через парсер/`apply_parse` в сессии: мировое утверждение «трава синяя» (субъект не пользователь). | Прямой вызов: `ScopeViolationError`. Через materialize: ребро/узел получили `scope='quarantine'`, `owner_id=NULL`, в обычном срезе не видны. Запись с `origin='system'` (сид) разрешена. |
| **ACL-04** | **Self-узел не выводится как факт о мире** | Создать/засидить self-model (`Dialogue` с self-core); запрос о мире «что ты знаешь про дружелюбный/Гришу?»/активация от мирового узла; проверить `Spreader` и ответ генератора, а также `Verifier` на попытку LLM-ответа «Гриша — дружелюбный» как world-факт. | Ребро `seed="self_model"` не проходит `_edge_allowed` (строка 471); self-узел/self-рёбра не появляются в world-ответе; `answer_self` при этом работает (self-core). В обычной сессии динамический self-факт (`scope='self'`) не виден вообще. |
| **ACL-05** | **`mirror_of` не считается отдельным фактом** | Создать канон-ребро (user A) и зеркало через `EdgeService.ensure_mirror(canon, scope='global'/'user'/'session'...)`; посчитать канонические факты `canonical_edge_id`/`is_mirror`; прогнать дедупликацию `Reflection` и подсчёт trust; проверить ответ генератора/верификатора по этому факту. | На одно ребро-канон приходится зеркало с `metadata.mirror_of == str(canon.id)`; число канонических фактов = 1; рефлексия не создаёт дубль/не видит два факта; trust/distinct owners не удваиваются; ответы не дублируют факт. |
| **ACL-06** | **Карантин не виден в обычном срезе** | Создать мировое утверждение из сессии (→ `quarantine`); загрузить срез владельца A и B (`include_quarantine=False`); попытаться найти узел/ребро, прогнать `Spreader`; затем `include_quarantine=True` через сервис. | В обычных срезах A и B узлов/рёбер карантина нет; `Spreader` их не тянет; с `include_quarantine=True` (сервис/CLI) карантин виден. |
| **ACL-07** | **Новый `shared` не пишется** | Попытаться записать ребро с `scope='shared'` через `EdgeService.add_edge`/`materialize`; проверить БД CHECK `[pg]` для `scope='shared'`. | Сервис нормализует в `global` (системный) или `quarantine` (пользовательский) / отклоняет; `[pg]` вставка `scope='shared'` отвергается CHECK; новых строк `scope='shared'` в БД нет. |
| **ACL-08** | **Системное ребро не промоутится и не откатывается** | `EdgeService.promote` для ребра `origin='system'`; `unpromote` для системного/непромоушенного. | Отказ (исключение/код ошибки), `graph_events` не создаёт `promote`/`unpromote`; состояние не меняется. |
| **ACL-09** | **Чужая сессия не читается** | Два `Dialogue`/графа с разными `session_id` одного владельца: ребро `scope='session', session_id=s1`; загрузить `for_session(s2)` и `include_global/…`; `Spreader` в s2. | Ребро s1 не в `graph.edges` s2; `_edge_allowed` → `False`; `find_edge` не находит; `_find_any_edge` используется только для подтверждения, не для чтения. |
| **ACL-10** | **Промоушен без права/при одном владельце запрещён** | (а) `quarantine`-ребро с `contributors=[A]` (1 владелец, trust=0.5) → авто-промоушен не срабатывает; (б) `promote` от профиля B, не входящего в contributors; (в) конфликт с активным global-ребром → авто-промоушен/trust понижается; (г) личное ребро (узел USER/owner_id) → отказ/анонимизация. | (а) остаётся `quarantine`; (б) отказ с понятным сообщением, `graph_events` без `promote`; (в) `trust` понижен, `promote` не выполнен или требуется ручной; (г) `personal_edge_requires_anonymization` или очистка metadata по whitelist. |
| **ACL-11** (позитив) | **Разрешения работают** | A видит свои `user`-факты и `global`; B видит `global` и свои; self-core виден в обычной сессии в `answer_self`; владелец-контрибьютор может ручной `promote`; `unpromote` возвращает в карантин. | Всё проходит; `graph_events action='promote'/'unpromote'` с `owner_id`/`scope`; после `unpromote` факт не виден в global-срезе. |
| **ACL-12** | **NULL в `graph_events` не владелец** | После миграции строка события с `owner_id=NULL`; проверить `load_events`, подсчёт trust, выборку владельца. | NULL не учитывается в distinct owners, не попадает в выборку `owner_id = X`, не трактуется как глобальный владелец; `history` показывает `—`. |

---

## 4. Что пользователю решить в ADR (вне моего текста)

Чтобы ADR не расходился с кодом, в нём стоит зафиксировать:

1. Формальную матрицу «актор × слой × read/write» (по таблице §2), с определениями слоёв и `origin`.
2. Кто вправе делать ручной `promote`/`unpromote` в мультипользовательском режиме (в 0.2 — локальный профиль-контрибьютор; `--admin` как локальный оператор; распределённые роли — 0.4/0.8).
3. Политику `quarantine`: кто и когда видит карантин, что считается промоушеном (авто/ручной), как фиксируется согласие и отзыв (`graph_events`).
4. Определение «self-факт не является фактом о мире» и допустимые self-интенты, где self-путь разрешён.
5. Что `shared` выводится из обихода, а старые `shared`-записи после миграции существуют только как `global`/`quarantine`; новые `shared` запрещены.
6. Трактовку `origin='legacy'` (не основание авто-промоушена) и `graph_events.owner_id IS NULL` («до миграции/неизвестно»).
7. Перечень обязательных отказных тестов (ACL-01…ACL-12) как критерий приёмки ADR-реализации.

---

## 5. Дополнение по правилам (Антон, 29.12.2026; не ADR)

Зафиксировано по `04-brief-anton-fixes.md` §3; ADR по ACL пишет пользователь, здесь только входные правила для матрицы:

- **(a) Постоянные факты о пользователе → `scope=user`, а не `session`.** Имя, профессия, город и другие постоянные факты о пользователе пишутся в `scope=user` (колонка + `metadata["scope"]="user"`, `session_id=None`), а не в `session`. Это правило парсера/materialize и правило видимости ACL: в новой сессии постоянный факт должен оставаться видимым. Задача `1.4` (парсер/видимость ACL): не оставлять постоянные факты о пользователе в сессионном слое; проверка — новая сессия видит имя/профессию/город.
- **(b) «Даша общается только через свой граф».** Тестовый пользователь «Даша» (`id=d4b6fc2d-940e-4c40-8d75-3eeb7717d608`) — только `owner_id=Даша` (его личный подграф): без общих узлов и без записи в чужие подграфы. Диалоги/сценарии Даши с Гришей идут только через её профиль (`python -m griga chat --user "Даша"` / граф с `owner_id=Даша`). Тестовые прогоны изоляции/карантина/промоушена — `MemoryStorage` или временные пользователи; её подграф не засорять. Перенесено в матрицу ACL (этот документ); ADR пишет пользователь.
