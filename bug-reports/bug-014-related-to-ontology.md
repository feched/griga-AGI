# BUG-014 — `related_to` больше не catch-all: онтология отношений + weak

## Причина

В парсере типовые глагольно-предложные связи («ходили в магазин», «приехал в пятницу», «у меня есть квартира») падали в общий `RELATED_TO`. В логе хода 3 это дало ~23 `related_to`-ребра, в том числе `пользователь — магазин`, который затем попадал в LLM-факты и провоцировал галлюцинацию.

## Что изменено (было → стало)

| Файл | Было | Стало | Почему |
|---|---|---|---|
| `griga/perception/models.py` | у `Statement` не было признаков вида/слабости | добавлены `RELATION_METADATA_KIND = "kind"`, `RELATION_METADATA_WEAK = "weak"`, `WEAK_RELATION_WEIGHT = 0.1`, свойства `Statement.is_weak`, `Statement.relation_kind` | единый контракт weak-метки для BUG-012/015, без смены enum |
| `griga/perception/parser.py` | все глагольно-предложные связи → `RELATED_TO` без вида | онтология видов: `ходить_в`, `приехать_в`, `бывать_в`, `жить_в`, `работать_в`, `любить`, `иметь`, `общая_связь` (`_ONTOLOGY_KIND_*`); `_verb_ontology_metadata(lemma, preposition, case)` и `_verb_relation` выставляют `metadata["kind"]` и `weak` | правила строятся по грамматическому паттерну (лемма глагола + предлог + падеж), а не по словарю тем |
| `griga/perception/models.py` / `parser.py` | нераспознанное → «голый» `RELATED_TO` | для известных видов `weak=False` и конкретный `kind`; для нераспознанного — `RELATED_TO` с `kind="общая_связь"`, `weak=True` | обратная совместимость `RelationType.RELATED_TO` сохранена для схемы хранения и старых тестов |
| `griga/dialogue.py::_llm_context` | weak-рёбра не отличались от обычных | фильтр `excluded()` пропускает statement/edge с `metadata["weak"]` | weak не попадает в факты для LLM и в белый список Верификатора |

Примеры из тестов:

```text
«ходили в магазин»       → RELATED_TO, label="ходить_в", kind="ходить_в", weak=False
«приехал в пятницу»      → RELATED_TO, kind="приехать_в", weak=False
«у меня есть квартира»   → RELATED_TO, label="есть_у", kind="иметь", weak=False
«я скучаю по дому»       → RELATED_TO, label="скучать_по", kind="общая_связь", weak=True
```

## Про seed активации

`Dialogue._seed_nodes(parse)` строит зародыши активации из **узлов парса** (`parse.nodes`), а не из рёбер; weak-рёбра не используются как seed. В `_llm_context` weak исключены жёстко. Вес weak-ребра остаётся в графе (совместимость), но оно не является сильным фактом для вывода.

## Без хардкода тем

`grep`/`Select-String` по `griga/perception/parser.py` на `магазин|пятница|улей|квартира` — пусто. Словарь — только грамматические леммы глаголов/предлоги/падежи.

## Тесты

- `tests/test_bug_014_related_to.py` — **7 тестов**: онтология для ходить/приехать/иметь/жить/работать/любить, weak для неизвестного, эвристический и DeepParser пути, отсутствие хардкода тем.
- Точечный прогон BUG-014 + смежные (`m36_golden_parser`, `m13_events`, `m14_abstraction`, `m33_possession`, `m39_penguins`, `bug_006_prichyom_parsing`, `bug_009_modal_invitation`): **106 passed**.

## Ограничения

- Enum `RelationType` не расширялся (чтобы не ломать БД/схему); конкретный вид хранится в `metadata["kind"]` и `Statement.label`.
- В длинном рассказе часть связей («квартира» из составного предложения) может оставаться weak — они теперь не попадают в LLM-факты, что и требовалось для P0.
