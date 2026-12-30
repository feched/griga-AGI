# Бриф архитектору — Стёпа. Блок 0.3 «Контракт метаданных сессии»

**Роль:** Стёпа, архитектор Griga AGI. Рабочая папка `H:\GRISHA\griga-v01`, ветка `foundation` (HEAD `9041c4e`, тег `v0.10.1` → `518569c`, `main`/`origin/main` = `985463a`).
**Вход:** `bug-reports/phase0-03/00-source-plan-0.3.md`; артефакты 0.1–0.2 (`bug-reports/phase0-01/`, `bug-reports/phase0-02/`, `12-acl-input.md`, `14-known-limitations.md`); репозиторий.

## Задача
Превратить план пользователя 0.3 в подробный архитектурный план для Антона и требования к сценариям Даши. Ответить на 13 вопросов архитектору (раздел 8 плана) с обоснованием и конкретикой (файлы/классы/функции/DDL/команды).

**Обязательные решения:**
1. **Артефакты 0.3:** папка `bug-reports/phase0-03/` (предлагается: `10-stepa-plan.md`, `11-session-contract.md`, `12-adr-input.md` — заготовка/вход для ADR, сам ADR пишет пользователь? по плану ADR входит в блок — уточни, кто пишет; `13-dasha-requirements.md`).
2. **`SessionMeta`/`SessionBudget`/`Channel`:** dataclass vs pydantic; где живут (`griga/session/`?), поля/дефолты/валидация (неизвестный channel отклонять — ошибка); вычисляемые `is_idle`, `slots_free`, `disk_free_mb`; как `budget` попадает в `SessionMeta`.
3. **`TimeProvider`:** интерфейс и реализации (`SystemTimeProvider` для CLI, `FakeTimeProvider` для тестов); где живут; кто создаёт; как передаётся.
4. **`SessionRegistry`:** DDL `sessions`; кэш (write-through vs инвалидация); поведение при перезапуске; `register/touch/get/list/idle/close`; кто и когда обновляет `last_activity_at` (начало/конец `Dialogue.turn`); связь с 0.2 (`owner_id`/`session_id` в `graph_events`) и `SessionEpisode`.
5. **`ResourceManager` + `user_quotas`:** DDL; атомарность (`UPDATE ... WHERE used + cost <= limit`) без транзакций (DEBT-101); глобальный пул из `config.toml`; поведение при исчерпании; `acquire`/`release`; место в `Dialogue`/CLI (Dialogue получает готовую сессию/разрешение, не списывает сам); backfill из `users.metadata`?
6. **`[sessions]` в `config.toml`:** `idle_threshold_seconds`, `idle_check_interval_seconds`, глобальный пул (слоты/диск); `SessionConfig` в `griga/config.py`; дефолты; валидация.
7. **Прокидывание во все точки входа:** `cli.py` (`Channel.CLI`), `agent.py` (`Channel.AGENT`), тесты (`Channel.TEST`); `Dialogue`, `KnowledgeGraph`, `Spreader`, парсер — сигнатуры параметра `session_meta=None` (легаси/тесты) vs обязательный в продакшне; как не сломать 1223 теста и 25 реплик.
8. **Запрет прямых `time.time()`/`os.statvfs`/`channel`:** где сейчас есть (собрать список в коде по grep, что из этого трогаем, что исключение-логирование); формат проверки (grep-тест/сканер или runtime-mock).
9. **ADR:** что фиксируем (поля, кто заполняет/читает, дефолты в тестах/обязательность в продакшне, `is_idle` вычисляемое, channel enum, TimeProvider интерфейс). Кто пишет ADR — уточнить: по общему правилу ADR пишет пользователь; ты готовишь `12-adr-input.md` или текст ADR по плану.
10. **Тесты (3.8):** кто пишет (Антон — pytest; Даша — формальные сценарии), перечень, что считается «зелёным»; тест «SessionMeta не глобальная» — как проверять; «SessionRegistry переживает перезапуск» — на PostgreSQL или MemoryStorage? (учесть D-04 из 0.2: `[pg]`-тесты).
11. **Срок 1–2 дня:** реален? что урезаем, что нет (DoD).
12. **Синхронизация с 0.2:** `12-acl-input.md` §5a («постоянные факты → scope=user») не конфликтует; `SessionMeta` не трогает scope; `owner_id`/`session_id` из 0.2 не дублировать.
13. **D-01 (DEBT-260) / D-05** — не в 0.3. Отметить, что не трогаем.

**Ограничения:** не правишь код и не коммитишь; не трогаешь `main`, 17 удалённых `bug-reports/*.md`, личный untracked txt в `docs/`, `.env`. Пиши только в `bug-reports/phase0-03/` (`10-stepa-plan.md` + доп. файлы). **Профиль «Даша» — только её граф** (не смешивать с графом основного пользователя); сценарии Даши — в `13-dasha-requirements.md`.

**Результат:** `bug-reports/phase0-03/10-stepa-plan.md` — самодостаточный план с решениями по 13 вопросам, схемой изменений, задачами Антону, требованиями к Даше, рисками и DoD-чек-листом.
