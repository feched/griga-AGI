# Отчёты по багам BUG-001…BUG-020

- BUG-001…BUG-007 — сессия 24.12.2026;
- BUG-008…BUG-011 — сессия 25.12.2026 (лог `logs/session_2026-12-25_00-10-38.txt`);
- BUG-012…BUG-015, BUG-020 — пакет Dialogue P0, 27.12.2026 (лог
  `logs/session_2026-12-27_20-20-09.txt`), ветка `feature/dialogue-p0`, тег
  `v0.10.1-dialogue-p0`; сводный отчёт — `docs/reports/DIALOGUE_P0_REPORT.md`.

Ветка `feature/dialogue-p0`; пакет BUG-008…011 закоммичен в `d9278d2`.

## Таблица отчётов

| Баг | Тема | Отчёт |
|---|---|---|
| BUG-001 | Арбитр на ничьей 0–0 выбирает symbolic вместо LLM | [bug-001-arbiter-tie-break.md](bug-001-arbiter-tie-break.md) |
| BUG-002 | Нет интента «приглашение рассказать» | [bug-002-invite-narrative.md](bug-002-invite-narrative.md) |
| BUG-003 | «супер» перед наречием даёт эмоцию «радость» | [bug-003-super-intensifier-emotion.md](bug-003-super-intensifier-emotion.md) |
| BUG-004 | «За что ты рад?» → ответ о себе, не о причине | [bug-004-za-chto-rad-cause.md](bug-004-za-chto-rad-cause.md) |
| BUG-005 | «А причем тут я?» → «Это узел.» | [bug-005-prichyom-ya-end-to-end.md](bug-005-prichyom-ya-end-to-end.md) |
| BUG-006 | «причем тут я?» не парсится (`no_fact`) | [bug-006-prichyom-ya-parsing.md](bug-006-prichyom-ya-parsing.md) |
| BUG-007 | Fallback `ответить_прямо` подставляет случайный узел | [bug-007-fallback-random-node.md](bug-007-fallback-random-node.md) |
| BUG-008 | Арбитр 0–0 выбирает мусорный `ack_property` | [bug-008-weak-ack-arbiter.md](bug-008-weak-ack-arbiter.md) |
| BUG-009 | «намерен/собираюсь/хочу/готов + инфинитив» → `has_property` | [bug-009-modal-invitation.md](bug-009-modal-invitation.md) |
| BUG-010 | Qwen вставляет китайский: промпт + CJK-retry (вариант b) | [bug-010-qwen-cjk-retry.md](bug-010-qwen-cjk-retry.md) |
| BUG-011 | Guard `why_no_facts` блокирует честный LLM | [bug-011-honest-why-llm.md](bug-011-honest-why-llm.md) |
| BUG-012 | Долгий ход: таймаут 60 с, 28 фактов в промпте, LLM для `narrative_start` | [bug-012-dialogue-speed.md](bug-012-dialogue-speed.md) |
| BUG-013 | Галлюцинация «ты ведь магазин продуктов» после BUG-014 | [bug-013-shop-hallucination.md](bug-013-shop-hallucination.md) |
| BUG-014 | `related_to` больше не catch-all: онтология + weak | [bug-014-related-to-ontology.md](bug-014-related-to-ontology.md) |
| BUG-015 | Негация идентичности не ретрактит ребро роли | [bug-015-identity-negation.md](bug-015-identity-negation.md) |
| BUG-020 | «Создатель» подставляется в приветствие по умолчанию | [bug-020-default-creator.md](bug-020-default-creator.md) |

## Общая проверка

Команда:

```powershell
.venv\Scripts\python.exe -m pytest -o addopts="" -q -p no:warnings
```

- После BUG-001…007: `1027 passed, 6 skipped` (75.10 s).
- После BUG-008…011: `1118 passed, 6 skipped` (76.15 s, `EXIT=0`).
- Отдельный прогон новых тестов BUG-008…011 + ключевых регрессий: `117 passed`.
- После Dialogue P0 (BUG-012…015, 020): `1166 passed, 6 skipped` (77.57 s);
  `run_eval` — `20/20`; `run_multi_turn` — `64/64` (инварианты графа `2/2`);
  новые тесты P0 (5 файлов) — `35 passed`.

Сквозной сценарий BUG-001…007:

```text
T1 «давай я расскажу тебе как прошел мой день. супер подробно»
   intent: начать_рассказ | response: Расскажи, я слушаю.
T2 «за что ты рад?»
   intent: answer_why    | response: Я не знаю, почему это произошло.
T3 «а причем тут я?»
   intent: уточнить      | response: Не совсем понял. Уточни, о чём речь?
```

Гейты BUG-008…011:

```text
«я намерен с тобой наконец-то поговорить»
  без LLM: small_talk | «Давай поговорим. О чём хочешь поболтать?»
  с LLM:   small_talk | «Окей, давай поговорим! Чем конкретно тебя интересует?»

«почему ты снова отключил ллм?» (честный LLM-ответ)
  answer_why | «Извините, но у меня нет информации о том, что я отключал что-либо…»

«за что ты рад?» (выдуманная LLM эмоция)
  answer_why | «Я не знаю, почему это произошло.»
```

## Изменённые файлы кода

- `griga/dialogue.py` — BUG-001, BUG-004, BUG-008, BUG-011;
- `griga/perception/models.py` — BUG-006, BUG-009;
- `griga/perception/parser.py` — BUG-003, BUG-004, BUG-006, BUG-009;
- `griga/speech/intents.py` — BUG-002, BUG-006, BUG-009;
- `griga/speech/generator.py` — BUG-007;
- `griga/speech/language.py` — BUG-010;
- `griga/speech/stylist.py` — BUG-010;
- `config.toml`, `griga/config.py`, `griga/dialogue.py` — BUG-012;
- `griga/perception/parser.py`, `griga/perception/models.py` — BUG-014;
- `griga/perception/materialize.py` — BUG-015;
- `griga/speech/generator.py` — BUG-020;
- `tests/test_m42_model_choice.py` — BUG-012 (порог timeout 20 с).

## Тестовые файлы

- `tests/test_m47_5_arbiter.py` — BUG-001 (+5 тестов);
- `tests/test_bug_002_invite_narrative.py` — BUG-002 (4 теста);
- `tests/test_bug_003_super_emotion.py` — BUG-003 (5 тестов);
- `tests/test_bug_004_za_chto_rad.py` — BUG-004 (6 тестов);
- `tests/test_bug_005_prichyom_ya.py` — BUG-005 (2 теста);
- `tests/test_bug_006_prichyom_parsing.py` — BUG-006 (5 параметров + 2 теста);
- `tests/test_bug_007_fallback_node.py` — BUG-007 (3 теста);
- `tests/test_bug_008_weak_ack_arbiter.py` — BUG-008 (8 тестов);
- `tests/test_bug_009_modal_invitation.py` — BUG-009 (40 тестов);
- `tests/test_bug_010_qwen_cjk.py` — BUG-010 (13 тестов);
- `tests/test_bug_011_honest_why_llm.py` — BUG-011 (30 тестов);
- `tests/test_bug_012_speed.py` — BUG-012 (8 тестов);
- `tests/test_bug_014_related_to.py` — BUG-014 (7 тестов);
- `tests/test_bug_015_identity_negation.py` — BUG-015 (11 тестов);
- `tests/test_bug_020_default_creator.py` — BUG-020 (9 тестов);
- `tests/integration/test_p0_session.py` — BUG-013 + P0-сценарий (5 тестов).

Папка `bug-reports/` временная — её можно удалить целиком, на код и тесты это не повлияет.
