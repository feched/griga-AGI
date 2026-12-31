"""Выбор коммуникативного намерения (ADR-004, шаг 1).

Намерение — функция ответа, а не слово. Правила разрешения:

- приветствие → поздороваться;
- эмоция → выразить эмпатию;
- команда → отказать (v0.1 не выполняет действий);
- вопрос с найденным фактом → ответить прямо/с оговоркой;
- вопрос без факта → признать незнание;
- новая информация → запомнить факт;
- непонятная реплика → уточнить.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from enum import Enum

from griga.graph.azbuka import azbuka_ancestors
from griga.graph.edge import (
    SCOPE_SESSION,
    SCOPE_SHARED,
    SCOPE_USER,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType, label_matches
from griga.perception.models import (
    EVENT_FOOD_LABEL,
    EVENT_LABEL,
    EVENT_OBJECT_LABEL,
    EVENT_PLACE_LABEL,
    SELF_LEMMA,
    USER_LEMMA,
    Markers,
    Mention,
    ParseResult,
    Polarity,
    SpeechAct,
    Statement,
)
from griga.perception.morphology import normalize_word
from griga.thinking.spreader import WorkingMemory
from griga.tracing.marks import is_service_node

# Длинный рассказ: больше 25 слов и есть события (M17).
_LONG_STORY_MIN_WORDS = 25
# Приветствие с историей: больше 15 слов или несколько событий (M18).
_GREETING_STORY_MIN_WORDS = 15

# Вопросы о возможностях Гриши (M21).
_ABILITY_WHO_RE = re.compile(r"\bкто\s+(?:ты|вы)\b")
_ABILITY_CANNOT_RE = re.compile(
    r"\bчто\s+(?:ты\s+)?не\s+(?:умеешь|можешь)\b"
)
_ABILITY_CAN_RE = re.compile(r"\bчто\s+(?:ты\s+)?(?:умеешь|можешь)\b")
# Рефлексия о беседе (M21).
_REFLECTION_NOUNS = frozenset(
    {
        "разговор",
        "разговоре",
        "разговора",
        "беседа",
        "беседе",
        "беседы",
        "общение",
        "общении",
        "общения",
    }
)
_REFLECTION_CUES = frozenset(
    {"думаешь", "скажешь", "впечатление", "понравилось"}
)
# «Зачем ты каждый раз говоришь мне, что ты Гриша?» — мета-вопрос о
# собственном поведении, а не запрос факта из графа (M24).
_META_QUESTION_WORDS = frozenset({"зачем", "почему", "как"})
_META_QUESTION_PRONOUNS = frozenset({"ты", "тебя", "тебе", "тобой"})
_META_SPEECH_PREFIXES = ("говор", "называ")
_WORD_RE = re.compile(r"[А-Яа-яЁёA-Za-z]+")
# M50: «Все те же», «Всё те же», «Те же» — восстановление контекста.
_RESTORE_RE = re.compile(
    r"^\s*(?:а\s+|ну\s+|и\s+)?(?:вс[её]\s+)?те\s+же"
    r"(?:\s+самые)?\s*[.!?…]*\s*$",
    re.IGNORECASE,
)
_HUMAN_LEMMA = "человек"
# «Расскажи о себе» / «о себе рассказать» — самопрезентация (M25/M43).
_SELF_DISCLOSURE_RE = re.compile(
    r"(?:\bрасскажи(?:те)?\s+(?:мне\s+)?(?:о|про)\s+себ[ея]\b"
    r"|\b(?:о|про)\s+себ[ея]\b[^.!?…]{0,40}?\bрассказать\b)"
)
# M39: «Расскажи про Солнце», «Объясни, почему небо голубое» — просьба
# рассказать/объяснить, а не команда выполнить действие.
_COGNITIVE_REQUEST_RE = re.compile(
    r"\b(?:расскажи(?:те)?|объясни(?:те)?|покажи(?:те)?|найди(?:те)?)\b"
    r".*\b(?:о|об|обо|про|почему|зачем|как|что|где|когда)\b",
    re.IGNORECASE,
)
_COGNITIVE_ACTION_LEMMAS = frozenset(
    {"рассказать", "объяснить", "показать", "найти", "рассказ"}
)
# M44: «давай поговорим», «давай поболтаем» — приглашение к беседе, а не
# команда. Раньше императив «давай» уводил такую реплику в отказ.
_SMALL_TALK_RE = re.compile(
    r"\bдавай(?:те)?\b[^.!?…]{0,25}?"
    r"\b(?:поговор\w*|поболта\w*|пообща\w*|побеседу\w*|потрещ\w*)\b",
    re.IGNORECASE,
)
# M45: приглашение к беседе может быть длиннее 25 символов:
# «давай ... а сейчас поговорим о насущем». Достаточно «давай» и
# диалогового глагола в любом месте реплики.
_DIALOGUE_VERB_RE = re.compile(
    r"\b(?:поговор\w*|поболта\w*|пообща\w*|побеседу\w*|потрещ\w*|"
    r"обсуд\w*|разговор\w*)\b",
    re.IGNORECASE,
)
# M45: отказ уместен только при action-глаголе. «Давай без приколов» —
# не команда писать код, а просьба о разговоре.
_ACTION_VERB_RE = re.compile(
    r"\b(?:сделай(?:те)?|напиши(?:те)?|создай(?:те)?|удали(?:те)?|"
    r"открой(?:те)?|закрой(?:те)?|запусти(?:те)?|выполни(?:те)?|"
    r"построй(?:те)?|нарисуй(?:те)?|запусти(?:те)?|переведи(?:те)?|"
    r"вычисли(?:те)?|посчитай(?:те)?|расскажи(?:те)?|"
    r"покажи(?:те)?|найди(?:те)?)\b",
    re.IGNORECASE,
)
# M44: «Расскажи всё», «Расскажи, что знаешь» — тоже самопрезентация,
# а не просьба о рассказе про конкретный предмет.
_SELF_KNOWLEDGE_RE = re.compile(
    r"\bрасскажи(?:те)?[,\s]+(?:мне\s+)?"
    r"(?:вс[её](?:[,\s]+что\s+(?:ты\s+)?знаешь)?"
    r"|что\s+(?:ты\s+)?знаешь|о\s+чем\s+знаешь)"
    r"(?:\s+(?:о|про)\s+себ[ея])?[.!?…]*$"
)
# M44: «Ты пока не знаешь выходной» — не претензия к графу, а болтовня.
# Не путаем с вопросом «Ты не знаешь, что такое X?»: он остаётся вопросом.
_KNOWLEDGE_DENIAL_RE = re.compile(
    r"\bты\s+(?:пока\s+)?не\s+знаешь\b", re.IGNORECASE
)
# «Кто я такой?», «Кем я работаю?» — вопросы о личности пользователя (M25).
_IDENTITY_WORK_RE = re.compile(r"\bработ\w*\b")
# «Где я работаю?» — место, а не профессия (M45).
_OCCUPATION_QUESTION_RE = re.compile(
    r"\bгде\b[^?!.]{0,30}\bработ\w*\b", re.IGNORECASE
)
# M48: «Сколько мне лет?», «Какой у меня возраст?» — вопрос о возрасте.
_AGE_QUESTION_RE = re.compile(
    r"\bсколько\s+(?:же\s+)?(?:мне|тебе|ему|ей|нам|вам)\s+"
    r"(?:уже\s+|сейчас\s+)?(?:лет|год(?:а|ов)?)\b"
    r"|\bкакой\s+у\s+(?:меня|тебя)\s+возраст\b",
    re.IGNORECASE,
)
# M48: «Чего ты перепутал?» — вопрос о непонятном, а не справка о себе.
# «Чего ты хочешь?» под шаблон не попадает и остаётся вопросом к Грише.
_CONFUSED_QUESTION_RE = re.compile(
    r"\bчего\b[^?!.]{0,40}\bперепута\w*", re.IGNORECASE
)
_IDENTITY_PRONOUNS = frozenset({"я", "мы", "меня", "мне", "мной"})
# «Что такое X?» и «Что значит X?» — определение, даже если в вопросе
# есть «ты/тебя»: «Ты не знаешь, что такое вредная?» (M27).
_DEFINITION_QUESTION_RE = re.compile(
    r"\bчто\s+(?:такое|значит|означает)\b"
)
# M45: разговор о разговоре, а не факт о мире.
_META_DISCUSSION_RE = re.compile(
    r"\b(?:мы\s+(?:только\s+что\s+)?обсужда\w*\s+(?:то|что|как)|"
    r"переш[её]л\w*\s+на\s+вы|на\s+вы\s+переш[её]л\w*|"
    r"без\s+таких\s+приколов|"
    r"следишь\s+за\s+контекст\w*|ты\s+говориш\w*|ты\s+сказал\w*|"
    r"я\s+хочу\s+убедить|поверил\w*\s+тому|"
    r"(?:веришь|венришь)\s+в\s+(?:то|это)|"
    r"обманывать\s+не\s+хорошо)\b",
    re.IGNORECASE,
)
# «Создатель» как роль пользователя: «ты мой создатель?», «кто твой
# создатель?», «доказать, что я твой создатель». Вопрос об определении
# слова «создатель» сюда не попадает — он разбирается раньше.
_CREATOR_QUESTION_RE = re.compile(r"\bсоздател\w*\b", re.IGNORECASE)
_CREATOR_POSSESSIVE_RE = re.compile(
    r"\b(?:твой|твоя|тво[её]го|твоим|мой|моя|мо[её]го|моим)\b",
    re.IGNORECASE,
)
# M46: «ты можешь назвать меня другом?» — просьба о социальной роли,
# а не вопрос об определении слова «дружба» в придаточном.
_RELATION_REQUEST_RE = re.compile(
    # Просьба, а не упрёк: нужен модальный глагол или «считаешь».
    # «Почему ты называешь меня другом?» сюда не попадает.
    r"\b(?:мож(?:ешь|ете|ет|но)|счита(?:ешь|ете|ет|ть))\b"
    r"[\s\S]{0,40}?\bменя\s+"
    r"(?:(?:наз(?:вать|ови|ывать)|счита(?:ть|ешь|ете|ет))\s+)?"
    r"(?:сво(?:им|ей|ю|ё|его|ими)\s+)?(?P<form>[а-яё]+)",
    re.IGNORECASE,
)


# M47.1 (ADR-047): belief-вопросы — об эпистемическом состоянии, а не о
# факте мира. Узкие шаблоны: «ты в это веришь?» остаётся answer_directly.
_BELIEF_BELIEVE_RE = re.compile(
    r"\bты\s+веришь\s*,?\s*(?:в\s+то\s*,?\s*)?что\b", re.IGNORECASE
)
_BELIEF_SURE_RE = re.compile(r"\bты\s+уверен[а]?\b", re.IGNORECASE)
_BELIEF_SOURCE_RE = re.compile(
    r"\bоткуда\s+ты\s+(?:это\s+|так\s+|об\s+этом\s+)?знаешь\b",
    re.IGNORECASE,
)
_BELIEF_KNOWS_ME_RE = re.compile(
    r"\bчто\s+ты\s+знаешь\s+(?:обо\s+мне|про\s+меня)\b", re.IGNORECASE
)
_BELIEF_TOLD_RE = re.compile(
    r"\bчто\s+я\s+тебе\s+(?:говорил[а]?|рассказывал[а]?|сказал[а]?)\b",
    re.IGNORECASE,
)
_BELIEF_STOPWORDS = frozenset(
    {
        "ты", "я", "мы", "он", "она", "оно", "они", "это", "этот", "эта",
        "что", "чтобы", "как", "так", "там", "тут", "вот", "же", "ли",
        "твой", "твоя", "твое", "твои", "мой", "моя", "мое", "мои",
        "веришь", "думаешь", "уверен", "уверена", "знаешь", "говорил",
        "говорила", "рассказывал", "рассказывала", "сказал", "сказала",
        "обо", "мне", "меня", "про", "тебе", "тебя", "они", "все",
    }
)
_BELIEF_RANK = {"confirmed": 3, "asserted": 2, "negated": 1, "retracted": 0}


class Intent(str, Enum):
    """Стартовый набор ADR-004 + служебные намерения v0.1."""

    GREET = "поздороваться"
    EMPATHIZE = "выразить_эмпатию"
    ANSWER_DIRECTLY = "ответить_прямо"
    ANSWER_WITH_HEDGE = "ответить_с_оговоркой"
    ADMIT_IGNORANCE = "признать_незнание"
    ACKNOWLEDGE = "запомнить_факт"
    CLARIFY = "уточнить"
    REFUSE = "отказать"
    NARRATIVE_START = "начать_рассказ"
    EXPLAIN_FAILURE = "объяснить_непонимание"
    ANSWER_SELF = "ответить_о_себе"
    TELL_EVENT = "запомнить_событие"
    SUMMARIZE_CONTEXT = "summarize_context"
    LINGUISTIC_LIMIT = "linguistic_limit"
    ACK_STORY = "ack_story"
    ANSWER_PERSONAL_FACT = "answer_personal_fact"
    ANSWER_WHY = "answer_why"
    ANSWER_ABILITIES = "answer_abilities"
    REFLECT_ON_DIALOGUE = "reflect_on_dialogue"
    META_QUESTION = "meta_question"
    ANSWER_IDENTITY = "answer_identity"
    # M47.1 (ADR-047): вопрос о вере/знании («ты веришь, что я…?»,
    # «откуда ты знаешь?»), а не о факте мира.
    ANSWER_BELIEF = "answer_belief"
    TELL_ABOUT_SELF = "tell_about_self"
    CLARIFY_EVENT = "clarify_event"
    # M39: «Расскажи про Солнце» — не отказ, а просьба о рассказе.
    TELL_STORY = "tell_story"
    # M40: «Сколько сердец у осьминога?» и «Что будет, если …?» —
    # ответ цитатой известного факта из графа.
    ANSWER_COUNT = "answer_count"
    ANSWER_CONSEQUENCE = "answer_consequence"
    # M44: короткая реплика без факта и вопроса, «давай поговорим».
    # Верификатор в этом режиме проверяет только Safety и язык.
    SMALL_TALK = "small_talk"
    # M45: «ты понял?» / «тебе всё понятно?» — проверка понимания.
    CHECK_UNDERSTANDING = "check_understanding"
    # M45: «ты мой создатель?» / «кто твой создатель?» — подтверждение
    # того, что пользователь уже говорил о роли.
    CONFIRM_CREATOR = "confirm_creator"
    # M46: «ты можешь назвать меня другом?» — согласие на социальную
    # роль, а не определение слова и не эмпатия.
    CONFIRM_RELATION = "confirm_relation"
    # M45: разговор о самом разговоре («ты перешёл на вы», «мы
    # обсуждали») — это диалог, а не материал для графа.
    DIALOGUE_META = "dialogue_meta"
    # M45: «Где я работаю?» — место работы (WORKS_IN), отдельно от
    # профессии и личности.
    ANSWER_OCCUPATION = "answer_occupation"
    # M48: «Сколько мне лет?» — возраст из факта «пользователь — возраст — 21».
    ANSWER_AGE = "answer_age"
    # M50 (ADR-050): персональный подграф активного события/действия и
    # восстановление предыдущих активных узлов/ответа («все те же»).
    ANSWER_PERSONAL_SUBGRAPH = "answer_personal_subgraph"
    RESTORE_CONTEXT = "restore_context"


@dataclass(frozen=True)
class IntentDecision:
    intent: Intent
    confidence: float = 1.0
    topic: Node | None = None
    reason: str = ""
    question_word: str | None = None
    event_date: str | None = None
    date_label: str | None = None
    event_action: str | None = None
    # Узел-причина для ответа «Почему?» (M20).
    cause: Node | None = None
    # ``why`` / ``iz_za`` — выбор шаблона ответа.
    why_kind: str | None = None
    # Цепочка причин от первопричины к событию (M21).
    cause_chain: tuple[Node, ...] = ()
    # Метаданные «Почему?»: готовая фраза причины из исходного текста (M41).
    cause_quote: str | None = None
    # ``can`` / ``cannot`` / ``about`` — вопрос о возможностях (M21).
    ability_kind: str | None = None
    # ``work`` / ``who`` — вопрос о личности пользователя (M25).
    identity_kind: str | None = None
    # Найденная профессия или категория пользователя (M25).
    identity_target: Node | None = None
    # Готовая фраза-цитата из графа: известное число или следствие (M40).
    quote: str | None = None
    # M41: составляющие ответа «Сколько X у Y?» без готовой цитаты.
    count_item: Node | None = None
    count_owner: Node | None = None
    count_value: str | None = None
    # M46: слово-роль для согласия — «друг» из «назвать меня другом».
    relation_lemma: str | None = None
    # M47.1 (ADR-047): belief-вопрос — вид и статус известного ребра.
    belief_kind: str | None = None
    belief_status: str | None = None
    # M48: найденный возраст пользователя для «Сколько мне лет?».
    age_value: str | None = None
    # M50: человеческие узлы персонального подграфа (ADR-050).
    subgraph_targets: tuple[Node, ...] = ()


def question_statements(result: ParseResult):
    return tuple(
        statement for statement in result.statements if statement.is_question
    )


def topical_concepts(result: ParseResult):
    """Концепты реплики без служебного узла «пользователь» (M13)."""
    return tuple(
        mention
        for mention in result.concepts()
        if mention.lemma != USER_LEMMA
    )


def known_unknown_node(
    result: ParseResult,
    graph: KnowledgeGraph,
    owner_id: uuid.UUID | None = None,
) -> Node | None:
    """Слово, которое парсер не разобрал, но граф уже знает (M41).

    Аббревиатуры вроде «ИИ»/«ПО» не всегда попадают в упоминания, но
    могут быть узлом графа. Fallback должен узнать их в текущей реплике,
    а не отвечать про случайный активный концепт из памяти.
    """
    for word in result.unknown_words:
        node = graph.find_visible_node(word, None, owner_id)
        if node is not None:
            return node
    return None


def answer_topic(topic: Node | None, subject: Node | None) -> Node | None:
    """Тема ответа без служебных узлов (M13).

    «Гриша» не должен становиться темой вопроса «ты знаешь, что такое
    утро?»: иначе незнание звучит как «не знаю, что такое ты».
    """
    if topic is not None and is_service_node(topic):
        topic = None
    if subject is not None and is_service_node(subject):
        subject = None
    if topic is not None and topic.node_type is not NodeType.SELF:
        return topic
    if subject is not None and subject.node_type in {
        NodeType.CONCEPT,
        NodeType.USER,
    }:
        return subject
    return None


def topic_node(
    result: ParseResult,
    graph: KnowledgeGraph,
    memory: WorkingMemory,
    owner_id: uuid.UUID | None = None,
    *,
    definition: bool = False,
) -> Node | None:
    """Первый концепт реплики, который реально есть в графе.

    Для вопроса об определении тема — только названное слово. Если его
    нет в графе, нельзя подменять тему случайно активным концептом:
    «Что такое вредная?» не должно отвечать фактом о «сущности» (M27).
    """
    for mention in result.concepts():
        node = graph.find_visible_node(
            mention.lemma, mention.node_type, owner_id
        )
        if node is not None:
            return node

    # «Что такое ты?», «что тебе рассказать?» — тема сам Гриша (M13).
    # Если в реплике есть другой концепт («ты знаешь, что такое утро?»),
    # тема — он, а не Гриша.
    if not topical_concepts(result):
        for mention in result.nodes:
            if mention.node_type is not NodeType.SELF:
                continue
            node = graph.find_visible_node(
                mention.lemma, NodeType.SELF, owner_id
            )
            if node is not None:
                return node

    # Если в реплике назван явный концепт, но его нет в графе, нельзя
    # подменять тему случайно активным концептом из прошлой памяти:
    # «Какая пара?» после «Я пошел в колледж» должно уточнять событие,
    # а не отвечать про колледж (M25 + M50.1).
    if topical_concepts(result):
        return None

    for item in memory:
        if is_service_node(item.node):
            continue
        if item.node.node_type is not NodeType.CONCEPT:
            continue
        # Сид-модель себя не должна становиться темой случайного вопроса (M21).
        if item.node.metadata.get("seed") == "self_model":
            continue
        return item.node
    return None


def visible_edges(
    graph: KnowledgeGraph,
    node: Node,
    owner_id: uuid.UUID | None = None,
):
    """Исходящие и входящие рёбра, доступные этому пользователю."""
    edges = graph.get_out_edges(node.id) + graph.get_in_edges(node.id)
    edges = [edge for edge in edges if not edge.is_negated]
    edges = [
        edge
        for edge in edges
        if not _edge_touches_service(graph, edge)
    ]
    if owner_id is None:
        return edges
    return [
        edge
        for edge in edges
        if edge.owner_id is None or edge.owner_id == owner_id
    ]


def _edge_touches_service(graph: KnowledgeGraph, edge) -> bool:
    source = graph.nodes.get(getattr(edge, "source_id", None))
    if source is not None and is_service_node(source):
        return True
    target = graph.nodes.get(getattr(edge, "target_id", None))
    return target is not None and is_service_node(target)


def is_restore_request(text: str) -> bool:
    """M50: «Все те же» / «Всё те же» / «Те же»."""
    return bool(_RESTORE_RE.match(text or ""))


def _subgraph_edge_visible(
    edge,
    graph: KnowledgeGraph,
    owner_id: uuid.UUID | None,
) -> bool:
    """M50.4: ребро персонального подграфа в области user/session."""
    if not edge.is_active or edge.is_negated:
        return False
    metadata = edge.metadata or {}
    if metadata.get("seed") == "self_model":
        return False
    scope = metadata.get("scope")
    if scope == SCOPE_SHARED:
        return True
    if scope == SCOPE_USER:
        effective_user = (
            owner_id if owner_id is not None else getattr(graph, "owner_id", None)
        )
        if effective_user is None:
            return True
        meta_user = metadata.get("user_id") or metadata.get("owner_id")
        if edge.owner_id == effective_user:
            return True
        return meta_user is not None and str(meta_user) == str(effective_user)
    if scope == SCOPE_SESSION:
        session_id = getattr(graph, "session_id", None)
        if session_id is None:
            return True
        return metadata.get("session_id") in (None, session_id)
    return True


def is_human_node(
    graph: KnowledgeGraph,
    node: Node,
    owner_id: uuid.UUID | None = None,
) -> bool:
    """M50.4: является ли концепт человеком (по азбуке или ``is_a``)."""
    if node.node_type is not NodeType.CONCEPT:
        return False
    if normalize_word(node.name) == _HUMAN_LEMMA:
        return True
    if _HUMAN_LEMMA in {
        normalize_word(item) for item in azbuka_ancestors(graph, node.name)
    }:
        return True

    # Пользовательское «студент — это человек» тоже учитывается.
    queue: list[tuple[Node, int]] = [(node, 0)]
    seen: set[uuid.UUID] = {node.id}
    while queue:
        current, depth = queue.pop(0)
        if depth >= 4:
            continue
        for edge in graph.get_out_edges(current.id):
            if edge.relation_type is not RelationType.IS_A:
                continue
            if not _subgraph_edge_visible(edge, graph, owner_id):
                continue
            target = graph.nodes.get(edge.target_id)
            if target is None:
                continue
            if normalize_word(target.name) == _HUMAN_LEMMA:
                return True
            if target.id not in seen and target.node_type is NodeType.CONCEPT:
                seen.add(target.id)
                queue.append((target, depth + 1))
    return False


def is_personal_subgraph_query(
    result: ParseResult,
    graph: KnowledgeGraph,
    memory: WorkingMemory,
    owner_id: uuid.UUID | None = None,
) -> bool:
    """M50.4: «кто/какие/кто такие» о людях активного события/действия."""
    if not result.markers.is_question:
        return False
    if result.markers.definition:
        return False
    question_word = result.markers.question_word
    if question_word not in {
        "кто",
        "какой",
        "какая",
        "какое",
        "какие",
    }:
        return False
    text = normalize_word(result.text)
    if ability_kind(result) is not None:
        return False
    # «Кто ты?» / «Что ты умеешь?» — вопрос о самом Грише, не подграф.
    if any(word in {"ты", "вы", "тебя", "тебе"} for word in _WORD_RE.findall(text)):
        return False
    # Явный человеческий концепт («Кто такие студенты?») — это вопрос
    # определения/типа, а не перечисление активных людей.
    for mention in topical_concepts(result):
        node = graph.find_visible_node(
            mention.lemma, mention.node_type, owner_id
        )
        if node is not None and is_human_node(graph, node, owner_id):
            return False
    if not personal_subgraph_targets(graph, memory, owner_id):
        return False
    if question_word == "кто":
        return True
    # «Какие?» без явной темы — перечисление людей из активного события.
    return not topical_concepts(result)


def personal_subgraph_targets(
    graph: KnowledgeGraph,
    memory: WorkingMemory,
    owner_id: uuid.UUID | None = None,
) -> list[Node]:
    """M50.4: люди, связанные с активными узлами события/действия.

    Учитываются только активные узлы рабочей памяти, видимые рёбра и
    человеческие концепты (по азбуке: ``студент is_a человек``).
    Пользователь/Гриша и общий тип «человек» кандидатами не являются.
    """
    generic = {"человек", "люди", "пользователь", "гриша"}
    active: dict[uuid.UUID, Node] = {}
    levels: dict[uuid.UUID, float] = {}
    for item in memory:
        node = item.node
        if item.activation <= 0.0 or is_service_node(node):
            continue
        active[node.id] = node
        levels[node.id] = float(item.activation)

    human_cache: dict[uuid.UUID, bool] = {}

    def human(node: Node) -> bool:
        if node.id not in human_cache:
            human_cache[node.id] = (
                node.node_type is NodeType.CONCEPT
                and normalize_word(node.name) not in generic
                and is_human_node(graph, node, owner_id)
            )
        return human_cache[node.id]

    scores: dict[uuid.UUID, float] = {}
    nodes: dict[uuid.UUID, Node] = {}
    for node_id, node in active.items():
        if human(node):
            scores[node_id] = max(scores.get(node_id, 0.0), levels[node_id])
            nodes[node_id] = node

    for anchor_id, anchor in active.items():
        base = levels[anchor_id]
        incident = list(graph.get_out_edges(anchor_id)) + list(
            graph.get_in_edges(anchor_id)
        )
        for edge in incident:
            metadata = edge.metadata or {}
            if metadata.get("azbuka"):
                continue
            if not _subgraph_edge_visible(edge, graph, owner_id):
                continue
            other_id = (
                edge.target_id
                if edge.source_id == anchor_id
                else edge.source_id
            )
            if other_id == anchor_id:
                continue
            other = graph.nodes.get(other_id)
            if other is None or not human(other):
                continue
            score = base + float(edge.weight) + levels.get(other_id, 0.0)
            if score > scores.get(other_id, -1.0):
                scores[other_id] = score
                nodes[other_id] = other

    ordered = sorted(
        nodes.values(),
        key=lambda node: (
            -scores.get(node.id, 0.0),
            node.name.casefold(),
            str(node.id),
        ),
    )
    return ordered[:5]


def open_question_edges(
    graph: KnowledgeGraph,
    subject: Node,
    statement: Statement,
    owner_id: uuid.UUID | None = None,
):
    """Рёбра субъекта, подходящие под открытый вопрос (DEBT-207)."""
    edges = graph.get_out_edges(subject.id)
    if owner_id is not None:
        edges = [
            edge
            for edge in edges
            if edge.owner_id is None or edge.owner_id == owner_id
        ]
    edges = [edge for edge in edges if not edge.is_negated]

    if statement.relation is RelationType.RELATED_TO:
        return [
            edge
            for edge in edges
            if edge.relation_type is RelationType.RELATED_TO
            and label_matches(
                statement.label, edge.metadata.get("label")
            )
        ]
    return [
        edge
        for edge in edges
        if edge.relation_type is statement.relation
    ]


def personal_event_edges(
    graph: KnowledgeGraph,
    user: Node,
    owner_id: uuid.UUID | None = None,
    event_date: str | None = None,
):
    """Исходящие рёбра пользователя к событиям (M18, M19).

    ``event_date`` — ISO-дата из вопроса: «вчера» → 2026-12-02.
    """
    edges = graph.get_out_edges(user.id)
    if owner_id is not None:
        edges = [
            edge
            for edge in edges
            if edge.owner_id is None or edge.owner_id == owner_id
        ]
    result = []
    for edge in edges:
        if edge.relation_type is not RelationType.RELATED_TO:
            continue
        if edge.is_negated:
            continue
        if edge.metadata.get("label") != EVENT_LABEL:
            continue
        if event_date is not None:
            target = graph.nodes.get(edge.target_id)
            if target is None or target.metadata.get("date") != event_date:
                continue
        result.append(edge)
    return result


def definition_edges(
    graph: KnowledgeGraph,
    node: Node,
    owner_id: uuid.UUID | None = None,
):
    """Рёбра, которые годятся для ответа «Что такое X?» (DEBT-215).

    Сначала исходящие определения (is_a, part_of), потом прочие
    исходящие связи. Входящие is_a не годятся: «квазар → галактика» не
    делает галактику квазаром. Входящие прочие связи допустимы как
    слабый ответ («Что такое свет?» → «Солнце даёт свет»).
    """
    def allowed(edge) -> bool:
        return not edge.is_negated and (
            owner_id is None or edge.owner_id in (None, owner_id)
        )

    out = [edge for edge in graph.get_out_edges(node.id) if allowed(edge)]
    definitional = [
        edge
        for edge in out
        if edge.relation_type
        in {RelationType.IS_A, RelationType.SYNONYM, RelationType.PART_OF}
    ]
    if definitional:
        # M48: пользовательское определение точнее фонового факта азбуки:
        # «Москва — это город» должно отвечать «город», а не «место».
        own = [edge for edge in definitional if not edge.metadata.get("azbuka")]
        return own or definitional
    if out:
        own = [edge for edge in out if not edge.metadata.get("azbuka")]
        return own or out
    return [
        edge
        for edge in graph.get_in_edges(node.id)
        if allowed(edge) and edge.relation_type is not RelationType.IS_A
    ]


def contradiction_edges(
    graph: KnowledgeGraph,
    subject: Node,
    asked_target_id: uuid.UUID | None,
    owner_id: uuid.UUID | None = None,
):
    """Сильные альтернативы для is_a: «трава → растение» при вопросе
    «трава — животное?» (DEBT-210)."""
    result = []
    for edge in graph.get_out_edges(subject.id):
        if edge.relation_type is not RelationType.IS_A:
            continue
        if edge.is_negated or edge.target_id == asked_target_id:
            continue
        if edge.weight < 0.5:
            continue
        if owner_id is not None and edge.owner_id not in (None, owner_id):
            continue
        result.append(edge)
    return result


def transitive_edges(
    graph: KnowledgeGraph,
    subject: Node,
    statement: Statement,
    owner_id: uuid.UUID | None = None,
):
    """Путь A -[глагол]-> B -[is_a]-> C (DEBT-213).

    v0.1: «Саша живёт в Москве» + «Москва — город» даёт ответ на
    «Саша живёт в городе?». Правило работает только для related_to с
    совпадающей меткой глагола и is_a.
    """
    if statement.relation is not RelationType.RELATED_TO:
        return []

    paths = []
    for first in graph.get_out_edges(subject.id):
        if first.relation_type is not RelationType.RELATED_TO:
            continue
        if first.is_negated or first.weight < 0.5:
            continue
        if owner_id is not None and first.owner_id not in (None, owner_id):
            continue
        if not label_matches(statement.label, first.metadata.get("label")):
            continue
        middle = graph.nodes.get(first.target_id)
        if middle is None:
            continue
        for second in graph.get_out_edges(middle.id):
            if second.relation_type is not RelationType.IS_A:
                continue
            if second.is_negated or second.weight < 0.5:
                continue
            if owner_id is not None and second.owner_id not in (None, owner_id):
                continue
            target = graph.nodes.get(second.target_id)
            if target is None:
                continue
            if target.name.casefold() != statement.object.lemma.casefold():
                continue
            paths.append((first, middle, second, target, subject))
    return paths


def ability_kind(result: ParseResult) -> str | None:
    """``can`` / ``cannot`` / ``about`` для вопроса о возможностях (M21)."""
    text = normalize_word(result.text)
    if _ABILITY_WHO_RE.search(text):
        return "about"
    if _ABILITY_CANNOT_RE.search(text):
        return "cannot"
    if _ABILITY_CAN_RE.search(text):
        return "can"
    return None


def is_meta_question(result: ParseResult) -> bool:
    """Вопрос о собственном речевом поведении Гриши (M24).

    «Зачем ты каждый раз говоришь мне, что ты Гриша?» — это не запрос
    факта из графа, а просьба объяснить, почему Гриша представляется.
    """
    if not result.markers.is_question:
        return False
    words = _WORD_RE.findall(normalize_word(result.text))
    if not any(word in _META_QUESTION_WORDS for word in words):
        return False
    if not any(word in _META_QUESTION_PRONOUNS for word in words):
        return False
    return any(word.startswith(_META_SPEECH_PREFIXES) for word in words)


def is_tell_about_self(result: ParseResult) -> bool:
    """«Расскажи о себе» / «Расскажи, что знаешь» — самопрезентация (M25/M44)."""
    text = normalize_word(result.text)
    return bool(
        _SELF_DISCLOSURE_RE.search(text)
        or _SELF_KNOWLEDGE_RE.search(text)
    )


def is_small_talk(result: ParseResult) -> bool:
    """«Давай поговорим» / «ты не знаешь X» — болтовня, а не команда (M44/M45)."""
    text = normalize_word(result.text)
    if _SMALL_TALK_RE.search(text):
        return True
    # «Давай ... а сейчас поговорим о насущем»: диалоговый глагол может
    # стоять далеко от «давай».
    if re.search(r"\bдавай(?:те)?\b", text) and _DIALOGUE_VERB_RE.search(text):
        return True
    return (
        not result.markers.is_question
        and bool(_KNOWLEDGE_DENIAL_RE.search(text))
    )


def has_action_verb(result: ParseResult) -> bool:
    """Есть ли в команде глагол действия, а не только «давай» (M45)."""
    return bool(_ACTION_VERB_RE.search(result.text))


def is_cognitive_request(result: ParseResult) -> bool:
    """«Расскажи про X», «Объясни, почему…» — рассказ, а не приказ (M39).

    M41: просьба важнее маркера эмоции. «Я устал, расскажи про вулканы»
    — это и эмпатия, и запрос рассказа; план получает оба сигнала.
    """
    if not _COGNITIVE_REQUEST_RE.search(result.text):
        return False
    return story_subject_mention(result) is not None or any(
        mention.node_type is NodeType.CONCEPT
        for mention in result.nodes
    )


def story_subject_mention(result: ParseResult) -> Mention | None:
    """О чём просят рассказать: «про Солнце» → узел «солнце» (M39)."""
    for mention in reversed(result.nodes):
        if mention.node_type is not NodeType.CONCEPT:
            continue
        if mention.lemma in {USER_LEMMA, SELF_LEMMA}:
            continue
        if normalize_word(mention.lemma) in _COGNITIVE_ACTION_LEMMAS:
            continue
        return mention
    return None


def is_definition_question(result: ParseResult) -> bool:
    """«Что такое X?» / «Что значит X?» — вопрос об определении (M27).

    Проверка идёт по тексту, а не по позиции фразы: определение может
    быть встроено в вопрос («Ты не знаешь, что такое вредная?»).
    """
    if not result.markers.is_question:
        return False
    return bool(
        _DEFINITION_QUESTION_RE.search(normalize_word(result.text))
    )


def definition_intent(
    result: ParseResult,
    graph: KnowledgeGraph,
    topic: Node | None,
    owner_id: uuid.UUID | None = None,
) -> IntentDecision:
    """Ответ на вопрос «Что такое X?» (M27).

    Определение приоритетнее вопросов о «ты»: «Ты не знаешь, что такое
    вредная?» — это запрос значения слова, а не самопрезентация.
    """
    if result.error is not None and result.error.is_definition_unclear:
        return IntentDecision(Intent.CLARIFY, reason="definition unclear")

    # «Что такое ты?» — вопрос о самом Грише, а не о неизвестном
    # концепте. Но «ты не знаешь, что значит X?» — это определение X,
    # поэтому сам себя отвечаем только когда термин — само «ты» (M27).
    definition_self = any(
        mention.node_type is NodeType.SELF
        and mention.features.get("definition_term") == "true"
        for mention in result.nodes
    )
    if definition_self and not topical_concepts(result):
        self_node = graph.find_visible_node(
            SELF_LEMMA, NodeType.SELF, owner_id
        )
        if self_node is not None:
            return IntentDecision(
                Intent.ANSWER_SELF,
                confidence=1.0,
                topic=self_node,
                reason="question about self",
            )

    # «Что такое X?» — определение ищется только по исходящим is_a:
    # входящее «квазар → галактика» не делает галактику квазаром
    # (DEBT-215).
    if topic is None or topic.node_type is not NodeType.CONCEPT:
        return IntentDecision(
            Intent.ADMIT_IGNORANCE,
            confidence=0.0,
            reason="definition topic is unknown",
        )
    edges = definition_edges(graph, topic, owner_id)
    if not edges:
        return IntentDecision(
            Intent.ADMIT_IGNORANCE,
            confidence=0.0,
            topic=topic,
            reason="definition not found",
        )
    best = max(edge.weight for edge in edges)
    intent = (
        Intent.ANSWER_DIRECTLY
        if best >= 0.5
        else Intent.ANSWER_WITH_HEDGE
    )
    return IntentDecision(
        intent,
        confidence=best,
        topic=topic,
        reason="definition found",
    )


def identity_kind(result: ParseResult) -> str | None:
    """``work`` / ``who`` для «Кем я работаю?», «Кто я такой?» (M25)."""
    if not result.markers.is_question:
        return None
    text = normalize_word(result.text)
    words = set(_WORD_RE.findall(text))
    if not words & _IDENTITY_PRONOUNS:
        return None
    if _IDENTITY_WORK_RE.search(text):
        return "work"
    if words & {"кто", "кем", "какой", "какая", "каков"}:
        return "who"
    return None


def identity_target(
    graph: KnowledgeGraph,
    kind: str,
    owner_id: uuid.UUID | None = None,
) -> tuple[Node | None, Node | None]:
    """Пользователь и его профессия/категория из графа (M25).

    M47.2: «Кто я?» сначала отвечает именем, если оно есть в графе;
    профессия/категория — запасной вариант. Берутся только активные
    рёбра (``asserted``/``confirmed``), отменённые и отрицания
    игнорируются. Профессия из ``related_to`` с меткой «работать»
    («я работаю преподавателем») учитывается; место работы
    («работать_в») профессией не считается.
    """
    user = graph.find_visible_node(USER_LEMMA, NodeType.USER, owner_id)
    if user is None:
        return None, None
    if kind == "who":
        _, name = profile_target(graph, "имя", owner_id)
        if name is not None:
            return user, name
    relations = (
        (RelationType.WORKS_AS,)
        if kind == "work"
        else (RelationType.IS_A, RelationType.WORKS_AS)
    )
    for relation in relations:
        for edge in graph.get_out_edges(user.id):
            if edge.relation_type is not relation:
                continue
            if not edge.is_active or edge.weight < 0.5:
                continue
            if owner_id is not None and edge.owner_id not in (None, owner_id):
                continue
            target = graph.nodes.get(edge.target_id)
            if target is not None:
                return user, target
    for edge in graph.get_out_edges(user.id):
        if edge.relation_type is not RelationType.RELATED_TO:
            continue
        if not edge.is_active or edge.weight < 0.5:
            continue
        if owner_id is not None and edge.owner_id not in (None, owner_id):
            continue
        stored = str(edge.metadata.get("label") or "").casefold()
        if stored != "работать":
            continue
        target = graph.nodes.get(edge.target_id)
        if target is not None:
            return user, target
    return user, None


def is_occupation_question(result: ParseResult) -> bool:
    """«Где я работаю?» — вопрос о месте работы (M45)."""
    if not result.markers.is_question:
        return False
    return bool(_OCCUPATION_QUESTION_RE.search(normalize_word(result.text)))


def is_age_question(result: ParseResult) -> bool:
    """«Сколько мне лет?» / «Какой у меня возраст?» (M48)."""
    if not result.markers.is_question:
        return False
    return bool(_AGE_QUESTION_RE.search(normalize_word(result.text)))


def is_user_age_question(result: ParseResult) -> bool:
    """Вопрос о возрасте пользователя, а не собеседника."""
    words = set(_WORD_RE.findall(normalize_word(result.text)))
    return bool(words & {"мне", "меня", "мой", "моя", "мое", "мои"})


def occupation_target(
    graph: KnowledgeGraph,
    owner_id: uuid.UUID | None = None,
) -> tuple[Node | None, Node | None]:
    """Пользователь и его место работы ``WORKS_IN`` (M45).

    M47.2: «я работаю в колледже» парсер пишет как ``related_to`` с
    меткой «работать_в», а не ``WORKS_IN``; оба варианта — место работы.
    """
    user = graph.find_visible_node(USER_LEMMA, NodeType.USER, owner_id)
    if user is None:
        return None, None
    for edge in graph.get_out_edges(user.id):
        if not (
            edge.relation_type is RelationType.WORKS_IN
            or (
                edge.relation_type is RelationType.RELATED_TO
                and str(edge.metadata.get("label") or "").casefold()
                == "работать_в"
            )
        ):
            continue
        if not edge.is_active or edge.weight < 0.5:
            continue
        if owner_id is not None and edge.owner_id not in (None, owner_id):
            continue
        target = graph.nodes.get(edge.target_id)
        if target is not None:
            return user, target
    return user, None


def is_meta_discussion_text(text: str) -> bool:
    """Текст — разговор о самом разговоре (M45)."""
    return bool(_META_DISCUSSION_RE.search(normalize_word(text)))


def is_meta_discussion(result: ParseResult) -> bool:
    """Разговор о самом разговоре, а не факт о мире (M45).

    «Ты перешёл на вы», «мы обсуждали», «ты говоришь, что…» — это
    реплики о диалоге. Их нельзя отправлять в ingest и нельзя отвечать
    случайным ребром из графа.
    """
    return is_meta_discussion_text(result.text)


def profile_target(
    graph: KnowledgeGraph,
    relation_label: str,
    owner_id: uuid.UUID | None = None,
) -> tuple[Node | None, Node | None]:
    """Пользователь и его цель по метке ``related_to`` (M45)."""
    user = graph.find_visible_node(USER_LEMMA, NodeType.USER, owner_id)
    if user is None:
        return None, None
    for edge in graph.get_out_edges(user.id):
        if edge.relation_type is not RelationType.RELATED_TO:
            continue
        if not edge.is_active or edge.weight < 0.5:
            continue
        if owner_id is not None and edge.owner_id not in (None, owner_id):
            continue
        stored = str(edge.metadata.get("label") or "")
        if not label_matches(relation_label, stored):
            continue
        target = graph.nodes.get(edge.target_id)
        if target is not None:
            return user, target
    return user, None


def named_identity_target(
    result: ParseResult,
    graph: KnowledgeGraph,
    owner_id: uuid.UUID | None = None,
) -> tuple[Node | None, Node | None] | None:
    """«Кто такой Саша?» о собственном имени пользователя (M45)."""
    if not result.markers.is_question:
        return None
    words = set(_WORD_RE.findall(normalize_word(result.text)))
    if not words & {"кто", "кем", "какой", "какая", "каков"}:
        return None
    user, name = profile_target(graph, "имя", owner_id)
    if name is None:
        return None
    if name.name not in {mention.lemma for mention in result.nodes}:
        return None
    # Если про имя уже есть определение («Саша — это человек»),
    # отвечаем определением, а не «ты — Саша» (M45).
    if any(
        edge.relation_type is RelationType.IS_A and not edge.is_negated
        for edge in graph.get_out_edges(name.id)
    ):
        return None
    return user, name


def creator_question_decision(
    result: ParseResult,
    graph: KnowledgeGraph,
    owner_id: uuid.UUID | None = None,
) -> IntentDecision | None:
    """«Ты мой создатель?», «Кто твой создатель?» (M45)."""
    if not result.markers.is_question:
        return None
    text = normalize_word(result.text)
    if not _CREATOR_QUESTION_RE.search(text):
        return None
    if not _CREATOR_POSSESSIVE_RE.search(text):
        return None
    user, creator = profile_target(graph, "создатель", owner_id)
    return IntentDecision(
        Intent.CONFIRM_CREATOR,
        confidence=1.0 if creator is not None else 0.3,
        topic=creator,
        reason="creator confirmed" if creator is not None else "creator unknown",
    )


def relation_question_decision(
    result: ParseResult,
) -> IntentDecision | None:
    """«Ты можешь назвать меня другом?» — согласие на роль (M46).

    Вопрос синтаксически вложен в «когда ты знаешь, что такое дружба»,
    поэтому `markers.definition` взводится на придаточном. Главное
    действие — «назвать меня X», и отвечать нужно на него.
    """
    if not result.markers.is_question:
        return None
    match = _RELATION_REQUEST_RE.search(normalize_word(result.text))
    if match is None:
        return None
    form = match.group("form")
    # «другом» и «подругой» — падежные формы; леммы в узлах уже
    # нормализованы, поэтому сверяем по основе.
    def stem(word: str) -> str:
        return word[:-1] if word[-1:] in "аяоеёиыую" else word

    mention = max(
        (
            item
            for item in result.nodes
            if item.node_type is NodeType.CONCEPT
            and stem(item.lemma)
            and form.startswith(stem(item.lemma))
        ),
        key=lambda item: len(item.lemma),
        default=None,
    )
    if mention is None:
        return None
    return IntentDecision(
        Intent.CONFIRM_RELATION,
        confidence=1.0,
        reason=f"relation consent: {mention.lemma}",
        relation_lemma=mention.lemma,
    )


def _user_belief_edges(
    graph: KnowledgeGraph,
    user: Node | None,
) -> list:
    if user is None:
        return []
    return [
        edge
        for edge in graph.edges.values()
        if edge.source_id == user.id or edge.target_id == user.id
    ]


def _edge_keywords(graph: KnowledgeGraph, edge) -> set[str]:
    keywords: set[str] = set()
    for node_id in (edge.source_id, edge.target_id):
        node = graph.nodes.get(node_id)
        if node is None:
            continue
        for part in str(node.name).casefold().replace("ё", "е").split("_"):
            part = re.sub(r"[^а-яa-z-]", "", part)
            if len(part) >= 3:
                keywords.add(part)
    label = normalize_word(str(edge.metadata.get("label") or ""))
    for part in re.findall(r"[а-яa-z-]{3,}", label):
        keywords.add(part)
    return keywords


def _belief_token_match(word: str, keyword: str) -> bool:
    if word == keyword:
        return True
    if len(word) >= 5 and len(keyword) >= 5:
        return word[:5] == keyword[:5]
    return False


def belief_target_edge(
    graph: KnowledgeGraph,
    user: Node | None,
    text: str,
):
    """Ребро пользователя, о котором спрашивают «ты веришь, что я X?»."""
    normalized = normalize_word(text)
    words = {
        word
        for word in re.findall(r"[а-яa-z-]{3,}", normalized)
        if word not in _BELIEF_STOPWORDS
    }
    if not words or user is None:
        return None
    best = None
    best_key = None
    for edge in _user_belief_edges(graph, user):
        keywords = _edge_keywords(graph, edge)
        score = sum(
            1
            for word in words
            if any(_belief_token_match(word, kw) for kw in keywords)
        )
        if score <= 0:
            continue
        key = (
            score,
            _BELIEF_RANK.get(edge.status, 0),
            edge.weight,
            str(edge.id),
        )
        if best_key is None or key > best_key:
            best = edge
            best_key = key
    return best


def belief_question_decision(
    result: ParseResult,
    graph: KnowledgeGraph,
    owner_id: uuid.UUID | None = None,
) -> IntentDecision | None:
    """«Ты веришь, что я…?», «Откуда ты знаешь?» и др. (M47.1, ADR-047)."""
    if not result.markers.is_question:
        return None
    text = normalize_word(result.text)
    user = graph.find_user_node(owner_id)
    edges = _user_belief_edges(graph, user)
    confirmed = any(edge.status == "confirmed" for edge in edges)
    asserted = any(edge.status == "asserted" for edge in edges)

    def decision(kind: str, status: str | None) -> IntentDecision:
        return IntentDecision(
            Intent.ANSWER_BELIEF,
            confidence=1.0,
            topic=user,
            belief_kind=kind,
            belief_status=status,
            reason=f"belief question: {kind}",
        )

    if _BELIEF_KNOWS_ME_RE.search(text):
        status = "confirmed" if confirmed else ("asserted" if asserted else None)
        return decision("knows_about_me", status)
    if _BELIEF_TOLD_RE.search(text):
        status = "confirmed" if confirmed else ("asserted" if asserted else None)
        return decision("what_told", status)
    if _BELIEF_SOURCE_RE.search(text):
        status = "confirmed" if confirmed else ("asserted" if asserted else None)
        return decision("source", status)
    if _BELIEF_BELIEVE_RE.search(text) or (
        _BELIEF_SURE_RE.search(text) and "что" in text.split()
    ):
        edge = belief_target_edge(graph, user, result.text)
        return decision(
            "believe", edge.status if edge is not None else None
        )
    if _BELIEF_SURE_RE.search(text):
        status = "confirmed" if confirmed else ("asserted" if asserted else None)
        return decision("sure", status)
    return None


def recent_event_node(
    graph: KnowledgeGraph,
    memory: WorkingMemory,
    owner_id: uuid.UUID | None = None,
) -> Node | None:
    """Последнее событие из рабочей памяти или графа (M25)."""
    for item in memory:
        node = item.node
        if node.node_type is not NodeType.EVENT:
            continue
        if owner_id is not None and node.owner_id not in (None, owner_id):
            continue
        return node
    events = [
        node
        for node in graph.nodes.values()
        if node.node_type is NodeType.EVENT
        and (owner_id is None or node.owner_id in (None, owner_id))
    ]
    return events[-1] if events else None


def is_reflection_request(result: ParseResult) -> bool:
    """«Что ты думаешь о нашем разговоре?», «Как тебе беседа?» (M21)."""
    if not result.markers.is_question:
        return False
    text = normalize_word(result.text)
    words = set(re.findall(r"[а-яе-]+", text))
    if not words & _REFLECTION_NOUNS:
        return False
    return bool(
        words & _REFLECTION_CUES
        or "как тебе" in text
        or "как вам" in text
    )


def _event_action_name(event: Node) -> str:
    return event.metadata.get("action") or event.name.split("_", 1)[0]


def _event_object_names(graph: KnowledgeGraph, event: Node) -> set[str]:
    names: set[str] = set()
    for edge in graph.get_out_edges(event.id):
        if edge.is_negated:
            continue
        if edge.metadata.get("label") not in {
            EVENT_OBJECT_LABEL,
            EVENT_FOOD_LABEL,
            EVENT_PLACE_LABEL,
        }:
            continue
        target = graph.nodes.get(edge.target_id)
        if target is not None:
            names.add(target.name.casefold())
    return names


def _action_matches(question: str | None, event: str) -> bool:
    """«есть» и «поесть» — одно действие; «зайти» — только зайти (M20)."""
    if not question:
        return True
    if question == event:
        return True
    short, long = sorted((question, event), key=len)
    return len(short) >= 3 and long.endswith(short)


def why_target(
    result: ParseResult,
    graph: KnowledgeGraph,
    markers: Markers,
    owner_id: uuid.UUID | None = None,
) -> tuple[Node | None, Node | None, str | None]:
    """Событие из вопроса «Почему?» и его причина (M20/M41).

    Возвращает ``(цель, причина, готовая_фраза_причины)``. Для «поэтому»
    в ребре сохранена исходная причинная часть, поэтому ответ звучит как
    «Потому что магма поднимается», а не «Потому что магма».
    """
    user = graph.find_visible_node(USER_LEMMA, NodeType.USER, owner_id)
    target_object: str | None = None
    for statement in question_statements(result):
        if (
            statement.subject.lemma == USER_LEMMA
            and statement.relation is RelationType.RELATED_TO
        ):
            target_object = statement.object.lemma.casefold()
            break

    candidates: list[tuple[int, Node]] = []
    if user is not None:
        for edge in personal_event_edges(graph, user, owner_id):
            event = graph.nodes.get(edge.target_id)
            if event is None:
                continue
            if not _action_matches(
                markers.question_action, _event_action_name(event)
            ):
                continue
            objects = _event_object_names(graph, event)
            if target_object:
                if target_object in objects:
                    score = 2
                elif not objects:
                    score = 1
                else:
                    continue
            else:
                score = 0
            candidates.append((score, event))

    # Вопрос может быть о событии третьего лица: «Почему автобус застрял?».
    if not candidates and markers.question_action:
        for node in graph.nodes.values():
            if node.node_type is not NodeType.EVENT:
                continue
            if not _action_matches(
                markers.question_action, _event_action_name(node)
            ):
                continue
            candidates.append((0, node))

    if candidates:
        candidates.sort(key=lambda item: item[0])
        event = candidates[-1][1]
        for edge in reversed(graph.get_in_edges(event.id)):
            cause, quote = _cause_from_edge(graph, edge, owner_id)
            if cause is not None:
                return event, cause, quote
        return event, None, None

    # M41: цель причины может быть концептом («извержение»), а не
    # событием-глаголом. Тогда ищем CAUSES по упоминанию из вопроса.
    mentioned = {
        normalize_word(mention.lemma) for mention in result.nodes
    }
    for edge in graph.edges.values():
        if edge.relation_type is not RelationType.CAUSES:
            continue
        target = graph.nodes.get(edge.target_id)
        if target is None or normalize_word(target.name) not in mentioned:
            continue
        cause, quote = _cause_from_edge(graph, edge, owner_id)
        if cause is not None:
            return target, cause, quote

    return None, None, None


def _cause_from_edge(
    graph: KnowledgeGraph,
    edge,
    owner_id: uuid.UUID | None,
) -> tuple[Node | None, str | None]:
    """Причина из ребра CAUSES и сохранённая фраза причины (M41)."""
    if edge.relation_type is not RelationType.CAUSES or edge.is_negated:
        return None, None
    if owner_id is not None and edge.owner_id not in (None, owner_id):
        return None, None
    cause = graph.nodes.get(edge.source_id)
    if cause is None:
        return None, None
    quote = edge.metadata.get("cause_phrase")
    if not isinstance(quote, str) or not quote.strip():
        quote = None
    return cause, quote


# M40: «Что будет, если …?» — вопрос о следствии, а не о факте.
_CONSEQUENCE_RE = re.compile(
    r"\bчто\s+(?:будет|произойдёт|произойдет|случится|станет)\b",
    re.IGNORECASE,
)


def count_target(
    result: ParseResult,
    graph: KnowledgeGraph,
    owner_id: uuid.UUID | None = None,
) -> tuple[Node | None, Node | None, str | None, str | None]:
    """Факт владения для вопроса «Сколько X у Y?» (M40/M41).

    Возвращает ``(деталь, владелец, число, цитата)``. Ребро владения
    хранит деталь в источнике, а владельца — в цели, поэтому «у осьминога
    три сердца» даёт ``(сердце, осьминог, "3", "У осьминога три сердца.")``.

    Если числа в графе нет, но связь есть, вернётся ``None`` вместо
    ``count``: Fallback честно скажет «не знаю сколько», а не «кратер
    ест у вулкана».
    """
    concepts = [
        normalize_word(item.lemma)
        for item in result.nodes
        if item.node_type is NodeType.CONCEPT
        and normalize_word(item.lemma) not in {USER_LEMMA, SELF_LEMMA}
    ]
    mentions = set(concepts)
    # «Сколько X у Y?»: второй концепт — владелец. Если владелец назван,
    # старое ребро о другом владельце («у вулкана есть кратер») не ответ.
    owner_candidates = set(concepts[1:])

    best: tuple[
        int, int, float, Node, Node, str | None, str | None
    ] | None = None

    for edge in graph.edges.values():
        if edge.relation_type not in {
            RelationType.RELATED_TO,
            RelationType.PART_OF,
        }:
            continue
        source = graph.nodes.get(edge.source_id)
        target = graph.nodes.get(edge.target_id)
        if source is None or target is None:
            continue
        source_name = normalize_word(source.name)
        target_name = normalize_word(target.name)

        # Ребро владения встречается в двух порядках:
        # «сердце → осьминог» (деталь → владелец) и
        # «сон → час» (владелец/процесс → деталь). Пробуем обе стороны.
        orientations = (
            (source, source_name, target, target_name),
            (target, target_name, source, source_name),
        )
        for item, item_name, owner, owner_name in orientations:
            if item_name not in mentions:
                continue
            # M44: если в вопросе назван владелец («у Луны»), ребро о
            # другом владельце не подходит, даже если деталь совпала.
            if owner_candidates and owner_name not in owner_candidates:
                continue
            score = 2 if owner_name in mentions else 1
            raw_count = edge.metadata.get("count")
            count = str(raw_count) if raw_count is not None else None
            # M41: цитата «У вулкана есть кратер» не отвечает на «сколько».
            # Цитируем исходную фразу только когда число известно.
            quote = edge.metadata.get("source") if count is not None else None
            if not isinstance(quote, str) or not quote.strip():
                quote = None
            has_count = 1 if count is not None else 0
            candidate = (
                has_count,
                score,
                float(edge.weight),
                item,
                owner,
                count,
                quote,
            )
            if best is None or candidate[:3] > best[:3]:
                best = candidate

    if best is None:
        return None, None, None, None
    _, _, _, item, owner, count, quote = best
    return item, owner, count, quote


def causal_effect_target(
    result: ParseResult,
    graph: KnowledgeGraph,
    owner_id: uuid.UUID | None = None,
) -> tuple[Node | None, Node | None, str | None]:
    """Следствие связи CAUSES по упомянутому объекту (M40).

    «Что будет, если потеряет щупальце?» → ребро
    ``терять_щупальце --CAUSES--> отрастать``. События-глаголы не попали
    в упоминания, поэтому ребро ищется по существительному в имени
    события («щупальце»).
    """
    mentions = [
        normalize_word(item.lemma)
        for item in result.nodes
        if len(normalize_word(item.lemma)) >= 3
    ]
    scored: list[tuple[int, Node, Node, object]] = []
    for edge in graph.edges.values():
        if edge.relation_type is not RelationType.CAUSES:
            continue
        source = graph.nodes.get(edge.source_id)
        target = graph.nodes.get(edge.target_id)
        if source is None or target is None:
            continue
        name = normalize_word(source.name)
        overlap = sum(1 for mention in mentions if mention in name)
        if overlap:
            scored.append((overlap, source, target, edge))

    if not scored:
        return None, None, None
    scored.sort(key=lambda item: item[0])
    _, source, target, edge = scored[-1]

    topic: Node | None = None
    for mention in result.nodes:
        if normalize_word(mention.lemma) in normalize_word(source.name):
            candidate = graph.find_visible_node(
                mention.lemma, mention.node_type, owner_id
            )
            if candidate is not None:
                topic = candidate
                break
    quote = edge.metadata.get("source")
    if not isinstance(quote, str) or not quote.strip():
        quote = None
    return topic or source, target, quote


def _event_signature(
    graph: KnowledgeGraph, event: Node
) -> tuple[str, str | None, frozenset[str]] | None:
    """Признак события для склейки причины и следствия (M21)."""
    if event.node_type is not NodeType.EVENT:
        return None
    action = (
        event.metadata.get("action")
        or event.metadata.get("action_form")
        or event.name.split("_", 1)[0]
    )
    return (
        action.casefold(),
        event.metadata.get("date"),
        frozenset(_event_object_names(graph, event)),
    )


def _same_event(graph: KnowledgeGraph, left: Node, right: Node) -> bool:
    """Одно и то же событие, даже если узлы созданы в разных ходах."""
    if left.id == right.id:
        return True
    left_signature = _event_signature(graph, left)
    right_signature = _event_signature(graph, right)
    if left_signature is None or right_signature is None:
        return False
    if (
        left_signature[0] != right_signature[0]
        or left_signature[1] != right_signature[1]
    ):
        return False
    left_objects, right_objects = left_signature[2], right_signature[2]
    if left_objects and right_objects:
        return left_objects == right_objects
    return True


def _incoming_causes(
    graph: KnowledgeGraph,
    event: Node,
    owner_id: uuid.UUID | None,
) -> list[Node]:
    """Входящие причины события и его эквивалентов из прошлых ходов."""
    targets = [event]
    targets.extend(
        node
        for node in graph.nodes.values()
        if node.id != event.id and _same_event(graph, event, node)
    )
    causes: list[Node] = []
    for target in targets:
        for edge in graph.get_in_edges(target.id):
            if edge.relation_type is not RelationType.CAUSES:
                continue
            if edge.is_negated:
                continue
            if owner_id is not None and edge.owner_id not in (
                None,
                owner_id,
            ):
                continue
            cause = graph.nodes.get(edge.source_id)
            if cause is not None and all(
                cause.id != item.id for item in causes
            ):
                causes.append(cause)
    return causes


def causal_chain(
    graph: KnowledgeGraph,
    event: Node | None,
    owner_id: uuid.UUID | None = None,
    max_depth: int = 3,
) -> tuple[Node, ...]:
    """Цепочка причин от первопричины к событию, глубина до ``max_depth``."""
    if event is None:
        return ()
    chain: list[Node] = []
    current = event
    seen = {event.id}
    while len(chain) < max_depth:
        causes = _incoming_causes(graph, current, owner_id)
        if not causes:
            break
        cause = causes[-1]
        if cause.id in seen:
            break
        chain.append(cause)
        seen.add(cause.id)
        current = cause
    chain.reverse()
    return tuple(chain)


def describe_markers(markers: Markers) -> str:
    """Человеческий контекст реплики для плана ответа (M30.3).

    Базовый интент остаётся одним (например, ``greeting``), но план
    получает все сигналы сразу: приветствие, эмоцию, вопрос, команду.
    Это снимает «intent hijack»: один маркер больше не скрывает остальные.
    """
    parts: list[str] = []
    if markers.is_greeting:
        parts.append("пользователь поздоровался")
    if markers.emotion is not None:
        parts.append(f"эмоция: {markers.emotion}")
    if markers.is_question:
        parts.append("это вопрос")
    if markers.speech_act is SpeechAct.COMMAND:
        parts.append("это команда")
    if markers.has_negation:
        parts.append("есть отрицание")
    if markers.correction:
        parts.append("пользователь поправляет")
    return "; ".join(parts)


def choose_intent(
    result: ParseResult,
    graph: KnowledgeGraph,
    memory: WorkingMemory,
    owner_id: uuid.UUID | None = None,
) -> IntentDecision:
    markers = result.markers
    if is_restore_request(result.text):
        return IntentDecision(
            Intent.RESTORE_CONTEXT, reason="restore previous context"
        )
    definition = markers.definition or is_definition_question(result)
    topic = topic_node(
        result, graph, memory, owner_id, definition=definition
    )

    if markers.is_greeting:
        # «Привет бро, а я уже дома, у меня сегодня было…» — это не
        # только приветствие. Если после него идёт длинная история или
        # несколько событий, поддерживаем рассказ, а не обрываем его
        # коротким «Привет!» (M18).
        if (
            len(result.text.split()) > _GREETING_STORY_MIN_WORDS
            or len(result.events) > 1
        ):
            return IntentDecision(
                Intent.ACK_STORY, reason="greeting + story"
            )
        return IntentDecision(Intent.GREET, reason="greeting")

    # «Расскажи о себе» — самопрезентация, а не команда (M25).
    if is_tell_about_self(result):
        return IntentDecision(
            Intent.TELL_ABOUT_SELF, reason="self disclosure request"
        )

    # M44: «давай поговорим» — приглашение к беседе. Проверяем до
    # COMMAND: императив «давай» раньше давал отказ «я не выполняю
    # действия», хотя пользователь просто хочет поговорить.
    if is_small_talk(result):
        reason = (
            "invitation to chat"
            if _SMALL_TALK_RE.search(normalize_word(result.text))
            or _DIALOGUE_VERB_RE.search(normalize_word(result.text))
            else "knowledge denial"
        )
        return IntentDecision(Intent.SMALL_TALK, reason=reason)

    # «Ты мой создатель?» — подтверждение роли важнее метаразговора:
    # «ты веришь в то, что я твой создатель?» (M45).
    creator_decision = creator_question_decision(
        result, graph, owner_id
    )
    if creator_decision is not None:
        return creator_decision

    # M47.1 (ADR-047): «ты веришь, что я…?», «откуда ты знаешь?»,
    # «что ты знаешь обо мне?» — вопрос о вере/знании, не о факте.
    # Стоит после creator: «ты веришь в то, что я твой создатель?»
    # остаётся confirm_creator (M45).
    belief_decision = belief_question_decision(result, graph, owner_id)
    if belief_decision is not None:
        return belief_decision

    # M45: реплики о самом разговоре остаются диалогом и не попадают
    # в граф как факт («ты перешёл на вы», «ты не следишь за контекстом»).
    if is_meta_discussion(result):
        return IntentDecision(
            Intent.DIALOGUE_META, reason="meta discussion"
        )

    # «Расскажи про Солнце», «Объясни, почему небо голубое» — когнитивная
    # просьба. Раньше императив сразу давал отказ «я не выполняю действия»
    # (M39).
    if is_cognitive_request(result):
        subject = story_subject_mention(result)
        story_topic = topic
        if subject is not None:
            story_topic = graph.find_visible_node(
                subject.lemma, subject.node_type, owner_id
            ) or topic
        return IntentDecision(
            Intent.TELL_STORY,
            topic=story_topic,
            reason=f"cognitive request about {subject.lemma}"
            if subject is not None
            else "cognitive request",
        )

    # BUG-002: «Хочу рассказать, как прошёл мой день» / «давай я расскажу
    # тебе как прошел мой день» — начало рассказа (M12 фаза 5). Явное
    # намерение рассказать важнее и стилевой эмоции («супер подробно»),
    # и императива «давай» без глагола действия: раньше эмпатия отвечала
    # «Здорово! Рад за тебя.», а после удаления эмоции-усилителя (BUG-003)
    # реплику перехватывала ветка COMMAND → small_talk. Подлинная эмпатия
    # («Мне очень грустно.») narrative_start не выставляет и не затронута.
    if markers.narrative_start:
        return IntentDecision(
            Intent.NARRATIVE_START, reason="modal verb + infinitive"
        )

    # BUG-009: «я намерен / собираюсь / хочу / готов + поговорить» —
    # намерение поговорить (приглашение к беседе), а не факт-свойство
    # «пользователь намеренный». narrative_start (BUG-002) проверяется
    # выше: «хочу рассказать, как прошёл день» остаётся началом рассказа.
    if markers.dialogue_invitation:
        return IntentDecision(
            Intent.SMALL_TALK, reason="invitation to chat"
        )

    if markers.speech_act is SpeechAct.COMMAND:
        # M45: отказ только при явном действии. «Давай без приколов» —
        # не команда, а просьба о разговоре.
        if has_action_verb(result):
            return IntentDecision(Intent.REFUSE, reason="command")
        return IntentDecision(
            Intent.SMALL_TALK, reason="imperative without action"
        )

    # M45: эмоция не должна съедать факт. «Вот, супер, я твой создатель»
    # — это утверждение о создателе, а не только радость.
    # M46: вопрос важнее эмоции. «Супер, ты можешь назвать меня другом?»
    # — вопрос, а не эмпатия; эмоция остаётся стилевым сигналом.
    # BUG-002: narrative_start уже обработан выше, поэтому реплика-приглашение
    # к рассказу не доходит до эмпатии даже при наличии стилевой эмоции.
    if (
        markers.emotion is not None
        and not result.facts()
        and not markers.is_question
        and not markers.narrative_start
    ):
        return IntentDecision(Intent.EMPATHIZE, reason="emotion")

    # «Что конкретно тебе не понятно?» — вопрос о нашем непонимании,
    # а не обычный вопрос по графу (M12 фаза 5).
    if markers.explain_failure:
        return IntentDecision(
            Intent.EXPLAIN_FAILURE, reason="question about understanding"
        )

    # M45: «ты понял?» / «тебе всё понятно?» — отдельная проверка
    # понимания, а не запрос объяснения.
    if markers.understanding_check:
        return IntentDecision(
            Intent.CHECK_UNDERSTANDING, reason="understanding check"
        )

    # Длинный рассказ с событиями — это история, а не короткая реплика
    # «я поспал». Поддерживаем рассказчика, а не отвечаем роботизированным
    # «А что было дальше?» на первую же фразу (M17).
    if (
        not markers.is_question
        and result.events
        and len(result.text.split()) > _LONG_STORY_MIN_WORDS
    ):
        return IntentDecision(Intent.ACK_STORY, reason="long event story")

    # «Что такое глагол?» — вопрос о грамматике. Отвечаем честной
    # границей раньше, чем сработает обычный путь определений (M16).
    if markers.linguistic_limit:
        return IntentDecision(
            Intent.LINGUISTIC_LIMIT, reason="linguistic term question"
        )

    # «О чём мы говорили?», «Что я рассказывал?» — пересказ контекста,
    # а не поиск случайного факта в графе (M16).
    if markers.summarize_context:
        return IntentDecision(
            Intent.SUMMARIZE_CONTEXT, reason="context summary request"
        )

    if markers.is_question:
        # BUG-006: «А причем тут я?», «Как это связано со мной?» — вопрос
        # о связи темы с пользователем, а не запрос факта из графа.
        if markers.connection_question:
            return IntentDecision(
                Intent.CLARIFY,
                confidence=0.8,
                reason="connection question",
            )

        # M46: «можешь назвать меня другом?» — согласие на роль важнее
        # встроенного «что такое дружба» в придаточном.
        relation_decision = relation_question_decision(result)
        if relation_decision is not None:
            return relation_decision

        # «Что такое X?» / «Что значит X?» — приоритет определения над
        # вопросами о «ты» (M27). Проверка стоит до meta/identity/ability.
        if definition:
            return definition_intent(result, graph, topic, owner_id)

        # «Ты мой создатель?», «Кто твой создатель?» — подтверждение
        # роли, которую пользователь уже называл (M45).
        creator_decision = creator_question_decision(
            result, graph, owner_id
        )
        if creator_decision is not None:
            return creator_decision

        # «Зачем ты каждый раз говоришь мне, что ты Гриша?» — вопрос о
        # собственном поведении, а не о факте из графа (M24).
        if is_meta_question(result):
            return IntentDecision(
                Intent.META_QUESTION, reason="meta question about speech"
            )

        # «Где я работаю?» — место работы, отдельно от личности (M45).
        if is_occupation_question(result):
            user, place = occupation_target(graph, owner_id)
            if place is not None:
                return IntentDecision(
                    Intent.ANSWER_OCCUPATION,
                    confidence=1.0,
                    topic=place,
                    reason="occupation found",
                )

        # M48: «Сколько мне лет?» — возраст из личного факта.
        if is_age_question(result):
            if is_user_age_question(result):
                user, age = profile_target(graph, "возраст", owner_id)
                if age is not None:
                    return IntentDecision(
                        Intent.ANSWER_AGE,
                        confidence=1.0,
                        topic=user,
                        age_value=age.name,
                        reason="age found",
                    )
                return IntentDecision(
                    Intent.ADMIT_IGNORANCE,
                    confidence=0.0,
                    topic=user,
                    reason="age not found",
                )
            return IntentDecision(
                Intent.ADMIT_IGNORANCE,
                confidence=0.0,
                reason="age question not about user",
            )

        # «Кто такой Саша?» о своём имени — это ответ о пользователе,
        # а не поиск случайного узла «саша» (M45).
        named = named_identity_target(result, graph, owner_id)
        if named is not None:
            user, target = named
            return IntentDecision(
                Intent.ANSWER_IDENTITY,
                confidence=1.0,
                topic=user,
                identity_kind="who",
                identity_target=target,
                reason="named identity found",
            )

        # «Кем я работаю?», «Кто я такой?» — личность пользователя (M25).
        identity = identity_kind(result)
        if identity is not None:
            user, target = identity_target(graph, identity, owner_id)
            if target is None:
                return IntentDecision(
                    Intent.ADMIT_IGNORANCE,
                    confidence=0.0,
                    topic=user,
                    reason="identity not found",
                )
            return IntentDecision(
                Intent.ANSWER_IDENTITY,
                confidence=1.0,
                topic=user,
                identity_kind=identity,
                identity_target=target,
                reason="identity found",
            )

        # M50.4: «Кто?» / «Какие?» / «Кто сдает ЕГЭ?» — люди активного
        # события/действия в личном подграфе пользователя/сессии.
        if is_personal_subgraph_query(result, graph, memory, owner_id):
            targets = tuple(
                personal_subgraph_targets(graph, memory, owner_id)
            )
            return IntentDecision(
                Intent.ANSWER_PERSONAL_SUBGRAPH,
                confidence=1.0,
                topic=targets[0] if targets else None,
                reason="active personal subgraph",
                subgraph_targets=targets,
            )

        # «Какая пара?» о событии: свойств у события нет, честно
        # уточняем, что именно интересует (M25).
        if markers.question_word in {
            "какой",
            "какая",
            "какое",
            "какие",
        }:
            event = (
                topic
                if topic is not None and topic.node_type is NodeType.EVENT
                else None
            )
            if event is None and topic is None:
                event = recent_event_node(graph, memory, owner_id)
            if event is not None:
                return IntentDecision(
                    Intent.CLARIFY_EVENT,
                    confidence=0.9,
                    topic=event,
                    reason="kind question about event",
                )

        # «Что ты умеешь?», «Кто ты?» — ответ по сид-модели себя (M21).
        kind = ability_kind(result)
        if kind is not None:
            self_node = graph.find_visible_node(
                SELF_LEMMA, NodeType.SELF, owner_id
            )
            return IntentDecision(
                Intent.ANSWER_ABILITIES,
                confidence=1.0 if self_node is not None else 0.0,
                topic=self_node,
                ability_kind=kind,
                reason="self abilities question",
            )

        # «Что ты думаешь о нашем разговоре?» — рефлексия по истории (M21).
        if is_reflection_request(result):
            return IntentDecision(
                Intent.REFLECT_ON_DIALOGUE,
                confidence=0.9,
                reason="dialogue reflection",
            )

        # «Сколько сердец у осьминога?» — цитируем известный факт с числом
        # из метаданных ребра (M40). Если числа нет, но связь есть, честно
        # отвечаем «не знаю сколько» (M41).
        if markers.is_question and markers.question_word == "сколько":
            item, owner, count, quote = count_target(
                result, graph, owner_id
            )
            if quote is not None or item is not None:
                return IntentDecision(
                    Intent.ANSWER_COUNT,
                    confidence=0.9 if count or quote else 0.4,
                    topic=item or topic,
                    quote=quote,
                    count_item=item,
                    count_owner=owner,
                    count_value=count,
                    reason=(
                        "count found"
                        if count or quote
                        else "count not found"
                    ),
                )
            # M44: связи для «сколько» нет. Честный Fallback должен
            # назвать узел из текущей реплики, а не тему из старой памяти.
            current = next(
                (
                    mention
                    for mention in result.nodes
                    if mention.node_type is NodeType.CONCEPT
                    and mention.lemma not in {USER_LEMMA, SELF_LEMMA}
                ),
                None,
            )
            current_node = (
                graph.find_visible_node(
                    current.lemma, current.node_type, owner_id
                )
                if current is not None
                else None
            )
            return IntentDecision(
                Intent.ADMIT_IGNORANCE,
                confidence=0.0,
                topic=current_node,
                reason="count target not found",
            )

        # «Что будет, если …?» — следствие из связи CAUSES (M40).
        if (
            markers.is_question
            and "если" in result.text.casefold()
            and _CONSEQUENCE_RE.search(result.text)
        ):
            event, effect, quote = causal_effect_target(
                result, graph, owner_id
            )
            if effect is not None and quote is not None:
                return IntentDecision(
                    Intent.ANSWER_CONSEQUENCE,
                    confidence=0.8,
                    topic=event or topic,
                    quote=quote,
                    reason="consequence found",
                )

        # «Почему …?», «Из-за чего …?» — ищем входящую причину (M20),
        # а затем цепочку причин до трёх шагов (M21).
        if markers.why_question:
            if markers.why_kind == "purpose":
                # «Зачем меняют цвет?» — цель лежит в исходящей CAUSES.
                event, effect, _ = causal_effect_target(
                    result, graph, owner_id
                )
                return IntentDecision(
                    Intent.ANSWER_WHY,
                    confidence=0.8 if effect is not None else 0.0,
                    topic=event,
                    cause=effect,
                    why_kind="purpose",
                    reason=(
                        "purpose found"
                        if effect is not None
                        else "purpose not found"
                    ),
                )
            event, cause, cause_quote = why_target(
                result, graph, markers, owner_id
            )
            chain = (
                causal_chain(graph, event, owner_id)
                if event is not None
                else ()
            )
            if chain:
                cause = chain[-1]
            return IntentDecision(
                Intent.ANSWER_WHY,
                confidence=0.8 if cause is not None else 0.0,
                topic=event,
                cause=cause,
                cause_quote=cause_quote,
                cause_chain=chain,
                why_kind=markers.why_kind,
                reason=(
                    "cause found"
                    if cause is not None
                    else "cause not found"
                ),
            )

        # «Ты в это веришь?», «Что ты думаешь?» — вопрос о мнении.
        # Это не повод выдавать справку «Я Гриша…» (M15).
        if markers.belief and not topical_concepts(result):
            return IntentDecision(
                Intent.ANSWER_DIRECTLY,
                confidence=0.8,
                reason="belief question",
            )

        # M41: «то есть без модели?» — слово из текущей реплики уже есть в
        # графе, но связи для ответа нет. Это честное незнание, а не
        # вопрос о личности Гриши и не повод доставать тему из памяти.
        current_known = known_unknown_node(result, graph, owner_id)
        if current_known is not None and not topical_concepts(result):
            return IntentDecision(
                Intent.ADMIT_IGNORANCE,
                confidence=0.0,
                topic=current_known,
                reason="current reply node without answer",
            )

        # M48: «Чего ты перепутал» — вопрос о непонятном, а не справка
        # «Я Гриша…». Ставим до ветки ANSWER_SELF.
        if _CONFUSED_QUESTION_RE.search(result.text):
            return IntentDecision(
                Intent.CLARIFY,
                confidence=0.8,
                reason="what did you confuse",
            )

        # «Что тебе рассказать?», «что ты хочешь, чтобы я рассказал?» —
        # вопрос адресован Грише, а не неизвестному концепту (M13).
        if (
            topic is not None
            and topic.node_type is NodeType.SELF
            and not topical_concepts(result)
        ):
            return IntentDecision(
                Intent.ANSWER_SELF,
                confidence=1.0,
                topic=topic,
                reason="question about self",
            )

        # «Где я сегодня был?», «Что я делал?», «Куда я зашел?» —
        # вопрос о личных событиях пользователя. Парсер уже свёл «я» к
        # [пользователь]; ищем исходящие рёбра-события (M18).
        if (
            markers.past_tense
            and markers.question_word in {"где", "куда", "что", "когда"}
            and any(
                mention.node_type is NodeType.USER
                for mention in result.nodes
            )
        ):
            user = graph.find_visible_node(
                USER_LEMMA, NodeType.USER, owner_id
            )
            if user is not None and personal_event_edges(
                graph,
                user,
                owner_id,
                event_date=markers.event_date,
            ):
                return IntentDecision(
                    Intent.ANSWER_PERSONAL_FACT,
                    confidence=0.8,
                    topic=user,
                    reason="personal fact question",
                    question_word=markers.question_word,
                    event_date=markers.event_date,
                    date_label=markers.event_date_label,
                    event_action=markers.question_action,
                )
            return IntentDecision(
                Intent.ADMIT_IGNORANCE,
                confidence=0.0,
                reason="personal fact not found",
            )

        asked = question_statements(result)
        if asked:
            statement = asked[0]
            subject = graph.find_visible_node(
                statement.subject.lemma,
                statement.subject.node_type,
                owner_id,
            )
            obj = graph.find_visible_node(
                statement.object.lemma,
                statement.object.node_type,
                owner_id,
            )

            if (
                subject is not None
                and obj is None
                and statement.is_open_question
            ):
                edges = open_question_edges(
                    graph, subject, statement, owner_id
                )
                if not edges:
                    return IntentDecision(
                        Intent.ADMIT_IGNORANCE,
                        confidence=0.0,
                        topic=answer_topic(None, subject),
                        reason="open question fact not found",
                    )
                best = max(edge.weight for edge in edges)
                intent = (
                    Intent.ANSWER_DIRECTLY
                    if best >= 0.5
                    else Intent.ANSWER_WITH_HEDGE
                )
                return IntentDecision(
                    intent,
                    confidence=best,
                    topic=answer_topic(None, subject),
                    reason="open question fact found",
                )
            edge = None
            if subject is not None and obj is not None:
                edge = graph.find_edge(
                    subject.id, obj.id, statement.relation
                )

            if edge is not None and edge.is_negated:
                # Факт был отвергнут коррекцией — спокойно говорим «нет»
                # (DEBT-210).
                return IntentDecision(
                    Intent.ANSWER_DIRECTLY,
                    confidence=1.0,
                    topic=answer_topic(topic, subject),
                    reason="yes/no fact is negated",
                )

            if (
                subject is not None
                and obj is not None
                and statement.relation is RelationType.IS_A
            ):
                alternatives = contradiction_edges(
                    graph, subject, obj.id, owner_id
                )
                if alternatives and (
                    edge is None or edge.weight < 0.5
                ):
                    # «Трава — животное?», а в графе «трава → растение».
                    return IntentDecision(
                        Intent.ANSWER_DIRECTLY,
                        confidence=1.0,
                        topic=answer_topic(topic, subject),
                        reason="yes/no contradicts is_a",
                    )

            if edge is not None:
                intent = (
                    Intent.ANSWER_DIRECTLY
                    if edge.weight >= 0.5
                    else Intent.ANSWER_WITH_HEDGE
                )
                return IntentDecision(
                    intent,
                    confidence=edge.weight,
                    topic=answer_topic(topic, subject),
                    reason="yes/no fact found",
                )

            if subject is not None:
                paths = transitive_edges(
                    graph, subject, statement, owner_id
                )
                if paths:
                    # «Саша живёт в Москве» + «Москва — город».
                    return IntentDecision(
                        Intent.ANSWER_DIRECTLY,
                        confidence=max(
                            min(first.weight, second.weight)
                            for first, _, second, _, _ in paths
                        ),
                        topic=answer_topic(topic, subject),
                        reason="transitive fact",
                    )

            return IntentDecision(
                Intent.ADMIT_IGNORANCE,
                confidence=0.0,
                topic=topic,
                reason="yes/no fact not found",
            )

        if topic is None:
            return IntentDecision(
                Intent.ADMIT_IGNORANCE,
                confidence=0.0,
                reason="question topic is unknown",
            )

        edges = visible_edges(graph, topic, owner_id)
        if not edges:
            return IntentDecision(
                Intent.ADMIT_IGNORANCE,
                confidence=0.0,
                topic=topic,
                reason="no edges around topic",
            )

        best = max(edge.weight for edge in edges)
        intent = (
            Intent.ANSWER_DIRECTLY
            if best >= 0.5
            else Intent.ANSWER_WITH_HEDGE
        )
        return IntentDecision(
            intent,
            confidence=best,
            topic=topic,
            reason="question fact found",
        )

    # Событие из прошлого: «я сегодня проснулся в 12» (M13). Отвечаем
    # пересказом события, а не сухим подтверждением факта.
    if result.events:
        return IntentDecision(
            Intent.TELL_EVENT,
            confidence=max(item.confidence for item in result.facts())
            if result.facts()
            else 0.55,
            topic=topic,
            reason="new event",
        )

    if result.facts():
        return IntentDecision(
            Intent.ACKNOWLEDGE,
            confidence=max(item.confidence for item in result.facts()),
            topic=topic,
            reason="new facts",
        )

    if any(
        item.polarity is not Polarity.ASSERTED
        for item in result.statements
    ):
        return IntentDecision(
            Intent.ACKNOWLEDGE,
            confidence=0.4,
            topic=topic,
            reason="non-asserted statement",
        )

    # M44: короткая реплика без факта и вопроса — это болтовня, а не
    # повод переспрашивать «что ты имеешь в виду?». Неизвестное слово —
    # не болтовня: его нужно уточнить (M12).
    if (
        not markers.is_question
        and len(result.text.split()) < 5
        and not any(
            mention.node_type is NodeType.CONCEPT
            for mention in result.nodes
        )
    ):
        return IntentDecision(Intent.SMALL_TALK, reason="short small talk")

    return IntentDecision(Intent.CLARIFY, topic=topic, reason="no facts")
