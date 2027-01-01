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

import logging
import re
import uuid
from collections import Counter
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from functools import lru_cache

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
from griga.speech.plan import PlanClaim, ResponsePlan
from griga.speech.realizer import Realizer, claim_in_text, coverage_words
from griga.speech.intents import (
    Intent,
    is_meta_discussion_text,
    is_restore_request,
)
from griga.speech.language import (
    DEFAULT_LANGUAGE,
    coerce_language,
)
from griga.speech.verifier import (
    VerificationResult,
    Verifier,
)
from griga.thinking.spreader import Spreader, WorkingMemory
from griga.tracing import explain as trace_explain
from griga.tracing.builder import AnswerTrace, AnswerTraceBuilder
from griga.tracing.service import (
    AnswerTraceWriter,
    latest_answer_trace_node,
    list_answer_traces,
    load_answer_trace,
    purge_answer_traces,
)
from griga.reflection.background import BackgroundTrigger
from griga.reflection.dream import DreamReplay
from griga.reflection.gestalt import (
    apply_reflection_report_to_gestalts,
    apply_trace_to_gestalts,
    list_gestalts,
    load_gestalt,
)
from griga.reflection.models import (
    AggregateDelta,
    BackgroundReport,
    DreamReport,
    Gestalt,
    MomentReport,
    build_aggregate_delta,
)
from griga.reflection.moment import MomentReflection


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


@lru_cache(maxsize=1)
def _coverage_morphology() -> Morphology:
    """Общий лемматизатор для _emotion_markers (ленивый, один на процесс)."""
    return Morphology()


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
    # Блок 0.5: план ответа realizer'а (None в legacy/ingest/restore).
    plan: ResponsePlan | None = None
    # Блок 0.6: семантическая трассировка ответа (None в legacy/ingest).
    answer_trace: AnswerTrace | None = None

    @property
    def conflicts(self) -> int:
        return self.applied.conflicting_edges


@dataclass(frozen=True)
class TurnSnapshot:
    """M50.3: снимок хода для «все те же».

    Хранит активные узлы top-k, полное состояние остаточной активации,
    символический и финальный (после realizer'а/Верификатора) ответы.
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
    # Блок 0.5: план ответа realizer'а (None в legacy/ingest/restore).
    plan: ResponsePlan | None = None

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
        verifier: Verifier | None = None,
        trace: bool = False,
        trace_logger: TraceLogger | None = None,
        deep_parser: DeepParser | None = None,
        language: str = DEFAULT_LANGUAGE,
        session_meta: SessionMeta | None = None,
        registry: object | None = None,
        resume_episode: SessionEpisode | None = None,
        generator_backend: str | None = None,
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
        requested_backend = (
            generator_backend
            if generator_backend is not None
            else self.config.generator.backend
        )
        self.generator_backend = str(requested_backend).strip().lower()
        if self.generator_backend != "realizer":
            raise ValueError(
                "generator backend must be 'realizer' "
                f"(got {generator_backend!r})"
            )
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
        # Верификатор читает именно это значение.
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

        # Блок 0.5: Верификатор и realizer создаются всегда.
        self.verifier = verifier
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
        self.realizer = Realizer(
            self.graph, self.config, generator=self.generator
        )

        # Блок 0.6: семантическая трассировка ответа (answer_trace).
        self.answer_trace_builder = AnswerTraceBuilder()
        self.answer_trace_writer = AnswerTraceWriter(self.graph, self.config)
        self.answer_traces: list[AnswerTrace] = []
        self.last_answer_trace: AnswerTrace | None = None
        self._last_verification: VerificationResult | None = None

        # Блок 0.7: рефлексия v1 (гештальты, фон, сон-реплей, агрегаты).
        self.moment_reflection = MomentReflection(self.graph, self.config)
        self.moment_reports: list[MomentReport] = []
        self.dream_reports: list[DreamReport] = []
        self._closed_gestalts: dict[str, Gestalt] = {}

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
        plan: ResponsePlan | None = None,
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
            plan=plan,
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
        self._turn_reflection_event = None
        self._trace("USER_INPUT", text)
        if trace_explain.is_explain_answer_request(text):
            return self._explain_turn(text)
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
        plan: ResponsePlan | None = None
        answer_trace: AnswerTrace | None = None
        if restore_snapshot is None:
            generated, plan = self._realize(generated, parse, memory, text)
            answer_trace = self._record_answer_trace(plan, memory)
            if answer_trace is not None:
                self._moment_reflection(answer_trace)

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
            plan=plan,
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
            plan=plan,
            answer_trace=answer_trace,
        )

    def _record_answer_trace(
        self,
        plan: ResponsePlan | None,
        memory: WorkingMemory | None = None,
    ) -> AnswerTrace | None:
        """Строит и записывает трассу ответа (блок 0.6)."""
        if plan is None or not self.config.tracing.enabled:
            return None
        verification = self._last_verification
        if not self.answer_trace_builder.should_trace(plan, verification):
            return None
        trace = self.answer_trace_builder.build(
            plan,
            verification,
            owner_id=self.owner_id,
            session_id=self.session_id,
            turn_id=plan.turn_index,
            activation=self.activation_state,
        )
        self.answer_traces.append(trace)
        self.last_answer_trace = trace
        self._trace("ANSWER_TRACE", trace.to_log_payload())
        if self.owner_id is not None:
            self.answer_trace_writer.write(trace)
        return trace

    def _moment_reflection(self, trace: AnswerTrace) -> None:
        if self.owner_id is None or not self.config.reflection.enabled:
            return
        try:
            report = self.moment_reflection.observe(
                trace,
                owner_id=self.owner_id,
                session_id=self.session_id,
                turn_id=trace.turn_id,
            )
        except Exception:  # noqa: BLE001 - фаза A не должна ронять ход
            logging.getLogger(__name__).debug(
                "moment reflection failed", exc_info=True
            )
            return
        self.moment_reports.append(report)
        self._remember_closed_gestalts(report)
        self._trace(
            "REFLECTION_MOMENT",
            {
                "opened": len(report.opened),
                "updated": len(report.updated),
                "closed": len(report.closed),
                "capped": int(report.capped),
                "skipped": bool(report.skipped),
                "reason": report.reason,
            },
        )
        self._trace_gestalt_capped(report)

    def _trace_gestalt_capped(self, report: MomentReport) -> None:
        if report.capped <= 0:
            return
        self._trace(
            "GESTALT_CAPPED",
            {
                "action": "cap",
                "capped": int(report.capped),
                "reason": "max_open_gestalts",
            },
        )

    def _remember_closed_gestalts(self, report: MomentReport) -> None:
        if not report.closed or self.owner_id is None:
            return
        wanted = set(report.closed)
        for node in list_gestalts(self.graph, owner_id=self.owner_id):
            metadata = node.metadata or {}
            gid = str(metadata.get("gestalt_id") or "")
            if gid in wanted or node.name in wanted:
                try:
                    self._closed_gestalts[gid or node.name] = load_gestalt(
                        node
                    )
                except ValueError:
                    continue

    def _remember_dream_closed(self, report: DreamReport | None) -> None:
        if report is None or report.event_id is None or self.owner_id is None:
            return
        try:
            event_id = uuid.UUID(str(report.event_id))
        except (ValueError, TypeError):
            return
        node = self.graph.nodes.get(event_id)
        if node is None:
            return
        metadata = node.metadata or {}
        wanted = {
            str(item)
            for item in (metadata.get("closed_gestalt_ids") or [])
        }
        if not wanted:
            return
        for gestalt_node in list_gestalts(
            self.graph, owner_id=self.owner_id
        ):
            gid = str((gestalt_node.metadata or {}).get("gestalt_id") or "")
            if gid in wanted:
                try:
                    self._closed_gestalts[gid] = load_gestalt(gestalt_node)
                except ValueError:
                    continue

    def _post_session_reflection(
        self, report: ReflectionReport
    ) -> None:
        now = self.moment_reflection.clock.now()
        traces = list_answer_traces(
            self.graph, owner_id=self.owner_id, session_id=self.session_id
        )
        for node in traces:
            trace = load_answer_trace(node)
            moment_report = apply_trace_to_gestalts(
                self.graph,
                trace,
                owner_id=self.owner_id,
                session_id=self.session_id,
                turn_id=trace.turn_id,
                now=now,
                config=self.config,
            )
            if not moment_report.skipped:
                self.moment_reports.append(moment_report)
                self._remember_closed_gestalts(moment_report)
                self._trace_gestalt_capped(moment_report)
        reflection_report = apply_reflection_report_to_gestalts(
            self.graph,
            report,
            owner_id=self.owner_id,
            session_id=self.session_id,
            now=now,
            config=self.config,
        )
        if not reflection_report.skipped:
            self.moment_reports.append(reflection_report)
            self._remember_closed_gestalts(reflection_report)
            self._trace_gestalt_capped(reflection_report)
        excluded = {
            change.edge_id for change in (*report.modified, *report.created)
        }
        dream_report = DreamReplay(
            self.graph, self.config, clock=self.moment_reflection.clock
        ).run(
            owner_id=self.owner_id,
            session_id=self.session_id,
            reason="close_session",
            exclude_edge_ids=excluded,
            now=now,
        )
        if dream_report is not None:
            self.dream_reports.append(dream_report)
            self._remember_dream_closed(dream_report)
            self._trace(
                "DREAM_REPLAY",
                {
                    "traces": dream_report.traces,
                    "claims_reviewed": dream_report.claims_reviewed,
                    "gestalts_opened": dream_report.gestalts_opened,
                    "gestalts_closed": dream_report.gestalts_closed,
                    "edges_reinforced": dream_report.edges_reinforced,
                    "edges_softened": dream_report.edges_softened,
                    "skipped_excluded": dream_report.skipped_excluded,
                    "reason": dream_report.reason,
                },
            )

    def sleep_replay(
        self, *, now: datetime | None = None
    ) -> DreamReport | None:
        """Явный запуск сон-реплея по текущим answer_trace (не из turn)."""
        if self.owner_id is None or not self.config.reflection.enabled:
            return None
        report = DreamReplay(
            self.graph, self.config, clock=self.moment_reflection.clock
        ).run(
            owner_id=self.owner_id,
            session_id=self.session_id,
            reason="explicit",
            now=now,
        )
        if report is not None:
            self.dream_reports.append(report)
            self._remember_dream_closed(report)
            self._trace(
                "DREAM_REPLAY",
                {
                    "traces": report.traces,
                    "claims_reviewed": report.claims_reviewed,
                    "gestalts_opened": report.gestalts_opened,
                    "gestalts_closed": report.gestalts_closed,
                    "edges_reinforced": report.edges_reinforced,
                    "edges_softened": report.edges_softened,
                    "skipped_excluded": report.skipped_excluded,
                    "reason": report.reason,
                },
            )
        return report

    def maybe_background_reflection(
        self, *, now: datetime | None = None
    ) -> BackgroundReport:
        """Явная проверка фона (is_idle); без цикла/потоков/таймеров."""
        trigger = BackgroundTrigger(
            self.graph, self.config, clock=self.moment_reflection.clock
        )
        report = trigger.check(
            session_meta=self.session_meta,
            registry=self.registry,
            owner_id=self.owner_id,
            now=now,
        )
        self._trace(
            "BACKGROUND_REFLECTION",
            {
                "checked_sessions": report.checked_sessions,
                "idle_sessions": len(report.idle_sessions),
                "replayed_sessions": len(report.replayed_sessions),
                "skipped": bool(report.skipped),
                "reasons": list(report.reasons)[:16],
            },
        )
        return report

    def reflection_aggregate_delta(
        self, *, now: datetime | None = None
    ) -> AggregateDelta | None:
        """Чистый расчёт анонимных счётчиков сессии для публикации."""
        if self.owner_id is None or not self.config.reflection.enabled:
            return None
        return build_aggregate_delta(
            turns=self.turn_index,
            traces=list(self.answer_traces),
            moment_reports=list(self.moment_reports),
            dream_reports=list(self.dream_reports),
            closed_gestalts=list(self._closed_gestalts.values()),
        )

    def explain_last_answer(self, turn_id: int | None = None) -> str:
        """Читаемое объяснение последнего (или указанного turn_id) ответа."""
        trace: AnswerTrace | None = None
        if turn_id is not None:
            for item in reversed(self.answer_traces):
                if item.turn_id == turn_id:
                    trace = item
                    break
        else:
            trace = self.last_answer_trace
        if trace is None:
            try:
                node = latest_answer_trace_node(
                    self.graph, owner_id=self.owner_id, session_id=None
                )
                if node is not None:
                    trace = load_answer_trace(node)
            except Exception:  # noqa: BLE001 - объяснение не должно падать
                trace = None
        if trace is None:
            return trace_explain.format_no_trace()
        return trace_explain.format_answer_explanation(self.graph, trace)

    def _explain_turn(self, text: str) -> TurnResult:
        """Ответ на «Почему ты так сказал?» без записи в граф."""
        explanation = self.explain_last_answer()
        parse = ParseResult(text=text)
        applied = AppliedParse()
        memory = self.spreader.last_memory or WorkingMemory(
            items=(),
            threshold=self.config.activation.threshold,
            top_k=self.config.memory.top_k,
        )
        self._record_snapshot(
            text=text,
            memory=memory,
            activation=self.activation_state,
            symbolic_response=explanation,
            final_response=explanation,
            intent=trace_explain.EXPLAIN_INTENT,
            construction_id=trace_explain.EXPLAIN_CONSTRUCTION_ID,
        )
        self.history.append((text, explanation))
        self.last_response = explanation
        self.turn_index += 1
        self._trace("FINAL_RESPONSE", explanation)
        return TurnResult(
            user_text=text,
            response=explanation,
            parse=parse,
            applied=applied,
            memory=memory,
            intent=trace_explain.EXPLAIN_INTENT,
            construction_id=trace_explain.EXPLAIN_CONSTRUCTION_ID,
            mode="chat",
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

    def _realize(
        self,
        generated: GeneratedResponse,
        parse: ParseResult,
        memory: WorkingMemory,
        text: str,
    ) -> tuple[GeneratedResponse, ResponsePlan]:
        """Realizer v0 → Verifier (строгий) → partial_drop/fallback → план."""
        self._last_verification = None
        context = TurnContext(
            last_response=self.last_response,
            turn_index=self.turn_index,
            recent_responses=tuple(
                response for _, response in self.history[-5:]
            ),
            last_error=self.last_error,
            last_unknown_words=self.last_unknown_words,
            recent_events=tuple(self.recent_events),
            recent_facts=tuple(self.recent_facts),
        )
        plan = self.realizer.realize(
            parse,
            memory,
            context,
            owner_id=self.owner_id,
            turn_index=self.turn_index,
        )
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
            plan.text,
            allowed_facts=plan.allowed_statements(),
            intent=plan.intent,
            focus=focus,
            mode=None,
        )
        self._trace(
            "VERIFIER_RESULT",
            {
                "allowed": verification.allowed,
                "reason": verification.reason,
                "message": verification.message,
                "violations": list(verification.violations),
            },
        )
        partial_applied = False
        trusted = self.realizer.is_trusted_realization(plan)
        if verification.allowed and verification.partial:
            if not trusted and not self._template_only_drop(verification):
                plan = self._apply_partial_drop(plan, verification)
                partial_applied = True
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
        rejected = (
            not verification.allowed
            or (verification.partial and not verification.text.strip())
        )
        if rejected and trusted:
            final_plan = plan.with_text(plan.text)
            self._last_verification = verification
        elif rejected:
            fallback_plan = self.realizer.fallback(
                parse,
                memory,
                generated,
                owner_id=self.owner_id,
                topic_node_id=generated.topic_node_id,
                reason="verifier_reject",
                turn_index=self.turn_index,
            )
            fv = self.verifier.verify(
                fallback_plan.text,
                allowed_facts=fallback_plan.allowed_statements(),
                intent=fallback_plan.intent,
                focus=focus,
                mode=None,
            )
            if not fv.allowed or (fv.partial and not fv.text.strip()):
                # Последний рубеж: текст «не знаю» из банка (не константа).
                fallback_plan = self.realizer.unknown_plan(
                    parse,
                    memory,
                    owner_id=self.owner_id,
                    turn_index=self.turn_index,
                    topic_node_id=generated.topic_node_id,
                    effort=generated.attempts,
                )
            final_plan = fallback_plan
            self._last_verification = fv
            self._trace(
                "REALIZER_FALLBACK",
                {
                    "reason": "verifier_reject",
                    "has_topic": generated.topic_node_id is not None,
                    "construction_id": final_plan.construction_id,
                    "epistemic_counts": final_plan.epistemic_counts,
                    "allowed": fv.allowed,
                    "verifier_reason": fv.reason,
                },
            )
        else:
            out_text = verification.text if partial_applied else plan.text
            final_plan = plan.with_text(out_text)
            self._last_verification = verification
        if final_plan.fallback is not None:
            self._trace(
                "REALIZER_FALLBACK",
                {
                    "reason": final_plan.fallback,
                    "has_topic": generated.topic_node_id is not None,
                    "construction_id": final_plan.construction_id,
                    "epistemic_counts": final_plan.epistemic_counts,
                },
            )
        self._trace(
            "RESPONSE_PLAN",
            final_plan.to_log_payload(
                include_text=self.config.logging.include_text
            ),
        )
        return replace(generated, text=final_plan.text), final_plan

    def _template_only_drop(self, verification: VerificationResult) -> bool:
        """True, если Verifier вырезал только literal-фразы шаблонов банка.

        Строгий режим разбирает оценочную фразу шаблона («Звучит как
        насыщенный день.») как claim, хотя это не знание графа, а готовая
        лексика construction-узла. Такие предложения не вырезаем: иначе
        текст регрессии 25 расходится с baseline, а Verifier не меняется.
        """
        dropped = [
            sentence.strip()
            for sentence in verification.dropped_sentences
            if str(sentence).strip()
        ]
        if not dropped:
            return False
        constructions = getattr(self.realizer, "constructions", ()) or ()
        for sentence in dropped:
            if not any(
                sentence in construction.template
                for construction in constructions
            ):
                return False
        return True

    def _apply_partial_drop(
        self, plan: ResponsePlan, verification: VerificationResult
    ) -> ResponsePlan:
        """Помечает claims, вырезанные Verifier'ом при partial_drop."""
        morph = getattr(self.realizer.generator, "morph", None)
        words = coverage_words(verification.text, morph)
        updated: list[PlanClaim] = []
        for claim in plan.claims:
            if claim.relation == "—":
                updated.append(
                    replace(claim, in_text=bool(verification.text.strip()))
                )
                continue
            now_in_text = claim_in_text(claim.subject, claim.object, words)
            dropped = claim.dropped_by_verifier or (
                claim.in_text and not now_in_text
            )
            updated.append(
                replace(
                    claim,
                    in_text=now_in_text,
                    dropped_by_verifier=dropped,
                )
            )
        return plan.with_claims(updated)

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
        # Блок 0.7: сверка гештальтов/сон-реплей по answer_trace ДО purge 0.6.
        if self.owner_id is not None and self.config.reflection.enabled:
            try:
                self._post_session_reflection(report)
            except Exception:  # noqa: BLE001 - 0.7 не должен ломать M51/purge
                logging.getLogger(__name__).debug(
                    "post-session reflection failed", exc_info=True
                )
        if self.config.tracing.enabled and self.owner_id is not None:
            try:
                purge_answer_traces(
                    self.graph,
                    owner_id=self.owner_id,
                    session_id=self.session_id,
                )
            except Exception:  # noqa: BLE001 - purge не должен ронять закрытие
                logging.getLogger(__name__).debug(
                    "answer_trace purge failed", exc_info=True
                )
        self.answer_traces.clear()
        self.last_answer_trace = None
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
