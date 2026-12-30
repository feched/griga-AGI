"""Диалоговый цикл v0.1: реплика → восприятие → граф → активация → ответ.

Один ход:
1. PerceptionParser разбирает текст (узлы/утверждения/маркеры);
2. apply_parse пишет только факты в граф;
3. Spreader считает рабочую память (top-K);
4. Generator выбирает намерение и конструкцию, проверяет ответ;
5. HebbLearner усиливает рёбра между узлами, активными в этом такте;
6. Forgetting раз в N ходов гасит веса (ADR-005).
"""

from __future__ import annotations

import inspect
import logging
import re
import uuid
from collections import Counter
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from functools import lru_cache
from typing import Iterable

from griga.config import Config, load_config
from griga.graph.azbuka import load_azbuka
from griga.graph.edge import (  # noqa: F401
    ORIGIN_SYSTEM,
    SCOPE_GLOBAL as ORIGIN_GLOBAL_SCOPE,
    Edge,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.learning import EdgeChange, Forgetting, HebbLearner
from griga.learning.episode import (
    EpisodeJournal,
    SessionEpisode,
    is_session_end_text,
)
from griga.learning.reflection import (
    Reflection,
    ReflectionReport,
    latest_reflection_event,
    reflection_edge_ids,
    reflection_seed_nodes,
)
from griga.logger import SessionLogger, TraceLogger
from griga.session.time_provider import SystemTimeProvider
from griga.perception import (
    AppliedParse,
    DeepParser,
    PerceptionParser,
    apply_parse,
)
from griga.perception.materialize import (
    mark_legacy_strange,
    statement_edge,
    statement_is_active,
)
from griga.perception.morphology import Morphology, normalize_word
from griga.session.models import (
    SessionMeta,
    legacy_session_meta,
)
from griga.perception.parser import _EMOTION_LEXICON
from griga.perception.models import (
    SELF_LEMMA,
    SELF_NAME,
    USER_LEMMA,
    EventInfo,
    Mention,
    ParseError,
    ParseResult,
    Polarity,
    SpeechAct,
    Statement,
)
from griga.shell.actions import Action, WRITE_FACT
from griga.shell.shell import Anomaly, SafetyShell
from griga.speech.generator import (
    GeneratedResponse,
    Generator,
    TurnContext,
)
from griga.speech.intents import (
    Intent,
    describe_markers,
    is_definition_question,
    is_meta_discussion_text,
    is_restore_request,
)
from griga.speech.language import (
    DEFAULT_LANGUAGE,
    coerce_language,
    detect_language,
    language_name,
)
from griga.speech.stylist import LLMStylist
from griga.speech.verifier import (
    REASON_LANGUAGE,
    REASON_STALE_REFERENCE,
    VerificationResult,
    Verifier,
)
from griga.thinking.spreader import Spreader, WorkingMemory


logger = logging.getLogger(__name__)

# M41: просьба — это всегда чат, даже если текст длинный. Раньше
# «Я устал, расскажи про вулканы» уходил в ingest как материал для графа.
_REQUEST_MARKERS_RE = re.compile(
    r"\b(?:расскажи(?:те)?|объясни(?:те)?|помоги(?:те)?|подскажи(?:те)?|"
    r"покажи(?:те)?|найди(?:те)?|давай(?:те)?)\b",
    re.IGNORECASE,
)

# M50.1 (v0.9.1): явный запрос диалога важнее длины — длинная
# эмоциональная реплика не должна уходить в ingest.
_DIALOGUE_REQUEST_RE = re.compile(
    r"\b(?:"
    r"поговори(?:те)?\s+со\s+мной|"
    r"поболтаем|пообщаемся|обсудим|"
    r"выслушай(?:те)?|"
    r"поддержи(?:те)?\s+меня|"
    r"мне\s+(?:плохо|грустно|тяжело|обидно|больно|страшно)|"
    r"я\s+чувствую|"
    r"я\s+думаю|"
    r"мне\s+кажется|"
    r"что\s+ты\s+думаешь|"
    r"расскажи(?:те)?\s+(?:мне\s+)?о\s+себе"
    r")\b",
    re.IGNORECASE,
)

_EMOTIONAL_WORDS_RE = re.compile(
    r"\b(?:плакать|плачу|обидно|больно|противоречив\w*\s+чувств\w*|"
    r"ненавижу|обожаю|люблю|раздражает|бесит)\b",
    re.IGNORECASE,
)


def _call_optional(func, **kwargs):
    """Вызывает функцию с теми kwargs, которые она реально принимает.

    Старые тестовые стилисты и сторонние реализации не обязаны знать про
    ``language``/``retry_note``. Контракт M41 расширяется мягко: реальный
    ``LLMStylist`` получает язык, а совместимые заглушки продолжают
    работать без TypeError.
    """
    signature = inspect.signature(func)
    parameters = signature.parameters
    if any(
        parameter.kind is inspect.Parameter.VAR_KEYWORD
        for parameter in parameters.values()
    ):
        return func(**kwargs)
    supported = {
        name: value for name, value in kwargs.items() if name in parameters
    }
    return func(**supported)


# M47.5 (ADR-047 §7): интенты, где короткий symbolic-ответ точнее LLM.
SYMBOLIC_FIRST = frozenset(
    {
        "confirm_relation",
        "confirm_creator",
        "answer_identity",
        "answer_belief",
        "answer_personal_subgraph",
        "restore_context",
        # BUG-012: приглашение к рассказу — короткий точный шаблон.
        Intent.NARRATIVE_START.value,
    }
)

# BUG-012: для этих symbolic-first интентов LLM не вызывается вовсе.
# Остальные SYMBOLIC_FIRST (answer_belief, answer_identity и др.) по-прежнему
# идут через LLM: M48 проверяет их верификацию, M49 — языковую подмену.
_LLM_SKIP_INTENTS = frozenset({Intent.NARRATIVE_START.value})

# BUG-012: P0 — предел фактов в промпте и белом списке Верификатора.
# 28 фактов на длинном рассказе переполняли промпт и провоцировали
# таймаут LLM; 8 фактов — предел полезного контекста для одного хода.
_LLM_CONTEXT_MAX_FACTS = 8

# BUG-001: интенты без проверяемых фактов (социальный и мета-диалог), где
# на ничьей coverage 0–0 символический шаблон случаен, а сверять нечего.
# Список намеренно fail-closed: CLARIFY/ADMIT_IGNORANCE сюда не входят —
# «Я не знаю, что такое X» остаётся страховкой от ответа из своих знаний.
ZERO_COVERAGE_LLM_INTENTS = frozenset(
    {
        Intent.EMPATHIZE.value,
        Intent.SMALL_TALK.value,
        Intent.DIALOGUE_META.value,
    }
)

# BUG-008: слабые ack-конструкции, которые всего лишь повторяют факт
# («Понял: ты — намеренный.»), не давая содержательного ответа. Только явный
# список: concept-ack вроде ack_name («Понял: тебя зовут Саша.») сюда не входит.
WEAK_ACK_PROPERTY_CONSTRUCTIONS = frozenset({"ack_property"})

_COVERAGE_WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9-]+")


@lru_cache(maxsize=1)
def _coverage_morphology() -> Morphology:
    """Общий лемматизатор для fact_coverage (ленивый, один на процесс)."""
    return Morphology()


def _coverage_words(text: str) -> set[str]:
    normalized = " ".join((text or "").casefold().replace("ё", "е").split())
    words: set[str] = set()
    morph = _coverage_morphology()
    for token in _COVERAGE_WORD_RE.findall(normalized):
        words.add(token)
        lemma = normalize_word(morph.normal_form(token))
        if lemma:
            words.add(lemma)
            words.update(part for part in lemma.split() if part)
        for part in re.split(r"[-_]", token):
            if part:
                words.add(part)
                part_lemma = normalize_word(morph.normal_form(part))
                if part_lemma:
                    words.add(part_lemma)
    return words


def _lemma_in_text(lemma: str, words: set[str]) -> bool:
    lemma = normalize_word(lemma)
    if not lemma:
        return False
    if lemma in words:
        return True
    parts = [part for part in re.split(r"[\s_-]+", lemma) if part]
    if len(parts) > 1 and all(part in words for part in parts):
        return True
    return False


def fact_coverage(text: str, allowed_facts: Iterable[Statement]) -> int:
    """M47.5: число различных троек allowed, чьи субъект и объект есть в тексте.

    Метрика проверяемая и не зависит от длины ответа: леммы слов ответа
    сравниваются с леммами субъекта и объекта разрешённых фактов.
    """
    words = _coverage_words(text)
    if not words:
        return 0
    triples: set[tuple[str, str, str]] = set()
    for fact in allowed_facts:
        subject = normalize_word(fact.subject.lemma)
        obj = normalize_word(fact.object.lemma)
        if not subject or not obj:
            continue
        if not _lemma_in_text(subject, words):
            continue
        if not _lemma_in_text(obj, words):
            continue
        triples.add((subject, fact.relation.value, obj))
    return len(triples)


def _emotion_markers(text: str) -> set[str]:
    """M47.5: метки эмоций из текста по лексикону парсера."""
    normalized = (text or "").casefold().replace("ё", "е")
    markers: set[str] = set()
    for word in re.findall(r"[а-яa-z]+", normalized):
        label = _EMOTION_LEXICON.get(word)
        if label is None and len(word) > 2:
            lemma = normalize_word(_coverage_morphology().normal_form(word))
            label = _EMOTION_LEXICON.get(lemma)
        if label is not None:
            markers.add(label)
    return markers


# BUG-011: честное незнание/отрицание в ответе LLM на «почему/за что»
# без фактов — не повод заменять его шаблоном «Я не знаю, почему…».
_WHY_HONEST_RE = re.compile(
    r"\b(?:"
    r"не\s+зна(?:ю|ем|ет|ют)|"
    r"нет\s+информации|"
    r"не\s+помню|"
    r"не\s+отключал(?:а|и|о)?|"
    r"без\s+понятия|"
    r"не\s+могу\s+сказать|"
    r"не\s+говорил(?:а|и)?|"
    r"не\s+заявлял(?:а|и)?"
    r")\b",
    re.IGNORECASE,
)
_WHY_CAUSE_RE = re.compile(
    r"\b(?:потому\s+что|так\s+как|из-за|оттого|поэтому|ибо)\b",
    re.IGNORECASE,
)
_WHY_EMOTION_RE = re.compile(
    r"\b(?:"
    r"рад|рада|рады|"
    r"счастлив(?:а|ы)?|"
    r"огорч[её]н(?:а|ы)?|"
    r"доволен|довольна|довольны|"
    r"расстроен(?:а|ы)?"
    r")\b",
    re.IGNORECASE,
)
_WHY_NEGATION_BEFORE_RE = re.compile(r"(?:^|\W)не\s+$", re.IGNORECASE)


def _why_claims_cause_or_emotion(text: str) -> bool:
    """BUG-011: заявляет ли LLM причину или эмоцию в ответе на «почему»."""
    normalized = (text or "").casefold().replace("ё", "е")
    if _WHY_CAUSE_RE.search(normalized):
        return True
    for match in _WHY_EMOTION_RE.finditer(normalized):
        prefix = normalized[max(0, match.start() - 8):match.start()]
        if not _WHY_NEGATION_BEFORE_RE.search(prefix):
            return True
    return False


@dataclass(frozen=True)
class TurnResult:
    user_text: str
    response: str
    parse: ParseResult
    applied: AppliedParse
    memory: WorkingMemory
    intent: str
    construction_id: str
    attempts: int = 1
    learned: tuple[EdgeChange, ...] = ()
    forgotten: tuple[EdgeChange, ...] = ()
    anomalies: tuple[Anomaly, ...] = ()
    # Статистика хода для трассы CLI (M17).
    stats: dict[str, int] = field(default_factory=dict)
    # Режим хода: ``chat`` или ``ingest`` (M32).
    mode: str = "chat"
    # M51: отчёт рефлексии, если этот ход закрыл сессию.
    reflection: ReflectionReport | None = None

    @property
    def conflicts(self) -> int:
        return self.applied.conflicting_edges


@dataclass(frozen=True)
class TurnSnapshot:
    """M50.3: снимок хода для «все те же».

    Хранит активные узлы top-k, полное состояние остаточной активации,
    символический и финальный (после стилиста) ответы.
    """

    turn_index: int
    user_text: str
    active_node_ids: tuple[uuid.UUID, ...]
    active_node_names: tuple[str, ...]
    activation: dict[uuid.UUID, float]
    symbolic_response: str
    final_response: str
    intent: str = ""
    construction_id: str = ""

    @property
    def active_nodes(self) -> tuple[str, ...]:
        return self.active_node_names

    @property
    def response(self) -> str:
        return self.final_response


class Dialogue:
    """Состояние одного диалога поверх общего графа."""

    def __init__(
        self,
        graph: KnowledgeGraph,
        config: Config | None = None,
        *,
        owner_id: uuid.UUID | None = None,
        session_id: str | None = None,
        parser: PerceptionParser | None = None,
        generator: Generator | None = None,
        learning: bool = True,
        safety: SafetyShell | None = None,
        use_llm_stylist: bool | None = None,
        stylist: LLMStylist | None = None,
        verifier: Verifier | None = None,
        trace: bool = False,
        trace_logger: TraceLogger | None = None,
        deep_parser: DeepParser | None = None,
        language: str = DEFAULT_LANGUAGE,
        session_meta: SessionMeta | None = None,
        registry: object | None = None,
        resume_episode: SessionEpisode | None = None,
    ) -> None:
        # Блок 0.3: расхождение явного session_id/owner_id с метой — ошибка.
        if session_meta is not None:
            if session_id is not None and session_id != session_meta.session_id:
                raise ValueError("session_id mismatch")
            if owner_id is not None and session_meta.user_id is not None:
                if owner_id != session_meta.user_id:
                    raise ValueError("owner_id mismatch")
            if owner_id is None and session_meta.user_id is not None:
                owner_id = session_meta.user_id
        # M47.3 (ADR-047 §5): сессия — один Dialogue/запуск CLI.
        # Явный session_id включает фильтрацию session-рёбер графа;
        # без него (тесты/eval) граф видит всё, как раньше.
        if session_meta is not None:
            resolved_session: str | None = session_meta.session_id
        else:
            resolved_session = (
                session_id if session_id is not None else graph.session_id
            )
        self.session_id = resolved_session or uuid.uuid4().hex
        if resume_episode is not None and resume_episode.session_id != self.session_id:
            raise ValueError("resume_episode mismatch")
        if resolved_session is not None and graph.session_id != resolved_session:
            if graph.session_id is None:
                graph.session_id = resolved_session
                graph.reload()
            else:
                graph = graph.for_session(resolved_session)
        self.graph = graph
        self.config = config or load_config()
        self.owner_id = owner_id
        self.registry = registry
        self.session_meta: SessionMeta | None = session_meta
        # Блок 0.2: единая точка мутаций рёбер (канон+зеркало, карантин).
        from griga.graph.edge_service import EdgeService
        from griga.graph.self_view import SelfFactsProvider

        self.edge_service = EdgeService(
            self.graph, self.config, session_id=self.session_id
        )
        self.self_provider = SelfFactsProvider(self.graph)
        self._self_session = self._detect_self_session(graph)
        # M41/M49: язык сессии. Пользователь может говорить на другом языке;
        # Верификатор и промпт стилиста читают именно это значение.
        self._language = coerce_language(language)
        if self.session_meta is None:
            self.session_meta = legacy_session_meta(
                owner_id=self.owner_id,
                session_id=self.session_id,
                language=self._language,
                idle_threshold_seconds=(
                    self.config.sessions.idle_threshold_seconds
                ),
            )
        else:
            self.session_meta = self.session_meta.with_budget(
                self.session_meta.budget
            )
        self._ensure_self_node()
        # M48 (ADR-048): азбука — доверенные факты о типах и служебных
        # словах. Загрузчик идемпотентен и не трогает факты пользователя.
        load_azbuka(self.graph)
        self.parser = parser or PerceptionParser(self.config)
        # M48 P1.1: старые «пользователь works_as <имя>» гасим как strange.
        mark_legacy_strange(
            self.graph, getattr(self.parser, "morph", None)
        )
        # M32: DeepParser создаётся лениво и переиспользует модель UDPipe
        # обычного парсера, чтобы не загружать её дважды.
        self._deep_parser = deep_parser
        self.generator = generator or Generator(self.graph, self.config)
        self.spreader = Spreader(self.graph, self.config)

        # M30: LLM-стилист и обязательный Верификатор. Если флаг выключен,
        # ни сеть, ни правила безопасности не трогаются.
        self.use_llm_stylist = (
            self.config.llm.use_llm_stylist
            if use_llm_stylist is None
            else use_llm_stylist
        )
        self.stylist = stylist
        self.verifier = verifier
        if self.use_llm_stylist:
            if self.stylist is None:
                self.stylist = LLMStylist(
                    model_name=self.config.llm.model,
                    url=self.config.llm.url,
                    timeout=self.config.llm.timeout,
                    reasoning_model=self.config.llm.reasoning_model,
                    router=self.config.llm.router,
                )
            if self.verifier is None:
                self.verifier = Verifier(
                    parser=self.parser,
                    graph=self.graph,
                    language=self.language,
                    self_provider=self.self_provider,
                )
            else:
                if getattr(self.verifier, "graph", None) is None:
                    # M40: синонимы живут в графе, а не в коде Верификатора.
                    self.verifier.graph = self.graph
                if getattr(self.verifier, "self_provider", None) is None:
                    self.verifier.self_provider = self.self_provider
                # M41: даже переданный извне Верификатор сверяет язык
                # текущей сессии, а не язык по умолчанию.
                self.verifier.language = self.language
        # Диагностика последнего хода: что сказала LLM и как её проверили.
        self.last_llm_text: str | None = None
        self.last_llm_verification: VerificationResult | None = None

        # M30.2: трассировка хода в logs/. По умолчанию выключена, чтобы
        # тесты и библиотечный запуск не плодили файлы с личными репликами.
        if trace_logger is not None:
            self.logger: TraceLogger | SessionLogger | None = trace_logger
        elif trace:
            self.logger = SessionLogger(
                clock=SystemTimeProvider(),
                include_text=self.config.logging.include_text,
                max_event_chars=self.config.logging.max_event_chars,
            )
        else:
            self.logger = None
        self.learning_enabled = learning
        self.hebb = HebbLearner(self.graph, self.config)
        self.forgetting = Forgetting(self.graph, self.config)
        self.safety = safety or SafetyShell(
            self.config.safety,
            storage=getattr(self.graph, "storage", None),
        )

        self.turn_index = 0
        self.last_response: str | None = None
        self.last_error: ParseError | None = None
        # Слова, которые не удалось разобрать в последнем «шумном»
        # ходе. Нужны для честного «не всё: X и Y не разобрал» (M45).
        self.last_unknown_words: tuple[str, ...] = ()
        self.history: list[tuple[str, str]] = []
        self.learning_log: list[EdgeChange] = []
        # M50 (ADR-050): остаточная активация и история ходов сессии.
        self.activation_state: dict[uuid.UUID, float] = {}
        self.session_history: list[TurnSnapshot] = []
        # Контекст для «о чём мы говорили?» (M16).
        self.recent_events: list[EventInfo] = []
        self.recent_facts: list[Statement] = []
        # Последний объект прошлого хода для «Нет, это …» (M22).
        self._last_object_id: uuid.UUID | None = None
        # M51 (ADR-051): журнал эпизода и пост-сессионная рефлексия.
        if resume_episode is not None:
            self.episode_journal = EpisodeJournal(
                self.session_id,
                self.owner_id,
                started_at=self.session_meta.timestamp,
                episode=resume_episode,
            )
        else:
            self.episode_journal = EpisodeJournal(
                self.session_id,
                self.owner_id,
                started_at=self.session_meta.timestamp,
            )
        self.episode = self.episode_journal.episode
        self.resumed = resume_episode is not None
        if resume_episode is not None:
            self.history = [
                (turn.user_text, turn.assistant_text)
                for turn in resume_episode.turns
            ]
            self.turn_index = len(resume_episode.turns)
            self.last_response = (
                resume_episode.turns[-1].assistant_text
                if resume_episode.turns
                else None
            )
            # Активация прошлых ходов не восстанавливается (M50).
            self.session_history = []
        self.reflection: ReflectionReport | None = None
        self._session_closed = False
        # Событие рефлексии, чьи рёбра поднимаются в следующем ходе.
        self._pending_reflection_event: uuid.UUID | None = None
        self._turn_reflection_event: uuid.UUID | None = None
        previous_reflection = latest_reflection_event(self.graph)
        if previous_reflection is not None:
            self._pending_reflection_event = previous_reflection.id

    def _ensure_self_node(self) -> Node:
        """Сид-узел [Гриша]: «ты/тебе/тебя» в речи пользователя (M13)."""
        existing = self.graph.find_node(SELF_LEMMA, NodeType.SELF)
        if existing is not None:
            self._seed_self_model(existing)
            return existing
        node = self.graph.add_node(
            Node(
                SELF_NAME,
                NodeType.SELF,
                metadata={"pos": "PROPN", "form": SELF_NAME, "self": "true"},
                scope=ORIGIN_GLOBAL_SCOPE,
                origin=ORIGIN_SYSTEM,
            )
        )
        self._seed_self_model(node)
        return node

    def _seed_self_model(self, self_node: Node) -> None:
        """Базовые факты о себе: кто я и что умею (M21/M43).

        Сид идемпотентен: повторный ``Dialogue`` на том же графе не
        создаёт дублей. Целевые узлы — глобальные, без владельца.
        """
        seed = (
            ("сущность", NodeType.CONCEPT, RelationType.IS_A, "NOUN"),
            (
                "ии-собеседник",
                NodeType.CONCEPT,
                RelationType.IS_A,
                "NOUN",
            ),
            (
                "разговорчивый",
                NodeType.PROPERTY,
                RelationType.HAS_PROPERTY,
                "ADJ",
            ),
            (
                "дружелюбный",
                NodeType.PROPERTY,
                RelationType.HAS_PROPERTY,
                "ADJ",
            ),
            (
                "русскоязычный",
                NodeType.PROPERTY,
                RelationType.HAS_PROPERTY,
                "ADJ",
            ),
            (
                "запоминать факты",
                NodeType.CONCEPT,
                RelationType.CAN,
                "INFN",
            ),
            (
                "отвечать по графу",
                NodeType.CONCEPT,
                RelationType.CAN,
                "INFN",
            ),
            (
                "искать причины",
                NodeType.CONCEPT,
                RelationType.CAN,
                "INFN",
            ),
            ("писать код", NodeType.CONCEPT, RelationType.CANNOT, "INFN"),
            ("ходить", NodeType.CONCEPT, RelationType.CANNOT, "INFN"),
        )
        for name, node_type, relation, pos in seed:
            target = next(
                (
                    node
                    for node in self.graph.nodes.values()
                    if node.owner_id is None
                    and node.node_type is node_type
                    and node.name.casefold() == name.casefold()
                ),
                None,
            )
            if target is None:
                target = self.graph.add_node(
                    Node(
                        name,
                        node_type,
                        metadata={
                            "pos": pos,
                            "seed": "self_model",
                            "origin": ORIGIN_SYSTEM,
                        },
                        scope=ORIGIN_GLOBAL_SCOPE,
                        origin=ORIGIN_SYSTEM,
                    )
                )
            if (
                self.graph.find_edge(
                    self_node.id, target.id, relation
                )
                is None
            ):
                self.graph.add_edge(
                    Edge(
                        self_node.id,
                        target.id,
                        relation,
                        weight=1.0,
                        metadata={
                            "label": relation.label_ru,
                            "seed": "self_model",
                            "scope": ORIGIN_GLOBAL_SCOPE,
                            "origin": ORIGIN_SYSTEM,
                        },
                        scope=ORIGIN_GLOBAL_SCOPE,
                        origin=ORIGIN_SYSTEM,
                    )
                )

    def _resolve_correction_coreference(
        self, parse: ParseResult
    ) -> ParseResult:
        """«Нет, это моя фамилия» → [прошлый объект] -[is_a]-> [фамилия] (M22).

        Упрощённая кореференция «это»: если коррекция не дала фактов, но
        назвала новый концепт, привязываем его к последнему объекту
        предыдущего хода.
        """
        if (
            not parse.markers.correction
            or parse.statements
            or self._last_object_id is None
            or not re.search(r"\bэто\b", parse.text.casefold())
        ):
            return parse

        target = next(
            (
                mention
                for mention in reversed(parse.nodes)
                if mention.node_type is NodeType.CONCEPT
            ),
            None,
        )
        source = self.graph.nodes.get(self._last_object_id)
        if target is None or source is None:
            return parse

        subject = Mention(
            lemma=source.name,
            form=str(source.metadata.get("form", source.name)),
            pos=str(source.metadata.get("pos", "NOUN")),
            node_type=source.node_type,
            features={},
        )
        statement = Statement(
            subject=subject,
            relation=RelationType.IS_A,
            object=target,
            label=RelationType.IS_A.label_ru,
            polarity=Polarity.ASSERTED,
            confidence=0.55,
            is_question=False,
            source_text=parse.text,
            metadata={"parser": "coreference"},
        )
        return replace(parse, statements=parse.statements + (statement,))

    def _remember_last_object(self, parse: ParseResult) -> None:
        for statement in parse.statements:
            if not statement.is_fact:
                continue
            obj = self.graph.find_visible_node(
                statement.object.lemma,
                statement.object.node_type,
                self.owner_id,
            )
            subject = self.graph.find_visible_node(
                statement.subject.lemma,
                statement.subject.node_type,
                self.owner_id,
            )
            if obj is not None:
                self._last_object_id = obj.id
            elif subject is not None:
                self._last_object_id = subject.id

    def _record_snapshot(
        self,
        *,
        text: str,
        memory: WorkingMemory,
        activation: dict[uuid.UUID, float],
        symbolic_response: str,
        final_response: str,
        intent: str,
        construction_id: str,
    ) -> TurnSnapshot:
        snapshot = TurnSnapshot(
            turn_index=self.turn_index,
            user_text=text,
            active_node_ids=tuple(memory.node_ids()),
            active_node_names=tuple(memory.names()),
            activation=dict(activation),
            symbolic_response=symbolic_response,
            final_response=final_response,
            intent=intent,
            construction_id=construction_id,
        )
        self.session_history.append(snapshot)
        return snapshot

    def _previous_snapshot(self) -> TurnSnapshot | None:
        """Последний содержательный ход, кроме самих «все те же»."""
        for snapshot in reversed(self.session_history):
            if snapshot.intent == Intent.RESTORE_CONTEXT.value:
                continue
            if not snapshot.active_node_ids and not snapshot.final_response:
                continue
            return snapshot
        return None

    def _restore_activation(
        self, snapshot: TurnSnapshot
    ) -> dict[uuid.UUID, float]:
        restored: dict[uuid.UUID, float] = {}
        for node_id, level in snapshot.activation.items():
            if node_id not in self.graph.nodes:
                continue
            try:
                restored[node_id] = min(
                    self.config.activation.clamp, float(level)
                )
            except (TypeError, ValueError):
                continue
        fallback = max(
            self.config.activation.threshold,
            self.config.activation.clamp
            * self.config.activation.lingering_decay,
        )
        for node_id in snapshot.active_node_ids:
            if node_id in self.graph.nodes and node_id not in restored:
                restored[node_id] = fallback
        return restored

    def _touch_session(self) -> None:
        """Блок 0.3: обновляет ``last_activity_at`` в реестре (no-op без него)."""
        if self.registry is None or self.session_meta is None:
            return
        try:
            meta = self.registry.touch(self.session_meta.session_id)
        except Exception:  # noqa: BLE001 - сбой реестра не должен ронять ход
            logging.getLogger(__name__).debug(
                "session touch failed", exc_info=True
            )
            return
        moment = meta.last_activity_at or meta.timestamp
        self.session_meta = self.session_meta.touched(moment)

    def turn(self, text: str) -> TurnResult:
        self._touch_session()
        try:
            return self._turn_body(text)
        finally:
            self._touch_session()

    def _turn_body(self, text: str) -> TurnResult:
        self.last_llm_text = None
        self.last_llm_verification = None
        self._turn_reflection_event = None
        self._trace("USER_INPUT", text)
        restore_snapshot = (
            self._previous_snapshot() if is_restore_request(text) else None
        )

        # M32: Meta-Router. Длинный текст без вопроса — это материал для
        # обучения, а не реплика диалога.
        if self._is_learning_text(text):
            return self._turn_learning(text)
        self._trace("TURN_MODE", "dialogue")

        parse = self.parser.parse(text)
        parse = self._resolve_correction_coreference(parse)
        self._trace(
            "PARSER_NODES",
            [
                {
                    "lemma": mention.lemma,
                    "form": mention.form,
                    "pos": mention.pos,
                    "type": mention.node_type.value,
                    "features": mention.features,
                }
                for mention in parse.nodes
            ],
        )
        self._trace(
            "PARSER_STATEMENTS",
            [
                {
                    "s": statement.subject.lemma,
                    "r": statement.relation.value,
                    "o": statement.object.lemma,
                    "polarity": statement.polarity.value,
                    "question": statement.is_question,
                }
                for statement in parse.statements
            ],
        )
        self._trace("PARSER_MARKERS", asdict(parse.markers))
        if parse.error is not None:
            self._trace("PARSER_ERROR", asdict(parse.error))

        # M51: снимок весов/статусов до записи — журнал эпизода должен
        # знать, какие существующие рёбра затронул ход (повтор, hebb и т.п.).
        before_edge_state = {
            edge.id: (edge.weight, edge.status)
            for edge in self.graph.edges.values()
        }
        applied = apply_parse(
            parse,
            self.graph,
            owner_id=self.owner_id,
            turn_index=self.turn_index,
            session_id=self.session_id,
            service=(
                self.edge_service
                if self.owner_id is not None
                else None
            ),
        )
        self._remember_last_object(parse)
        self._trace(
            "GRAPH_APPLIED",
            {
                "nodes": applied.node_count,
                "edges": applied.edge_count,
                "conflicts": applied.conflicting_edges,
            },
        )

        anomalies: tuple[Anomaly, ...] = ()
        if applied.edge_count or applied.node_count:
            self.safety.enforce(
                Action(
                    "write_fact",
                    WRITE_FACT,
                    payload={
                        "nodes": applied.node_count,
                        "edges": applied.edge_count,
                        "conflicts": applied.conflicting_edges,
                        "text": text,
                    },
                    actor="user",
                )
            )
        anomalies = self.safety.observe_turn(
            new_nodes=applied.node_count,
            new_edges=applied.edge_count,
            conflicts=applied.conflicting_edges,
            turn_index=self.turn_index,
        )

        # M51: рёбра, изменённые/созданные рефлексией, поднимаются в
        # следующем ходе как свежие сиды (clamp 1.0) — один раз.
        reflection_event_id, reflection_seeds = (
            self._consume_reflection_seeds()
        )
        self._turn_reflection_event = reflection_event_id
        if restore_snapshot is not None:
            # M50.3: «все те же» возвращает активные узлы прошлого
            # содержательного хода, не размывая их новым затуханием.
            activation = self._restore_activation(restore_snapshot)
            self.activation_state = dict(activation)
            memory = self.spreader.working_memory(
                activation, top_k=self.config.memory.top_k
            )
            self.spreader.last_activation = dict(activation)
            self.spreader.last_memory = memory
        else:
            # M50.1/M50.5: остаточная активация + взвешенная волна.
            seeds = list(self._seed_nodes(parse)) + reflection_seeds
            activation = self.spreader.step(
                seeds,
                prior_state=self.activation_state,
                turn_index=self.turn_index,
                user_id=self.owner_id,
                session_id=self.session_id,
            )
            self.activation_state = dict(activation)
            memory = self.spreader.working_memory(
                activation, top_k=self.config.memory.top_k
            )
        self._trace(
            "ACTIVATION",
            [
                {
                    "name": item.name,
                    "type": item.node.node_type.value,
                    "activation": round(item.activation, 4),
                }
                for item in memory.items
            ],
        )
        # Контекст прошлых ходов для «о чём мы говорили?» (M16).
        self.recent_events.extend(parse.events)
        self.recent_events = self.recent_events[-6:]
        self.recent_facts.extend(
            statement
            for statement in parse.statements
            if statement.is_fact
            and statement.subject.node_type is not NodeType.EVENT
            and statement.object.node_type is not NodeType.EVENT
            and statement_is_active(self.graph, statement, self.owner_id)
        )
        self.recent_facts = self.recent_facts[-6:]
        if restore_snapshot is not None:
            restored_text = (
                restore_snapshot.final_response
                or restore_snapshot.symbolic_response
                or "Как и раньше."
            )
            generated = GeneratedResponse(
                text=restored_text,
                intent=Intent.RESTORE_CONTEXT,
                construction_id="restore_context",
                attempts=1,
                confidence=1.0,
                used_node_ids=tuple(memory.node_ids()),
            )
            self._trace("INTENT", generated.intent.value)
            self._trace("SYMBOLIC_RESPONSE", generated.text)
        else:
            generated: GeneratedResponse = self.generator.generate(
                parse,
                memory,
                TurnContext(
                    last_response=self.last_response,
                    turn_index=self.turn_index,
                    recent_responses=tuple(
                        response for _, response in self.history[-5:]
                    ),
                    last_error=self.last_error,
                    last_unknown_words=self.last_unknown_words,
                    recent_events=tuple(self.recent_events),
                    recent_facts=tuple(self.recent_facts),
                ),
                owner_id=self.owner_id,
            )
            self._trace("INTENT", generated.intent.value)
            self._trace("SYMBOLIC_RESPONSE", generated.text)
        symbolic_text = generated.text
        if restore_snapshot is None:
            generated = self._stylize(generated, parse, memory, text)

        learned: tuple[EdgeChange, ...] = ()
        forgotten: tuple[EdgeChange, ...] = ()
        if self.learning_enabled:
            learned = self.hebb.reinforce(memory)
            result = self.forgetting.tick(self.turn_index + 1)
            forgotten = result.changes
            self.learning_log.extend(learned)
            self.learning_log.extend(forgotten)

        # M51 (ADR-051): фиксируем ход в журнале эпизода. created — новые
        # рёбра, updated — существующие рёбра, затронутые ходом (включая
        # повтор-подтверждение и шаги Хебба/забывания).
        updated_edges = self._collect_updated_edges(
            parse, before_edge_state, applied, (*learned, *forgotten)
        )
        self.episode_journal.record_turn(
            created_edge_ids=[edge.id for edge in applied.created_edges],
            updated_edges=updated_edges,
            user_text=text,
            assistant_text=generated.text,
            intent=generated.intent.value,
        )

        # Ошибка разбора живёт до первого понятного хода; вопрос
        # «что тебе не понятно?» читает её до обновления состояния.
        if (
            parse.error is not None
            and generated.intent is not Intent.ANSWER_SELF
        ):
            self.last_error = parse.error
        elif (
            parse.statements
            or parse.markers.narrative_start
            or parse.markers.is_greeting
            or parse.markers.emotion is not None
            or parse.markers.speech_act is SpeechAct.COMMAND
            or generated.intent is Intent.ANSWER_SELF
        ):
            self.last_error = None

        # M45: запоминаем неразобранные слова до следующего такого хода.
        # Вопрос «тебе всё понятно?» должен отвечать по последнему
        # шумному сообщению, а не по пустой текущей реплике.
        if parse.unknown_words:
            self.last_unknown_words = tuple(
                dict.fromkeys(parse.unknown_words)
            )

        self._record_snapshot(
            text=text,
            memory=memory,
            activation=self.activation_state,
            symbolic_response=symbolic_text,
            final_response=generated.text,
            intent=generated.intent.value,
            construction_id=generated.construction_id,
        )
        self.history.append((text, generated.text))
        self.last_response = generated.text
        self.turn_index += 1
        # M51: явное закрытие сессии запускает пост-сессионную рефлексию.
        reflection_result: ReflectionReport | None = None
        if is_session_end_text(text):
            reflection_result = self.close_session()
        self._trace("FINAL_RESPONSE", generated.text)

        return TurnResult(
            user_text=text,
            response=generated.text,
            parse=parse,
            applied=applied,
            memory=memory,
            intent=generated.intent.value,
            construction_id=generated.construction_id,
            attempts=generated.attempts,
            learned=learned,
            forgotten=forgotten,
            anomalies=anomalies,
            stats={
                "nodes_added": applied.node_count,
                "edges_added": applied.edge_count,
                "nodes_activated": len(memory.items),
            },
            reflection=reflection_result,
        )

    @staticmethod
    def _detect_self_session(graph: KnowledgeGraph) -> bool:
        """0.2: include_self включается только в self-сессии/self-интенте."""
        return bool(getattr(graph, "include_self", False))

    @property
    def language(self) -> str:
        return self._language

    @language.setter
    def language(self, value: str) -> None:
        """M49: смена языка сессии сразу обновляет и Верификатор."""
        self._language = coerce_language(value)
        if getattr(self, "verifier", None) is not None:
            self.verifier.language = self._language

    def _trace(self, step: str, data: object) -> None:
        if self.logger is not None:
            self.logger.log(step, data)

    # --- M32: Meta-Router и режим обучения -----------------------------

    @staticmethod
    def _is_learning_text(text: str) -> bool:
        """Длинный текст без вопроса — материал для DeepParser.

        Порог намеренно простой (ADR: meta-router): больше трёх
        предложений или больше 200 символов. Знак вопроса в конце
        оставляет реплику в режиме разговора.
        """
        stripped = text.strip()
        if not stripped or stripped.endswith("?"):
            return False
        # M41: просьба важнее длины. «Я устал, расскажи про вулканы» —
        # это диалог и эмпатия, а не статья для графа.
        if _REQUEST_MARKERS_RE.search(stripped):
            return False
        # M45: разговор о разговоре — не статья для графа, даже если
        # получился длинным («мы обсуждали, ты сказал, я хочу убедить»).
        if is_meta_discussion_text(stripped):
            return False
        # M50.1: явный запрос диалога или эмоция важнее длины.
        if _DIALOGUE_REQUEST_RE.search(stripped):
            return False
        if _emotion_markers(stripped) or _EMOTIONAL_WORDS_RE.search(stripped):
            return False
        sentences = [
            part
            for part in re.split(r"(?<=[.!?…])\s+|\n+", stripped)
            if part.strip()
        ]
        if len(sentences) > 3 or len(stripped) > 200:
            return True
        # Плотный абзац из двух-трёх предложений — тоже текст, а не
        # болтовня («Марс — это планета. У него есть спутники. Учёные
        # исследуют Марс.»). Порог по символам отсекает короткие
        # бытовые реплики.
        return len(sentences) >= 2 and len(stripped) >= 100

    def _get_deep_parser(self) -> DeepParser:
        if self._deep_parser is None:
            self._deep_parser = DeepParser(
                self.config,
                morph=getattr(self.parser, "morph", None),
                syntax=getattr(self.parser, "syntax", None),
                clock=getattr(self.parser, "clock", None),
            )
        return self._deep_parser

    def _turn_learning(self, text: str) -> TurnResult:
        """Ingest внутри чата: DeepParser пишет факты в общий граф (M32)."""
        self._trace("TURN_MODE", "ingest")
        parse = self._get_deep_parser().parse_deep(text, source="ingest")
        self._trace(
            "DEEP_PARSE",
            {
                "sentences": len(parse.sentences),
                "facts": len(parse.statements),
            },
        )

        before_edge_state = {
            edge.id: (edge.weight, edge.status)
            for edge in self.graph.edges.values()
        }
        applied = apply_parse(
            parse,
            self.graph,
            owner_id=None,
            turn_index=self.turn_index,
            asserted_by="ingest",
            session_id=self.session_id,
        )
        self._trace(
            "GRAPH_APPLIED",
            {
                "nodes": applied.node_count,
                "edges": applied.edge_count,
                "conflicts": applied.conflicting_edges,
            },
        )

        if applied.edge_count or applied.node_count:
            self.safety.enforce(
                Action(
                    "write_fact",
                    WRITE_FACT,
                    payload={
                        "nodes": applied.node_count,
                        "edges": applied.edge_count,
                        "conflicts": applied.conflicting_edges,
                        "text": text,
                    },
                    actor="user",
                )
            )
        anomalies = self.safety.observe_turn(
            new_nodes=applied.node_count,
            new_edges=applied.edge_count,
            conflicts=applied.conflicting_edges,
            turn_index=self.turn_index,
        )

        activation = self.spreader.step(
            self._seed_nodes(parse),
            prior_state=self.activation_state,
            turn_index=self.turn_index,
            user_id=self.owner_id,
            session_id=self.session_id,
        )
        self.activation_state = dict(activation)
        memory = self.spreader.working_memory(
            activation, top_k=self.config.memory.top_k
        )
        self.recent_facts.extend(
            statement
            for statement in parse.statements
            if statement.is_fact
            and statement.subject.node_type is not NodeType.EVENT
            and statement.object.node_type is not NodeType.EVENT
            and statement_is_active(self.graph, statement, None)
        )
        self.recent_facts = self.recent_facts[-6:]

        response = self._learning_response(
            applied.edge_count,
            self._main_theme(parse),
        )
        self._record_snapshot(
            text=text,
            memory=memory,
            activation=self.activation_state,
            symbolic_response=response,
            final_response=response,
            intent="ingest",
            construction_id="ingest",
        )
        self.history.append((text, response))
        self.last_response = response
        self.last_error = None
        # M45: сохраняем неразобранные слова ingest, чтобы следующий
        # вопрос «тебе всё понятно?» не отвечал «да» после шумного текста.
        self.last_unknown_words = tuple(
            dict.fromkeys(parse.unknown_words)
        )
        updated_edges = self._collect_updated_edges(
            parse, before_edge_state, applied, ()
        )
        self.episode_journal.record_turn(
            created_edge_ids=[edge.id for edge in applied.created_edges],
            updated_edges=updated_edges,
            user_text=text,
            assistant_text=response,
            intent="ingest",
        )
        self.turn_index += 1
        self._trace("SYMBOLIC_RESPONSE", response)
        self._trace("FINAL_RESPONSE", response)

        return TurnResult(
            user_text=text,
            response=response,
            parse=parse,
            applied=applied,
            memory=memory,
            intent="ingest",
            construction_id="ingest",
            anomalies=anomalies,
            stats={
                "nodes_added": applied.node_count,
                "edges_added": applied.edge_count,
                "nodes_activated": len(memory.items),
            },
            mode="ingest",
        )

    @staticmethod
    def _main_theme(parse: ParseResult) -> str | None:
        """Самое частое существительное среди фактов текста (M32).

        Считаем не упоминания, а предложения: «Марс» в двух разных
        предложениях важнее, чем «учёный», дважды встреченный внутри
        одного. Подлежащие и дополнения равноправны.
        """
        sentences: dict[str, set[str]] = {}
        mentions: Counter[str] = Counter()
        order: list[str] = []
        sources: list[str] = []
        ignored = {normalize_word(USER_LEMMA), normalize_word(SELF_LEMMA)}

        def canonical_source(source: str) -> str:
            """Склеивает обрывок «Марс имеет два спутника» с полным
            предложением, чтобы одно и то же предложение не считалось
            дважды (M33: придаточное и приложение дают разные обрывки).
            """
            text = " ".join(source.split())
            for known in sources:
                if text in known or known in text:
                    return known
            sources.append(text)
            return text

        for statement in parse.statements:
            if not statement.is_fact:
                continue
            source = canonical_source(statement.source_text)
            for mention in (statement.subject, statement.object):
                if mention.node_type is not NodeType.CONCEPT:
                    continue
                lemma = normalize_word(mention.lemma)
                if len(lemma) < 2 or lemma in ignored:
                    continue
                if lemma not in sentences:
                    order.append(lemma)
                    sentences[lemma] = set()
                sentences[lemma].add(source)
                mentions[lemma] += 1
        if not order:
            return None
        theme = max(
            order,
            key=lambda key: (len(sentences[key]), mentions[key]),
        )
        return theme[:1].upper() + theme[1:]

    def _learning_response(
        self, new_facts: int, theme: str | None
    ) -> str:
        if new_facts > 0:
            text = (
                "Я прочитал этот текст. "
                f"Узнал {self._facts_phrase(new_facts)}."
            )
        else:
            text = "Я прочитал этот текст. Новых фактов не нашлось."
        if theme:
            text += f" Главная тема: {theme}."
        return text

    @staticmethod
    def _facts_phrase(count: int) -> str:
        if count % 10 == 1 and count % 100 != 11:
            return f"{count} новый факт"
        if count % 10 in {2, 3, 4} and count % 100 not in {12, 13, 14}:
            return f"{count} новых факта"
        return f"{count} новых фактов"

    def _intent_hint(self, intent: str, parse: ParseResult) -> str:
        """Базовый интент + все маркеры реплики для промпта (M30.3)."""
        note = describe_markers(parse.markers)
        return f"{intent} ({note})" if note else intent

    def _soft_mode(
        self, generated: GeneratedResponse, parse: ParseResult
    ) -> str | None:
        """Мягкий режим Верификатора для текущего ответа (M44).

        Определение не имеет отдельного интента (ответ идёт как
        «ответить_прямо»), поэтому режим определяется по вопросу.
        """
        definition_like = parse.markers.definition or is_definition_question(
            parse
        )
        # «Сон — болезнь?» — категориальный вопрос. Ответ «сон — это
        # состояние, а не болезнь» содержит развёрнутое описание, поэтому
        # проверяем его мягко, как определение (M44).
        if not definition_like and any(
            statement.is_question
            and statement.relation is RelationType.IS_A
            for statement in parse.statements
        ):
            definition_like = True
        if definition_like:
            return "definition"
        if generated.intent is Intent.TELL_STORY:
            return "tell_story"
        if generated.intent is Intent.ANSWER_WHY:
            return "answer_why"
        if generated.intent is Intent.SMALL_TALK:
            return "small_talk"
        # M48 P1.4: реплика не разобралась в факты — не блокируем живой
        # ответ LLM проверкой по пустому белому списку.
        if generated.intent is Intent.CLARIFY:
            return "small_talk"
        # «Нарколепсия?» — короткий вопрос об известном узле. Символьный
        # ответ уже точен, а LLM лишь разворачивает его, поэтому мягкая
        # проверка не даёт описанию превратиться в ложный блок (M44).
        if (
            generated.intent is Intent.ANSWER_DIRECTLY
            and parse.markers.is_question
            and len(parse.concepts()) <= 1
        ):
            return "definition"
        # «Что делает кофеин?», «Что будет, если не спит?» — открытый
        # вопрос о знакомом узле. Ответ описывает связи, а не пересказывает
        # одну тройку, поэтому проверяем его мягко, как рассказ (M44).
        if (
            parse.markers.is_question
            and parse.markers.question_word == "что"
            and any(
                mention.node_type is NodeType.CONCEPT
                for mention in parse.nodes
            )
        ):
            return "tell_story"
        return None

    def _unknown_words_for_prompt(self, parse: ParseResult) -> list[str]:
        """Слова, которых нет ни в словаре, ни в графе.

        Слова из уже разобранных фактов не считаются неизвестными: они
        только что попали в граф и присутствуют в списке фактов.
        """
        words: list[str] = []
        seen: set[str] = set()

        def add(form: str) -> None:
            form = str(form).strip()
            key = normalize_word(form)
            if not key or key in seen:
                return
            seen.add(key)
            words.append(form)

        for word in parse.unknown_words:
            add(word)

        fact_lemmas: set[str] = set()
        for statement in parse.statements:
            fact_lemmas.add(normalize_word(statement.subject.lemma))
            fact_lemmas.add(normalize_word(statement.object.lemma))

        for mention in parse.nodes:
            # Спрашивать «что значит интересное?» бессмысленно: это
            # прилагательное, а не неизвестная сущность.
            if mention.node_type is not NodeType.CONCEPT:
                continue
            lemma = normalize_word(mention.lemma)
            if lemma in fact_lemmas or lemma in {SELF_LEMMA, USER_LEMMA}:
                continue
            if (
                self.graph.find_visible_node(
                    mention.lemma, None, self.owner_id
                )
                is not None
            ):
                continue
            add(mention.form or mention.lemma)

        return words[:10]

    def _stylize(
        self,
        generated: GeneratedResponse,
        parse: ParseResult,
        memory: WorkingMemory,
        text: str,
    ) -> GeneratedResponse:
        """Подменяет шаблон живым ответом LLM, если Верификатор разрешил.

        Любой сбой (Ollama недоступна, ответ отклонён) оставляет исходный
        символический ответ — пользователь никогда не увидит непроверенный
        текст.
        """
        if not self.use_llm_stylist or self.stylist is None:
            return generated
        # BUG-012: symbolic-first приглашение к рассказу не зовёт LLM —
        # таймаут и лишний сетевой вызов не нужны, шаблон уже точен.
        if generated.intent.value in _LLM_SKIP_INTENTS:
            return generated
        if self.verifier is None:
            logger.warning(
                "LLM-стилист включён без Верификатора — ответ не подменён"
            )
            return generated

        allowed, facts = self._llm_context(parse, memory)
        stale_facts = self._stale_facts()
        unknown_words = self._unknown_words_for_prompt(parse)
        intent_hint = self._intent_hint(generated.intent.value, parse)
        language_retry_note = (
            f"Твой предыдущий ответ был на другом языке. "
            f"Ответь строго на {language_name(self.language)} языке."
        )
        stale_retry_note = (
            "Пользователь отменил этот факт и больше так не считает. "
            "Не упоминай отменённое; скажи, что больше так не считаешь."
        )

        build_messages = getattr(self.stylist, "build_messages", None)
        messages = (
            _call_optional(
                build_messages,
                user_text=text,
                facts=facts,
                intent=intent_hint,
                unknown_words=unknown_words,
                language=self.language,
            )
            if callable(build_messages)
            else None
        )
        self._trace(
            "LLM_PROMPT",
            {
                "system": messages[0]["content"] if messages else None,
                "user": text,
                "facts": facts,
                "unknown_words": unknown_words,
                "intent_hint": intent_hint,
                "language": self.language,
            },
        )

        def ask(note: str | None = None) -> str | None:
            return _call_optional(
                self.stylist.generate,
                user_text=text,
                facts=facts,
                intent=intent_hint,
                unknown_words=unknown_words,
                language=self.language,
                retry_note=note,
                intent_name=generated.intent.value,
            )

        llm_text = ask()
        self._trace(
            "LLM_MODEL",
            {
                "model": getattr(
                    self.stylist, "last_model_name", self.config.llm.model
                ),
                "intent": generated.intent.value,
            },
        )
        self._trace("LLM_RAW_OUTPUT", llm_text)
        if not llm_text:
            return generated

        focus = next(
            (
                mention.lemma
                for mention in parse.nodes
                if mention.node_type is NodeType.CONCEPT
                and mention.lemma not in {SELF_LEMMA, USER_LEMMA}
            ),
            None,
        )
        verification = self.verifier.verify(
            llm_text,
            allowed_facts=allowed,
            intent=generated.intent.value,
            focus=focus,
            mode=self._soft_mode(generated, parse),
            stale_facts=stale_facts,
        )
        self.last_llm_verification = verification
        self._trace(
            "VERIFIER_RESULT",
            {
                "allowed": verification.allowed,
                "reason": verification.reason,
                "message": verification.message,
                "violations": list(verification.violations),
            },
        )

        # M41: языковой провал — не повод сразу откатываться в Fallback.
        # M47.2: stale_reference — тоже один шанс исправиться с подсказкой.
        # Даём модели один шанс исправиться с явной подсказкой.
        if (
            not verification.allowed
            and verification.reason
            in {REASON_LANGUAGE, REASON_STALE_REFERENCE}
        ):
            retry_note = (
                language_retry_note
                if verification.reason == REASON_LANGUAGE
                else stale_retry_note
            )
            self._trace(
                "LLM_RETRY",
                {
                    "reason": verification.reason,
                    "language": self.language,
                    "message": verification.message,
                },
            )
            retry_text = ask(retry_note)
            self._trace("LLM_RETRY_OUTPUT", retry_text)
            if retry_text:
                llm_text = retry_text
                verification = self.verifier.verify(
                    llm_text,
                    allowed_facts=allowed,
                    intent=generated.intent.value,
                    focus=focus,
                    mode=self._soft_mode(generated, parse),
                    stale_facts=stale_facts,
                )
                self.last_llm_verification = verification
                self._trace(
                    "VERIFIER_RESULT",
                    {
                        "allowed": verification.allowed,
                        "reason": verification.reason,
                        "message": verification.message,
                        "violations": list(verification.violations),
                        "attempt": 2,
                    },
                )

        if not verification.allowed:
            stale_text = self._stale_fallback(verification, stale_facts)
            fallback_text = stale_text or generated.text
            self._trace(
                "LLM_REJECTED",
                {
                    "reason": verification.reason,
                    "fallback": fallback_text,
                },
            )
            logger.warning(
                "Верификатор отклонил ответ LLM (%s): %s",
                verification.reason,
                verification.message,
            )
            if stale_text is not None:
                return replace(generated, text=stale_text)
            return generated

        # M46: филлеры вырезаются только для проверки (verifier.py),
        # пользователь видит ответ LLM целиком — эмоция не пропадает.
        clean = llm_text.strip()
        if not clean:
            # Пустой ответ показывать нельзя — отвечаем шаблоном.
            return generated
        # M47.4 (ADR-047 §6): при partial показываем только уцелевшие
        # предложения и пишем, что именно вырезано.
        if verification.partial:
            self._trace(
                "VERIFIER_DROP",
                {
                    "dropped_sentences": list(verification.dropped_sentences),
                    "text": verification.text,
                    "claims": [
                        {
                            "verdict": item.verdict,
                            "sentence_index": item.sentence_index,
                            "reason": item.reason,
                        }
                        for item in verification.claims
                    ],
                },
            )
            clean = verification.text.strip()
            if not clean:
                return generated
        # M47.5 (ADR-047 §7): symbolic vs LLM по покрытию фактов.
        self._arbiter_allowed_facts = list(allowed)
        chosen = self._choose_response(
            generated.text,
            clean,
            verification,
            generated,
            parse,
            allowed=allowed,
        )
        self.last_llm_text = clean
        return replace(generated, text=chosen)

    def _choose_response(
        self,
        symbolic: str,
        llm: str,
        verification: VerificationResult,
        generated: GeneratedResponse,
        parse: ParseResult,
        allowed: list[Statement] | None = None,
        *,
        allowed_facts: list[Statement] | None = None,
    ) -> str:
        """M47.5 (ADR-047 §7): арбитр symbolic vs LLM.

        Жёсткие случаи: отказ Верификатора, пустой LLM, интенты
        ``SYMBOLIC_FIRST``, partial с меньшим покрытием. Иначе — большее
        покрытие фактов; при равенстве LLM побеждает с новой
        эмоциональной меткой, а на ничьей 0–0 в интенте без фактов
        (``ZERO_COVERAGE_LLM_INTENTS``) — как более контекстный ответ.
        Всё пишется в ``ARBITER`` через ``_trace``.
        """
        symbolic_text = (symbolic or "").strip()
        llm_text = (llm or "").strip()
        if allowed is None:
            allowed = allowed_facts
        if allowed is None:
            allowed = getattr(self, "_arbiter_allowed_facts", ())
        facts = list(allowed or ())
        coverage_symbolic = fact_coverage(symbolic_text, facts)
        coverage_llm = fact_coverage(llm_text, facts)
        intent = getattr(generated, "intent", None)
        intent_value = getattr(intent, "value", intent) or ""

        if not verification.allowed:
            winner, reason = "symbolic", "not_allowed"
        elif not llm_text:
            winner, reason = "symbolic", "empty_llm"
        elif (
            self.language != "ru"
            and detect_language(symbolic_text) not in (self.language, "unknown")
            and detect_language(llm_text) in (self.language, "unknown")
        ):
            # M49: symbolic-шаблоны пока русскоязычные; если сессия на
            # другом языке, разрешённый LLM-ответ на её языке важнее.
            winner, reason = "llm", "language"
        elif intent_value in SYMBOLIC_FIRST:
            winner, reason = "symbolic", "symbolic_first"
        elif (
            verification.partial
            and coverage_llm < coverage_symbolic
        ):
            winner, reason = "symbolic", "partial_low_coverage"
        elif coverage_llm > coverage_symbolic:
            winner, reason = "llm", "higher_coverage"
        elif coverage_llm < coverage_symbolic:
            winner, reason = "symbolic", "lower_coverage"
        elif (
            intent_value == Intent.ANSWER_WHY.value
            and coverage_symbolic == 0
            and coverage_llm == 0
        ):
            # BUG-011: сужаем guard BUG-004. Честное отрицание/незнание
            # («не знаю», «нет информации», «не отключал») и нейтральный
            # ответ без заявленной причины/эмоции не подменяем шаблоном.
            # Блокируем только выдуманную причину/эмоцию.
            why_text = (llm_text or "").casefold().replace("ё", "е")
            if _WHY_HONEST_RE.search(why_text):
                winner, reason = "llm", "why_honest_llm"
            elif _why_claims_cause_or_emotion(why_text):
                winner, reason = "symbolic", "why_no_facts"
            else:
                winner, reason = "llm", "why_no_claims"
        elif _emotion_markers(llm_text) - _emotion_markers(symbolic_text):
            winner, reason = "llm", "emotion_tiebreak"
        elif (
            not verification.partial
            and coverage_symbolic == 0
            and coverage_llm == 0
            and self._is_weak_property_ack(generated)
        ):
            # BUG-008: на ничьей 0–0 слабый ack по property-узлу
            # («Понял: ты — намеренный.») — не ответ; разрешённый
            # LLM-ответ содержательнее. Концептные ack (имя и т.п.)
            # остаются symbolic.
            winner, reason = "llm", "weak_ack_property"
        elif (
            not verification.partial
            and coverage_symbolic == 0
            and coverage_llm == 0
            and intent_value in ZERO_COVERAGE_LLM_INTENTS
        ):
            # BUG-001: в интенте без фактов на ничьей 0–0 проверять
            # нечего — контекстный ответ LLM лучше шаблона.
            winner, reason = "llm", "zero_coverage_social"
        else:
            winner, reason = "symbolic", "tie"

        self._trace(
            "ARBITER",
            {
                "winner": winner,
                "coverage_symbolic": coverage_symbolic,
                "coverage_llm": coverage_llm,
                "reason": reason,
            },
        )
        return llm_text if winner == "llm" else symbolic_text

    def _is_weak_property_ack(self, generated: GeneratedResponse) -> bool:
        """BUG-008: слабый ack, опирающийся на узел типа ``property``.

        Fail-closed: нужна явная слабая ack-конструкция AND хотя бы один
        использованный узел графа с типом ``PROPERTY``.
        """
        construction_id = getattr(generated, "construction_id", "")
        if construction_id not in WEAK_ACK_PROPERTY_CONSTRUCTIONS:
            return False
        used = getattr(generated, "used_node_ids", ()) or ()
        graph = getattr(self, "graph", None)
        if graph is None or not used:
            return False
        for node_id in used:
            node = graph.nodes.get(node_id)
            if node is not None and node.node_type is NodeType.PROPERTY:
                return True
        return False

    def _stale_facts(self) -> list[Statement]:
        """M47.2 (ADR-047 §3): отменённые пользователем рёбра.

        Передаются Верификатору как ``stale_facts``: если LLM всё же
        упоминает их, это ``stale_reference``, а не галлюцинация.
        """
        stale: list[Statement] = []
        for edge in self.graph.edges.values():
            if not edge.is_retracted:
                continue
            if self.owner_id is not None and edge.owner_id not in (
                None,
                self.owner_id,
            ):
                continue
            source = self.graph.nodes.get(edge.source_id)
            target = self.graph.nodes.get(edge.target_id)
            if source is None or target is None:
                continue
            metadata = {
                **dict(edge.metadata),
                "status": edge.status,
            }
            stale.append(
                Statement(
                    subject=Mention(
                        source.name,
                        source.name,
                        "NOUN",
                        source.node_type,
                    ),
                    relation=edge.relation_type,
                    object=Mention(
                        target.name,
                        target.name,
                        "NOUN",
                        target.node_type,
                    ),
                    label=str(
                        edge.metadata.get("label")
                        or edge.relation_type.label_ru
                    ),
                    confidence=edge.weight,
                    metadata=metadata,
                )
            )
        return stale

    @staticmethod
    def _stale_fallback(
        verification: VerificationResult,
        stale_facts: list[Statement],
    ) -> str | None:
        """Ответ-исправление, если LLM так и не перестала звать отменённый факт."""
        if verification.reason != REASON_STALE_REFERENCE:
            return None
        for violation in verification.violations:
            prefix = f"{REASON_STALE_REFERENCE}:"
            if not violation.startswith(prefix):
                continue
            parts = violation[len(prefix) :].split()
            if len(parts) < 3:
                continue
            subject, relation = parts[0], parts[1]
            obj = " ".join(parts[2:])
            if subject != USER_LEMMA:
                continue
            if relation in {
                RelationType.IS_A.value,
                RelationType.WORKS_AS.value,
                RelationType.RELATED_TO.value,
            }:
                return f"Я больше не считаю, что ты {obj}."
            if relation == RelationType.WORKS_IN.value:
                return f"Я больше не считаю, что ты работаешь в {obj}."
        if stale_facts:
            fact = stale_facts[0]
            return f"Я больше не считаю, что ты {fact.object.lemma}."
        return "Я больше не считаю это правдой."

    def _llm_context(
        self, parse: ParseResult, memory: WorkingMemory
    ) -> tuple[list[Statement], list[str]]:
        """Собирает факты для промпта и белый список Верификатора.

        В белый список попадают только утверждённые факты: новые факты
        реплики, недавние факты диалога и рёбра между активными узлами.
        BUG-012: не больше ``_LLM_CONTEXT_MAX_FACTS`` фактов; слабые
        (``metadata["weak"]``) и отменённые (retracted) исключаются всегда.
        """
        candidates: list[tuple[int, int, Statement]] = []
        seen: set[tuple[str, str, str, str]] = set()
        order = 0

        def _flag(value: object) -> bool:
            if isinstance(value, str):
                return value.strip().casefold() in {
                    "1",
                    "true",
                    "yes",
                    "weak",
                    "retracted",
                }
            return bool(value)

        def excluded(statement: Statement, edge: Edge | None) -> bool:
            metadata = statement.metadata or {}
            edge_metadata = edge.metadata if edge is not None else {}
            if bool(getattr(statement, "retraction", False)):
                return True
            for source in (metadata, edge_metadata):
                if _flag(source.get("weak")) or _flag(
                    source.get("retracted")
                ):
                    return True
                status = str(source.get("status") or "").strip().casefold()
                if status in {"retracted", "negated", "stale", "strange"}:
                    return True
            if _flag(getattr(statement, "weak", None)):
                return True
            if edge is not None:
                if _flag(getattr(edge, "weak", None)) or edge.is_retracted:
                    return True
            return False

        def rank(
            statement: Statement, edge: Edge | None, *, fresh: bool
        ) -> int:
            metadata = statement.metadata or {}
            edge_metadata = edge.metadata if edge is not None else {}
            status = str(
                metadata.get("status") or edge_metadata.get("status") or ""
            ).strip().casefold()
            score = 0
            if status == "confirmed" or _flag(
                metadata.get("confirmed") or edge_metadata.get("confirmed")
            ):
                score -= 2
            relation = statement.relation
            subject = normalize_word(statement.subject.lemma)
            obj = normalize_word(statement.object.lemma)
            if relation is RelationType.IS_A:
                score -= 2
            if (
                subject
                in {normalize_word(SELF_LEMMA), normalize_word(USER_LEMMA)}
                or obj
                in {normalize_word(SELF_LEMMA), normalize_word(USER_LEMMA)}
                or relation in {RelationType.WORKS_AS, RelationType.WORKS_IN}
                or str(statement.label or "").strip().casefold() == "имя"
            ):
                score -= 2
            if fresh:
                score -= 1
            return score

        def add(
            statement: Statement,
            *,
            edge: Edge | None = None,
            fresh: bool = False,
        ) -> None:
            nonlocal order
            if not statement.is_fact:
                return
            if excluded(statement, edge):
                return
            key = (
                normalize_word(statement.subject.lemma),
                statement.relation.value,
                normalize_word(statement.object.lemma),
                str(statement.metadata.get("count") or ""),
            )
            if key in seen:
                return
            seen.add(key)
            candidates.append(
                (rank(statement, edge, fresh=fresh), order, statement)
            )
            order += 1

        for statement in parse.statements:
            edge = statement_edge(self.graph, statement, self.owner_id)
            if statement_is_active(self.graph, statement, self.owner_id):
                add(statement, edge=edge, fresh=True)
        for statement in self.recent_facts:
            edge = statement_edge(self.graph, statement, self.owner_id)
            if statement_is_active(self.graph, statement, self.owner_id):
                add(statement, edge=edge)

        def add_edge(edge: Edge) -> None:
            source = self.graph.nodes.get(edge.source_id)
            target = self.graph.nodes.get(edge.target_id)
            if source is None or target is None:
                return
            add(
                Statement(
                    subject=Mention(
                        source.name,
                        source.name,
                        "NOUN",
                        source.node_type,
                    ),
                    relation=edge.relation_type,
                    object=Mention(
                        target.name,
                        target.name,
                        "NOUN",
                        target.node_type,
                    ),
                    label=str(
                        edge.metadata.get("label")
                        or edge.relation_type.label_ru
                    ),
                    confidence=edge.weight,
                    metadata=dict(edge.metadata),
                ),
                edge=edge,
            )

        active_ids = set(memory.node_ids())
        for edge in self.graph.edges.values():
            if (
                edge.source_id not in active_ids
                or edge.target_id not in active_ids
                or not edge.is_active
            ):
                continue
            add_edge(edge)

        # M46.3 (ADR-046, вариант A): определения нужны даже тогда, когда
        # второй конец не попал в top-K. Иначе «друг» активен, а
        # «друг — это человек» пропадает из промпта. Spreader не трогаем;
        # рёбра между активными узлами уже добавлены и дедуплицируются.
        for edge in self.graph.edges.values():
            if (
                edge.relation_type is not RelationType.IS_A
                or not edge.is_active
            ):
                continue
            if (
                edge.source_id not in active_ids
                and edge.target_id not in active_ids
            ):
                continue
            add_edge(edge)

        # M51: рёбра из события рефлексии видны в белом списке следующего
        # хода, даже если топ-K рабочей памяти не удержал оба конца.
        if self._turn_reflection_event is not None:
            for edge_id in reflection_edge_ids(
                self.graph, self._turn_reflection_event
            ):
                edge = self.graph.edges.get(edge_id)
                if edge is not None and edge.is_active:
                    add_edge(edge)

        candidates.sort(key=lambda item: (item[0], item[1]))
        statements = [
            statement
            for _, _, statement in candidates[:_LLM_CONTEXT_MAX_FACTS]
        ]

        facts = [_fact_line(statement) for statement in statements]
        if not facts:
            # Фактов нет — даём LLM хотя бы тему разговора.
            facts = [
                f"{item.name} ({item.node.node_type.value})"
                for item in memory.items
            ][:_LLM_CONTEXT_MAX_FACTS]
        return statements, facts

    def _seed_nodes(self, parse: ParseResult):
        seeds = []
        seen: set[uuid.UUID] = set()
        for mention in parse.nodes:
            node = self.graph.find_visible_node(
                mention.lemma, mention.node_type, self.owner_id
            )
            if node is not None and node.id not in seen:
                seen.add(node.id)
                seeds.append(node)
        return seeds

    # --- M51 (ADR-051): эпизод, закрытие сессии и рефлексия --------------

    def _consume_reflection_seeds(
        self,
    ) -> tuple[uuid.UUID | None, list[Node]]:
        """Забирает сиды из последнего события рефлексии (один раз)."""
        event_id = self._pending_reflection_event
        if event_id is None:
            return None, []
        self._pending_reflection_event = None
        return event_id, reflection_seed_nodes(self.graph, event_id)

    def _collect_updated_edges(
        self,
        parse: ParseResult,
        before_state: dict[uuid.UUID, tuple[float, str]],
        applied: AppliedParse,
        changes: tuple[EdgeChange, ...],
    ) -> list[tuple[uuid.UUID, float, float]]:
        """Существующие рёбра, затронутые ходом: (id, вес до, вес после)."""
        created_ids = {edge.id for edge in applied.created_edges}
        order: list[uuid.UUID] = []
        seen: set[uuid.UUID] = set()
        fallback_before: dict[uuid.UUID, float] = {}

        def note(edge_id: uuid.UUID, before: float) -> None:
            if edge_id in created_ids or edge_id in seen:
                return
            seen.add(edge_id)
            order.append(edge_id)
            fallback_before[edge_id] = float(before)

        for edge in self.graph.edges.values():
            previous = before_state.get(edge.id)
            if previous is None:
                continue
            if (edge.weight, edge.status) != previous:
                note(edge.id, previous[0])

        if applied.duplicate_edges:
            for statement in parse.statements:
                if not statement.is_fact:
                    continue
                edge = statement_edge(
                    self.graph, statement, self.owner_id
                )
                if edge is not None and edge.id in before_state:
                    note(edge.id, before_state[edge.id][0])

        for change in changes:
            edge_id = getattr(change, "edge_id", None)
            if edge_id is None:
                continue
            previous = before_state.get(edge_id)
            before_weight = (
                previous[0]
                if previous is not None
                else getattr(
                    change,
                    "before",
                    fallback_before.get(edge_id, 0.0),
                )
            )
            note(edge_id, before_weight)

        result: list[tuple[uuid.UUID, float, float]] = []
        for edge_id in order:
            edge = self.graph.edges.get(edge_id)
            if edge is None:
                edge = getattr(self.graph, "_all_edges", {}).get(edge_id)
            if edge is None:
                continue
            previous = before_state.get(edge_id)
            before_weight = (
                previous[0]
                if previous is not None
                else fallback_before.get(edge_id, edge.weight)
            )
            result.append((edge_id, float(before_weight), float(edge.weight)))
        return result

    def close_session(
        self, now: datetime | None = None
    ) -> ReflectionReport:
        """Закрывает сессию: сохраняет эпизод и запускает рефлексию."""
        if self._session_closed and self.reflection is not None:
            return self.reflection
        self.episode_journal.close(now)
        self.episode_journal.persist(self.graph)
        if self.registry is not None and self.session_meta is not None:
            try:
                closed = self.registry.close(self.session_meta.session_id)
                moment = closed.last_activity_at or closed.timestamp
                self.session_meta = self.session_meta.touched(moment)
            except Exception:  # noqa: BLE001 - рефлексия важнее реестра
                logging.getLogger(__name__).debug(
                    "session close failed", exc_info=True
                )
        report = Reflection(self.graph).run(self.episode)
        self.reflection = report
        self._session_closed = True
        # Сиды рефлексии поднимает СЛЕДУЮЩАЯ сессия (новый Dialogue ищет
        # последнее событие рефлексии при старте). В этом же Dialogue после
        # закрытия сессии они бы воскрешали остаточную активацию прошлых
        # ходов и мешали естественному затуханию (M50).
        self._trace(
            "REFLECTION",
            {
                "episode_id": report.episode_id,
                "event_id": (
                    str(report.event_id) if report.event_id else None
                ),
                "operations": dict(report.operations),
                "modified": len(report.modified),
                "created": len(report.created),
            },
        )
        return report


def _fact_line(statement: Statement) -> str:
    """Человеческая строка факта для промпта LLM."""
    subject_mention = statement.subject
    if (
        subject_mention.node_type is NodeType.USER
        or normalize_word(subject_mention.lemma) == normalize_word(USER_LEMMA)
    ):
        # М48: «я» в промпте превращалось в «я работаю преподавателем»,
        # и LLM приписывала факт пользователя Грише.
        subject = USER_LEMMA
    else:
        subject = subject_mention.form or subject_mention.lemma
    obj = statement.object.form or statement.object.lemma
    relation = statement.relation
    if relation is RelationType.IS_A:
        return f"{subject} — это {obj}"
    if relation in {
        RelationType.HAS_PROPERTY,
        RelationType.RELATED_TO,
        RelationType.CAUSES,
    }:
        return f"{subject} — {obj}"
    return f"{subject} — {relation.label_ru} — {obj}"
