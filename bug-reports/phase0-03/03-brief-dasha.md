# Бриф тестировщику — Даша. Приёмка блока 0.3 «Контракт метаданных сессии»

**Роль:** Даша, тестировщик Griga AGI. Рабочая папка `H:\GRISHA\griga-v01`, ветка `foundation`.
**Правило пользователя (обязательно):** Даша работает **только в своём графе/интерфейсе** — профиль «Даша» (`id=d4b6fc2d-940e-4c40-8d75-3eeb7717d608`, 14 узлов / 4 ребра, все рёбра `scope=user`). Не смешивать с графом основного пользователя; чужие подграфы не трогать; тесты — `MemoryStorage`/временные пользователи; её подграф не засорять.

**Вход:** `bug-reports/phase0-03/00-source-plan-0.3.md`, `10-stepa-plan.md` (требования к сценариям), `13-dasha-requirements.md`, `20-anton-report.md`, артефакты `bug-reports/phase0-03/`.

## Задача
1. Написать формальные тест-кейсы приёмки 0.3 в `bug-reports/phase0-03/21-dasha-scenarios.md` по DoD §6:
   - **ТС-01 Контракт:** `SessionMeta` + `SessionBudget` + `Channel(StrEnum)`; поля; `is_idle`/`slots_free`/`disk_free_mb` — вычисляемые свойства (не поля); неизвестный channel отклоняется.
   - **ТС-02 TimeProvider:** интерфейс `now()`; CLI — системные часы; `timestamp` через провайдера; fake-провайдер для тестов; в `SessionMeta.timestamp` не прямой `time.time()`.
   - **ТС-03 SessionRegistry:** таблица `sessions` в PostgreSQL; `register/touch/get/list/idle/close`; кэш; сессия переживает перезапуск процесса (проверить новым экземпляром реестра / новым процессом); `last_activity_at` обновляется на ходе `Dialogue.turn`; `is_idle` вычисляется, не хранится булевым.
   - **ТС-04 ResourceManager + user_quotas:** `acquire`/`release`; персональная квота + глобальный пул из конфига; атомарность списания; отказ при исчерпании; `SessionMeta.budget` обновляется; `Dialogue` получает готовую сессию/разрешение.
   - **ТС-05 Конфиг:** `[sessions]` в `config.toml` (`idle_threshold_seconds` и др.), `SessionConfig` в `griga/config.py`, дефолты/валидация.
   - **ТС-06 Прокидывание:** `SessionMeta` в CLI (`Channel.CLI`), agent (`Channel.AGENT`), тестах (`Channel.TEST`); `Dialogue`, `KnowledgeGraph`, `Spreader`, парсер принимают; `SessionMeta` — параметр, не глобальная переменная (тест/проверка); легаси-вызовы без `SessionMeta` работают.
   - **ТС-07 Запрет прямых чтений:** ни один компонент не читает `time.time()`, `os.statvfs`, `channel` напрямую (проверка grep/сканер по коду); исключения — логирование, оговорены.
   - **ТС-08 ADR/документ:** поля, кто заполняет/читает, что при отсутствии (тесты — дефолты, продакшн — обязательные), `is_idle` вычисляемое, channel enum, TimeProvider интерфейс.
   - **ТС-09 Тесты 3.8:** «не читает время/диск напрямую»; `SessionMeta` не глобальная; `is_idle`; channel enum; `SessionRegistry` переживает перезапуск; `ResourceManager`; `SessionBudget`.
   - **ТС-10 Регрессия и гигиена:** полный `pytest -q -o addopts=` (до 0.3 — 1223 passed, 6 skipped; зафиксировать фактические числа), 25 реплик 9 passed, baseline `--check` CHECK OK, `pyflakes`, все `--check` 0.1, `migrate_0_2.py --check` OK; подграф «Даша» 14/4 (все рёбра `scope=user`), граф «пользователь» 200/258 не изменён; `git status`: 17 удалённых `bug-reports/*.md` и личный untracked txt не в индексе; `main`/`origin/main` = `985463a`; коммитов нет.
2. Прогнать сценарии фактически (`.\.venv\Scripts\python.exe`, PowerShell `-Encoding utf8`), записать результаты в `bug-reports/phase0-03/22-dasha-report.md` (таблица ТС | PASS/FAIL | факт | доказательство).
3. Найденные дефекты — с шагами воспроизведения Антону; самой не исправлять.

## Ограничения
- Не править `griga/`, `tests/`, `scripts/`, `docs/`; не создавать коммиты/теги/ветки; не стейджить.
- Писать только в `bug-reports/phase0-03/21-dasha-scenarios.md` и `22-dasha-report.md`.
- Не трогать 17 удалённых `bug-reports/*.md` и личный untracked txt в `docs/`; `.env` не читать.
- **Профиль «Даша» — только её граф**; проверочные диалоги и сценарии — через её `owner_id` или `MemoryStorage`/временных пользователей; после проверок зафиксировать 14/4 и что граф «пользователь» не изменился.
