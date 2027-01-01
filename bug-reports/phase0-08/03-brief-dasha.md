# Бриф тестировщику — Даша. Приёмка блока 0.8 «Доверие (минимум)»

**Роль:** Даша, тестировщик Griga AGI. Рабочая папка `H:\GRISHA\griga-v01`, ветка `foundation`, HEAD `146a859` = origin/foundation (0.7 закоммичен/запушен); `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c`.

**Правило пользователя:** работать только в своём графе/консоли — профиль «Даша» (`d4b6fc2d-940e-4c40-8d75-3eeb7717d608`), не смешивать с «пользователем»/чужими подграфами. Эталон: **Даша 18/6**; три профиля; NULL scope/origin 0/0; **«пользователь» 203/258** с оговоркой о pre-existing живой сессии `d9bc30c6…` (3 `answer_trace`, 1 quarantine-ребро, 10 graph_events, sessions_total=1, quota=1, pool 1/16 — не удалять/не закрывать/не менять!). Новые `trust`/`trust_sources` уже применены миграцией 0.8 к рабочей БД: **8 таблиц**, `edges_missing_trust=0`, `trust_sources_count=8`; НЕ применять `--apply`/миграцию к рабочей БД повторно; для проверок миграции использовать `--check`/`--dry-run` и `MemoryStorage`/временные пользователи с очисткой. Не менять графы/сессию пользователя и Даши.

**Вход:** `bug-reports/phase0-08/00-source-plan-0.8.md`, `10-stepa-plan.md`, `11-0-8-contract.md`, `12-adr-input.md`, `13-dasha-requirements.md` (ТС-01…ТС-14 — чек-лист), `20-anton-report.md`, код/тесты на HEAD `146a859` + рабочие изменения 0.8.

## Задача
1. Написать формальные тест-кейсы в `bug-reports/phase0-08/21-dasha-scenarios.md` по всем ТС-01…ТС-14.
2. Фактически прогнать все ТС (PowerShell `-Encoding utf8`, `.\.venv\Scripts\python.exe`, из корня `H:\GRISHA\griga-v01`):
   - living `trust`: `edges.metadata["trust"]` + `trust_sources` (не USER-узел), `Edge.weight` не тронут; initial `system=1.0`/`user=0.5`/`legacy=0.5`/`promoted=0.8`/`inferred=0.5`, новый пользователь=0.5;
   - `TrustManager`/`EdgeService`: `base=min(1, distinct_owner_weight*distinct_owners)`, конфликт `* conflict_penalty=0.5` идемпотентно, повышение только новый валидный `owner_id` (UUID), `min_distinct_owners=2`, `promoted=0.8`, `unpromote=0.5`, `trust≠weight`; `Reflection`/`materialize` только сообщают (`report_conflict`), `conflict_slot` не штрафует, `Verifier` read-only, `answer_trace` не влияет;
   - промоушен: threshold 0.7 + distinct owners + нет конфликта/ретракции + согласие (consent tri-state, совместимость 0.2); `auto_promote`/`require_manual_confirm`/`system_sources`; системные вне промоушена; ручной `promote`/`unpromote` 0.2 не сломан; аудит `graph_events action="trust_change"`;
   - **три именованных теста дополнений DoD:** недоверенный источник (`trust<min_trust`/один owner_id/конфликт) не попадает в general, остаётся в quarantine; доверенный (`trust>=min_trust` + `min_distinct_owners>=2` + нет конфликта + согласие) → `global`, `origin="promoted"`, trust 0.8; новый пользователь получает `user=0.5` — стартовый дефолт, живёт и меняется, не «особый» trust и не «скептичность» (Phase 2);
   - миграция: `scripts/migrate_0_8.py --check`/`--dry-run` (не `--apply` на рабочей БД), идемпотентность, бэкап-файл/целостность, без потери данных, trust_sources/8 таблиц; существующие 0.2/0.7 не сломаны;
   - полный pytest, регрессия 25/baseline не перезаписан, `[pg]` 7 passed/skip, pyflakes, migrate_0_2/0_8 `--check`, все `--check` 0.1, test_0_3_no_direct, grep LLM, SQL-сверка, git-гигиена.
3. Записать результаты и доказательства в `bug-reports/phase0-08/22-dasha-report.md`: таблица `ТС | PASS/FAIL | факт | доказательство` + фрагменты. PASS только при полном воспроизводимом выполнении; частичное = FAIL; skip — непроверенное, не PASS. Дефекты — с шагами воспроизведения; сама не исправлять.

**Ограничения:** не править код/тесты/конфиг/`docs/`; писать только `21-dasha-scenarios.md` и `22-dasha-report.md`; не коммитить/не стейджить; не трогать `main`/тег/17 удалённых/личный txt/`.env`; не удалять/не закрывать живую сессию `d9bc30c6…` и не менять её данные; не копировать сырые личные тексты из logs — только пути/схемы/счётчики/хэши; SQL-снимок до/после должен совпасть (с учётом уже применённой миграции и 8 таблиц).

В финале верни: итог по ТС (PASS/FAIL), найденные дефекты с шагами, фактические числа pytest/регрессии/pg/SQL/миграции, статус отчётов 21/22 и подтверждение неизменности графов/сессии.