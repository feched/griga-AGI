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

## Phase 0 (0.2–0.9): ADR-статусы (блок 0.9)

- **ADR 0.2–0.8 отсутствуют** — файлов в `docs/adr/` нет; текст пишет пользователь.
  Входы/проекты: `bug-reports/phase0-02/12-adr-input.md` … `bug-reports/phase0-08/12-adr-input.md`.
  Отсутствие текста не блокировало 0.2–0.8 и закрытие Phase 0 (0.9).
- **ADR 0.9** — вход/проект решений: `bug-reports/phase0-09/12-adr-input.md`
  (индекс Phase 0 и вход 0.9; не текст ADR; номер не назначен — за пользователем).
- Пропуск **ADR-007** сохранён (DEBT-004 закрыт в 0.9); номера 0052+ не занимать
  без решения пользователя.
- Существующие ADR-041–048, 050, 051 — accepted; их тексты не изменялись.

## Ближайшие недостающие решения для v0.1

- **ADR-013** — причинность для v0.1 не блокирует: в scope только `это`,
  `часть`, `свойство`, `связано_с` и глагольные рёбра уровня 0.
