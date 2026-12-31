"""Структуры выхода Perception (ADR-002).

Парсер возвращает три потока:

- ``nodes``      — упоминания концептов и свойств;
- ``statements`` — что записать в граф (рёбра);
- ``markers``    — тип реплики: вопрос, приветствие, эмоция, атрибуция.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from griga.graph.node import NodeType
from griga.graph.relations import RelationType


# Узел, которым обозначается сам говорящий. «Я люблю кофе» пишется как
# ``пользователь -[любить]-> кофе`` (DEBT-207).
USER_LEMMA = "пользователь"
USER_NAME_LABEL = "имя"
# BUG-014: признаки онтологического вида и слабости связи в metadata.
# Слабые связи остаются RELATED_TO для совместимости схемы, но
# помечаются ``weak=True``, чтобы BUG-012 исключал их из контекста ответа
# и из зародышей активации.
RELATION_METADATA_KIND = "kind"
RELATION_METADATA_WEAK = "weak"
WEAK_RELATION_WEIGHT = 0.1
# Узел-собеседник: «ты/тебе/тебя» → ``гриша`` (M13).
SELF_LEMMA = "гриша"
SELF_NAME = "Гриша"
SELF_NAME_LABEL = "Гриша"
# Метка ребра «пользователь совершил событие».
EVENT_LABEL = "совершил"
EVENT_OBJECT_LABEL = "объект"
EVENT_FOOD_LABEL = "еда"
EVENT_PLACE_LABEL = "место"
EVENT_TIME_LABEL = "время"
# «По пути» — обстоятельство, а не место действия (M19).
PATH_NOUNS = frozenset({"путь", "дорога", "время", "ход"})
DESTINATION_PREPOSITIONS = frozenset({"в", "во", "на", "к", "ко"})


class SpeechAct(str, Enum):
    """Тип реплики пользователя (ADR-002, маркеры)."""

    STATEMENT = "statement"
    QUESTION = "question"
    GREETING = "greeting"
    EMOTION = "emotion"
    COMMAND = "command"
    UNKNOWN = "unknown"


class Polarity(str, Enum):
    """Модальность утверждения (ADR-002).

    В долговременный граф попадают только ``ASSERTED`` и не-вопросы.
    """

    ASSERTED = "asserted"
    NEGATED = "negated"
    UNSURE = "unsure"


@dataclass(frozen=True)
class Mention:
    """Упоминание узла в тексте.

    ``lemma`` — каноническая форма (pymorphy2), ``form`` — как в тексте.
    ``node_type`` отделяет концепт (существительное) от свойства
    (прилагательное).
    """

    lemma: str
    form: str
    pos: str
    node_type: NodeType = NodeType.CONCEPT
    features: dict[str, str] = field(default_factory=dict)

    @property
    def is_concept(self) -> bool:
        return self.node_type is NodeType.CONCEPT

    @property
    def is_property(self) -> bool:
        return self.node_type is NodeType.PROPERTY


@dataclass(frozen=True)
class Statement:
    """Утверждение «субъект — отношение ——> объект»."""

    subject: Mention
    relation: RelationType
    object: Mention
    label: str
    polarity: Polarity = Polarity.ASSERTED
    confidence: float = 0.55
    is_question: bool = False
    source_text: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    correction: bool = False
    # M47.2 (ADR-047): «я не X» — попытка отменить собственное
    # утверждение/роль пользователя, а не отрицание факта о мире.
    retraction: bool = False

    @property
    def is_fact(self) -> bool:
        """Можно ли писать в долговременный граф (ADR-002)."""
        return self.polarity is Polarity.ASSERTED and not self.is_question

    @property
    def is_open_question(self) -> bool:
        """Вопрос «что/где/как …?», где искомый объект ещё не назван."""
        return (
            self.is_question
            and self.object.features.get("open_question") == "true"
        )

    @property
    def is_weak(self) -> bool:
        """BUG-014: связь без распознанного онтологического паттерна."""
        return bool(self.metadata.get(RELATION_METADATA_WEAK))

    @property
    def relation_kind(self) -> str:
        """BUG-014: онтологический вид связи (или базовый тип)."""
        return str(
            self.metadata.get(RELATION_METADATA_KIND) or self.relation.value
        )

    @property
    def weight(self) -> float:
        return self.confidence

    def mentions(self) -> tuple[Mention, Mention]:
        return (self.subject, self.object)


@dataclass(frozen=True)
class ParseError:
    """Почему реплику не удалось превратить в факт (M12 фаза 5).

    ``reason`` — машинная причина: ``unknown_word`` (слова нет в словаре
    и опечатку не исправить) или ``no_fact`` (слова знакомы, но факта в
    предложении нет). ``word`` — исходное написание проблемного слова.
    """

    reason: str
    raw_text: str
    word: str | None = None

    @property
    def is_unknown_word(self) -> bool:
        return self.reason == "unknown_word"

    @property
    def is_definition_unparsed(self) -> bool:
        """Фраза похожа на объяснение слова, но факта из неё не вышло."""
        return self.reason == "definition_unparsed"

    @property
    def is_definition_unclear(self) -> bool:
        """«Что значит…» без понятного слова-термина (M15)."""
        return self.reason == "definition_unclear"


@dataclass(frozen=True)
class Markers:
    """Диалоговые маркеры реплики (ADR-002)."""

    speech_act: SpeechAct = SpeechAct.STATEMENT
    is_question: bool = False
    has_negation: bool = False
    emotion: str | None = None
    attribution: str | None = None
    question_word: str | None = None
    greeting: str | None = None
    modality: str | None = None
    correction: bool = False
    definition: bool = False
    # «Хочу рассказать, как прошёл мой день» — модальный глагол + инфинитив.
    narrative_start: bool = False
    # BUG-009: «Я намерен / собираюсь / хочу / готов + поговорить» —
    # намерение поговорить, а не свойство «намеренный».
    dialogue_invitation: bool = False
    # «Что конкретно тебе не понятно?» — вопрос о непонимании.
    explain_failure: bool = False
    # «Ты понял?», «Тебе всё понятно?» — проверка понимания (M45).
    understanding_check: bool = False
    # «Снова — это заново», «Забыть — перестать помнить»: реплика
    # объясняет слово, а не сообщает факт о мире (M14).
    word_definition: bool = False
    # «Ты в это веришь?», «Что ты думаешь?» — вопрос о мнении, а не
    # справка о Грише (M15).
    belief: bool = False
    # «О чём мы говорили?», «Что я рассказывал?» — просьба пересказать
    # контекст диалога, а не вопрос о факте графа (M16).
    summarize_context: bool = False
    # «Что такое глагол?», «Какой падеж…?» — вопрос о грамматике, в
    # которой Гриша не разбирается (M16).
    linguistic_limit: bool = False
    # В реплике есть глагол в прошедшем времени (M18). Нужно, чтобы
    # отличить «Где я живу?» от «Где я был?».
    past_tense: bool = False
    # Абсолютная дата из вопроса: «вчера» → 2026-12-02 (M19).
    event_date: str | None = None
    event_date_label: str | None = None
    # Глагол вопроса: «Что я ел вчера?» → есть (M19).
    question_action: str | None = None
    # «Почему …?», «Из-за чего …?» — вопрос о причине (M20).
    why_question: bool = False
    # ``why`` или ``iz_za`` — чтобы выбрать уместный шаблон ответа.
    why_kind: str | None = None
    # BUG-006: «А причем тут я?», «Как это связано со мной?» — вопрос о
    # связи темы с пользователем, а не факт о мире.
    connection_question: bool = False

    @property
    def is_greeting(self) -> bool:
        return self.speech_act is SpeechAct.GREETING

    @property
    def is_emotional(self) -> bool:
        return self.speech_act is SpeechAct.EMOTION


@dataclass(frozen=True)
class EventInfo:
    """Событие из реплики: «я сегодня проснулся в 12» (M13).

    ``action`` — лемма глагола для узла, ``action_form`` — как сказано
    (для ответа), ``object``/``time`` — что и когда.
    """

    action: str
    action_form: str
    object: str | None = None
    object_form: str | None = None
    # Предлог объекта события: «пошел в колледж» (M25).
    preposition: str | None = None
    time: str | None = None
    # Абсолютная дата события и её подпись: «2026-12-02», «вчера» (M19).
    date: str | None = None
    date_label: str | None = None
    # Готовая фраза причины для ответа «Потому что …» (M20).
    phrase: str | None = None
    # Явное имя узла: для причины это слаг фразы + дата (M20).
    name: str | None = None


@dataclass(frozen=True)
class ParseResult:
    """Полный результат разбора одной реплики."""

    text: str
    nodes: tuple[Mention, ...] = ()
    statements: tuple[Statement, ...] = ()
    # M30.3: слова, которых нет в словаре pymorphy2 и которые не удалось
    # исправить как опечатку. Идут в план ответа как «чего я не знаю».
    unknown_words: tuple[str, ...] = ()
    markers: Markers = Markers()
    sentences: tuple[str, ...] = ()
    error: ParseError | None = None
    events: tuple[EventInfo, ...] = ()

    # --- удобные срезы ------------------------------------------------

    def concepts(self) -> tuple[Mention, ...]:
        return tuple(item for item in self.nodes if item.is_concept)

    def properties(self) -> tuple[Mention, ...]:
        return tuple(item for item in self.nodes if item.is_property)

    def node_names(self) -> list[str]:
        return [item.lemma for item in self.nodes]

    def concept_names(self) -> list[str]:
        return [item.lemma for item in self.concepts()]

    def facts(self) -> tuple[Statement, ...]:
        return tuple(item for item in self.statements if item.is_fact)

    def find_statement(
        self,
        subject: str,
        relation: RelationType | str,
        obj: str,
    ) -> Statement | None:
        if not isinstance(relation, RelationType):
            relation = RelationType(relation)
        for statement in self.statements:
            if (
                statement.subject.lemma.casefold() == subject.casefold()
                and statement.relation is relation
                and statement.object.lemma.casefold() == obj.casefold()
            ):
                return statement
        return None
