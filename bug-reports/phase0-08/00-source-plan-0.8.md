# Рабочий план для архитектора: 0.8 Доверие (минимум)

**Фаза:** Phase 0. **Блок:** 0.8, маленький (1–2 дня). Зависит от 0.2 (карантин, `[trust]`/`[promotion]`, `origin`, `EdgeService`, `promote`/`unpromote`), частично от 0.6 (`answer_trace`), 0.7 (`Reflection`/`conflict_triple`/`conflict_slot`). Не блокирует 0.9.
**Вход:** ветка `foundation`, HEAD `146a859` = `origin/foundation` (коммит 0.7 выполнен и запушен); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`. Артефакты 0.1–0.7, `[trust]`/`[promotion]` и `origin` 0.2, `EdgeService`, `Reflection` 0.7, `materialize`/`Verifier`, `graph_events` с `owner_id`+`scope`, `SessionMeta`/`SessionRegistry` 0.3, `answer_trace` 0.6.

## Дополнения пользователя к DoD (обязательны)
- [ ] **Именованный тест «недоверенный источник не попадает в general»**: источник с `trust < min_trust` (или один `owner_id`, или с конфликтом) → промоушен `quarantine → global` не происходит, узел остаётся в карантине.
- [ ] **Именованный тест «доверенный — попадает»**: `trust >= min_trust` + `min_distinct_owners ≥ 2` + нет конфликта + есть согласие → `quarantine → global`, `origin="promoted"`, trust 0.8.
- [ ] **Начальный trust нового пользователя — Гриша сам выставляет (в 0.8 — дефолт, который живёт и меняется)**: явно зафиксировать «новый пользователь получает `user=0.5` (стартовый дефолт)», не «особый» trust; полноценно «сам выставляет» — Phase 2; не путать со «скептичностью по умолчанию» (Phase 2).
- **Ручной промоушен как админка (CLI-команда `promote`/`unpromote` из 0.2) — не входит**: CLI уже есть в 0.2, админки/ролей в 0.8 нет; ручной `promote`/`unpromote` не сломан.
- Решение пользователя: **запускаем 0.8 сейчас**, открытые вопросы архитектору решаются в плане/контракте по ходу; `inferred`-trust, место хранения, формулы `conflict_penalty`/`distinct_owner_weight`, `auto_promote`/`system_sources` — вопросы архитектору (вопросы 3, 4, 7, 9, 11).
- **Pre-existing живая CLI-сессия `d9bc30c6…` не чистится** (оставлена как есть); эталон «пользователь» — **203/258** с оговоркой (`answer_trace_total=3`, `sessions_total=1`, `user_quotas_count=1`, пул 1/16). Даша — **18/6**. Эталон 200/258 — только по отдельной команде.

## 1. Зачем
В 0.2 есть политика промоушена (`trust_threshold=0.7`, `min_distinct_owners=2`, `distinct_owner_weight=0.5`, `conflict_penalty=0.5`, `auto_promote=true`, `system_sources`), `origin`, карантин, ручной `promote`/`unpromote` с аудитом. Но нет живой числовой переменной `trust`; понижение при конфликте разрознено; повышение при независимом подтверждении не формализовано; `trust` и `weight` легко смешать; начальные значения не заданы. 0.8 — минимум: живой `trust` + единый `TrustManager` + политика из конфига. Полная trust-модель и «скептичность по умолчанию» — Phase 2.

## 2. Шесть результатов
1. **`trust` как живая переменная:** на ребре + агрегат на источнике (`origin`/пользователь), **не в узле пользователя**, не константа в коде; живёт и меняется.
2. **Начальные значения:** `system=1.0`, `user=0.5`, `legacy=0.5`, `promoted=0.8` — по `origin`; инициализируются при создании ребра и при миграции существующих (0.2 уже проставил `origin`); сами изменяются.
3. **Понижение при конфликте — единое:** конфликт фиксируют `materialize`/`Verifier` (`negated`/`retracted`/живой конфликт) и `Reflection` 0.7 (`conflict_triple`/`conflict_slot`, `validation="conflict"`), но понижает **единый `TrustPolicy`/`TrustManager` в `EdgeService`** (тот же слой, что канон+зеркало); `Reflection` только сообщает.
4. **Повышение при независимом подтверждении:** при подтверждении разными `owner_id` (не сессии, не один владелец) — trust растёт детерминированно, не LLM.
5. **`trust` ≠ `weight`:** `weight` — сила активации (Hebb/forgetting/reflection), `trust` — надёжность факта/источника и допуск к промоушену; разные поля/места; `weight` не трогать.
6. **Промоушен по политике из конфига:** разрешён при `trust >= min_trust` **и** `min_distinct_owners` **и** нет активного конфликта/ретракции **и** есть явное согласие владельца; высокий trust одного может снизить требуемое число подтверждений (через `distinct_owner_weight`), но не до 1 (кроме ручного `promote`); системные источники вне промоушена (`origin="system"`, trust 1.0); ручной `promote`/`unpromote` 0.2 + аудит не сломать.

## 3. Задачи
- **3.1 Подготовка:** что уже реализовано в 0.2 (`[trust]`, `[promotion]`, `EdgeService`, `promote`/`unpromote`, `graph_events`), 0.7 (`conflict_triple`/`conflict_slot`), `materialize`/`Verifier` (`negated`/`retracted`), `origin` (`system`/`legacy`/`user`/`promoted`/`inferred`), `answer_trace` (в 0.8 не влияет на trust; Phase 2 — возможно). Коммит 0.7 подтверждён (`146a859`).
- **3.2 `trust` как переменная:** хранение (на ребре — metadata/поле/колонка? + агрегат источника — таблица/узел/metadata? **не в узле пользователя**); инициализация по `origin`; миграция существующих (массовая/ленивая; бэкап/dry-run); живые изменения.
- **3.3 `TrustManager` в `EdgeService`:** единый компонент; `Reflection`/`materialize`/`Verifier` только сообщают; формула понижения `conflict_penalty=0.5` (умножение/вычитание — решить); повышение `distinct_owner_weight=0.5` (как — решить); не смешивать с `weight`; аудит `graph_events` (`action="trust_change"`? metadata?).
- **3.4 Повышение при независимом подтверждении:** что считается подтверждением (тот же `(source, relation, target)` от другого `owner_id`; разные сессии одного владельца не считаются); счётчик независимых `owner_id`; связь с `min_distinct_owners=2`, `distinct_owner_weight=0.5`.
- **3.5 Промоушен:** связать с живым trust; `auto_promote=true` — что уже работает/что добавить; `system_sources` — список/сопоставление с `origin="system"`/trust=1.0; согласие — metadata `consent` + `graph_events` `action="promote"`; отзыв `unpromote`; при конфликте trust источника понижается через `TrustManager`; не сломать 51 тест 0.2.
- **3.6 Начальные значения/миграция:** значения по `origin`; `inferred` — решить (0.5? suppose-уровень? отдельно?); массовая/ленивая миграция; бэкап+dry-run; не сломать 0.2/0.7; регрессия 25 baseline.
- **3.7 Тесты:** живое изменение trust; TrustManager (Reflection/materialize/Verifier только сообщают); промоушен (включая 3 именованных теста дополнений); начальные значения/миграция; trust != weight; не сломать 1407 passed/0 skipped, 0.2 (51), 0.7 (74); Даша 18/6; пользователь 203/258 с оговоркой; baseline.
- **3.8 ADR:** trust (где/начальные/живое), TrustManager, trust != weight, промоушен, миграция по origin, «скептичность» — Phase 2.

## 4. НЕ делаем
Полная trust-модель (история конфликтов, восстановление, кросс-пользовательские конфликты), «скептичность по умолчанию», гормоны, воспитание/отношения (Phase 2); мышление/воображение (Phase 1/3); агентность (Phase 3/4); хвосты/DEBT-015/delete_user/D-05/свип retention/живые доки (0.9); влияние answer_trace на trust (0.8 — нет); трогать weight/ACL/карантин 0.2; ADR 0.2–0.7 (за пользователем); main; baseline; чистка сессии d9bc30c6; en/zh; LLM.

## 5. Принципы
Не сносить — надстраивать; без нового хардкода (начальные trust — конфиг/дефолты, формулы в TrustPolicy/TrustManager, `[trust]`/`[promotion]` конфиг); ADR+тесты; 8 GB VRAM/32 GB RAM; SessionMeta — параметр; TimeProvider — не прямые часы; логи не в граф (DEBT-104); регрессия 25 не хуже baseline; Даша 18/6, пользователь 203/258 с оговоркой; main/origin = 985463a не трогать; 17 удалённых и личный txt не в индекс; коммит 0.7 `146a859` подтверждён.

## 6. DoD
- trust как живая переменная (ребро + агрегат источника, не узел пользователя, не константа).
- Начальные значения system=1.0/user=0.5/legacy=0.5/promoted=0.8 по origin; живые.
- Понижение единое через TrustManager в EdgeService; Reflection/materialize/Verifier только сообщают.
- Повышение при независимом подтверждении (разные owner_id, не сессии/один владелец), формула детерминированная.
- trust != weight; weight не трогать.
- Промоушен по политике: trust>=min_trust + min_distinct_owners + max_conflicts=0 + согласие; один высокий trust не до 1 (кроме ручного promote); system вне промоушена; promote/unpromote 0.2 не сломан.
- 3 именованных теста дополнений (untrusted→не в general; trusted→global/promoted/trust0.8; новый пользователь=0.5).
- Начальные значения/миграция по origin; бэкап+dry-run; регрессия 25 baseline OK.
- Тесты, ADR, регрессия 25 baseline (`09b0c2a9…`), 1407 passed/0 skipped, pyflakes, migrate --check, Даша 18/6, пользователь 203/258 с оговоркой, git-гигиена, коммит 0.7 подтверждён.

## 7. Риски
trust≠weight; разрозненное понижение (единый TrustManager); не сломать промоушен 0.2; начальные значения/миграция по origin; `inferred` — какой trust; `promoted` origin/trust=0.8 и promote/unpromote; `system_sources`; `auto_promote`; формулы conflict_penalty/distinct_owner_weight; массовая/ленивая миграция (бэкап+dry-run); pre-existing сессия 203/258 не трогать; 0.9 независима; срок 1–2 дня (урезать миграцию/расширенные тесты, DoD не урезать); Reflection 0.7 не сломать; EdgeService 0.2 не дублировать; answer_trace в 0.8 не влияет; данные Даши/пользователя не менять; коммит 0.7 выполнен.

## 8. Вопросы архитектору (21)
1. Артефакты 0.8: `bug-reports/phase0-08/`? Формат?
2. Что уже есть в коде: `[trust]`/`[promotion]`, trust на ребре, TrustManager, promote/unpromote?
3. Где хранится trust: ребро (metadata/поле/колонка) + агрегат источника (таблица/узел/metadata), не в узле пользователя?
4. Начальные значения по origin; `inferred` — какой trust? инициализация/миграция?
5. Миграция существующих рёбер: массовая/ленивая? бэкап+dry-run?
6. TrustManager: где, что делает, API сообщения от Reflection/materialize/Verifier?
7. Формулы conflict_penalty=0.5 и distinct_owner_weight=0.5?
8. Повышение при независимом подтверждении: что считается, min_distinct_owners=2, distinct_owner_weight=0.5?
9. Промоушен: что уже в 0.2, что добавить; auto_promote=true, system_sources?
10. promoted origin trust=0.8; promote/unpromote — как с trust?
11. inferred origin — какой trust?
12. trust ≠ weight — где weight не трогать, как разделить?
13. Аудит graph_events action="trust_change" или metadata?
14. Тесты: живое изменение, понижение/повышение, промоушен, не сломать 0.2/0.7?
15. Срок 1–2 дня: что урезаем?
16. Синхронизация с 0.7: Reflection conflict_triple/slot → TrustManager; не сломать 0.7.
17. Синхронизация с 0.9: что 0.8 даёт 0.9, DEBT-015/delete_user trust-поля? Порядок/параллельно?
18. Синхронизация с 0.6: answer_trace verdict не влияет на trust в 0.8? Phase 2?
19. Pre-existing сессия d9bc30c6: оставлена, пользователь 203/258, answer_trace=3, sessions=1 — оговорка; 200/258 по отдельной команде? Подтверждаешь?
20. ADR 0.7 за пользователем; 0.8 не блокирует.
21. Коммит 0.7 `146a859` выполнен — подтверждаешь?

**Итог:** 0.8 — минимум trust: живая переменная trust (ребро+агрегат источника), начальные значения по origin, единый TrustManager в EdgeService, trust != weight, промоушен по политике из [trust]/[promotion] (0.2 — связать с живым trust), 3 именованных теста и user=0.5. Не входит Phase 2/0.9/LLM/en/zh. Главные риски — trust≠weight, единое понижение, не сломать 0.2, миграция, inferred. Коммит 0.7 выполнен. Результат — фундамент Phase 2 и 0.9.