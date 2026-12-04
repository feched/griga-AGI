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

import re
import uuid
from dataclasses import dataclass, field, replace

from griga.config import Config, load_config
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.learning import EdgeChange, Forgetting, HebbLearner
from griga.perception import AppliedParse, PerceptionParser, apply_parse
from griga.perception.models import (
    SELF_LEMMA,
    SELF_NAME,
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
from griga.speech.intents import Intent
from griga.thinking.spreader import Spreader, WorkingMemory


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

    @property
    def conflicts(self) -> int:
        return self.applied.conflicting_edges


class Dialogue:
    """Состояние одного диалога поверх общего графа."""

    def __init__(
        self,
        graph: KnowledgeGraph,
        config: Config | None = None,
        *,
        owner_id: uuid.UUID | None = None,
        parser: PerceptionParser | None = None,
        generator: Generator | None = None,
        learning: bool = True,
        safety: SafetyShell | None = None,
    ) -> None:
        self.graph = graph
        self.config = config or load_config()
        self.owner_id = owner_id
        self._ensure_self_node()
        self.parser = parser or PerceptionParser(self.config)
        self.generator = generator or Generator(self.graph, self.config)
        self.spreader = Spreader(self.graph, self.config)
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
        self.history: list[tuple[str, str]] = []
        self.learning_log: list[EdgeChange] = []
        # Контекст для «о чём мы говорили?» (M16).
        self.recent_events: list[EventInfo] = []
        self.recent_facts: list[Statement] = []
        # Последний объект прошлого хода для «Нет, это …» (M22).
        self._last_object_id: uuid.UUID | None = None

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
            )
        )
        self._seed_self_model(node)
        return node

    def _seed_self_model(self, self_node: Node) -> None:
        """Базовые факты о себе: кто я и что умею (M21).

        Сид идемпотентен: повторный ``Dialogue`` на том же графе не
        создаёт дублей. Целевые узлы — глобальные, без владельца.
        """
        seed = (
            ("сущность", NodeType.CONCEPT, RelationType.IS_A, "NOUN"),
            (
                "разговорчивый",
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
                        metadata={"pos": pos, "seed": "self_model"},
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
                        },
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

    def turn(self, text: str) -> TurnResult:
        parse = self.parser.parse(text)
        parse = self._resolve_correction_coreference(parse)
        applied = apply_parse(
            parse, self.graph, owner_id=self.owner_id
        )
        self._remember_last_object(parse)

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

        memory = self.spreader.activate(
            self._seed_nodes(parse),
            top_k=self.config.memory.top_k,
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
        )
        self.recent_facts = self.recent_facts[-6:]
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
                recent_events=tuple(self.recent_events),
                recent_facts=tuple(self.recent_facts),
            ),
            owner_id=self.owner_id,
        )

        learned: tuple[EdgeChange, ...] = ()
        forgotten: tuple[EdgeChange, ...] = ()
        if self.learning_enabled:
            learned = self.hebb.reinforce(memory)
            result = self.forgetting.tick(self.turn_index + 1)
            forgotten = result.changes
            self.learning_log.extend(learned)
            self.learning_log.extend(forgotten)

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

        self.history.append((text, generated.text))
        self.last_response = generated.text
        self.turn_index += 1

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
        )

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
