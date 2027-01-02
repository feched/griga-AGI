# Griga AGI — домашняя страница

Этот каталог `docs/` — **и есть Obsidian-vault**. Ничего никуда не
копируется: и человек, и агент редактируют одни и те же Markdown-файлы в
репозитории. Obsidian только показывает их с графом ссылок.

> Статус проекта на **02.01.2027**: **Phase 0 (блоки 0.1–0.9) закрыта;
> pre-Phase 1 cleanups (пункты 2/4/5) приняты и закоммичены; следующая —
> Phase 1.**
> Ветка `foundation`: HEAD `6a25a01` = `origin/foundation`;
> `main`/`origin/main` = `985463a`; тег `v0.10.1` → `518569c` (не тронуты).
> Версия пакета — `0.10.1`; новый релиз не присваивался.

## С чего начать

- [[VISION]] — зачем проект и что считаем успехом.
- [[ARCHITECTURE]] — как устроено: граф, активация, генерация, safety.
- [[GLOSSARY]] — термины.
- [[USAGE]] — подробное руководство по запуску, командам и проверкам.
- [[DEBT]] — все нерешённые архитектурные вопросы и инженерные долги.
- [[ROADMAP]] — статус Phase 0 (0.1–0.9), pre-Phase 1 cleanups, план
  Phase 1 и историческая справка v0.4–v0.10.
- [[adr/README|Индекс ADR]] — журнал решений; тексты ADR 0.2–0.9 созданы
  02.01.2027 как ADR-052…059.
- [`README.md`](../README.md) — установка, быстрый старт и обзор.
- [`CHANGELOG.md`](../CHANGELOG.md) — история и фактические итоги
  Phase 0 / pre-Phase 1.

## Текущий срез (02.01.2027)

- **Символическое ядро без LLM:** граф знаний, волна активации, Хебб и
  забывание; 202 декларативных паттерна в
  `griga/perception/parser_patterns.json` (`lexicon` 139, `regex` 43,
  `ontology` 15, `frame` 5; 76 `lexicon.runtime_*`; все `ru`),
  `NodeType.PATTERN` — только системный in-memory граф; realizer v0
  (`ResponsePlan`, эпистемика `know/suppose/unknown`,
  `[generator] backend = "realizer"`), 175 конструкций / 36 интентов,
  Верификатор проверяет текст. LLM-инфраструктура удалена в блоке 0.5
  ([[adr/0055-realizer-no-llm|ADR-055]]). Только русский MVP; `en`/`zh` —
  Phase 2.
- **Трассировка и объяснение (блок 0.6, [[adr/0056-answer-trace|ADR-056]]):**
  `answer_trace` (`NodeType.EVENT`, `kind="answer_trace"`, `service=True`),
  `service`-фильтр, `/why` в `chat` и фраза «объясни, почему ты так
  сказал…», шаблоны `griga/tracing/explain_templates.json`, retention
  `retention_days = 7`, purge трасс сессии после рефлексии, явный свип
  `scripts/sweep_retention.py`.
- **Рефлексия v0 и v1 ([[adr/0051-reflection-v0|ADR-051]],
  [[adr/0057-reflection-v1|ADR-057]]):** пост-сессионный пересмотр M51;
  гештальты (`kind="gestalt"`), «зуд» и приоритет, фон по `is_idle` только
  явным вызовом, сон-реплей по `answer_trace`, частная и общая (анонимные
  агрегаты) рефлексия, двухфазность; `/reflect
  [sleep|background|aggregate|general]` в `chat` и `agent`; фонового цикла
  и таймеров нет (`Environment`/`BackgroundLoop` — заглушки, Phase 1/3).
- **Доверие-минимум (блок 0.8, [[adr/0058-trust-minimum|ADR-058]]):**
  `edges.metadata["trust"]`, `trust_sources` (8-я таблица), `TrustManager`,
  начальные значения по `origin` (1.0 / 0.5 / 0.5 / 0.8 / 0.5), промоушен
  и согласие, аудит `trust_change`, `scripts/migrate_0_8.py`; полная
  trust-модель — Phase 2.
- **ACL, сессии, ресурсы, время, логи (блоки 0.2–0.4, 0.9):**
  `scope`/`origin` и ACL по умолчанию ([[adr/0052-scope-origin-acl|ADR-052]]),
  `SessionMeta`/`SessionRegistry`/`ResourceManager`/`TimeProvider`
  ([[adr/0053-session-metadata|ADR-053]]), relative time, JSONL-логи и
  заглушки `Body`/`Environment` ([[adr/0054-body-v0|ADR-054]]),
  `delete_user.py`, `sweep_retention.py`, `reconcile_slots.py`,
  `check_all.py` ([[adr/0059-phase0-tail-cleanup|ADR-059]]).
- **Проверки:** `pytest -q -o addopts=` — **1530 passed, 0 failed,
  0 skipped**; `pytest -m pg` — **8 passed, 0 skipped** (с тестовой
  PostgreSQL); регрессия 25 — **12 passed**, `total=25 allowed=25 failed=0`,
  baseline `json_sha256=09b0c2a94b2d6199623d08ffc21e1104b88fc53ceb98a5f8ac0e6f3c56e5d64f`
  не перезаписан; `scripts/check_all.py` — `ИТОГ: OK`.
- **Рабочая БД (не менялась в 0.9 и pre-Phase 1, `core_sha256=f4c2e980…`):**
  **8 таблиц** — `edges`, `graph_events`, `nodes`, `resource_pool`,
  `sessions`, `trust_sources`, `user_quotas`, `users`; Даша — **18/6**;
  «пользователь» — **203/258 с оговоркой**: pre-existing открытая сессия
  `d9bc30c6…` не тронута (3 `answer_trace`, `sessions=1`,
  `user_quotas=1`, пул 1/16, карантин 1 ребро / 0 узлов); третий профиль —
  5/4; `temp_users=0`; `NULL scope/origin` — 0/0.
- **Открытые пункты:** тексты ADR 0.2–0.9 созданы 02.01.2027 (ADR-052…059);
  живые документы обновлены 02.01.2027; полный реестр долгов — [[DEBT]]
  (130 уникальных ID, 83 `closed` по отчёту 0.9); коммит 0.9 — `a9ff409`,
  pre-Phase 1 — `6a25a01`.
- **Следующая фаза — Phase 1:** сырой `metadata.source`/`phrase` фактов,
  future-tense парсер, `DEBT-001`/`DEBT-013` и другие пункты из [[DEBT]] и
  `bug-reports/pre-phase1/99-final-report.md`; Phase 2/4 — мультиязычность,
  полная trust-модель, `DEBT-104`, `DEBT-204`, PyYAML-валидация `ci.yml`.

## Карта решений

| Решение | Статус |
|---|---|
| [[adr/0001-ontology\|ADR-001 Онтология]] | accepted |
| [[adr/0002-text-parsing\|ADR-002 Парсинг текста]] | accepted |
| [[adr/0003-activation\|ADR-003 Активация]] | accepted |
| [[adr/0004-generation\|ADR-004 Генерация]] | accepted |
| [[adr/0005-memory-transition\|ADR-005 Память]] | accepted |
| [[adr/0006-module-protocol\|ADR-006 Протокол модулей]] | accepted |
| [[adr/0008-validation\|ADR-008 Валидация]] | accepted |
| [[adr/0009-constructions\|ADR-009 Конструкции]] | accepted |
| [[adr/0010-safety-shell\|ADR-010 Safety shell]] | accepted |
| [[adr/0014-memory-privacy\|ADR-014 Приватность]] | accepted |
| [[adr/0015-scope-v0.1\|ADR-015 Scope v0.1]] | accepted |
| [[adr/0041-language-as-parameter\|ADR-041 Язык сессии]] | accepted |
| [[adr/0042-model-router\|ADR-042 Две модели: Saiga + Qwen]] | accepted (исторический LLM-этап; LLM удалена в 0.5) |
| [[adr/0043-smart-verifier\|ADR-043 Умный Верификатор]] | accepted |
| [[adr/0044-language-aware-verifier\|ADR-044 Верификатор понимает язык]] | accepted |
| [[adr/0045-honest-dialogue\|ADR-045 Честный диалог]] | accepted |
| [[adr/0046-source-aware-perception\|ADR-046 Source-aware perception]] | accepted |
| [[adr/0047-belief-state-and-verifier-granularity\|ADR-047 Belief-state и Верификатор]] | accepted |
| [[adr/0048-azbuka\|ADR-048 Азбука]] | accepted |
| [[adr/0050-context-and-lingering-activation\|ADR-050 Контекст и остаточная активация]] | accepted |
| [[adr/0051-reflection-v0\|ADR-051 Reflection v0]] | accepted |
| [[adr/0052-scope-origin-acl\|ADR-052 Слои scope/origin и матрица ACL]] | accepted (02.01.2027) |
| [[adr/0053-session-metadata\|ADR-053 Контракт метаданных сессии]] | accepted (02.01.2027) |
| [[adr/0054-body-v0\|ADR-054 Время, логи, среда и Тело v0]] | accepted (02.01.2027) |
| [[adr/0055-realizer-no-llm\|ADR-055 Realizer без LLM и эпистемический план ответа]] | accepted (02.01.2027) |
| [[adr/0056-answer-trace\|ADR-056 Семантическая трассировка ответа answer_trace]] | accepted (02.01.2027) |
| [[adr/0057-reflection-v1\|ADR-057 Рефлексия v1: гештальты, фон, сон-реплей, частная и общая]] | accepted (02.01.2027) |
| [[adr/0058-trust-minimum\|ADR-058 Доверие (минимум): trust, TrustManager, промоушен, миграция]] | accepted (02.01.2027) |
| [[adr/0059-phase0-tail-cleanup\|ADR-059 Хвосты Phase 0: мёртвый код, декларативные паттерны, delete_user, retention, reconcile, CI]] | accepted (02.01.2027) |
| ADR-011 Лицензия | TBD → [[DEBT#A. Архитектурные решения (ADR)\|DEBT-001]] |
| ADR-012 Один агент с ролями | TBD → DEBT-002 |
| ADR-013 Причинность | TBD → DEBT-003 |

Пропуск ADR-007 сохранён (`DEBT-004` закрыт в 0.9). ADR-042 относится к
историческому этапу LLM-стилизации; текущий режим — realizer без LLM
([[adr/0055-realizer-no-llm|ADR-055]]).

## Как мы работаем одновременно

1. Vault открывается как папка `H:\GRISHA\griga-v01\docs`.
2. Правки — обычные Markdown-файлы; их видит и Obsidian, и агент.
3. Git — источник истины: `git pull` перед работой, `git commit` после.
4. Не создавай копии документов «для Obsidian» — редактируй оригинал.
5. Служебная папка `.obsidian/` в git не попадает (в `.gitignore`).

## Быстрые ссылки на код и отчёты

- `README.md` в корне — установка, быстрый старт, обзор возможностей.
- `docs/USAGE.md` — команды, конфиг, скрипты и проверки.
- `docs/ROADMAP.md` — Phase 0 / pre-Phase 1 / Phase 1 / история.
- `docs/DEBT.md` — реестр долгов (130 уникальных ID, 83 `closed`).
- `scripts/check_all.py` — единая проверка проекта.
- `griga/interfaces/reflect_cli.py` — общий обработчик `/reflect` для
  `chat` и `agent`.
- `docs/reports/REFLECTION_V0_REPORT.md` — отчёт Reflection v0 (M51).
- `bug-reports/phase0-09/99-final-report.md` — итог Phase 0 (блок 0.9).
- `bug-reports/pre-phase1/99-final-report.md` — итог pre-Phase 1 (2/4/5).
- `interfaces/README.md` — agent-style CLI и ярлыки.
- `eval/README.md` — eval-набор; `eval/multi_turn/README.md` —
  многоходовые сценарии.
- `CHANGELOG.md` — что вошло в релиз и `[Unreleased]`.

## Открытые вопросы

Все долги собраны в [[DEBT]]. Если нашёл новый `TBD` — добавь строку туда
и, если вопрос архитектурный, заведи ADR по правилам `adr/README.md`
(номера 0052+ уже заняты ADR-052…059).
