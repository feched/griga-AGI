"""Генерация ответа: намерение → конструкция → мониторинг (ADR-004).

Гарантия Grounded Generation: слоты заполняются только узлами и рёбрами,
которые реально есть в графе. Если подходящей конструкции нет — намерение
меняется на «признать незнание», а не выдумывается факт.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field, replace

from griga.config import Config, load_config
from griga.graph.azbuka import AZBUKA_SOURCE
from griga.graph.edge import STATUS_CONFIRMED
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType, label_matches
from griga.perception.materialize import statement_is_active
from griga.perception.models import (
    DESTINATION_PREPOSITIONS,
    EVENT_LABEL,
    PATH_NOUNS,
    SELF_LEMMA,
    USER_LEMMA,
    USER_NAME_LABEL,
    EventInfo,
    Mention,
    ParseError,
    ParseResult,
    Statement,
)
from griga.perception.morphology import (
    Morphology,
    case_for_preposition,
    normalize_word,
)
from griga.speech.constructions import (
    Construction,
    GraphPattern,
    SlotSpec,
    by_intent,
    load_constructions,
)
from griga.speech.intents import (
    Intent,
    IntentDecision,
    choose_intent,
    contradiction_edges,
    definition_edges,
    open_question_edges,
    question_statements,
    topic_node,
    transitive_edges,
    visible_edges,
)
from griga.thinking.spreader import WorkingMemory


_EMOTION_ADVERBS = {
    "радость": "радостно",
    "грусть": "грустно",
    "агрессия": "тяжело",
    "тревога": "тревожно",
    "обида": "обидно",
    "усталость": "тяжело",
    "благодарность": "приятно",
}

_FALLBACK_TEXT = "Я запутался, давай переформулируем."
# BUG-020: метки ролей пользователя (не имя). Роль нельзя подставлять в
# приветствие как имя, пока ребро не подтверждено (confirmed).
_USER_ROLE_LABELS = frozenset(
    {"создатель", "бог", "автор", "творец", "владелец", "хозяин"}
)
# Вопросы «какой/какая/какое/какие?» ищут свойства и прямые определения.
_KIND_QUESTION_WORDS = frozenset(
    {"какой", "какая", "какое", "какие", "чей"}
)

# Личные местоимения для узла «пользователь» (DEBT-217).
_USER_PRONOUNS = {
    "nominative": "ты",
    "genitive": "тебя",
    "accusative": "тебя",
    "dative": "тебе",
    "instrumental": "тобой",
    "prepositional": "тебе",
}

# M39: глаголы, которые требуют творительного падежа («кем/чем»).
# Без этого шаблон answer_verb_noprep давал «питается рыбу».
_INSTRUMENTAL_VERBS = frozenset(
    {
        "питаться",
        "интересоваться",
        "заниматься",
        "гордиться",
        "пользоваться",
        "управлять",
        "руководить",
        "обладать",
        "владеть",
        "являться",
        "называться",
        "казаться",
        "оказаться",
        "стать",
        "становиться",
        "быть",
        "работать",
        "служить",
    }
)


@dataclass(frozen=True)
class TurnContext:
    last_response: str | None = None
    turn_index: int = 0
    recent_responses: tuple[str, ...] = ()
    last_error: ParseError | None = None
    # M45: слова, которые не разобрал последний ingest (для честного
    # «не всё понял, X и Y не разобрал»).
    last_unknown_words: tuple[str, ...] = ()
    # События и факты прошлых ходов — для «о чём мы говорили?» (M16).
    recent_events: tuple[EventInfo, ...] = ()
    recent_facts: tuple[Statement, ...] = ()


@dataclass(frozen=True)
class GeneratedResponse:
    text: str
    intent: Intent
    construction_id: str
    attempts: int = 1
    confidence: float = 1.0
    used_node_ids: tuple[uuid.UUID, ...] = ()
    # Блок 0.5: тематический узел решения (для realizer'а и fallback).
    topic_node_id: uuid.UUID | None = None


@dataclass(frozen=True)
class SlotValue:
    lemma: str
    node_type: NodeType = NodeType.CONCEPT
    node_id: uuid.UUID | None = None
    pos: str = "NOUN"
    is_user: bool = False
    proper: bool = False
    text: str | None = None


@dataclass(frozen=True)
class _Candidate:
    construction: Construction
    values: dict[str, SlotValue] = field(default_factory=dict)
    verb_lemma: str | None = None
    preposition: str | None = None
    emotion_adv: str | None = None
    confidence: float = 1.0

    @property
    def used_node_ids(self) -> tuple[uuid.UUID, ...]:
        ids = {
            value.node_id
            for value in self.values.values()
            if value.node_id is not None
        }
        return tuple(ids)


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", normalize_word(text)).strip()


class Generator:
    """Собирает ответ из активных узлов и банка конструкций."""

    def __init__(
        self,
        graph: KnowledgeGraph,
        config: Config | None = None,
        *,
        morph: Morphology | None = None,
        constructions: tuple[Construction, ...] | None = None,
    ) -> None:
        self.graph = graph
        self.config = config or load_config()
        self.morph = morph or Morphology()
        self.constructions = constructions or load_constructions()
        self.max_attempts = self.config.generation.max_attempts

    # --- публичный вход ------------------------------------------------

    def generate(
        self,
        result: ParseResult,
        memory: WorkingMemory,
        context: TurnContext | None = None,
        *,
        owner_id: uuid.UUID | None = None,
    ) -> GeneratedResponse:
        context = context or TurnContext()
        decision = choose_intent(result, self.graph, memory, owner_id)
        # BUG-007: парсер не разобрал реплику (no_fact/unknown_word), в ней
        # нет ни концептов, ни свойств, ни разобранного вопроса. Тогда
        # ответ по графу опирался бы на случайный активный узел памяти
        # («причем тут я?» → «Это узел.»). Переводим решение в уточнение
        # без темы, чтобы и кандидаты, и монитор работали согласованно.
        if (
            decision.intent
            in {
                Intent.ANSWER_DIRECTLY,
                Intent.ANSWER_WITH_HEDGE,
                Intent.TELL_STORY,
            }
            and decision.reason != "belief question"
            and result.error is not None
            and not question_statements(result)
            and not result.concepts()
            and not result.properties()
        ):
            decision = replace(
                decision,
                intent=Intent.CLARIFY,
                topic=None,
                confidence=0.0,
                reason="parser error without question",
            )
        candidates = self._candidates(
            result, memory, decision, context, owner_id
        )

        attempts = 0
        recent = {
            _normalize_text(item) for item in context.recent_responses if item
        }
        for candidate in candidates:
            text = self.render(candidate)
            if not text:
                continue
            normalized = _normalize_text(text)
            # Анти-повтор: уточнения не должны звучать одинаково несколько
            # ходов подряд — берём следующую конструкцию, не тратя попытку
            # (DEBT-214). Для остальных намерений сравниваем только с
            # последней репликой.
            if (
                candidate.construction.intent is Intent.CLARIFY
                and candidate.construction.id != "clarify_word_definition"
                and normalized in recent
            ):
                continue
            if (
                context.last_response
                and normalized == _normalize_text(context.last_response)
                and candidate.construction.id
                not in {"clarify_word_definition", "ack_possessive"}
                and candidate.construction.intent
                is not Intent.ANSWER_PERSONAL_FACT
            ):
                continue
            attempts += 1
            if self._monitor(text, candidate, decision, context):
                return GeneratedResponse(
                    text=text,
                    intent=candidate.construction.intent,
                    construction_id=candidate.construction.id,
                    attempts=attempts,
                    confidence=candidate.confidence,
                    used_node_ids=candidate.used_node_ids,
                    topic_node_id=decision.topic.id if decision.topic else None,
                )
            if attempts >= self.max_attempts:
                break

        return GeneratedResponse(
            text=_FALLBACK_TEXT,
            intent=decision.intent,
            construction_id="fallback",
            attempts=max(1, attempts),
            confidence=0.0,
            used_node_ids=(decision.topic.id,) if decision.topic else (),
            topic_node_id=decision.topic.id if decision.topic else None,
        )

    # --- выбор кандидатов ---------------------------------------------

    def _candidates(
        self,
        result: ParseResult,
        memory: WorkingMemory,
        decision: IntentDecision,
        context: TurnContext,
        owner_id: uuid.UUID | None,
    ) -> list[_Candidate]:
        # BUG-007: реплика не разобрана парсером (no_fact/unknown_word), в
        # ней нет ни одного концепта или свойства и нет разобранного
        # вопроса. Ответ по графу здесь опирался бы на случайный активный
        # узел памяти («причем тут я?» → «Это узел.»), поэтому уточняем.
        if (
            decision.intent
            in {
                Intent.ANSWER_DIRECTLY,
                Intent.ANSWER_WITH_HEDGE,
                Intent.TELL_STORY,
            }
            and decision.reason != "belief question"
            and result.error is not None
            and not question_statements(result)
            and not result.concepts()
            and not result.properties()
        ):
            return self._simple_candidates(Intent.CLARIFY)

        if decision.intent is Intent.GREET:
            return self._greet_candidates(owner_id)

        if decision.intent is Intent.ANSWER_BELIEF:
            return self._belief_candidates(decision)

        if decision.intent is Intent.REFUSE:
            return self._simple_candidates(Intent.REFUSE)

        if decision.intent is Intent.META_QUESTION:
            return self._simple_candidates(Intent.META_QUESTION)

        if decision.intent is Intent.TELL_ABOUT_SELF:
            return self._simple_candidates(Intent.TELL_ABOUT_SELF)

        if decision.intent is Intent.SMALL_TALK:
            candidates = self._simple_candidates(Intent.SMALL_TALK)
            if decision.reason in {"short small talk", "knowledge denial"}:
                # Короткое «понял, спасибо» уместнее приглашения к беседе.
                ack = [
                    candidate
                    for candidate in candidates
                    if candidate.construction.id == "small_talk_ack"
                ]
                if ack:
                    return ack
            return candidates

        if decision.intent is Intent.ANSWER_IDENTITY:
            return self._identity_candidates(decision)

        if decision.intent is Intent.ANSWER_OCCUPATION:
            return self._occupation_candidates(decision)

        if decision.intent is Intent.ANSWER_AGE:
            return self._age_candidates(decision)

        if decision.intent is Intent.ANSWER_PERSONAL_SUBGRAPH:
            return self._personal_subgraph_candidates(decision)

        if decision.intent is Intent.RESTORE_CONTEXT:
            return self._simple_candidates(Intent.RESTORE_CONTEXT)

        if decision.intent is Intent.CLARIFY_EVENT:
            return self._clarify_event_candidates(decision)

        if decision.intent is Intent.EMPATHIZE:
            emotion = result.markers.emotion
            return self._simple_candidates(
                Intent.EMPATHIZE,
                emotion=emotion,
                emotion_adv=_EMOTION_ADVERBS.get(emotion or ""),
            )

        if decision.intent is Intent.NARRATIVE_START:
            values: dict[str, SlotValue] = {}
            if decision.topic is not None:
                values["X"] = self._slot_from_node(decision.topic)
            return self._simple_candidates(
                Intent.NARRATIVE_START, values=values
            )

        if decision.intent is Intent.EXPLAIN_FAILURE:
            return self._explain_candidates(context)

        if decision.intent is Intent.CHECK_UNDERSTANDING:
            return self._understanding_candidates(context)

        if decision.intent is Intent.CONFIRM_CREATOR:
            return self._confirm_creator_candidates(decision)

        if decision.intent is Intent.CONFIRM_RELATION:
            return self._confirm_relation_candidates(decision)

        if decision.intent is Intent.DIALOGUE_META:
            return self._simple_candidates(Intent.DIALOGUE_META)

        if decision.intent is Intent.ANSWER_SELF:
            return self._simple_candidates(Intent.ANSWER_SELF)

        if decision.intent is Intent.LINGUISTIC_LIMIT:
            return self._simple_candidates(Intent.LINGUISTIC_LIMIT)

        if decision.intent is Intent.SUMMARIZE_CONTEXT:
            return self._summary_candidates(context)

        if decision.intent is Intent.ACK_STORY:
            return self._simple_candidates(
                Intent.ACK_STORY,
                greeting=result.markers.is_greeting,
            )

        if decision.intent in {
            Intent.ANSWER_COUNT,
            Intent.ANSWER_CONSEQUENCE,
        }:
            if decision.intent is Intent.ANSWER_CONSEQUENCE:
                return self._quote_candidates(decision)
            return self._count_candidates(decision)

        if decision.intent is Intent.ANSWER_WHY:
            return self._why_candidates(decision)

        if decision.intent is Intent.ANSWER_ABILITIES:
            return self._ability_candidates(decision)

        if decision.intent is Intent.REFLECT_ON_DIALOGUE:
            return self._reflection_candidates(context)

        if decision.intent is Intent.ANSWER_PERSONAL_FACT:
            return self._personal_fact_candidates(decision)

        if decision.intent is Intent.TELL_EVENT:
            return self._event_candidates(result)

        if decision.intent is Intent.ACKNOWLEDGE:
            return self._acknowledge_candidates(result, owner_id)

        if decision.intent is Intent.CLARIFY:
            values: dict[str, SlotValue] = {}
            if decision.topic is not None:
                values["X"] = self._slot_from_node(decision.topic)
            candidates = self._simple_candidates(
                Intent.CLARIFY, values=values
            )
            if decision.reason == "what did you confuse":
                order = [
                    "clarify_confused",
                    "clarify_rephrase",
                    "clarify_generic",
                ]
                priority = {
                    name: index for index, name in enumerate(order)
                }
                preferred = [
                    candidate
                    for candidate in candidates
                    if candidate.construction.id in priority
                ]
                if preferred:
                    preferred.sort(
                        key=lambda item: priority[item.construction.id]
                    )
                    return preferred
            error = result.error
            if error is not None and error.is_definition_unparsed:
                preferred = [
                    candidate
                    for candidate in candidates
                    if candidate.construction.id
                    == "clarify_word_definition"
                ]
                if preferred:
                    rest = [
                        candidate
                        for candidate in candidates
                        if candidate.construction.id
                        != "clarify_word_definition"
                    ]
                    return preferred + rest
            if error is not None and error.is_definition_unclear:
                preferred = [
                    candidate
                    for candidate in candidates
                    if candidate.construction.id
                    == "clarify_definition_unclear"
                ]
                if preferred:
                    rest = [
                        candidate
                        for candidate in candidates
                        if candidate.construction.id
                        != "clarify_definition_unclear"
                    ]
                    return preferred + rest
            return candidates

        if decision.intent is Intent.ADMIT_IGNORANCE:
            return self._ignorance_candidates(result, decision, owner_id)

        if decision.reason == "belief question":
            return self._simple_candidates(Intent.ANSWER_DIRECTLY)

        if decision.intent is Intent.TELL_STORY:
            candidates = self._question_candidates(
                result, decision, memory, owner_id
            )
            # Ответ собираем обычными шаблонами, но намерение оставляем
            # tell_story: так его видит план ответа и лог (M39).
            return [
                replace(
                    candidate,
                    construction=replace(
                        candidate.construction,
                        intent=Intent.TELL_STORY,
                    ),
                )
                for candidate in candidates
            ]

        if decision.intent in {
            Intent.ANSWER_DIRECTLY,
            Intent.ANSWER_WITH_HEDGE,
        }:
            return self._question_candidates(
                result, decision, memory, owner_id
            )

        return self._simple_candidates(Intent.CLARIFY)

    def _simple_candidates(
        self,
        intent: Intent,
        *,
        values: dict[str, SlotValue] | None = None,
        emotion: str | None = None,
        emotion_adv: str | None = None,
        greeting: bool | None = None,
        preposition: str | None = None,
    ) -> list[_Candidate]:
        values = values or {}
        result: list[_Candidate] = []

        for construction in by_intent(self.constructions, intent):
            if construction.emotion and construction.emotion != emotion:
                continue
            if greeting is not None and construction.greeting != greeting:
                continue
            if "{PREP}" in construction.template and not preposition:
                # Шаблон «Ты пошел {PREP} {OBJECT}» без предлога
                # дал бы «Ты пошел колледж» (M25).
                continue
            if not construction.slot_names.issubset(values):
                continue
            result.append(
                _Candidate(
                    construction=construction,
                    values=values,
                    emotion_adv=emotion_adv,
                    preposition=preposition,
                )
            )

        return sorted(
            result,
            key=lambda item: (
                bool(
                    item.construction.emotion
                    and item.construction.emotion == emotion
                ),
                item.construction.weight,
            ),
            reverse=True,
        )

    def _event_candidates(
        self, result: ParseResult
    ) -> list[_Candidate]:
        """Пересказ события из реплики (M13).

        Значения передаются готовым текстом: глагол уже стоит в нужной
        форме («проснулся»), склонять его по падежам нельзя.
        """
        if not result.events:
            return []
        event = result.events[0]
        values: dict[str, SlotValue] = {
            "ACTION": SlotValue(
                lemma=event.action_form,
                pos="VERB",
                text=event.action_form,
            )
        }
        if event.object_form:
            values["OBJECT"] = SlotValue(
                lemma=event.object or event.object_form,
                pos="NOUN",
                text=event.object_form,
            )
        if event.time:
            values["TIME"] = SlotValue(
                lemma=event.time,
                pos="NOUN",
                text=event.time,
            )
        return self._simple_candidates(
            Intent.TELL_EVENT,
            values=values,
            preposition=event.preposition,
        )

    def _summary_candidates(
        self,
        context: TurnContext,
    ) -> list[_Candidate]:
        """Пересказ последних событий/фактов диалога (M16).

        События важнее фактов: если в прошлых ходах были события, именно
        они образуют «Мы говорили о том, что ты …». Иначе пересказываем
        последние факты. Все значения передаются готовым текстом, чтобы
        не склонять глаголы по падежам.
        """
        events = [
            event
            for event in context.recent_events[-3:]
            if event.action_form
        ]
        if events:
            values: dict[str, SlotValue] = {}
            names = ("ACTION_ONE", "ACTION_TWO", "ACTION_THREE")
            for name, event in zip(names, events):
                values[name] = SlotValue(
                    lemma=event.action_form,
                    pos="VERB",
                    text=event.action_form,
                )
            return self._simple_candidates(
                Intent.SUMMARIZE_CONTEXT, values=values
            )

        facts = [
            statement
            for statement in context.recent_facts[-3:]
            if statement.is_fact
        ]
        values = {}
        names = ("FACT_ONE", "FACT_TWO", "FACT_THREE")
        for name, statement in zip(names, facts):
            values[name] = SlotValue(
                lemma=statement.label,
                pos="NOUN",
                text=self._fact_phrase(statement),
            )
        return self._simple_candidates(
            Intent.SUMMARIZE_CONTEXT, values=values
        )

    def _fact_phrase(self, statement: Statement) -> str:
        """Короткая фраза о факте для пересказа контекста (M16)."""
        subject = statement.subject
        if (
            subject.lemma == USER_LEMMA
            or subject.node_type is NodeType.USER
        ):
            subject_text = "ты"
            person = "2per"
        else:
            subject_text = subject.form or subject.lemma
            person = "3per"

        object = statement.object
        object_text = object.form or object.lemma
        if statement.relation is RelationType.IS_A:
            return f"{subject_text} — это {object_text}"
        if object.node_type is NodeType.PROPERTY:
            return f"{subject_text} — {object_text}"

        verb, preposition = self._verb_parts(statement)
        if verb is not None:
            verb_text = self.morph.conjugate_present(
                verb, person=person
            )
            if preposition:
                return (
                    f"{subject_text} {verb_text} {preposition} "
                    f"{object_text}"
                )
            return f"{subject_text} {verb_text} {object_text}"

        return f"{subject_text} {statement.label} {object_text}"

    @staticmethod
    def _event_phrase(node: Node) -> str:
        return (
            node.metadata.get("phrase")
            or node.metadata.get("action_form")
            or node.name.split("_", 1)[0]
        )

    def _count_candidates(
        self,
        decision: IntentDecision,
    ) -> list[_Candidate]:
        """«Сколько X у Y?»: цитата, точное число или честное «не знаю» (M41)."""
        # Цитата уместна только вместе с числом; иначе она не отвечает
        # на вопрос «сколько» (M41).
        if decision.quote and decision.count_value:
            return self._quote_candidates(decision)

        item = decision.count_item
        owner = decision.count_owner
        if item is None or owner is None:
            return []

        values: dict[str, SlotValue] = {
            "X": self._counted_item_slot(item, decision.count_value),
            "Y": self._slot_from_node(owner),
        }
        if decision.count_value:
            values["COUNT"] = SlotValue(
                lemma=decision.count_value,
                pos="NUM",
                text=decision.count_value,
            )
            construction_id = "answer_count_known"
        else:
            construction_id = "answer_count_unknown"

        return [
            candidate
            for candidate in self._simple_candidates(
                Intent.ANSWER_COUNT, values=values
            )
            if candidate.construction.id == construction_id
        ]

    def _personal_subgraph_candidates(
        self,
        decision: IntentDecision,
    ) -> list[_Candidate]:
        """M50.4: люди активного события/действия из личного подграфа."""
        targets = list(decision.subgraph_targets)
        if not targets and decision.topic is not None:
            targets = [decision.topic]
        if not targets:
            return []
        names = [self._instance_name(node) for node in targets[:5]]
        text = (
            names[0]
            if len(names) == 1
            else ", ".join(names[:-1]) + " и " + names[-1]
        )
        values = {
            "X": SlotValue(
                lemma=text,
                node_type=NodeType.CONCEPT,
                node_id=targets[0].id,
                text=text,
            )
        }
        return [
            _Candidate(
                construction=construction,
                values=values,
                confidence=1.0,
            )
            for construction in by_intent(
                self.constructions, Intent.ANSWER_PERSONAL_SUBGRAPH
            )
            if construction.slot_names.issubset(values)
        ]

    def _age_candidates(
        self,
        decision: IntentDecision,
    ) -> list[_Candidate]:
        """«Сколько мне лет?» — число из факта «возраст» (M48)."""
        if decision.age_value:
            values = {
                "AGE": SlotValue(
                    lemma=decision.age_value,
                    pos="NUM",
                    text=decision.age_value,
                )
            }
            return [
                candidate
                for candidate in self._simple_candidates(
                    Intent.ANSWER_AGE, values=values
                )
                if candidate.construction.id == "answer_age_known"
            ]
        return [
            candidate
            for candidate in self._simple_candidates(Intent.ANSWER_AGE)
            if candidate.construction.id == "answer_age_unknown"
        ]

    def _counted_item_slot(
        self, item: Node, count: str | None
    ) -> SlotValue:
        """Согласует «3 кратера» / «5 кратеров», если число известно."""
        slot = self._slot_from_node(item)
        if not count or not count.isdigit():
            return slot
        value = int(count)
        tail = value % 100
        if 11 <= tail <= 14:
            case, number = "genitive", "plural"
        elif value % 10 == 1:
            case, number = "nominative", "singular"
        elif value % 10 in {2, 3, 4}:
            case, number = "genitive", "singular"
        else:
            case, number = "genitive", "plural"
        return replace(
            slot,
            text=self.morph.inflect_noun(item.name, case, number),
        )

    def _quote_candidates(
        self,
        decision: IntentDecision,
    ) -> list[_Candidate]:
        """Ответ цитатой известного факта из графа (M40).

        Число и условное следствие хранят исходную фразу в метаданных
        ребра, поэтому ответ звучит по-русски без склонения шаблона.
        """
        quote = decision.quote
        if not quote:
            return []
        values = {
            "X": SlotValue(
                lemma=quote,
                pos="NOUN",
                text=quote,
                node_id=decision.topic.id if decision.topic else None,
            )
        }
        return self._simple_candidates(decision.intent, values=values)

    def _why_candidates(
        self,
        decision: IntentDecision,
    ) -> list[_Candidate]:
        """Ответ на «Почему?» по входящей связи CAUSES (M20, M21)."""
        chain = decision.cause_chain
        if len(chain) >= 2 and decision.topic is not None:
            nodes = list(chain) + [decision.topic]
            names = ("X", "Y", "Z", "W")
            values: dict[str, SlotValue] = {}
            for name, node in zip(names, nodes):
                phrase = self._event_phrase(node)
                values[name] = SlotValue(
                    lemma=phrase,
                    pos="NOUN",
                    text=phrase,
                    node_id=node.id,
                )
            construction_id = (
                "answer_why_chain"
                if len(nodes) == 3
                else "answer_why_chain_deep"
            )
            chain_candidates = [
                candidate
                for candidate in self._simple_candidates(
                    Intent.ANSWER_WHY, values=values
                )
                if candidate.construction.id == construction_id
            ]
            if chain_candidates:
                return chain_candidates

        if decision.cause is None:
            return self._simple_candidates(Intent.ANSWER_WHY)

        phrase = decision.cause_quote or self._event_phrase(decision.cause)
        values = {
            "X": SlotValue(
                lemma=phrase,
                pos="NOUN",
                text=phrase,
                node_id=decision.cause.id,
            )
        }
        candidates = [
            candidate
            for candidate in self._simple_candidates(
                Intent.ANSWER_WHY, values=values
            )
            # «Я не знаю…» — только когда причины действительно нет.
            if candidate.construction.slot_names
        ]
        preferred_id = (
            "answer_why_purpose"
            if decision.why_kind == "purpose"
            else "answer_why_reason"
            if decision.why_kind == "iz_za"
            else "answer_why_cause"
        )
        preferred = [
            candidate
            for candidate in candidates
            if candidate.construction.id == preferred_id
        ]
        rest = [
            candidate
            for candidate in candidates
            if candidate.construction.id != preferred_id
        ]
        return preferred + rest

    def _ability_nodes(
        self,
        self_node: Node,
        relation: RelationType,
    ) -> list[Node]:
        result: list[Node] = []
        for edge in self.graph.get_out_edges(self_node.id):
            if edge.relation_type is not relation or edge.is_negated:
                continue
            target = self.graph.nodes.get(edge.target_id)
            if target is not None:
                result.append(target)
        return result

    def _ability_candidates(
        self,
        decision: IntentDecision,
    ) -> list[_Candidate]:
        """«Что ты умеешь?» и «Кто ты?» по сид-модели себя (M21)."""
        self_node = decision.topic
        if self_node is None:
            self_node = self.graph.find_visible_node(
                SELF_LEMMA, NodeType.SELF
            )
        if self_node is None:
            return self._simple_candidates(Intent.ANSWER_ABILITIES)

        can_nodes = self._ability_nodes(self_node, RelationType.CAN)
        cannot_nodes = self._ability_nodes(
            self_node, RelationType.CANNOT
        )
        values: dict[str, SlotValue] = {}
        # DEBT-259: перечисляем все CAN/CANNOT, а не только первые.
        if can_nodes:
            names = [node.name for node in can_nodes]
            values["X"] = SlotValue(
                lemma=", ".join(names),
                pos="NOUN",
                text=", ".join(names),
                node_id=can_nodes[0].id,
            )
        if cannot_nodes:
            names = [node.name for node in cannot_nodes]
            values["Y"] = SlotValue(
                lemma=", ".join(names),
                pos="NOUN",
                text=", ".join(names),
                node_id=cannot_nodes[0].id,
            )

        kind = decision.ability_kind or "about"
        allowed = {
            "can": {"answer_abilities"},
            "cannot": {"answer_abilities_cannot"},
            "about": {
                "answer_abilities_about",
                "answer_abilities",
            },
        }.get(kind, {"answer_abilities_about", "answer_abilities"})
        candidates = [
            candidate
            for candidate in self._simple_candidates(
                Intent.ANSWER_ABILITIES, values=values
            )
            if candidate.construction.id in allowed
        ]
        if candidates:
            return candidates
        if kind in {"can", "cannot"}:
            # Нет нужной стороны — честно говорим о себе в целом,
            # но не отвечаем на «не умеешь» списком умений.
            unknown = [
                candidate
                for candidate in self._simple_candidates(
                    Intent.ANSWER_ABILITIES
                )
                if candidate.construction.id == "answer_abilities_unknown"
            ]
            if unknown:
                return unknown
        return self._simple_candidates(Intent.ANSWER_ABILITIES)

    def _belief_candidates(
        self,
        decision: IntentDecision,
    ) -> list[_Candidate]:
        """M47.1 (ADR-047): ответ о вере/знании по статусу ребра."""
        kind = decision.belief_kind or ""
        status = decision.belief_status
        if kind == "believe":
            if status == "confirmed":
                order = ["belief_confirmed"]
            elif status == "asserted":
                order = ["belief_asserted"]
            elif status in {"negated", "retracted"}:
                order = ["belief_negated"]
            else:
                order = ["belief_unknown"]
        elif kind == "sure":
            order = (
                ["belief_sure"] if status else ["belief_sure_unknown"]
            )
        elif kind == "knows_about_me":
            if status == "confirmed":
                order = ["belief_knows_confirmed"]
            elif status == "asserted":
                order = ["belief_knows_asserted"]
            else:
                order = ["belief_unknown"]
        elif kind == "what_told":
            order = ["belief_told"] if status else ["belief_unknown"]
        elif kind == "source":
            if status == "confirmed":
                order = ["belief_source_confirmed"]
            elif status == "asserted":
                order = ["belief_source_asserted"]
            else:
                order = ["belief_source_unknown"]
        else:
            order = ["belief_unknown"]
        priority = {name: index for index, name in enumerate(order)}
        return sorted(
            (
                candidate
                for candidate in self._simple_candidates(
                    Intent.ANSWER_BELIEF
                )
                if candidate.construction.id in priority
            ),
            key=lambda item: priority[item.construction.id],
        )

    def _identity_candidates(
        self,
        decision: IntentDecision,
    ) -> list[_Candidate]:
        """«Кем я работаю?» и «Кто я такой?» по графу пользователя (M25)."""
        target = decision.identity_target
        if target is None:
            return []
        order = (
            ["answer_identity_work"]
            if decision.identity_kind == "work"
            else ["answer_identity_who", "answer_identity_who_alt"]
        )
        priority = {name: index for index, name in enumerate(order)}
        values = {"X": self._slot_from_node(target)}
        return sorted(
            (
                candidate
                for candidate in self._simple_candidates(
                    Intent.ANSWER_IDENTITY, values=values
                )
                if candidate.construction.id in priority
            ),
            key=lambda item: priority[item.construction.id],
        )

    def _occupation_candidates(
        self,
        decision: IntentDecision,
    ) -> list[_Candidate]:
        """«Где я работаю?» — место из ``WORKS_IN`` (M45)."""
        if decision.topic is None:
            return []
        values = {"X": self._slot_from_node(decision.topic)}
        return self._simple_candidates(
            Intent.ANSWER_OCCUPATION, values=values
        )

    def _clarify_event_candidates(
        self,
        decision: IntentDecision,
    ) -> list[_Candidate]:
        """«Какая пара?» об узле-событии: честное уточнение (M25)."""
        event = decision.topic
        if event is None:
            return []
        phrase = self._event_phrase(event)
        preposition = event.metadata.get("preposition")
        for edge in self.graph.get_out_edges(event.id):
            if edge.is_negated:
                continue
            if edge.metadata.get("label") == EVENT_LABEL:
                continue
            obj = self.graph.nodes.get(edge.target_id)
            if obj is None:
                continue
            if preposition:
                phrase = f"{phrase} {preposition} {obj.name}"
            else:
                phrase = f"{phrase} {obj.name}"
            break
        values = {
            "X": SlotValue(
                lemma=phrase,
                pos="NOUN",
                text=phrase,
                node_id=event.id,
            )
        }
        return self._simple_candidates(
            Intent.CLARIFY_EVENT, values=values
        )

    def _reflection_topic(
        self,
        context: TurnContext,
    ) -> tuple[str, int] | None:
        """Самый частый объект последних событий и фактов (M21).

        DEBT-260: при наличии событий факты того же диалога больше не
        отбрасываются — источники учитываются вместе. Тема, попавшая и
        в событие, и в факт одного хода, не удваивается (берётся
        максимум по источникам), чтобы счётчик reflect_topic/reflect_single
        оставался по числу упоминаний темы в диалоге.
        """
        event_counts: dict[str, int] = {}
        fact_counts: dict[str, int] = {}
        display: dict[str, str] = {}

        def add(bucket: dict[str, int], lemma: str | None, node_type) -> None:
            if not lemma:
                return
            key = lemma.casefold()
            if key in {USER_LEMMA, SELF_LEMMA}:
                return
            if node_type in {
                NodeType.USER,
                NodeType.SELF,
                NodeType.EVENT,
            }:
                return
            bucket[key] = bucket.get(key, 0) + 1
            # Лемма, а не словоформа: шаблон сам поставит нужный падеж.
            display.setdefault(key, lemma)

        for event in context.recent_events[-10:]:
            if event.object:
                add(event_counts, event.object, NodeType.CONCEPT)
        for statement in context.recent_facts[-10:]:
            if not statement.is_fact:
                continue
            add(fact_counts, statement.object.lemma, statement.object.node_type)
            add(fact_counts, statement.subject.lemma, statement.subject.node_type)

        keys = set(event_counts) | set(fact_counts)
        if not keys:
            return None
        counts = {
            key: max(event_counts.get(key, 0), fact_counts.get(key, 0))
            for key in keys
        }
        key = max(keys, key=lambda item: (counts[item], display[item]))
        return display[key], counts[key]

    def _reflection_candidates(
        self,
        context: TurnContext,
    ) -> list[_Candidate]:
        """«Что ты думаешь о нашем разговоре?» по последним ходам (M21)."""
        topic = self._reflection_topic(context)
        if topic is None:
            return self._simple_candidates(Intent.REFLECT_ON_DIALOGUE)

        display, count = topic
        values = {
            "TOPIC": SlotValue(
                lemma=display,
                pos="NOUN",
                proper=self.morph.is_proper_word(display),
            )
        }
        candidates = self._simple_candidates(
            Intent.REFLECT_ON_DIALOGUE, values=values
        )
        preferred_id = (
            "reflect_topic" if count >= 2 else "reflect_single"
        )
        preferred = [
            candidate
            for candidate in candidates
            if candidate.construction.id == preferred_id
        ]
        rest = [
            candidate
            for candidate in candidates
            if candidate.construction.id != preferred_id
        ]
        return preferred + rest

    def _personal_fact_candidates(
        self,
        decision: IntentDecision,
    ) -> list[_Candidate]:
        """Ответ на «Где я был?» / «Что я ел вчера?» по событиям (M19)."""
        user = decision.topic
        if user is None:
            return []

        events: list[tuple[Node, Node | None, str | None]] = []
        for edge in self.graph.get_out_edges(user.id):
            if edge.relation_type is not RelationType.RELATED_TO:
                continue
            if edge.is_negated:
                continue
            if edge.metadata.get("label") != EVENT_LABEL:
                continue
            event = self.graph.nodes.get(edge.target_id)
            if event is None:
                continue
            if (
                decision.event_date is not None
                and event.metadata.get("date") != decision.event_date
            ):
                continue
            if not self._action_matches(
                decision.event_action, self._event_action(event)
            ):
                continue
            obj, preposition = self._event_object(event, user)
            events.append((event, obj, preposition))

        if not events:
            return []

        candidates = [item for item in events if item[1] is not None] or events
        if decision.question_word in {"где", "куда"}:
            destinations = [
                item
                for item in candidates
                if item[2] in DESTINATION_PREPOSITIONS
            ]
            if destinations:
                candidates = destinations
        event, obj, preposition = candidates[-1]

        action = (
            event.metadata.get("action_form")
            or event.metadata.get("form")
            or event.name.split("_", 1)[0]
        )
        values: dict[str, SlotValue] = {
            "ACTION": SlotValue(
                lemma=action,
                pos="VERB",
                text=action,
                node_id=event.id,
            )
        }
        if obj is not None:
            values["OBJECT"] = SlotValue(
                lemma=obj.name,
                pos="NOUN",
                node_id=obj.id,
            )
        when = self._date_label(decision)
        if when is not None:
            values["WHEN"] = SlotValue(
                lemma=when,
                pos="NOUN",
                text=when,
            )

        return self._simple_candidates(
            Intent.ANSWER_PERSONAL_FACT,
            values=values,
            preposition=preposition,
        )

    def _event_action(self, event: Node) -> str:
        action = event.metadata.get("action")
        if action:
            return action
        head = event.name.split("_", 1)[0]
        return self.morph.normal_form(head)

    @staticmethod
    def _action_matches(question: str | None, event: str) -> bool:
        """«есть» и «поесть» — одно действие; «зайти» — только зайти (M19)."""
        if not question:
            return True
        if question == event:
            return True
        short, long = sorted((question, event), key=len)
        return len(short) >= 3 and long.endswith(short)

    def _event_object(
        self,
        event: Node,
        user: Node,
    ) -> tuple[Node | None, str | None]:
        """Объект события и предлог из ребра пользователя (M19)."""
        for edge in self.graph.get_out_edges(event.id):
            if edge.relation_type is not RelationType.RELATED_TO:
                continue
            if edge.is_negated:
                continue
            if edge.metadata.get("label") == EVENT_LABEL:
                continue
            obj = self.graph.nodes.get(edge.target_id)
            if obj is None or obj.name in PATH_NOUNS:
                continue
            return obj, self._event_preposition(user, event, obj)
        return None, None

    def _event_preposition(
        self,
        user: Node,
        event: Node,
        obj: Node,
    ) -> str | None:
        action = event.metadata.get("action") or ""
        for edge in self.graph.get_out_edges(user.id):
            if edge.target_id != obj.id or edge.is_negated:
                continue
            label = edge.metadata.get("label") or ""
            if "_" not in label:
                continue
            verb, preposition = label.split("_", 1)
            if verb == action:
                return preposition
        return None

    @staticmethod
    def _date_label(decision: IntentDecision) -> str | None:
        if decision.date_label:
            return decision.date_label
        if decision.event_date:
            return decision.event_date
        return None

    def _greet_candidates(
        self,
        owner_id: uuid.UUID | None,
    ) -> list[_Candidate]:
        """Приветствие по имени, если имя уже есть в графе (DEBT-207)."""
        values: dict[str, SlotValue] = {}
        name = self._user_name_node(owner_id)
        if name is not None:
            value = self._slot_from_node(name)
            if self._is_user_role_name(name.name):
                # Подтверждённую роль здороваемся с заглавной: «Создатель».
                value = replace(value, proper=True)
            values["X"] = value
        return self._simple_candidates(Intent.GREET, values=values)

    def _user_name_node(
        self,
        owner_id: uuid.UUID | None,
    ) -> Node | None:
        user = self.graph.find_user_node(owner_id)
        if user is None:
            # Совместимость со старым графом: до M14 «я» был концептом.
            user = self.graph.find_visible_node(
                USER_LEMMA, NodeType.CONCEPT, owner_id
            )
        if user is None:
            return None
        confirmed_role: Node | None = None
        for edge in self.graph.get_out_edges(user.id):
            if not edge.is_active:
                continue
            label = str(edge.metadata.get("label") or "").strip().casefold()
            target = self.graph.nodes.get(edge.target_id)
            if target is None:
                continue
            if label == USER_NAME_LABEL:
                # BUG-020: роль («создатель») могла ошибочно попасть в
                # ребро «имя». Такую роль показываем, только если ребро
                # подтверждено; обычное имя («саша») не трогаем.
                if (
                    self._is_user_role_name(target.name)
                    and edge.status != STATUS_CONFIRMED
                ):
                    continue
                return target
            if (
                label in _USER_ROLE_LABELS
                and edge.status == STATUS_CONFIRMED
            ):
                confirmed_role = target
        return confirmed_role

    @staticmethod
    def _is_user_role_name(name: str) -> bool:
        return normalize_word(name) in _USER_ROLE_LABELS

    def _ignorance_candidates(
        self,
        result: ParseResult,
        decision: IntentDecision,
        owner_id: uuid.UUID | None = None,
    ) -> list[_Candidate]:
        """Честный Fallback по узлам текущей реплики (M41).

        Нельзя брать случайный активный узел из памяти: на вопрос «то есть
        без модели?» ответ про колледж звучит как потеря контекста. Смотрим
        только на то, что реально прозвучало сейчас.
        """
        current_known = None
        for word in result.unknown_words:
            node = self.graph.find_visible_node(word, None, owner_id)
            if node is not None:
                current_known = node
                break

        # «Что такое вредная?» — это вопрос о слове, а не о свойстве
        # «вредный»: сохраняем форму из реплики (M14/M27).
        definition_term: Mention | None = next(
            (
                mention
                for mention in result.nodes
                if mention.features.get("definition_term") == "true"
            ),
            None,
        )

        known = decision.topic
        if definition_term is not None:
            # Слово-определение важнее случайного узла из той же реплики.
            known = None
        if known is None and definition_term is None:
            for mention in result.nodes:
                node = self.graph.find_visible_node(
                    mention.lemma, mention.node_type, owner_id
                )
                if node is not None and node.node_type is not NodeType.SELF:
                    known = node
                    break
        if known is None and definition_term is None:
            known = current_known

        values: dict[str, SlotValue] = {}
        if known is not None:
            values["X"] = self._slot_from_node(known)
        elif definition_term is not None:
            values["X"] = SlotValue(
                lemma=definition_term.lemma,
                node_type=definition_term.node_type,
                pos=definition_term.pos,
                text=definition_term.form,
            )
        else:
            # «Квазар синий?» — узла нет в графе, но слово из вопроса
            # есть; честно называем его (M40).
            concept_term = next(
                (
                    mention
                    for mention in result.nodes
                    if mention.node_type is NodeType.CONCEPT
                ),
                None,
            )
            if concept_term is not None:
                values["X"] = SlotValue(
                    lemma=concept_term.lemma,
                    node_type=concept_term.node_type,
                    pos=concept_term.pos,
                    text=concept_term.form,
                )

        candidates = self._simple_candidates(
            Intent.ADMIT_IGNORANCE, values=values
        )

        if known is not None:
            # Узел известен, а связи нет: не врём «не знаю, что такое X».
            order = [
                "unknown_yesno",
                "unknown_topic",
                "unknown_generic",
                "unknown_empty",
            ]
        elif "X" in values:
            order = ["unknown_topic", "unknown_generic", "unknown_empty"]
        else:
            # В реплике нет ни одного известного узла — не подтягиваем
            # тему из памяти.
            order = ["unknown_generic", "unknown_empty", "unknown_yesno"]

        priority = {name: index for index, name in enumerate(order)}
        candidates.sort(
            key=lambda item: (
                priority.get(item.construction.id, 99),
                -item.construction.weight,
            )
        )
        return candidates

    def _understanding_candidates(
        self,
        context: TurnContext,
    ) -> list[_Candidate]:
        """«Ты понял?»: честно перечисляем неразобранные слова (M45)."""
        unknown = tuple(dict.fromkeys(context.last_unknown_words))
        if unknown:
            values = {
                "X": SlotValue(lemma=unknown[0], text=unknown[0]),
                "Y": SlotValue(
                    lemma=unknown[1] if len(unknown) > 1 else unknown[0],
                    text=unknown[1] if len(unknown) > 1 else unknown[0],
                ),
            }
            order = ["understanding_gaps", "understanding_generic"]
        else:
            values = {}
            order = ["understanding_ok", "understanding_generic"]
        candidates: list[_Candidate] = []
        for construction in by_intent(
            self.constructions, Intent.CHECK_UNDERSTANDING
        ):
            if not construction.slot_names.issubset(values):
                continue
            candidates.append(
                _Candidate(construction=construction, values=values)
            )
        priority = {name: index for index, name in enumerate(order)}
        candidates.sort(
            key=lambda item: priority.get(item.construction.id, 99)
        )
        return candidates

    def _confirm_creator_candidates(
        self,
        decision: IntentDecision,
    ) -> list[_Candidate]:
        """«Ты мой создатель?» — да, если роль записана (M45)."""
        if decision.topic is None:
            order = ["confirm_creator_no"]
        else:
            order = ["confirm_creator_yes", "confirm_creator_yes_alt"]
        priority = {name: index for index, name in enumerate(order)}
        return sorted(
            (
                candidate
                for candidate in self._simple_candidates(
                    Intent.CONFIRM_CREATOR
                )
                if candidate.construction.id in priority
            ),
            key=lambda item: priority[item.construction.id],
        )

    def _confirm_relation_candidates(
        self,
        decision: IntentDecision,
    ) -> list[_Candidate]:
        """«Можешь назвать меня другом?» — социальное согласие (M46)."""
        if not decision.relation_lemma:
            return []
        values = {"RELATION": SlotValue(lemma=decision.relation_lemma)}
        return self._simple_candidates(Intent.CONFIRM_RELATION, values=values)

    def _explain_candidates(
        self,
        context: TurnContext,
    ) -> list[_Candidate]:
        """Ответ на «Что тебе не понятно?» из последней ошибки парсера."""
        error = context.last_error
        values: dict[str, SlotValue] = {}
        unknown = tuple(dict.fromkeys(context.last_unknown_words))
        if error is not None and error.is_unknown_word and error.word:
            values["WORD"] = SlotValue(
                lemma=error.word,
                text=error.word,
            )
            order = [
                "explain_unknown_word",
                "explain_unknown_word_alt",
                "explain_generic",
            ]
        elif unknown:
            # Ошибки в текущем ходе нет, но прошлый ingest оставил
            # неразобранные слова — не говорим «мне всё понятно» (M45).
            values["WORD"] = SlotValue(lemma=unknown[0], text=unknown[0])
            order = [
                "explain_unknown_word",
                "explain_unknown_word_alt",
                "explain_generic",
            ]
        elif error is not None:
            order = ["explain_no_fact", "explain_generic"]
        else:
            order = ["explain_all_clear", "explain_generic"]

        candidates: list[_Candidate] = []
        for construction in by_intent(
            self.constructions, Intent.EXPLAIN_FAILURE
        ):
            if not construction.slot_names.issubset(values):
                continue
            candidates.append(
                _Candidate(construction=construction, values=values)
            )

        priority = {name: index for index, name in enumerate(order)}
        candidates.sort(
            key=lambda item: priority.get(item.construction.id, 99)
        )
        return candidates

    def _direct_azbuka_type(self, lemma: str) -> str | None:
        """Ближайший тип из азбуки: ``обзор → действие`` (M48)."""
        wanted = normalize_word(lemma)
        for node in self.graph.nodes.values():
            if normalize_word(node.name) != wanted:
                continue
            for edge in self.graph.get_out_edges(node.id):
                if (
                    not edge.is_active
                    or edge.relation_type is not RelationType.IS_A
                    or edge.metadata.get("asserted_by") != AZBUKA_SOURCE
                ):
                    continue
                target = self.graph.nodes.get(edge.target_id)
                if target is not None:
                    return target.name
        return None

    def _type_mismatch_candidates(
        self,
        statement: Statement,
        owner_id: uuid.UUID | None,
    ) -> list[_Candidate]:
        """Уточнение для факта, погашенного type check как ``strange``."""
        is_user = (
            statement.subject.node_type is NodeType.USER
            or normalize_word(statement.subject.lemma) == USER_LEMMA
        )
        if is_user:
            type_name = self._direct_azbuka_type(statement.object.lemma)
            if not type_name:
                return []
            construction = next(
                (
                    item
                    for item in self.constructions
                    if item.id == "clarify_type_user"
                ),
                None,
            )
            if construction is None:
                return []
            obj_node = self.graph.find_node(
                statement.object.lemma, statement.object.node_type
            )
            values = {
                "Y": SlotValue(
                    lemma=statement.object.lemma,
                    node_type=statement.object.node_type,
                    node_id=obj_node.id if obj_node is not None else None,
                    pos=statement.object.pos,
                    text=statement.object.form or statement.object.lemma,
                ),
                "CLASS": SlotValue(
                    lemma=type_name,
                    pos="NOUN",
                    text=type_name,
                ),
            }
            return [
                _Candidate(
                    construction=construction,
                    values=values,
                    confidence=1.0,
                )
            ]
        construction = next(
            (
                item
                for item in self.constructions
                if item.id == "clarify_type_mismatch"
            ),
            None,
        )
        if construction is None:
            return []
        return [
            _Candidate(
                construction=construction,
                confidence=1.0,
            )
        ]

    def _acknowledge_candidates(
        self,
        result: ParseResult,
        owner_id: uuid.UUID | None,
    ) -> list[_Candidate]:
        candidates: list[_Candidate] = []
        # M48: strange-рёбра (type check) не должны подтверждаться как факт:
        # «я обзор» / «я улей» → уточнение, а не «Запомнил: ты — это обзор».
        active_facts = [
            statement
            for statement in result.facts()
            if statement_is_active(self.graph, statement, owner_id)
        ]
        strange = [
            statement
            for statement in result.facts()
            if not statement_is_active(self.graph, statement, owner_id)
        ]
        facts = sorted(
            active_facts, key=lambda item: item.confidence, reverse=True
        )

        if not facts:
            # M47.2 (ADR-047): «я не обзор» — не «отрицание в граф не
            # записываю», а явное «больше не считаю тебя обзором».
            retractions = [
                statement
                for statement in result.statements
                if statement.retraction
            ]
            if retractions:
                statement = retractions[-1]
                node = self.graph.find_visible_node(
                    statement.object.lemma,
                    statement.object.node_type,
                    owner_id,
                )
                values = {
                    "X": self._slot_from_statement(statement, 1, node)
                }
                specific = [
                    candidate
                    for candidate in self._simple_candidates(
                        Intent.ACKNOWLEDGE, values=values
                    )
                    if candidate.construction.id == "ack_retraction"
                ]
                if specific:
                    return specific

            if strange:
                mismatch = self._type_mismatch_candidates(
                    strange[-1], owner_id
                )
                if mismatch:
                    return mismatch

            # Отрицание/«наверное» — честно подтверждаем, но в граф не пишем.
            for construction in by_intent(
                self.constructions, Intent.ACKNOWLEDGE
            ):
                if construction.graph_pattern.relation is not None:
                    continue
                if construction.slot_names:
                    continue
                candidates.append(
                    _Candidate(
                        construction=construction,
                        confidence=0.4,
                    )
                )
            candidates.sort(
                key=lambda item: (
                    item.construction.id == "ack_negation",
                    item.construction.weight,
                ),
                reverse=True,
            )
            return candidates

        for statement in facts:
            subject = self.graph.find_visible_node(
                statement.subject.lemma,
                statement.subject.node_type,
                owner_id,
            )
            obj = self.graph.find_visible_node(
                statement.object.lemma,
                statement.object.node_type,
                owner_id,
            )
            values = {
                "X": self._slot_from_statement(
                    statement, 0, subject
                ),
                "Y": self._slot_from_statement(
                    statement, 1, obj
                ),
            }
            verb, preposition = self._verb_parts(statement)

            for construction in by_intent(
                self.constructions, Intent.ACKNOWLEDGE
            ):
                if construction.label and not label_matches(
                    construction.label, statement.label
                ):
                    continue
                if construction.user_only and not values["X"].is_user:
                    continue
                pattern = construction.graph_pattern
                if pattern.relation is None:
                    # Общие «Понял. Записал.» не должны перебивать
                    # конкретную конструкцию факта (M14).
                    continue
                if pattern.relation is not statement.relation:
                    continue
                if pattern.relation is not None and not pattern.is_forward:
                    continue
                if not self._vocabulary_matches(
                    construction, verb, preposition
                ):
                    continue
                if not construction.slot_names.issubset(values):
                    continue
                candidates.append(
                    _Candidate(
                        construction=construction,
                        values=values,
                        verb_lemma=verb,
                        preposition=preposition,
                        confidence=statement.confidence,
                    )
                )

        return sorted(
            candidates,
            key=lambda item: item.construction.weight,
            reverse=True,
        )

    def _question_candidates(
        self,
        result: ParseResult,
        decision: IntentDecision,
        memory: WorkingMemory,
        owner_id: uuid.UUID | None,
    ) -> list[_Candidate]:
        intents = [decision.intent]
        if decision.intent is Intent.ANSWER_DIRECTLY:
            intents.append(Intent.ANSWER_WITH_HEDGE)
        if decision.intent is Intent.TELL_STORY:
            intents.append(Intent.ANSWER_DIRECTLY)

        asked = question_statements(result)
        if asked:
            statement = asked[0]
            subject = self.graph.find_visible_node(
                statement.subject.lemma,
                statement.subject.node_type,
                owner_id,
            )
            obj = self.graph.find_visible_node(
                statement.object.lemma,
                statement.object.node_type,
                owner_id,
            )
            if subject is None:
                return []
            if obj is None:
                if not statement.is_open_question:
                    return []
                return self._open_question_candidates(
                    result, statement, subject, intents, owner_id
                )
            edge = self.graph.find_edge(
                subject.id, obj.id, statement.relation
            )
            if decision.reason == "yes/no contradicts is_a":
                return self._contradiction_candidates(
                    statement, subject, obj, intents, owner_id
                )
            if edge is not None and not edge.is_negated:
                return self._edge_candidates(
                    edge,
                    subject,
                    obj,
                    direction="forward",
                    intents=intents,
                    yes_no=True,
                )
            if edge is not None and edge.is_negated:
                return self._negative_candidates(
                    statement, subject, obj, intents
                )
            if decision.reason == "transitive fact":
                return self._transitive_candidates(
                    statement, subject, intents, owner_id
                )
            return []

        # BUG-007: вопрос не разобран парсером (ошибка no_fact/unknown_word
        # и в реплике нет ни одного концепта или свойства). Нельзя брать
        # тему из случайно активного узла памяти: иначе «причем тут я?»
        # превращается в «Это узел.» по случайной связи графа. Вместо
        # подстановки чужих слов честно уточняем.
        if (
            result.error is not None
            and not result.concepts()
            and not result.properties()
        ):
            return self._simple_candidates(Intent.CLARIFY)

        topic = decision.topic or topic_node(
            result,
            self.graph,
            memory,
            owner_id,
            definition=result.markers.definition,
        )
        if topic is None:
            return []

        candidates: list[_Candidate] = []
        question_word = result.markers.question_word
        kind_question = question_word in _KIND_QUESTION_WORDS
        # «Какие спутники у Марса?» — перечисление известных экземпляров
        # важнее свойства «маленькие» (M33).
        if not result.markers.definition and kind_question:
            candidates.extend(self._instance_candidates(topic, intents))
        # «Какая трава?» — все свойства сразу: «Трава — зелёная и мягкая»
        # (DEBT-208).
        if not result.markers.definition and kind_question:
            candidates.extend(
                self._aggregate_property_candidates(topic, intents)
            )
        if result.markers.definition:
            # «Что такое X?» — только исходящие определения (DEBT-215).
            edges = definition_edges(self.graph, topic, owner_id)
        else:
            edges = visible_edges(self.graph, topic, owner_id)
        # «Какое занятие?» — сначала свойства и прямые определения.
        # Входящее is_a («работа → занятие») оставляем только как
        # крайний случай, когда других связей нет (M24).
        if kind_question and any(
            edge.source_id == topic.id
            and edge.relation_type
            in {RelationType.HAS_PROPERTY, RelationType.IS_A}
            for edge in edges
        ):
            edges = [
                edge
                for edge in edges
                if not (
                    edge.target_id == topic.id
                    and edge.relation_type is RelationType.IS_A
                )
            ]
        edges = sorted(
            edges,
            key=lambda item: item.weight,
            reverse=True,
        )
        for edge in edges[:8]:
            forward = edge.source_id == topic.id
            other_id = edge.target_id if forward else edge.source_id
            other = self.graph.nodes.get(other_id)
            if other is None:
                continue
            if forward:
                candidates.extend(
                    self._edge_candidates(
                        edge,
                        topic,
                        other,
                        direction="forward",
                        intents=intents,
                        yes_no=False,
                        question_word=question_word,
                    )
                )
            else:
                candidates.extend(
                    self._edge_candidates(
                        edge,
                        topic,
                        other,
                        direction="reverse",
                        intents=intents,
                        yes_no=False,
                        question_word=question_word,
                    )
                )

        # Сначала прямые ответы, затем оговорки; внутри — релевантность
        # типу вопроса («что такое» → is_a, «где» → глагольная связь).
        order = {intent: index for index, intent in enumerate(intents)}
        return sorted(
            candidates,
            key=lambda item: (
                order.get(item.construction.intent, 99),
                # Имена экземпляров информативнее общего свойства (M33).
                0 if item.construction.id == "answer_instances" else 1,
                self._relation_priority(
                    item.construction.graph_pattern.relation,
                    question_word,
                ),
                -item.confidence,
                -item.construction.weight,
            ),
        )

    def _open_question_candidates(
        self,
        result: ParseResult,
        statement: Statement,
        subject: Node,
        intents: list[Intent],
        owner_id: uuid.UUID | None,
    ) -> list[_Candidate]:
        """«Что я люблю?» → рёбра субъекта, отобранные по глаголу вопроса."""
        edges = sorted(
            open_question_edges(self.graph, subject, statement, owner_id),
            key=lambda item: item.weight,
            reverse=True,
        )
        candidates: list[_Candidate] = []
        for edge in edges[:8]:
            other = self.graph.nodes.get(edge.target_id)
            if other is None:
                continue
            candidates.extend(
                self._edge_candidates(
                    edge,
                    subject,
                    other,
                    direction="forward",
                    intents=intents,
                    yes_no=False,
                )
            )

        order = {intent: index for index, intent in enumerate(intents)}
        question_word = result.markers.question_word
        return sorted(
            candidates,
            key=lambda item: (
                order.get(item.construction.intent, 99),
                self._relation_priority(
                    item.construction.graph_pattern.relation,
                    question_word,
                ),
                -item.confidence,
                -item.construction.weight,
            ),
        )

    @staticmethod
    def _relation_priority(
        relation: RelationType | None,
        question_word: str | None,
    ) -> int:
        if question_word in {"где", "куда", "откуда"}:
            order = [
                RelationType.RELATED_TO,
                RelationType.PART_OF,
                RelationType.IS_A,
                RelationType.HAS_PROPERTY,
            ]
        elif question_word in _KIND_QUESTION_WORDS:
            order = [
                RelationType.HAS_PROPERTY,
                RelationType.IS_A,
                RelationType.PART_OF,
                RelationType.RELATED_TO,
            ]
        else:
            order = [
                RelationType.IS_A,
                RelationType.SYNONYM,
                RelationType.HAS_PROPERTY,
                RelationType.PART_OF,
                RelationType.RELATED_TO,
            ]
        if relation not in order:
            return 99
        return order.index(relation)

    def _edge_candidates(
        self,
        edge,
        topic: Node,
        other: Node,
        *,
        direction: str,
        intents: list[Intent],
        yes_no: bool | None = None,
        question_word: str | None = None,
    ) -> list[_Candidate]:
        if direction == "forward":
            subject, obj = topic, other
        else:
            subject, obj = other, topic

        values = {
            "X": self._slot_from_node(subject),
            "Y": self._slot_from_node(obj),
        }
        verb: str | None = None
        preposition: str | None = None
        if edge.relation_type is RelationType.RELATED_TO and direction == "forward":
            verb, preposition = self._verb_parts_from_label(edge.metadata.get("label"))

        candidates: list[_Candidate] = []
        for intent in intents:
            for construction in by_intent(self.constructions, intent):
                pattern = construction.graph_pattern

                if construction.id.startswith("no_"):
                    # Отрицательные ответы собирает _negative_candidates.
                    continue
                if construction.id == "answer_properties":
                    # Агрегацию нескольких свойств собирает
                    # _aggregate_property_candidates.
                    continue
                if (
                    construction.id == "answer_what_kind"
                    and question_word not in _KIND_QUESTION_WORDS
                ):
                    # Короткий ответ «Оплачиваемое.» только на «какое …?».
                    continue
                if pattern.relation is None:
                    continue
                if pattern.relation is not edge.relation_type:
                    continue
                if pattern.direction != direction:
                    continue
                if yes_no is not None and construction.yes_no != yes_no:
                    continue
                if construction.label and not label_matches(
                    construction.label, edge.metadata.get("label")
                ):
                    continue
                if construction.user_only and not values["X"].is_user:
                    continue
                if not self._vocabulary_matches(
                    construction, verb, preposition
                ):
                    continue
                if not construction.slot_names.issubset(values):
                    continue

                candidates.append(
                    _Candidate(
                        construction=construction,
                        values=values,
                        verb_lemma=verb,
                        preposition=preposition,
                        confidence=min(edge.weight, 1.0),
                    )
                )
        return candidates

    # --- ответы на yes/no и вывод --------------------------------------

    def _property_adjective(self, node: Node, topic: Node) -> str:
        return self.morph.inflect_adjective(
            node.name,
            case="nominative",
            gender=self.morph.gender(topic.name),
        )

    def _instance_candidates(
        self,
        topic: Node,
        intents: list[Intent],
    ) -> list[_Candidate]:
        """«Какие спутники у Марса?» → «Это Фобос и Деймос.» (M33).

        Экземпляры — входящие ``IS_A`` в тему: их имена полезнее общего
        свойства «маленькие».
        """
        if Intent.ANSWER_DIRECTLY not in intents:
            return []

        weights: dict[uuid.UUID, float] = {}
        nodes: dict[uuid.UUID, Node] = {}
        for edge in self.graph.get_in_edges(topic.id):
            if edge.relation_type is not RelationType.IS_A:
                continue
            if edge.is_negated or edge.weight < 0.5:
                continue
            node = self.graph.nodes.get(edge.source_id)
            if node is None or node.node_type is not NodeType.CONCEPT:
                continue
            if node.id == topic.id:
                continue
            nodes[node.id] = node
            weights[node.id] = max(weights.get(node.id, 0.0), edge.weight)
        if len(nodes) < 2:
            return []

        ordered = sorted(
            nodes.values(), key=lambda node: weights[node.id], reverse=True
        )
        names = [self._instance_name(node) for node in ordered[:5]]
        text = ", ".join(names[:-1]) + " и " + names[-1]
        construction = next(
            (
                item
                for item in by_intent(
                    self.constructions, Intent.ANSWER_DIRECTLY
                )
                if item.id == "answer_instances"
            ),
            None,
        )
        if construction is None:
            return []

        values = {
            "X": SlotValue(
                lemma=text,
                node_type=NodeType.CONCEPT,
                text=text,
            ),
            "Y": self._slot_from_node(topic),
        }
        return [
            _Candidate(
                construction=construction,
                values=values,
                confidence=min(weights.values()),
            )
        ]

    def _instance_name(self, node: Node) -> str:
        form = node.metadata.get("form")
        text = (
            str(form)
            if form
            else self.morph.inflect_noun(node.name, "nominative")
        )
        if self._is_proper_name(node):
            text = text[:1].upper() + text[1:]
        return text

    def _aggregate_property_candidates(
        self,
        topic: Node,
        intents: list[Intent],
    ) -> list[_Candidate]:
        """Все свойства сразу: «Трава — зелёная и мягкая» (DEBT-208)."""
        if Intent.ANSWER_DIRECTLY not in intents:
            return []

        edges = [
            edge
            for edge in self.graph.get_out_edges(topic.id)
            if edge.relation_type is RelationType.HAS_PROPERTY
            and not edge.is_negated
            and edge.weight >= 0.5
        ]
        if len(edges) < 2:
            return []

        edges.sort(key=lambda item: item.weight, reverse=True)
        adjectives = [
            self._property_adjective(node, topic)
            for edge in edges
            if (node := self.graph.nodes.get(edge.target_id)) is not None
        ]
        if len(adjectives) < 2:
            return []

        primary = " и ".join(adjectives)
        secondary = " и ".join(reversed(adjectives))
        variants = [primary]
        if secondary != primary:
            variants.append(secondary)

        candidates: list[_Candidate] = []
        for variant in variants:
            for construction in by_intent(
                self.constructions, Intent.ANSWER_DIRECTLY
            ):
                if construction.id != "answer_properties":
                    continue
                values = {
                    "X": self._slot_from_node(topic),
                    "Y": SlotValue(
                        lemma=variant,
                        node_type=NodeType.PROPERTY,
                        text=variant,
                    ),
                }
                candidates.append(
                    _Candidate(
                        construction=construction,
                        values=values,
                        confidence=min(
                            edge.weight for edge in edges[: len(adjectives)]
                        ),
                    )
                )
        return candidates

    def _negative_candidates(
        self,
        statement: Statement,
        subject: Node,
        obj: Node,
        intents: list[Intent],
    ) -> list[_Candidate]:
        """«Нет, трава не синяя» после коррекции (DEBT-210)."""
        values = {
            "X": self._slot_from_node(subject),
            "Y": self._slot_from_node(obj),
        }
        by_relation = {
            RelationType.HAS_PROPERTY: "no_property",
            RelationType.IS_A: "no_is_a",
        }
        wanted_id = by_relation.get(statement.relation, "no_generic")

        candidates: list[_Candidate] = []
        for intent in intents:
            for construction in by_intent(self.constructions, intent):
                if construction.id != wanted_id:
                    continue
                if not construction.slot_names.issubset(values):
                    continue
                candidates.append(
                    _Candidate(
                        construction=construction,
                        values=values,
                        confidence=1.0,
                    )
                )
        return candidates

    def _contradiction_candidates(
        self,
        statement: Statement,
        subject: Node,
        obj: Node | None,
        intents: list[Intent],
        owner_id: uuid.UUID | None,
    ) -> list[_Candidate]:
        """«Трава — животное?» → «Нет, трава — это растение» (DEBT-210)."""
        alternatives = contradiction_edges(
            self.graph, subject, obj.id if obj is not None else None, owner_id
        )
        if not alternatives:
            return []
        best = max(alternatives, key=lambda item: item.weight)
        true_node = self.graph.nodes.get(best.target_id)
        if true_node is None:
            return []

        values = {
            "X": self._slot_from_node(subject),
            "Y": (
                self._slot_from_node(obj)
                if obj is not None
                else SlotValue(
                    lemma=statement.object.lemma,
                    node_type=statement.object.node_type,
                    pos=statement.object.pos,
                )
            ),
            "Z": self._slot_from_node(true_node),
        }

        candidates: list[_Candidate] = []
        for intent in intents:
            for construction in by_intent(self.constructions, intent):
                if construction.id != "no_is_a_conflict":
                    continue
                if not construction.slot_names.issubset(values):
                    continue
                candidates.append(
                    _Candidate(
                        construction=construction,
                        values=values,
                        confidence=best.weight,
                    )
                )
        return candidates

    def _transitive_candidates(
        self,
        statement: Statement,
        subject: Node,
        intents: list[Intent],
        owner_id: uuid.UUID | None,
    ) -> list[_Candidate]:
        """«Саша живёт в городе?» → «Да, Саша живёт в Москве (город)»."""
        paths = transitive_edges(
            self.graph, subject, statement, owner_id
        )
        candidates: list[_Candidate] = []
        for first, middle, second, target, _ in paths:
            verb, preposition = self._verb_parts_from_label(
                first.metadata.get("label")
            )
            values = {
                "X": self._slot_from_node(subject),
                "Y": self._slot_from_node(middle),
                "Z": self._slot_from_node(target),
            }
            for intent in intents:
                for construction in by_intent(self.constructions, intent):
                    if construction.id != "yes_transitive":
                        continue
                    if not self._vocabulary_matches(
                        construction, verb, preposition
                    ):
                        continue
                    if not construction.slot_names.issubset(values):
                        continue
                    candidates.append(
                        _Candidate(
                            construction=construction,
                            values=values,
                            verb_lemma=verb,
                            preposition=preposition,
                            confidence=min(first.weight, second.weight),
                        )
                    )
        return candidates

    # --- служебные преобразования -------------------------------------

    def _slot_from_node(self, node: Node) -> SlotValue:
        # Для причастий («оплачиваемое») лемма в графе — глагол
        # («оплачивать»). Сохранённая форма точнее для ответа (M24).
        text = None
        if node.metadata.get("case_sensitive") or str(
            node.metadata.get("pos") or ""
        ) == "NUM":
            text = node.name
        elif node.node_type is NodeType.PROPERTY:
            form = node.metadata.get("form")
            pos = str(node.metadata.get("pos") or "")
            # M40: прилагательное должно согласоваться с подлежащим
            # («осьминог — умный»), сохранённая форма может быть во
            # множественном числе («умные»). Причастия и глаголы
            # по-прежнему берут готовую форму (M24).
            if form and not pos.startswith("ADJ"):
                text = str(form)
        return SlotValue(
            lemma=node.name,
            node_type=node.node_type,
            node_id=node.id,
            pos=str(node.metadata.get("pos") or "NOUN"),
            # Профильный USER-узел может называться «пользователь <имя>».
            is_user=(
                node.node_type is NodeType.USER
                or node.name.casefold() == USER_LEMMA
            ),
            proper=self._is_proper_name(node),
            text=text,
        )

    def _is_proper_name(self, node: Node) -> bool:
        """Имя собственное: PROPN, ребро «имя» или pymorphy2 (DEBT-218)."""
        if str(node.metadata.get("pos") or "") == "PROPN":
            return True
        if node.name.casefold() == USER_LEMMA:
            return False
        if self.morph.is_proper_word(node.name):
            return True
        return any(
            edge.metadata.get("label") == USER_NAME_LABEL
            and not edge.is_negated
            for edge in self.graph.get_in_edges(node.id)
        )

    def _slot_from_statement(
        self,
        statement: Statement,
        index: int,
        node: Node | None,
    ) -> SlotValue:
        mention = statement.subject if index == 0 else statement.object
        is_user = mention.lemma.casefold() == USER_LEMMA
        if node is not None:
            proper = self._is_proper_name(node)
        else:
            proper = str(mention.pos) == "PROPN" or (
                index == 1 and statement.label == USER_NAME_LABEL
            )
        # M48: сокращение «ПО» регистрозависимо, а число не склоняется:
        # не даём рендерингу превратить их в «по» или иную форму.
        preserve = (
            mention.features.get("case_sensitive") == "true"
            or mention.features.get("abbreviation") == "true"
            or str(mention.pos) == "NUM"
        )
        return SlotValue(
            lemma=node.name if node is not None else mention.lemma,
            node_type=mention.node_type,
            node_id=node.id if node is not None else None,
            pos=mention.pos,
            is_user=is_user,
            proper=proper,
            text=mention.form if preserve and mention.form else None,
        )

    def _verb_parts(
        self, statement: Statement
    ) -> tuple[str | None, str | None]:
        if statement.relation is not RelationType.RELATED_TO:
            return None, None
        return self._verb_parts_from_label(statement.label)

    def _verb_parts_from_label(
        self, label: str | None
    ) -> tuple[str | None, str | None]:
        if not label:
            return None, None
        if "_" in label:
            verb, preposition = label.split("_", 1)
            return verb, preposition
        if self.morph.is_verb(label):
            return label, None
        return None, None

    @staticmethod
    def _verb_requires_instrumental(verb: str | None) -> bool:
        """«питаться», «являться», «работать» → творительный падеж (M39)."""
        if not verb:
            return False
        return normalize_word(verb) in _INSTRUMENTAL_VERBS

    @staticmethod
    def _vocabulary_matches(
        construction: Construction,
        verb: str | None,
        preposition: str | None,
    ) -> bool:
        template = construction.template
        needs_verb = "{VERB_PRES}" in template
        needs_prep = "{PREP}" in template

        if needs_verb and verb is None:
            return False
        if needs_prep and not preposition:
            return False
        if needs_verb and not needs_prep and preposition:
            # «трава расти газон» вместо «расти на газоне».
            return False
        return True

    # --- рендеринг -----------------------------------------------------

    def render_slots(
        self,
        construction: Construction,
        values: dict[str, SlotValue],
        *,
        verb_lemma: str | None = None,
        preposition: str | None = None,
        emotion_adv: str | None = None,
        confidence: float = 1.0,
    ) -> str:
        """Публичный рендер конструкции с готовыми слотами (для realizer'а)."""
        candidate = _Candidate(
            construction=construction,
            values=dict(values),
            verb_lemma=verb_lemma,
            preposition=preposition,
            emotion_adv=emotion_adv,
            confidence=confidence,
        )
        return self.render(candidate)

    def render(self, candidate: _Candidate) -> str:
        construction = candidate.construction
        text = construction.template

        for name, value in candidate.values.items():
            placeholder = f"{{{name}}}"
            if placeholder not in text:
                continue
            spec: SlotSpec = construction.slots[name]
            text = text.replace(
                placeholder,
                self._render_slot(value, spec, candidate, name),
            )

        if "{VERB_PRES}" in text:
            if not candidate.verb_lemma:
                return ""
            subject = candidate.values.get("X")
            person = (
                "2per"
                if subject is not None and subject.is_user
                else "3per"
            )
            text = text.replace(
                "{VERB_PRES}",
                self.morph.conjugate_present(
                    candidate.verb_lemma, person=person
                ),
            )

        if "{PREP}" in text:
            text = text.replace("{PREP}", candidate.preposition or "")

        if "{EMOTION_ADV}" in text:
            text = text.replace(
                "{EMOTION_ADV}", candidate.emotion_adv or "непросто"
            )

        text = re.sub(r"\s+", " ", text).strip()
        text = re.sub(r"\s+([.,!?;:])", r"\1", text)
        if text:
            text = text[0].upper() + text[1:]
        return text

    def _render_slot(
        self,
        value: SlotValue,
        spec: SlotSpec,
        candidate: _Candidate,
        slot_name: str,
    ) -> str:
        case = spec.case
        if case == "auto":
            case = case_for_preposition(candidate.preposition)
        # M39: «Пингвин питается …» требует творительного падежа, хотя
        # шаблон answer_verb_noprep объявляет объект винительным.
        if (
            slot_name == "Y"
            and candidate.construction.id.endswith("_verb_noprep")
            and self._verb_requires_instrumental(candidate.verb_lemma)
        ):
            case = "instrumental"

        if value.text is not None:
            return value.text

        if value.is_user and value.node_type in {
            NodeType.CONCEPT,
            NodeType.USER,
        }:
            return _USER_PRONOUNS.get(case, "ты")

        if value.node_type is NodeType.PROPERTY or spec.pos == "adjective":
            gender = None
            if spec.agree_with:
                agreement = candidate.values.get(spec.agree_with)
                if agreement is not None:
                    gender = self.morph.gender(agreement.lemma)
            return self.morph.inflect_adjective(
                value.lemma,
                case="nominative" if case == "auto" else case,
                gender=gender,
            )

        text = self._inflect_phrase(value.lemma, case)
        if value.proper:
            text = text[:1].upper() + text[1:]
        return text

    def _inflect_phrase(self, lemma: str, case: str) -> str:
        """Склоняет слово или составной термин «чёрная дыра» (DEBT-211)."""
        words = lemma.split()
        if len(words) <= 1:
            return self.morph.inflect_noun(lemma, case)

        # «Промежуток времени»: вершина стоит первой, зависимый
        # родительный падеж не склоняется вместе с ней (M12 фаза 5).
        if (
            len(words) == 2
            and self.morph.is_noun(words[0])
            and self.morph.is_noun(words[-1])
            and self.morph.case(words[-1]) == "gent"
        ):
            head = self.morph.inflect_noun(words[0], case)
            return f"{head} {words[-1]}"

        head = words[-1]
        gender = self.morph.gender(head)
        inflected = [
            self.morph.inflect_adjective(
                word, case=case, gender=gender
            )
            for word in words[:-1]
        ]
        inflected.append(self.morph.inflect_noun(head, case))
        return " ".join(inflected)

    # --- мониторинг ----------------------------------------------------

    def _monitor(
        self,
        text: str,
        candidate: _Candidate,
        decision: IntentDecision,
        context: TurnContext,
    ) -> bool:
        if not text or len(text) > 300:
            return False

        if (
            context.last_response
            and _normalize_text(text) == _normalize_text(context.last_response)
            and candidate.construction.id
            not in {"clarify_word_definition", "ack_possessive"}
            and candidate.construction.intent
            is not Intent.ANSWER_PERSONAL_FACT
        ):
            return False

        if (
            candidate.construction.intent is Intent.ANSWER_DIRECTLY
            and candidate.confidence < 0.5
        ):
            return False

        # Адекватность: ответ на вопрос обязан содержать тему вопроса.
        # Исключение — вопрос о вере/мнении: ответ говорит о самом Грише
        # и не опирается на узел графа (M15).
        if decision.intent in {
            Intent.ANSWER_DIRECTLY,
            Intent.ANSWER_WITH_HEDGE,
        }:
            if decision.reason == "belief question":
                return True
            if decision.topic is None:
                return False
            if decision.topic.id not in candidate.used_node_ids:
                return False

        return True
