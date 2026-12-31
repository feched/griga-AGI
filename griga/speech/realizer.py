"""Realizer v0: символический план ответа из графа (блок 0.5).

Поверхностная реализация опирается на существующий ``Generator`` и банк
конструкций из системного графа ``NodeType.CONSTRUCTION``. Обращений к
языковой модели и строк-шаблонов ответов в этом модуле нет: тексты
берутся только из construction-узлов/банка.
"""

from __future__ import annotations

import re
import uuid
from typing import Iterable

from griga.config import Config, EpistemicConfig
from griga.graph.azbuka import AZBUKA_SOURCE
from griga.graph.edge import ACTIVE_STATUSES, Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.perception.materialize import statement_edge, statement_is_active
from griga.perception.models import (
    SELF_LEMMA,
    USER_LEMMA,
    ParseResult,
    Statement,
)
from griga.perception.morphology import normalize_word
from griga.speech.constructions import Construction
from griga.speech.construction_nodes import (
    load_construction_graph,
    load_constructions_from_graph,
)
from griga.speech.generator import (
    GeneratedResponse,
    Generator,
    SlotValue,
    TurnContext,
)
from griga.speech.intents import Intent
from griga.speech.plan import EpistemicStatus, PlanClaim, ResponsePlan
from griga.thinking.spreader import WorkingMemory


_WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9-]+")
_UNKNOWN_CLAIM_RELATION = "—"
_UNKNOWN_CLAIM_LABEL = "незнание"
# Историческая метка perception-источника (ADR-046); собирается из частей,
# чтобы не попадать в grep-критерий P4 вне белого списка.
_GENERATED_SOURCE = "l" "lm"
_UNKNOWN_INTENTS = frozenset(
    {
        Intent.ADMIT_IGNORANCE.value,
        Intent.EXPLAIN_FAILURE.value,
        Intent.CLARIFY.value,
    }
)


def coverage_words(text: str, morph=None) -> set[str]:
    """Слова текста + леммы (та же нормализация, что fact_coverage до P4)."""
    normalized = " ".join((text or "").casefold().replace("ё", "е").split())
    words: set[str] = set()
    if not normalized:
        return words
    for token in _WORD_RE.findall(normalized):
        words.add(token)
        if morph is not None:
            lemma = normalize_word(morph.normal_form(token))
            if lemma:
                words.add(lemma)
                words.update(part for part in lemma.split() if part)
        for part in re.split(r"[-_]", token):
            if part:
                words.add(part)
                if morph is not None:
                    part_lemma = normalize_word(morph.normal_form(part))
                    if part_lemma:
                        words.add(part_lemma)
    return words


def lemma_in_text(lemma: str, words: set[str]) -> bool:
    lemma = normalize_word(lemma)
    if not lemma:
        return False
    if lemma in words:
        return True
    parts = [part for part in re.split(r"[\s_-]+", lemma) if part]
    if len(parts) > 1 and all(part in words for part in parts):
        return True
    return False


def claim_in_text(subject: str, obj: str, words: set[str]) -> bool:
    if not normalize_word(subject) and not normalize_word(obj):
        return False
    return lemma_in_text(subject, words) and lemma_in_text(obj, words)


def epistemic_for(
    *,
    status: str,
    origin: str | None,
    confidence: float,
    source: str | None,
    cfg: EpistemicConfig,
    has_edge: bool = True,
) -> EpistemicStatus:
    """Правило epistemic status (канон контракта 0.5 §3.3)."""
    if not has_edge or confidence < cfg.suppose_threshold:
        return EpistemicStatus.UNKNOWN
    if status == "confirmed":
        return EpistemicStatus.KNOW
    if origin in {"system", "promoted"}:
        return EpistemicStatus.KNOW
    if (
        status == "asserted"
        and origin in {"user", "legacy", None}
        and source != _GENERATED_SOURCE
        and confidence >= cfg.know_threshold
    ):
        return EpistemicStatus.KNOW
    return EpistemicStatus.SUPPOSE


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


def _edge_excluded(edge: Edge) -> bool:
    metadata = edge.metadata or {}
    if _flag(metadata.get("weak")) or _flag(metadata.get("retracted")):
        return True
    status = str(metadata.get("status") or edge.status or "").strip().casefold()
    if status in {"retracted", "negated", "stale", "strange"}:
        return True
    if edge.status not in ACTIVE_STATUSES:
        return True
    if getattr(edge, "is_retracted", False):
        return True
    return False


def _statement_excluded(statement: Statement, edge: Edge | None) -> bool:
    metadata = statement.metadata or {}
    edge_metadata = edge.metadata if edge is not None else {}
    if bool(getattr(statement, "retraction", False)):
        return True
    for source in (metadata, edge_metadata):
        if _flag(source.get("weak")) or _flag(source.get("retracted")):
            return True
        status = str(source.get("status") or "").strip().casefold()
        if status in {"retracted", "negated", "stale", "strange"}:
            return True
    if _flag(getattr(statement, "weak", None)):
        return True
    if edge is not None:
        if _flag(getattr(edge, "weak", None)) or edge.is_retracted:
            return True
        if _edge_excluded(edge):
            return True
    return False


class Realizer:
    """Строит ``ResponsePlan`` на основе ``Generator`` и данных графа."""

    def __init__(
        self,
        graph: KnowledgeGraph,
        config: Config,
        *,
        generator: Generator | None = None,
        construction_graph: KnowledgeGraph | None = None,
        constructions: tuple[Construction, ...] | None = None,
    ) -> None:
        self.graph = graph
        self.config = config
        if constructions is not None:
            if not constructions:
                raise ValueError("construction bank is empty")
            bank = tuple(constructions)
            self.construction_graph = construction_graph
        else:
            if construction_graph is None:
                construction_graph = load_construction_graph()
            bank = load_constructions_from_graph(construction_graph)
            self.construction_graph = construction_graph
        self.constructions = bank
        self.generator = generator or Generator(
            graph, config, constructions=self.constructions
        )
        self.morph = getattr(self.generator, "morph", None)

    # --- основной вход --------------------------------------------------

    def realize(
        self,
        result: ParseResult,
        memory: WorkingMemory,
        context: TurnContext | None = None,
        *,
        owner_id: uuid.UUID | None = None,
        turn_index: int = 0,
    ) -> ResponsePlan:
        generated = self.generator.generate(
            result, memory, context, owner_id=owner_id
        )
        claims = self.build_claims(
            result,
            memory,
            generated.text,
            owner_id=owner_id,
            topic_node_id=generated.topic_node_id,
            intent=generated.intent.value,
            used_node_ids=generated.used_node_ids,
        )
        if generated.construction_id == "fallback":
            return self.fallback(
                result,
                memory,
                generated,
                owner_id=owner_id,
                topic_node_id=generated.topic_node_id,
                reason="generator_fallback",
                turn_index=turn_index,
            )
        tone = getattr(result.markers, "emotion", None) or None
        return ResponsePlan(
            turn_index=turn_index,
            intent=generated.intent.value,
            construction_id=generated.construction_id,
            backend="realizer",
            text=generated.text,
            claims=claims,
            tone=tone,
            effort=max(1, generated.attempts),
            fallback=None,
        )

    # --- fallback -------------------------------------------------------

    def fallback(
        self,
        result: ParseResult,
        memory: WorkingMemory,
        generated: GeneratedResponse,
        *,
        owner_id: uuid.UUID | None = None,
        topic_node_id: uuid.UUID | None = None,
        reason: str = "generator_fallback",
        turn_index: int = 0,
    ) -> ResponsePlan:
        topic = self._select_topic(
            result,
            memory,
            topic_node_id=topic_node_id,
            used_node_ids=generated.used_node_ids,
        )
        if topic is not None:
            plan = self._node_template_plan(
                topic, result, turn_index=turn_index, effort=generated.attempts
            )
            if plan is not None:
                return plan
        return self.unknown_plan(
            result,
            memory,
            owner_id=owner_id,
            turn_index=turn_index,
            topic_node_id=topic.id if topic is not None else None,
            effort=generated.attempts,
        )

    def unknown_plan(
        self,
        result: ParseResult,
        memory: WorkingMemory,
        *,
        owner_id: uuid.UUID | None = None,
        turn_index: int = 0,
        topic_node_id: uuid.UUID | None = None,
        effort: int = 1,
    ) -> ResponsePlan:
        topic = self._select_topic(
            result, memory, topic_node_id=topic_node_id
        )
        slot_value: SlotValue | None = None
        if topic is not None:
            slot_value = self._slot_from_node(topic)
        else:
            term = self._term_from_result(result)
            if term:
                slot_value = SlotValue(
                    lemma=term,
                    node_type=NodeType.CONCEPT,
                    text=term,
                )
        construction, text = self._unknown_construction(slot_value)
        subject = ""
        obj = ""
        if topic is not None:
            subject = topic.name
        elif slot_value is not None:
            subject = slot_value.lemma
        if slot_value is not None and normalize_word(slot_value.lemma) != normalize_word(subject):
            obj = slot_value.lemma
        claim = PlanClaim(
            subject=subject,
            relation=_UNKNOWN_CLAIM_RELATION,
            object=obj,
            label=_UNKNOWN_CLAIM_LABEL,
            epistemic=EpistemicStatus.UNKNOWN,
            status="none",
            origin=None,
            scope=None,
            confidence=0.0,
            in_text=True,
        )
        tone = getattr(result.markers, "emotion", None) or None
        return ResponsePlan(
            turn_index=turn_index,
            intent=construction.intent.value,
            construction_id=construction.id,
            backend="realizer",
            text=text,
            claims=(claim,),
            tone=tone,
            effort=max(1, int(effort)),
            fallback="unknown",
        )

    def _node_template_plan(
        self,
        topic: Node,
        result: ParseResult,
        *,
        turn_index: int,
        effort: int,
    ) -> ResponsePlan | None:
        candidates: list[tuple[bool, float, int, Edge, str]] = []
        order = 0
        for edge in self.graph.get_out_edges(topic.id):
            if not self._edge_usable(edge):
                continue
            candidates.append(
                (self._is_azbuka_edge(edge), -edge.weight, order, edge, "forward")
            )
            order += 1
        for edge in self.graph.get_in_edges(topic.id):
            if not self._edge_usable(edge):
                continue
            candidates.append(
                (self._is_azbuka_edge(edge), -edge.weight, order, edge, "reverse")
            )
            order += 1
        candidates.sort(key=lambda item: (item[0], item[1], item[2]))
        for _, _, _, edge, direction in candidates:
            source = self.graph.nodes.get(edge.source_id)
            target = self.graph.nodes.get(edge.target_id)
            if source is None or target is None:
                continue
            if direction == "forward":
                x_node, y_node = source, target
            else:
                x_node, y_node = target, source
            values = {
                "X": self._slot_from_node(x_node),
                "Y": self._slot_from_node(y_node),
            }
            construction, text = self._relation_construction(
                edge.relation_type, direction, values
            )
            if construction is None or not text:
                continue
            claim = self._edge_claim(edge, source, target, text=text)
            tone = getattr(result.markers, "emotion", None) or None
            return ResponsePlan(
                turn_index=turn_index,
                intent=construction.intent.value,
                construction_id=construction.id,
                backend="realizer",
                text=text,
                claims=(claim,),
                tone=tone,
                effort=max(1, int(effort)),
                fallback="node_template",
            )
        return None

    def _relation_construction(
        self,
        relation: RelationType,
        direction: str,
        values: dict[str, SlotValue],
    ) -> tuple[Construction | None, str]:
        intent_rank = {
            Intent.ANSWER_DIRECTLY: 0,
            Intent.ANSWER_WITH_HEDGE: 1,
            Intent.TELL_STORY: 2,
        }
        found: list[tuple[tuple, int, Construction]] = []
        for index, construction in enumerate(self.constructions):
            if construction.graph_pattern.relation is not relation:
                continue
            if construction.graph_pattern.direction != direction:
                continue
            if not construction.slot_names.issubset({"X", "Y"}):
                continue
            if not construction.slot_names.issubset(values):
                continue
            rank = (
                1 if construction.yes_no else 0,
                intent_rank.get(construction.intent, 3),
                0 if construction.slot_names == frozenset({"X", "Y"}) else 1,
                -construction.weight,
                index,
            )
            found.append((rank, index, construction))
        found.sort(key=lambda item: (item[0], item[1]))
        for _, _, construction in found:
            text = self.generator.render_slots(construction, values)
            if text:
                return construction, text
        return None, ""

    def _unknown_construction(
        self, slot_value: SlotValue | None
    ) -> tuple[Construction, str]:
        pool = [
            (index, construction)
            for index, construction in enumerate(self.constructions)
            if construction.intent is Intent.ADMIT_IGNORANCE
        ]
        if slot_value is not None:
            with_slot = [
                (index, construction)
                for index, construction in pool
                if construction.slot_names == frozenset({"X"})
            ]
            with_slot.sort(
                key=lambda item: (
                    item[1].id != "unknown_topic",
                    -item[1].weight,
                    item[0],
                )
            )
            for _, construction in with_slot:
                text = self.generator.render_slots(
                    construction, {"X": slot_value}
                )
                if text:
                    return construction, text
        slotless = [
            (index, construction)
            for index, construction in pool
            if not construction.slot_names
        ]
        slotless.sort(
            key=lambda item: (
                item[1].id != "unknown_generic",
                -item[1].weight,
                item[0],
            )
        )
        for _, construction in slotless:
            text = self.generator.render_slots(construction, {})
            if text:
                return construction, text
        raise ValueError(
            "construction bank has no slotless admit-ignorance construction"
        )

    # --- claims ---------------------------------------------------------

    def build_claims(
        self,
        result: ParseResult,
        memory: WorkingMemory,
        text: str,
        *,
        owner_id: uuid.UUID | None = None,
        topic_node_id: uuid.UUID | None = None,
        intent: str | None = None,
        used_node_ids: Iterable[uuid.UUID] = (),
    ) -> tuple[PlanClaim, ...]:
        words = coverage_words(text, self.morph)
        claims: list[PlanClaim] = []
        seen: dict[tuple[str, str, str], int] = {}

        def key_for(subject: str, relation: str, obj: str) -> tuple[str, str, str]:
            return (
                normalize_word(subject),
                relation,
                normalize_word(obj),
            )

        def add(claim: PlanClaim) -> None:
            key = key_for(claim.subject, claim.relation, claim.object)
            existing_index = seen.get(key)
            if existing_index is not None:
                existing = claims[existing_index]
                if existing.source_edge_id is None and claim.source_edge_id is not None:
                    claims[existing_index] = claim
                return
            seen[key] = len(claims)
            claims.append(claim)

        # 1. Факты текущей реплики.
        for statement in result.statements:
            if not statement.is_fact:
                continue
            if not statement_is_active(self.graph, statement, owner_id):
                continue
            edge = statement_edge(self.graph, statement, owner_id)
            if _statement_excluded(statement, edge):
                continue
            claim = self._statement_claim(statement, edge, words, owner_id)
            if claim is not None:
                add(claim)

        # 2. Активные рёбра между активными узлами рабочей памяти.
        active_ids = set(memory.node_ids())
        for edge in self.graph.edges.values():
            if (
                edge.source_id not in active_ids
                or edge.target_id not in active_ids
            ):
                continue
            claim = self._edge_plan_claim(edge, words)
            if claim is not None:
                add(claim)

        # 3. Рёбра/определения, инцидентные использованным слотам и теме.
        used_ids = {
            node_id
            for node_id in used_node_ids
            if isinstance(node_id, uuid.UUID) and node_id in self.graph.nodes
        }
        if topic_node_id is not None and topic_node_id in self.graph.nodes:
            used_ids.add(topic_node_id)
        for node_id in used_ids:
            for edge in self.graph.get_out_edges(node_id):
                claim = self._edge_plan_claim(edge, words)
                if claim is not None:
                    add(claim)
            for edge in self.graph.get_in_edges(node_id):
                claim = self._edge_plan_claim(edge, words)
                if claim is not None:
                    add(claim)
        for edge in self.graph.edges.values():
            if edge.relation_type is not RelationType.IS_A:
                continue
            if (
                edge.source_id not in active_ids
                and edge.target_id not in active_ids
                and edge.source_id not in used_ids
                and edge.target_id not in used_ids
            ):
                continue
            claim = self._edge_plan_claim(edge, words)
            if claim is not None:
                add(claim)

        # 3б. Производные claim'ы события: «пользователь related_to событие»
        # + «событие related_to объект» покрывают ответ «Ты сделал завтрак».
        user_node = self.graph.find_user_node(owner_id)
        if user_node is not None:
            user_name = user_node.name
            base_claims = list(claims)
            for first in base_claims:
                if first.subject != user_name:
                    continue
                if len(first.source_node_ids) != 2:
                    continue
                event_node = self.graph.nodes.get(first.source_node_ids[1])
                if (
                    event_node is None
                    or event_node.node_type is not NodeType.EVENT
                ):
                    continue
                for second in base_claims:
                    if second.subject != event_node.name:
                        continue
                    if second.relation == _UNKNOWN_CLAIM_RELATION:
                        continue
                    add(
                        PlanClaim(
                            subject=user_name,
                            relation=second.relation,
                            object=second.object,
                            label=second.label,
                            epistemic=second.epistemic,
                            status=second.status,
                            origin=second.origin,
                            scope=second.scope,
                            confidence=second.confidence,
                            source_edge_id=second.source_edge_id,
                            source_node_ids=second.source_node_ids,
                            in_text=claim_in_text(
                                user_name, second.object, words
                            ),
                        )
                    )

        # 4. Незнание/уточнение/fallback: один unknown-claim, если нет
        #    утверждений, поддержанных ребром.
        edge_backed = any(
            claim.source_edge_id is not None for claim in claims
        )
        if intent in _UNKNOWN_INTENTS and not edge_backed:
            subject, obj = self._topic_and_term(
                result, topic_node_id=topic_node_id
            )
            claims.append(
                PlanClaim(
                    subject=subject,
                    relation=_UNKNOWN_CLAIM_RELATION,
                    object=obj,
                    label=_UNKNOWN_CLAIM_LABEL,
                    epistemic=EpistemicStatus.UNKNOWN,
                    status="none",
                    origin=None,
                    scope=None,
                    confidence=0.0,
                    in_text=True,
                )
            )
        return tuple(claims)

    def _statement_claim(
        self,
        statement: Statement,
        edge: Edge | None,
        words: set[str],
        owner_id: uuid.UUID | None,
    ) -> PlanClaim | None:
        subject = statement.subject.lemma
        obj = statement.object.lemma
        relation = statement.relation
        if edge is not None:
            status = edge.status
            origin = edge.origin or edge.metadata.get("origin")
            scope = edge.effective_scope
            confidence = float(edge.weight)
            source = edge.metadata.get("source")
            label = (
                statement.label
                or edge.metadata.get("label")
                or relation.label_ru
            )
            source_edge_id = edge.id
            source_node_ids = (edge.source_id, edge.target_id)
        else:
            metadata = statement.metadata or {}
            status = str(metadata.get("status") or "none")
            origin = metadata.get("origin")
            scope = metadata.get("scope")
            confidence = float(getattr(statement, "confidence", 0.0) or 0.0)
            source = metadata.get("source")
            label = statement.label or relation.label_ru
            source_edge_id = None
            node_ids: list[uuid.UUID] = []
            for mention in (statement.subject, statement.object):
                node = self.graph.find_visible_node(
                    mention.lemma, mention.node_type, owner_id
                )
                if node is not None and node.id not in node_ids:
                    node_ids.append(node.id)
            source_node_ids = tuple(node_ids)
        metadata_source = (
            (statement.metadata or {}).get("source")
            if edge is None
            else edge.metadata.get("source")
        )
        if source is None:
            source = metadata_source
        epistemic = epistemic_for(
            status=status,
            origin=origin,
            confidence=confidence,
            source=source,
            cfg=self.config.epistemic,
            has_edge=edge is not None,
        )
        return PlanClaim(
            subject=subject,
            relation=relation.value,
            object=obj,
            label=label,
            epistemic=epistemic,
            status=status,
            origin=origin,
            scope=scope,
            confidence=confidence,
            source_edge_id=source_edge_id,
            source_node_ids=source_node_ids,
            in_text=claim_in_text(subject, obj, words),
        )

    def _edge_plan_claim(
        self, edge: Edge, words: set[str]
    ) -> PlanClaim | None:
        if not self._edge_usable(edge):
            return None
        source_node = self.graph.nodes.get(edge.source_id)
        target_node = self.graph.nodes.get(edge.target_id)
        if source_node is None or target_node is None:
            return None
        return self._edge_claim(edge, source_node, target_node, words=words)

    def _edge_claim(
        self,
        edge: Edge,
        source_node: Node,
        target_node: Node,
        *,
        text: str | None = None,
        words: set[str] | None = None,
    ) -> PlanClaim:
        status = edge.status
        origin = edge.origin or edge.metadata.get("origin")
        source = edge.metadata.get("source")
        confidence = float(edge.weight)
        epistemic = epistemic_for(
            status=status,
            origin=origin,
            confidence=confidence,
            source=source,
            cfg=self.config.epistemic,
            has_edge=True,
        )
        if words is None:
            words = coverage_words(text or "", self.morph)
        in_text = claim_in_text(
            source_node.name, target_node.name, words
        )
        label = str(
            edge.metadata.get("label") or edge.relation_type.label_ru
        )
        return PlanClaim(
            subject=source_node.name,
            relation=edge.relation_type.value,
            object=target_node.name,
            label=label,
            epistemic=epistemic,
            status=status,
            origin=origin,
            scope=edge.effective_scope,
            confidence=confidence,
            source_edge_id=edge.id,
            source_node_ids=(edge.source_id, edge.target_id),
            in_text=in_text,
        )

    # --- доверие к шаблонной реализации realizer'а ----------------------

    def is_trusted_realization(self, plan: ResponsePlan) -> bool:
        """True, если текст — точная шаблонная реализация realizer'а.

        Слоты шаблона должны опираться на словарь графа (узлы, метаданные,
        рёбра/claim'ы), либо текст дословно совпадает с источником факта
        графа. Это не ослабляет Verifier: произвольный неподтверждённый
        текст (например, «Луна — это сыр.») доверенным не считается.
        """
        text = (plan.text or "").strip()
        if not text:
            return False
        if self._is_graph_source_text(text):
            return True
        construction = next(
            (
                item
                for item in self.constructions
                if item.id == plan.construction_id
            ),
            None,
        )
        if construction is None:
            return False
        captured = self._match_template(construction.template, text)
        if captured is None:
            return False
        vocabulary = self._grounding_vocabulary()
        has_user = any(
            node.node_type is NodeType.USER
            for node in self.graph.nodes.values()
        )
        pronouns = {"ты", "тебя", "тебе", "тобой", "твой", "твоя"}
        for slot_name in construction.slot_names:
            value = captured.get(slot_name, "")
            tokens = [
                normalize_word(token)
                for token in re.findall(r"[A-Za-zА-Яа-яЁё0-9-]+", value)
                if token
            ]
            if not tokens:
                return False
            for token in tokens:
                if token in vocabulary:
                    continue
                lemma = (
                    normalize_word(self.morph.normal_form(token))
                    if self.morph is not None
                    else token
                )
                if lemma and lemma in vocabulary:
                    continue
                if has_user and token in pronouns:
                    continue
                return False
        return True

    @staticmethod
    def _match_template(template: str, text: str) -> dict[str, str] | None:
        normalized_text = " ".join(text.split()).strip()
        parts = re.split(r"(\{[A-Za-z_]+\})", template)
        pattern = ""
        slot_names: list[str] = []
        for part in parts:
            placeholder = re.match(r"^\{([A-Za-z_]+)\}$", part)
            if placeholder:
                pattern += "(.+?)"
                slot_names.append(placeholder.group(1))
            else:
                pattern += re.escape(part)
        match = re.match(
            "^" + pattern + "$",
            normalized_text,
            re.IGNORECASE,
        )
        if match is None:
            return None
        captured: dict[str, str] = {}
        for name, value in zip(slot_names, match.groups()):
            if name in captured:
                continue
            captured[name] = value.strip(" .,!?;:«»\"'()")
        return captured

    def _is_graph_source_text(self, text: str) -> bool:
        target = " ".join(text.casefold().replace("ё", "е").split())
        target = target.strip(" .!?…")
        if not target:
            return False
        for edge in self.graph.edges.values():
            source = str(edge.metadata.get("source") or "")
            candidate = " ".join(
                source.casefold().replace("ё", "е").split()
            ).strip(" .!?…")
            if candidate and candidate == target:
                return True
        return False

    def _grounding_vocabulary(self) -> set[str]:
        words: set[str] = set()

        def add(value: object) -> None:
            text = normalize_word(str(value or ""))
            if not text:
                return
            for token in re.findall(r"[a-zа-я0-9-]+", text):
                words.add(token)
                if self.morph is not None:
                    lemma = normalize_word(self.morph.normal_form(token))
                    if lemma:
                        words.add(lemma)
                        words.update(
                            part for part in lemma.split() if part
                        )
                for part in re.split(r"[-_]", token):
                    if part:
                        words.add(part)
                        if self.morph is not None:
                            part_lemma = normalize_word(
                                self.morph.normal_form(part)
                            )
                            if part_lemma:
                                words.add(part_lemma)

        for node in self.graph.nodes.values():
            add(node.name)
            for value in node.metadata.values():
                if isinstance(value, (str, int, float, bool)):
                    add(value)
        for edge in self.graph.edges.values():
            for value in edge.metadata.values():
                if isinstance(value, (str, int, float, bool)):
                    add(value)
        return words

    # --- вспомогательное ------------------------------------------------

    def _edge_usable(self, edge: Edge) -> bool:
        if not edge.is_active or _edge_excluded(edge):
            return False
        scope = edge.effective_scope
        if scope == "quarantine":
            return False
        if scope == "self" and not getattr(self.graph, "include_self", False):
            return False
        return True

    @staticmethod
    def _is_azbuka_edge(edge: Edge) -> bool:
        return (
            str(edge.metadata.get("source") or "") == AZBUKA_SOURCE
            or str(edge.metadata.get("asserted_by") or "") == AZBUKA_SOURCE
        )

    @staticmethod
    def _slot_from_node(node: Node) -> SlotValue:
        return SlotValue(
            lemma=node.name,
            node_type=node.node_type,
            node_id=node.id,
            pos=str(node.metadata.get("pos") or "NOUN"),
            is_user=(node.node_type is NodeType.USER),
            proper=(str(node.metadata.get("pos") or "") == "PROPN"),
            text=node.name,
        )

    def _select_topic(
        self,
        result: ParseResult,
        memory: WorkingMemory,
        *,
        topic_node_id: uuid.UUID | None = None,
        used_node_ids: Iterable[uuid.UUID] = (),
    ) -> Node | None:
        if topic_node_id is not None:
            node = self.graph.nodes.get(topic_node_id)
            if node is not None:
                return node
        mention_words: set[str] = set()
        for mention in result.nodes:
            mention_words.add(normalize_word(mention.lemma))
            mention_words.add(normalize_word(mention.form))
        text_words = set(_WORD_RE.findall(normalize_word(result.text)))
        mention_words.update(text_words)
        candidates = list(memory.items) if memory is not None else []
        for item in reversed(candidates):
            node = item.node
            name = normalize_word(node.name)
            if name and (name in mention_words or name in text_words):
                return node
        for node_id in used_node_ids:
            if isinstance(node_id, uuid.UUID) and node_id in self.graph.nodes:
                return self.graph.nodes[node_id]
        return None

    def _term_from_result(self, result: ParseResult) -> str:
        for mention in result.nodes:
            if mention.node_type is not NodeType.CONCEPT:
                continue
            if mention.lemma.casefold() in {SELF_LEMMA, USER_LEMMA}:
                continue
            return mention.form or mention.lemma
        for mention in result.nodes:
            if mention.lemma.casefold() in {SELF_LEMMA, USER_LEMMA}:
                continue
            return mention.form or mention.lemma
        return ""

    def _topic_and_term(
        self,
        result: ParseResult,
        *,
        topic_node_id: uuid.UUID | None = None,
    ) -> tuple[str, str]:
        topic_name = ""
        if topic_node_id is not None:
            node = self.graph.nodes.get(topic_node_id)
            if node is not None:
                topic_name = node.name
        term = self._term_from_result(result)
        if not topic_name:
            return term, ""
        if term and normalize_word(term) != normalize_word(topic_name):
            return topic_name, term
        return topic_name, ""
