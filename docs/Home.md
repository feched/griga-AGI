# Griga AGI — домашняя страница

Этот каталог `docs/` — **и есть Obsidian-vault**. Ничего никуда не
копируется: и человек, и агент редактируют одни и те же Markdown-файлы в
репозитории. Obsidian только показывает их с графом ссылок.

> Статус проекта: **v0.9.1** (24.12.2026).

## С чего начать

- [[VISION]] — зачем проект и что считаем успехом.
- [[ARCHITECTURE]] — как устроено: граф, активация, генерация, safety.
- [[GLOSSARY]] — термины.
- [[USAGE]] — подробное руководство по запуску и демо.
- [[DEBT]] — все нерешённые архитектурные вопросы и инженерные долги.
- [[ROADMAP]] — план релизов: M49 «языки» (v0.8.0), M50 «контекст и остаточная активация» (v0.9.0, фикс роутера v0.9.1), M51 «выводы» (planned).

## Текущий срез v0.9.1 (24.12.2026)

- Гибрид: символическое ядро (граф, волна активации, парсер,
  Верификатор) + локальная LLM только как стилист (Saiga/Qwen).
- `pytest`: **995 passed, 6 skipped** (6 replay-тестов M46/M47.2/M48 без
  локальных логов); `pytest -k "hallucination"`: 13 passed;
  `run_eval`: 20/20; `run_multi_turn`: 64/64, инварианты графа 2/2.
- Открытые долги: 58 записей `open`/`partial` в [[DEBT]], включая 8 P1
  (`DEBT-001`, `DEBT-003`, `DEBT-007`, `DEBT-013`, `DEBT-015`,
  `DEBT-101`, `DEBT-102`, `DEBT-112`).
- Текущая веха: M51 «выводы» — planned; M50.1 — закрыта в v0.9.1.
- [[adr/README|Индекс ADR]] — журнал решений.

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
| [[adr/0042-model-router\|ADR-042 Две модели: Saiga + Qwen]] | accepted |
| [[adr/0043-smart-verifier\|ADR-043 Умный Верификатор]] | accepted |
| [[adr/0044-language-aware-verifier\|ADR-044 Верификатор понимает язык]] | accepted |
| [[adr/0045-honest-dialogue\|ADR-045 Честный диалог]] | accepted |
| [[adr/0046-source-aware-perception\|ADR-046 Source-aware perception]] | accepted |
| [[adr/0047-belief-state-and-verifier-granularity\|ADR-047 Belief-state и Верификатор]] | accepted |
| [[adr/0048-azbuka\|ADR-048 Азбука]] | accepted |
| [[adr/0050-context-and-lingering-activation\|ADR-050 Контекст и остаточная активация]] | accepted |
| ADR-011 Лицензия | TBD → [[DEBT#A. Архитектурные решения (ADR)\|DEBT-001]] |
| ADR-012 Один агент с ролями | TBD → DEBT-002 |
| ADR-013 Причинность | TBD → DEBT-003 |

## Как мы работаем одновременно

1. Vault открывается как папка `H:\GRISHA\griga-v01\docs`.
2. Правки — обычные Markdown-файлы; их видит и Obsidian, и агент.
3. Git — источник истины: `git pull` перед работой, `git commit` после.
4. Не создавай копии документов «для Obsidian» — редактируй оригинал.
5. Служебная папка `.obsidian/` в git не попадает (в `.gitignore`).

## Быстрые ссылки на код

- `README.md` в корне — запуск, CLI, визуализатор, eval.
- `interfaces/README.md` — agent-style CLI и ярлыки.
- `eval/README.md` — как устроен eval-набор.
- `CHANGELOG.md` — что вошло в релиз.

## Открытые вопросы

Все долги собраны в [[DEBT]]. Если нашёл новый `TBD` — добавь строку туда
и, если вопрос архитектурный, заведи ADR.
