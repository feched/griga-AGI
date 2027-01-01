"""Запись результата Perception в граф (ADR-002 → ADR-001).

В долговременный граф попадают только факты: ``statement.is_fact`` (не
вопросы, не отрицания, не «наверное»). Узлы создаются для концов фактов,
чтобы вопросы и болтовня не засоряли граф.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from griga.graph.azbuka import azbuka_ancestors, azbuka_incompatibilities
from griga.graph.edge import (
    ORIGIN_LEGACY,
    ORIGIN_USER,
    SCOPE_GLOBAL,
    SCOPE_QUARANTINE,
    SCOPE_SESSION,
    SCOPE_USER,
    STATUS_CONFIRMED,
    STATUS_STRANGE,
    Edge,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType, label_matches
from griga.perception.models import (
    USER_LEMMA,
    Mention,
    ParseResult,
    Polarity,
    Statement,
)
from griga.perception.morphology import normalize_word
from griga.validation import GraphValidator


# Категории свойств для умной коррекции (DEBT-216). В v0.1 это
# небольшой офлайн-словарь: «Нет, яблоко зелёное» гасит только цвет,
# а форму («круглое») не трогает.
_PROPERTY_CATEGORIES: dict[str, frozenset[str]] = {
    "цвет": frozenset(
        {
            "красный", "зеленый", "синий", "голубой", "желтый",
            "белый", "черный", "серый", "коричневый", "оранжевый",
            "фиолетовый", "розовый", "бирюзовый", "золотой",
            "серебряный", "бежевый", "бордовый",
        }
    ),
    "форма": frozenset(
        {
            "круглый", "квадратный", "овальный", "прямоугольный",
            "треугольный", "кубический", "шарообразный",
        }
    ),
    "размер": frozenset(
        {
            "большой", "маленький", "огромный", "крошечный",
            "высокий", "низкий", "длинный", "короткий",
            "широкий", "узкий", "глубокий", "мелкий",
        }
    ),
    "вкус": frozenset(
        {
            "сладкий", "кислый", "горький", "соленый", "острый",
            "пресный", "сочный", "терпкий",
        }
    ),
    "температура": frozenset(
        {"горячий", "холодный", "теплый", "прохладный", "ледяной"}
    ),
    "материал": frozenset(
        {
            "деревянный", "металлический", "пластиковый",
            "стеклянный", "бумажный", "каменный", "железный",
        }
    ),
    "текстура": frozenset(
        {"мягкий", "твердый", "гладкий", "шершавый", "пушистый"}
    ),
}


def _property_category(lemma: str) -> str | None:
    word = normalize_word(lemma)
    for category, words in _PROPERTY_CATEGORIES.items():
        if word in words:
            return category
    return None


def _correction_targets(
    statement: Statement,
    candidates: list[Edge],
    graph: KnowledgeGraph,
) -> list[Edge]:
    """Какие рёбра гасить при коррекции «Нет, X Y» (DEBT-216).

    Если у нового значения есть категория (цвет, форма, …), гасим
    только свойства той же категории. Если категории нет — самое
    свежее ребро: пользователь обычно исправляет последнюю ошибку.
    """
    if statement.relation is not RelationType.HAS_PROPERTY:
        return candidates
    if not candidates:
        return candidates

    category = _property_category(statement.object.lemma)
    if category is not None:
        same_category = [
            edge
            for edge in candidates
            if (target := graph.nodes.get(edge.target_id)) is not None
            and _property_category(target.name) == category
        ]
        if same_category:
            return same_category

    return candidates[-1:]


@dataclass(frozen=True)
class AppliedParse:
    """Что реально добавилось в граф после одной реплики."""

    created_nodes: tuple[Node, ...] = ()
    created_edges: tuple[Edge, ...] = ()
    skipped_statements: int = 0
    duplicate_edges: int = 0
    conflicting_edges: int = 0
    negated_edges: tuple[Edge, ...] = ()
    retracted_edges: tuple[Edge, ...] = ()

    @property
    def node_count(self) -> int:
        return len(self.created_nodes)

    @property
    def edge_count(self) -> int:
        return len(self.created_edges)


def _ensure_node(
    graph: KnowledgeGraph,
    mention: Mention,
    owner_id: uuid.UUID | None,
    confidence: float,
    *,
    source: str | None = None,
    session_id: str | None = None,
    scope: str | None = None,
    origin: str | None = None,
) -> tuple[Node | None, bool]:
    description = mention.features.get("description")
    if mention.node_type is NodeType.USER:
        # «Я» — это центр личного подграфа, а не отдельный концепт
        # «пользователь» (M14). Имя USER-узла может быть составным.
        existing = graph.find_user_node(owner_id)
    else:
        existing = graph.find_node(mention.lemma, mention.node_type, owner_id)
    if existing is not None:
        changed = False
        if description and not existing.metadata.get("description"):
            existing.metadata["description"] = description
            changed = True
        # Новое время/дата события обновляют метаданные (M16, M19).
        for key in (
            "time",
            "date",
            "date_label",
            "action",
            "action_form",
            "preposition",
            "phrase",
        ):
            value = mention.features.get(key)
            if value and existing.metadata.get(key) != str(value):
                existing.metadata[key] = str(value)
                changed = True
        if changed:
            graph.storage.save_node(existing)
        return existing, False

    metadata = {"pos": mention.pos, "form": mention.form}
    if description:
        metadata["description"] = description
    if source:
        metadata["source"] = source
    # Время и дата события хранятся в метаданных узла (M16, M19).
    for key in (
        "time",
        "date",
        "date_label",
        "action",
        "action_form",
        "preposition",
        "phrase",
    ):
        value = mention.features.get(key)
        if value:
            metadata[key] = str(value)

    # Блок 0.4: новый узел никогда не получает NULL scope/origin.
    resolved_scope = scope or (
        str(metadata.get("scope")) if metadata.get("scope") else None
    )
    resolved_origin = origin or (
        str(metadata.get("origin")) if metadata.get("origin") else None
    )
    if not resolved_scope:
        resolved_scope = (
            SCOPE_USER if owner_id is not None else SCOPE_GLOBAL
        )
    if not resolved_origin:
        if resolved_scope in {SCOPE_QUARANTINE, SCOPE_USER}:
            resolved_origin = ORIGIN_USER
        else:
            resolved_origin = ORIGIN_LEGACY
    metadata.setdefault("scope", resolved_scope)
    metadata.setdefault("origin", resolved_origin)
    node = Node(
        name=mention.lemma,
        node_type=mention.node_type,
        owner_id=owner_id,
        confidence=confidence,
        metadata=metadata,
        scope=resolved_scope,
        origin=resolved_origin,
    )
    graph.add_node(node, session_id=session_id)
    return node, True


def _type_incompatibility(
    graph: KnowledgeGraph, statement: Statement
) -> str | None:
    """M48 (ADR-048): несовместимость типов для утверждения ``is_a``.

    Проверяем только ``is_a``: «человек — это действие» или мусорное
    «я — улей / ночь / обзор» не должны становиться фактами о мире.
    Возвращает описание сработавшего правила или ``None``.
    """
    if statement.relation is not RelationType.IS_A:
        return None
    if statement.polarity is not Polarity.ASSERTED or not statement.is_fact:
        return None
    rules = azbuka_incompatibilities(graph)
    if not rules:
        return None
    subject_types = azbuka_ancestors(graph, statement.subject.lemma)
    if (
        statement.subject.node_type is NodeType.USER
        or normalize_word(statement.subject.lemma) == normalize_word(USER_LEMMA)
    ):
        subject_types.add("человек")
        subject_types |= azbuka_ancestors(graph, "человек")
    object_types = azbuka_ancestors(graph, statement.object.lemma)
    for subject_type, relation, object_type in rules:
        if (
            relation == RelationType.IS_A.value
            and subject_type in subject_types
            and object_type in object_types
        ):
            return f"{subject_type} !is_a {object_type}"
    return None


def _mark_strange_edge(graph: KnowledgeGraph, edge: Edge, reason: str) -> None:
    """Переводит ребро в ``strange``: оно остаётся в графе, но не используется."""
    edge.metadata["strange_reason"] = reason
    graph.set_status(edge, STATUS_STRANGE, source="type_check")


def mark_legacy_strange(graph: KnowledgeGraph, morph=None) -> int:
    """M48 P1.1: старый ``works_as`` для имён помечается ``strange``.

    Раньше «я саша» писалось как ``пользователь works_as саша``. Такие
    рёбра — не профессия, а имя; не удаляем их, а гасим статусом.
    """
    marked = 0
    for edge in list(graph.edges.values()):
        if not edge.is_active or edge.relation_type is not RelationType.WORKS_AS:
            continue
        target = graph.nodes.get(edge.target_id)
        if target is None:
            continue
        name = target.name.strip()
        is_name = str(target.metadata.get("pos") or "") == "PROPN"
        if not is_name and morph is not None:
            is_name = bool(morph.is_name_word(name))
        if not is_name:
            continue
        _mark_strange_edge(graph, edge, "works_as_name")
        marked += 1
    return marked


def _is_user_mention(mention: Mention) -> bool:
    return (
        mention.node_type is NodeType.USER
        or normalize_word(mention.lemma) == normalize_word(USER_LEMMA)
    )


def _is_user_subject(statement: Statement) -> bool:
    return _is_user_mention(statement.subject)


def _is_identity_statement(statement: Statement) -> bool:
    """Идентичность USER по ADR-047 §5: имя, is_a, works_as, works_in."""
    if not _is_user_subject(statement):
        return False
    if statement.relation in {
        RelationType.IS_A,
        RelationType.WORKS_AS,
        RelationType.WORKS_IN,
    }:
        return True
    return (
        statement.relation is RelationType.RELATED_TO
        and str(statement.label or "").strip().casefold()
        in {"имя", "работать", "работать_в"}
    )


def _apply_scope(
    metadata: dict,
    statement: Statement,
    session_id: str | None,
    *,
    user_context: bool = False,
) -> None:
    """M47.3 + 0.2: вычисляет scope и видимость ребра при записи.

    Без ``session_id`` (старые тесты/eval) метаданные не меняются —
    поведение прежнее. В пользовательском контексте (ACL-03) мировые
    утверждения уходят в карантин (owner NULL) до промоушена; в
    легаси-контексте без владельца мир остаётся global. Идентичность и
    состояние пользователя сессионны, пока не подтверждены; остальные
    личные факты принадлежат пользователю.
    """
    if session_id is None:
        return
    if not _is_user_subject(statement):
        if _is_user_mention(statement.object):
            # «у меня есть кошка» парсер пишет как «кошка есть_у
            # пользователь»: владение — личный факт, а не мир.
            metadata["scope"] = SCOPE_USER
            metadata["session_id"] = None
        else:
            metadata["scope"] = (
                SCOPE_QUARANTINE if user_context else SCOPE_GLOBAL
            )
            metadata["session_id"] = None
        return
    if _is_identity_statement(statement):
        if metadata.get("status") == STATUS_CONFIRMED:
            metadata["scope"] = SCOPE_USER
            metadata["session_id"] = None
        else:
            metadata["scope"] = SCOPE_SESSION
            metadata["session_id"] = session_id
        return
    if statement.relation is RelationType.HAS_PROPERTY:
        metadata["scope"] = SCOPE_SESSION
        metadata["session_id"] = session_id
        return
    metadata["scope"] = SCOPE_USER
    metadata["session_id"] = None


def _statement_metadata(
    statement: Statement,
    metadata_extra: dict | None,
    turn_index: int | None,
    asserted_by: str,
    session_id: str | None = None,
    *,
    user_context: bool = False,
) -> dict:
    metadata = {
        "label": statement.label,
        "source": statement.source_text,
        "pos_subject": statement.subject.pos,
        "pos_object": statement.object.pos,
    }
    # Модальность и прочие признаки утверждения должны дойти до ребра:
    # «должна быть уникальной» → metadata["modality"] = "obligation" (M27).
    metadata.update(statement.metadata)
    # M47.1 (ADR-047): статус и происхождение утверждения.
    metadata.setdefault("status", "asserted")
    metadata.setdefault("asserted_by", asserted_by)
    if turn_index is not None:
        metadata["asserted_turn"] = turn_index
    _apply_scope(
        metadata, statement, session_id, user_context=user_context
    )
    # Блок 0.2: origin проставляется при записи.
    metadata.setdefault(
        "origin", ORIGIN_USER if session_id is not None else ORIGIN_LEGACY
    )
    if metadata_extra:
        metadata.update(metadata_extra)
    return metadata


def _new_edge(
    subject: Node,
    obj: Node,
    statement: Statement,
    owner_id: uuid.UUID | None,
    weight: float | None,
    metadata: dict,
) -> Edge:
    # Блок 0.4: ребро всегда получает непустой слой/происхождение.
    scope = metadata.get("scope")
    origin = metadata.get("origin")
    if not scope:
        scope = SCOPE_USER if owner_id is not None else SCOPE_GLOBAL
    if not origin:
        if scope in {SCOPE_QUARANTINE, SCOPE_USER}:
            origin = ORIGIN_USER
        else:
            origin = ORIGIN_LEGACY
    edge_owner = None if scope == SCOPE_QUARANTINE else owner_id
    return Edge(
        source_id=subject.id,
        target_id=obj.id,
        relation_type=statement.relation,
        weight=max(
            0.05,
            min(1.0, statement.weight if weight is None else weight),
        ),
        owner_id=edge_owner,
        metadata=metadata,
        scope=scope,
        origin=origin,
    )


def _apply_statement(
    graph: KnowledgeGraph,
    statement: Statement,
    owner_id: uuid.UUID | None,
    *,
    weight: float | None = None,
    metadata_extra: dict | None = None,
    turn_index: int | None = None,
    asserted_by: str = "user",
    session_id: str | None = None,
    service=None,
) -> tuple[Node | None, Node | None, Edge | None, bool]:
    # ACL-03 применяется к пользовательской сессии (граф с session_id);
    # легаси-диалоги без явной сессии сохраняют прежнюю семантику.
    user_context = owner_id is not None and getattr(graph, "session_id", None) is not None
    legacy_personal = owner_id is not None and getattr(graph, "session_id", None) is None
    quarantine = (
        session_id is not None
        and user_context
        and not _is_user_subject(statement)
        and not _is_user_mention(statement.object)
    )
    node_owner = None if quarantine else owner_id
    node_scope = SCOPE_QUARANTINE if quarantine else None
    node_origin = ORIGIN_USER if session_id is not None else ORIGIN_LEGACY
    subject, subject_created = _ensure_node(
        graph,
        statement.subject,
        node_owner,
        statement.confidence,
        source=statement.source_text,
        session_id=session_id,
        scope=node_scope,
        origin=node_origin if quarantine else None,
    )
    obj, object_created = _ensure_node(
        graph,
        statement.object,
        node_owner,
        statement.confidence,
        source=statement.source_text,
        session_id=session_id,
        scope=node_scope,
        origin=node_origin if quarantine else None,
    )
    if subject is None or obj is None or subject.id == obj.id:
        return subject, obj, None, False

    incompatible = _type_incompatibility(graph, statement)
    existing = graph.find_edge(subject.id, obj.id, statement.relation)
    if existing is not None:
        if incompatible is not None:
            # Повтор мусорного утверждения не «подтверждает» его, а
            # помечает старое ребро как strange (M48).
            if existing.is_active:
                _mark_strange_edge(graph, existing, "type_incompatibility")
            return subject, obj, None, False
        # M40: повторный ingest уточняет существующее ребро числом
        # («сердце — три») и свежей формулировкой, без дубликата.
        count = statement.metadata.get("count")
        changed = False
        if count is not None:
            if existing.metadata.get("count") is None:
                existing.metadata["count"] = count
                changed = True
            if (
                existing.metadata.get("count") == count
                and statement.source_text
                and existing.metadata.get("source") != statement.source_text
            ):
                existing.metadata["source"] = statement.source_text
                changed = True
            if changed and statement.metadata.get("rule"):
                existing.metadata.setdefault(
                    "rule", statement.metadata["rule"]
                )
        if changed:
            save_edge = getattr(
                getattr(graph, "storage", None), "save_edge", None
            )
            if save_edge is not None:
                save_edge(existing)
        # M47.1 (ADR-047): повтор в другом ходу повышает asserted→confirmed
        # внутри graph.add_edge; сам повтор дубликатом не считается.
        candidate = _new_edge(
            subject,
            obj,
            statement,
            owner_id,
            weight,
            _statement_metadata(
                statement,
                metadata_extra,
                turn_index,
                asserted_by,
                session_id if not legacy_personal else None,
                user_context=user_context,
            ),
        )
        if service is not None:
            service.add_edge(candidate, session_id=session_id)
            if metadata_extra and metadata_extra.get("validation") == "conflict":
                trust_manager = getattr(service, "trust_manager", None)
                if trust_manager is not None:
                    trust_manager.report_conflict(
                        existing,
                        reason="validation_conflict",
                        source="materialize:validator",
                    )
        else:
            graph.add_edge(candidate, session_id=session_id)
        return subject, obj, None, False

    metadata = _statement_metadata(
        statement,
        metadata_extra,
        turn_index,
        asserted_by,
        session_id if not legacy_personal else None,
        user_context=user_context,
    )
    if incompatible is not None and metadata.get("status") == "asserted":
        metadata["status"] = STATUS_STRANGE
        metadata["strange_reason"] = "type_incompatibility"
        metadata["type_rule"] = incompatible
        weight = Edge.MIN_WEIGHT
    edge = _new_edge(subject, obj, statement, owner_id, weight, metadata)
    if service is not None:
        service.add_edge(edge, session_id=session_id)
        if metadata.get("validation") == "conflict":
            trust_manager = getattr(service, "trust_manager", None)
            if trust_manager is not None:
                trust_manager.report_conflict(
                    edge,
                    reason="validation_conflict",
                    source="materialize:validator",
                )
    else:
        graph.add_edge(edge, session_id=session_id)
    return subject, obj, edge, subject_created or object_created


def _find_statement_node(
    graph: KnowledgeGraph,
    mention: Mention,
    owner_id: uuid.UUID | None,
) -> Node | None:
    if (
        mention.node_type is NodeType.USER
        or normalize_word(mention.lemma) == normalize_word(USER_LEMMA)
    ):
        node = graph.find_user_node(owner_id)
        if node is not None:
            return node
    node = graph.find_node(mention.lemma, mention.node_type, owner_id)
    if node is None and owner_id is not None:
        node = graph.find_node(mention.lemma, mention.node_type, None)
    if node is None:
        node = graph.find_node(mention.lemma, mention.node_type)
    return node


def statement_edge(
    graph: KnowledgeGraph,
    statement: Statement,
    owner_id: uuid.UUID | None = None,
) -> Edge | None:
    """Ребро графа, в которое материализовано утверждение (M48)."""
    subject = _find_statement_node(graph, statement.subject, owner_id)
    obj = _find_statement_node(graph, statement.object, owner_id)
    if subject is None or obj is None:
        return None
    return graph.find_edge(subject.id, obj.id, statement.relation)


def statement_is_active(
    graph: KnowledgeGraph,
    statement: Statement,
    owner_id: uuid.UUID | None = None,
) -> bool:
    """False, если ребро утверждения погашено (strange/negated/retracted).

    Если ребра ещё нет в графе, утверждение считается активным: фильтр
    нужен для уже материализованных фактов, а не для парсера.
    """
    edge = statement_edge(graph, statement, owner_id)
    if edge is None:
        return True
    return edge.is_active


# BUG-015: метки RELATED_TO, выражающие роль пользователя
# («я твой создатель»). Список совпадает с parser._ROLE_NOUNS, но
# импортировать парсер отсюда нельзя (цикл); имя («имя») намеренно не
# входит — имя не роль.
_USER_ROLE_LABELS = frozenset(
    {"создатель", "бог", "автор", "творец", "владелец", "хозяин"}
)


def _is_user_role_edge(edge: Edge) -> bool:
    """Узкое правило BUG-015: role/identity-ребро пользователя.

    В отличие от ``_is_retractable_edge`` (куда входит и имя), здесь
    только роли/идентичность: is_a, works_as, works_in и related_to с
    меткой-ролью («создатель»). Место («магазин»), событие и имя этим
    правилом не ретрактятся.
    """
    if edge.relation_type in {
        RelationType.IS_A,
        RelationType.WORKS_AS,
        RelationType.WORKS_IN,
    }:
        return True
    return (
        edge.relation_type is RelationType.RELATED_TO
        and str(edge.metadata.get("label") or "").strip().casefold()
        in _USER_ROLE_LABELS
    )


def _is_user_identity_statement(statement: Statement) -> bool:
    """«Я не X» об идентичности/роли пользователя (M47.2, ADR-047 §4)."""
    is_user = (
        statement.subject.node_type is NodeType.USER
        or statement.subject.lemma == USER_LEMMA
    )
    if not is_user:
        return False
    if statement.relation in {
        RelationType.IS_A,
        RelationType.WORKS_AS,
        RelationType.WORKS_IN,
    }:
        return True
    return (
        statement.relation is RelationType.RELATED_TO
        and bool(statement.label)
        and statement.label.strip().casefold() == "имя"
    )


def _is_retractable_edge(edge: Edge) -> bool:
    """Какие рёбра пользователя отменяются через ``retract_edge``.

    Мир (свойства, причины, отношения) остаётся на ``negate_edge``:
    «трава не синяя» — не отмена собственного высказывания, а факт о мире.
    """
    if edge.relation_type in {
        RelationType.IS_A,
        RelationType.WORKS_AS,
        RelationType.WORKS_IN,
    }:
        return True
    return (
        edge.relation_type is RelationType.RELATED_TO
        and str(edge.metadata.get("label") or "").strip().casefold() == "имя"
    )


def _retract_for_statement(
    graph: KnowledgeGraph,
    statement: Statement,
    owner_id: uuid.UUID | None,
    *,
    source: str | None = None,
    turn: int | None = None,
    session_id: str | None = None,
) -> list[Edge]:
    """Гасит пользовательскую идентичность статусом ``retracted`` (M47.2)."""
    subject = graph.find_visible_node(USER_LEMMA, NodeType.USER, owner_id)
    if subject is None:
        return []
    wanted = normalize_word(statement.object.lemma)
    retracted: list[Edge] = []
    for edge in graph.get_out_edges(subject.id):
        if not edge.is_active or not _is_retractable_edge(edge):
            continue
        if owner_id is not None and edge.owner_id not in (None, owner_id):
            continue
        target = graph.nodes.get(edge.target_id)
        if target is None or normalize_word(target.name) != wanted:
            continue
        retracted.append(
            graph.retract_edge(
                edge,
                source=source or statement.source_text,
                turn=turn,
                session_id=session_id,
            )
        )
    return retracted


def _retract_user_roles_for_negated_turn(
    graph: KnowledgeGraph,
    result: ParseResult,
    owner_id: uuid.UUID | None,
    *,
    turn: int | None = None,
    session_id: str | None = None,
) -> list[Edge]:
    """BUG-015: косвенное отрицание роли пользователя в реплике.

    «я пока что не доказал тебе, что я создатель»: парсер помечает
    ``negated`` только related_to к событию «доказал», а роль
    «создатель» остаётся лишь узлом в ``result.nodes``. Семантически
    отрицание относится к роли, поэтому активное role/identity-ребро
    пользователя к упомянутому узлу гасится через ``retract_edge``.

    Правило намеренно узкое:
    - только при ``markers.has_negation`` и наличии negated-стейтмента
      пользователя, не являющегося прямой идентичностью (прямое «я не X»
      обрабатывает M47.2 выше);
    - только role/identity-рёбра пользователя (``_is_user_role_edge``),
      поэтому «я не в магазине» не трогает место и weak-рёбра, а имя
      («я не Саша», узел «саша») этим правилом не ретрактится;
    - узел, утверждаемый в этой же реплике («не X, а создатель»), не
      считается объектом отрицания.

    Вес ребра не меняется: ``retract_edge`` по контракту уводит его в
    минимум, поэтому прежний вес возвращается через
    ``update_edge_weight``; статус обратим штатным ``restore_edge``.
    """
    if not result.markers.has_negation:
        return []
    indirect = [
        statement
        for statement in result.statements
        if statement.polarity is Polarity.NEGATED
        and _is_user_subject(statement)
        and not _is_user_identity_statement(statement)
    ]
    if not indirect:
        return []

    asserted_lemmas = {
        normalize_word(mention.lemma)
        for statement in result.statements
        if statement.polarity is Polarity.ASSERTED
        and not statement.is_question
        for mention in (statement.subject, statement.object)
    }
    role_lemmas = {
        normalize_word(mention.lemma)
        for mention in result.nodes
        if mention.node_type is NodeType.CONCEPT
        and normalize_word(mention.lemma) not in asserted_lemmas
    }
    if not role_lemmas:
        return []

    subject = graph.find_visible_node(USER_LEMMA, NodeType.USER, owner_id)
    if subject is None:
        return []

    retracted: list[Edge] = []
    for edge in graph.get_out_edges(subject.id):
        if not edge.is_active or not _is_user_role_edge(edge):
            continue
        if owner_id is not None and edge.owner_id not in (None, owner_id):
            continue
        target = graph.nodes.get(edge.target_id)
        if target is None or normalize_word(target.name) not in role_lemmas:
            continue
        previous_weight = edge.weight
        updated = graph.retract_edge(
            edge,
            source=result.text,
            turn=turn,
            session_id=session_id,
        )
        if updated.weight != previous_weight:
            graph.update_edge_weight(updated, previous_weight)
        retracted.append(updated)
    return retracted


def _negate_for_statement(
    graph: KnowledgeGraph,
    statement: Statement,
    owner_id: uuid.UUID | None,
    *,
    session_id: str | None = None,
) -> list[Edge]:
    """Гасит рёбра, которые опровергает коррекция (DEBT-209, DEBT-216).

    «Нет, трава зелёная» отменяет прежнее свойство того же субъекта.
    Для `has_property` коррекция умная: гасится свойство той же
    категории (цвет/форма/…), а если категория неизвестна — самое
    свежее ребро. Так «Нет, яблоко зелёное» не стирает «круглое».
    """
    subject = graph.find_visible_node(
        statement.subject.lemma,
        statement.subject.node_type,
        owner_id,
    )
    if subject is None:
        return []

    wanted = statement.object.lemma.strip().casefold()
    negated: list[Edge] = []

    def same_relation(edge: Edge) -> bool:
        if edge.relation_type is not statement.relation:
            return False
        # «Нет, я люблю чай» не должно гасить «имя» или «жить_в».
        if statement.relation is RelationType.RELATED_TO:
            return label_matches(
                statement.label, edge.metadata.get("label")
            )
        return True

    if statement.polarity is Polarity.NEGATED:
        # «Трава не синяя» гасит именно ребро к синему.
        candidates = [
            edge
            for edge in graph.get_out_edges(subject.id)
            if same_relation(edge)
            and not edge.is_negated
            and (target := graph.nodes.get(edge.target_id)) is not None
            and target.name.strip().casefold() == wanted
        ]
    else:
        candidates = [
            edge
            for edge in graph.get_out_edges(subject.id)
            if same_relation(edge)
            and not edge.is_negated
            and (target := graph.nodes.get(edge.target_id)) is not None
            and target.name.strip().casefold() != wanted
        ]
        candidates = _correction_targets(statement, candidates, graph)

    for edge in candidates:
        if owner_id is not None and edge.owner_id not in (None, owner_id):
            continue
        negated.append(
            graph.negate_edge(
                edge, source=statement.source_text, session_id=session_id
            )
        )
    return negated


def apply_parse(
    result: ParseResult,
    graph: KnowledgeGraph,
    *,
    owner_id: uuid.UUID | None = None,
    include_all_mentions: bool = False,
    validator: GraphValidator | None = None,
    validate: bool = True,
    turn_index: int | None = None,
    asserted_by: str = "user",
    session_id: str | None = None,
    service=None,
) -> AppliedParse:
    """Переносит факты из ``ParseResult`` в ``KnowledgeGraph``.

    ``include_all_mentions=True`` дополнительно создаёт узлы для всех
    упоминаний, включая те, что не попали в факты (например, из вопроса).
    По умолчанию граф не засоряется.

    ``validator`` проверяет противоречия (ADR-008): конфликтующий факт
    пишется с низкой уверенностью, а не затирает старый.
    """
    if validator is None and validate:
        validator = GraphValidator(graph)

    created_nodes: list[Node] = []
    created_edges: list[Edge] = []
    seen_nodes: set[uuid.UUID] = set()
    skipped = 0
    duplicates = 0
    conflicts = 0

    def remember(node: Node | None) -> None:
        if node is not None and node.id not in seen_nodes:
            seen_nodes.add(node.id)
            created_nodes.append(node)

    if include_all_mentions:
        for mention in result.nodes:
            node, created = _ensure_node(
                graph,
                mention,
                owner_id,
                confidence=0.5,
                source=result.text,
                session_id=session_id,
            )
            if created:
                remember(node)

    negated_edges: list[Edge] = []
    retracted_edges: list[Edge] = []

    # BUG-015: «я не доказал, что я создатель» — отрицается событие, а
    # роль остаётся узлом в result.nodes. Ретрактим только role-ребро
    # пользователя к такому узлу, до общего разбора отрицаний, чтобы
    # negate_edge не погасил ребро первым.
    retracted_edges.extend(
        _retract_user_roles_for_negated_turn(
            graph,
            result,
            owner_id,
            turn=turn_index,
            session_id=session_id,
        )
    )

    for statement in result.statements:
        if statement.is_question:
            skipped += 1
            continue

        # Коррекция и отрицание гасят старые рёбра (DEBT-209).
        # M47.2 (ADR-047 §4): «я не X» об идентичности пользователя —
        # не отрицание мира, а отмена собственного утверждения (retracted).
        if statement.correction or statement.polarity is Polarity.NEGATED:
            if (
                statement.polarity is Polarity.NEGATED
                and _is_user_identity_statement(statement)
            ):
                retracted_edges.extend(
                    _retract_for_statement(
                        graph,
                        statement,
                        owner_id,
                        source=statement.source_text,
                        turn=turn_index,
                        session_id=session_id,
                    )
                )
            else:
                negated_edges.extend(
                    _negate_for_statement(
                        graph,
                        statement,
                        owner_id,
                        session_id=session_id,
                    )
                )
            if not statement.is_fact:
                skipped += 1
                continue

        if not statement.is_fact:
            skipped += 1
            continue

        weight = None
        metadata_extra = None
        if validator is not None:
            decision = validator.check(statement, owner_id)
            if decision.is_conflict:
                weight = decision.confidence
                metadata_extra = {
                    "validation": "conflict",
                    "conflicts_with": [
                        str(conflict.existing_edge_id)
                        for conflict in decision.conflicts
                    ],
                    "conflict_reason": decision.reason,
                }
                conflicts += 1

        subject, obj, edge, _ = _apply_statement(
            graph,
            statement,
            owner_id,
            weight=weight,
            metadata_extra=metadata_extra,
            turn_index=turn_index,
            asserted_by=asserted_by,
            session_id=session_id,
            service=service,
        )
        if edge is None:
            duplicates += 1
            continue

        remember(subject)
        remember(obj)
        created_edges.append(edge)

    # Блок 0.8: materialize только сообщает о конфликтах/погашении;
    # trust понижает TrustManager (идемпотентно). Легаси (service=None)
    # ничего не пишет.
    if service is not None:
        trust_manager = getattr(service, "trust_manager", None)
        if trust_manager is not None:
            for edge in retracted_edges:
                trust_manager.report_conflict(
                    edge,
                    reason="retracted",
                    source="materialize:retract",
                )
            for edge in negated_edges:
                trust_manager.report_conflict(
                    edge,
                    reason="negated",
                    source="materialize:negate",
                )

    return AppliedParse(
        created_nodes=tuple(created_nodes),
        created_edges=tuple(created_edges),
        skipped_statements=skipped,
        duplicate_edges=duplicates,
        conflicting_edges=conflicts,
        negated_edges=tuple(negated_edges),
        retracted_edges=tuple(retracted_edges),
    )
