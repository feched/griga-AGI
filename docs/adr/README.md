# ADR — журнал архитектурных решений

| ID      | Название                                        | Статус             | Файл                                                     |
| ------- | ----------------------------------------------- | ------------------ | -------------------------------------------------------- |
| ADR-001 | Онтология графа                                 | accepted           | [`0001-ontology.md`](0001-ontology.md)                   |
| ADR-002 | Построение графа из текста                      | accepted           | [`0002-text-parsing.md`](0002-text-parsing.md)           |
| ADR-003 | Активация и обучение                            | accepted           | [`0003-activation.md`](0003-activation.md)               |
| ADR-004 | Генерация текста: намерения и конструкции       | accepted           | [`0004-generation.md`](0004-generation.md)               |
| ADR-005 | Переход из рабочей памяти в долговременную      | accepted           | [`0005-memory-transition.md`](0005-memory-transition.md) |
| ADR-006 | Протокол взаимодействия модулей                 | accepted           | [`0006-module-protocol.md`](0006-module-protocol.md)     |
| ADR-007 | —                                               | отсутствует        | —                                                        |
| ADR-008 | Валидация графа (защита от взрыва)              | accepted           | [`0008-validation.md`](0008-validation.md)               |
| ADR-009 | Банк конструкций (генерация v0.1)               | accepted           | [`0009-constructions.md`](0009-constructions.md)         |
| ADR-010 | Safety-пороги, approval-gate                    | accepted           | [`0010-safety-shell.md`](0010-safety-shell.md)           |
| ADR-011 | Лицензия                                        | TBD                | —                                                        |
| ADR-012 | Один агент с ролями                             | TBD (решено: один) | —                                                        |
| ADR-013 | Причинность и заземление                        | TBD                | —                                                        |
| ADR-014 | Память и приватность (мультипользовательскость) | accepted           | [`0014-memory-privacy.md`](0014-memory-privacy.md)       |
| ADR-015 | Scope v0.1                                      | accepted           | [`0015-scope-v0.1.md`](0015-scope-v0.1.md)               |
| ADR-041 | Язык — параметр сессии                          | accepted           | [`0041-language-as-parameter.md`](0041-language-as-parameter.md) |
| ADR-042 | Две локальные модели: Saiga + Qwen              | accepted           | [`0042-model-router.md`](0042-model-router.md)           |
| ADR-043 | Умный Верификатор: self-модель и кореференция   | accepted           | [`0043-smart-verifier.md`](0043-smart-verifier.md)       |
| ADR-044 | Верификатор, который понимает язык              | accepted           | [`0044-language-aware-verifier.md`](0044-language-aware-verifier.md) |
| ADR-045 | Честный диалог: речь не становится фактом       | accepted           | [`0045-honest-dialogue.md`](0045-honest-dialogue.md)     |
| ADR-046 | Source-aware perception: текст знает, кто его произвёл | accepted      | [`0046-source-aware-perception.md`](0046-source-aware-perception.md) |
| ADR-047 | Belief-state, ретракция и гранулярность Верификатора | accepted      | [`0047-belief-state-and-verifier-granularity.md`](0047-belief-state-and-verifier-granularity.md) |
| ADR-048 | Азбука: понимание языка через знания | accepted | [`0048-azbuka.md`](0048-azbuka.md) |
| ADR-050 | Контекст и остаточная активация (M50) | accepted | [`0050-context-and-lingering-activation.md`](0050-context-and-lingering-activation.md) |
| ADR-051 | Reflection v0 — пост-сессионный пересмотр графа (M51) | accepted | [`0051-reflection-v0.md`](0051-reflection-v0.md) |
| ADR-052 | Слои scope/origin и матрица ACL (блок 0.2)     | accepted           | [`0052-scope-origin-acl.md`](0052-scope-origin-acl.md)   |
| ADR-053 | Контракт метаданных сессии (блок 0.3)           | accepted           | [`0053-session-metadata.md`](0053-session-metadata.md)   |
| ADR-054 | Время, логи, среда и Тело v0 (блок 0.4)         | accepted           | [`0054-body-v0.md`](0054-body-v0.md)                     |
| ADR-055 | Realizer без LLM и эпистемический план ответа (блок 0.5) | accepted | [`0055-realizer-no-llm.md`](0055-realizer-no-llm.md)     |
| ADR-056 | Семантическая трассировка ответа answer_trace (блок 0.6) | accepted | [`0056-answer-trace.md`](0056-answer-trace.md)           |
| ADR-057 | Рефлексия v1: гештальты, фон, сон-реплей, частная и общая (блок 0.7) | accepted | [`0057-reflection-v1.md`](0057-reflection-v1.md) |
| ADR-058 | Доверие (минимум): trust, TrustManager, промоушен, миграция (блок 0.8) | accepted | [`0058-trust-minimum.md`](0058-trust-minimum.md) |
| ADR-059 | Хвосты Phase 0: мёртвый код, декларативные паттерны, delete_user, retention, reconcile, CI (блок 0.9) | accepted | [`0059-phase0-tail-cleanup.md`](0059-phase0-tail-cleanup.md) |

## Phase 0 (0.2–0.9): ADR созданы (02.01.2027)

- **Все 8 ADR Phase 0 приняты и созданы 02.01.2027:** ADR-052 … ADR-059
  (ссылки на файлы — в таблице выше и в `docs/adr/0052-scope-origin-acl.md` …
  `docs/adr/0059-phase0-tail-cleanup.md`).
- Тексты опираются на входы блоков (`bug-reports/phase0-02/12-acl-input.md` …
  `bug-reports/phase0-09/12-adr-input.md`) и финальные отчёты/контракты 0.2–0.9;
  отражены фактические итоги: D-05 закрыт в 0.9, `delete_user`/DEBT-015,
  202 паттерна парсера, 1518 passed при закрытии 0.9 и 1530 passed / `-m pg`
  8 passed после pre-Phase 1, baseline `09b0c2a9…` не перезаписан.
- Пропуск **ADR-007** сохранён (номер не занимается).
- **ADR-051** не изменялся; существующие ADR-001…051 не переписывались.
- Живые доки (`README.md`, `CHANGELOG.md`, `docs/USAGE.md`, `docs/Home.md`,
  `docs/VISION.md`, `docs/ROADMAP.md`) обновлены 02.01.2027.

## Ближайшие недостающие решения для v0.1

- **ADR-013** — причинность для v0.1 не блокирует: в scope только `это`,
  `часть`, `свойство`, `связано_с` и глагольные рёбра уровня 0.
