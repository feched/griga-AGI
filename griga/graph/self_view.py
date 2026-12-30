"""Блок 0.2: провайдер self-фактов для верификатора (без второго графа).

Лениво читает self-слой (`scope='self'`) и self-core (`origin='system'`,
`scope='global'`) из хранилища на время self-хода; в обычном ходе не
вызывается (ACL-04/ТС-07).
"""

from __future__ import annotations

import uuid
from griga.graph.edge import ORIGIN_SYSTEM, SCOPE_GLOBAL, SCOPE_SELF, Edge
from griga.graph.node import Node, NodeType
from griga.perception.models import Mention, Statement


class SelfFactsProvider:
    """Отдаёт факты self-слоя как Statement'ы только для self-ветки."""

    def __init__(self, graph) -> None:
        self.graph = graph
        self._cache: list[Statement] | None = None
        self.calls = 0

    def refresh(self) -> None:
        self._cache = None

    def is_enabled(self) -> bool:
        return bool(getattr(self, "_enabled", True))

    def _self_edges(self) -> list[Edge]:
        storage = getattr(self.graph, "storage", None)
        owner = getattr(self.graph, "owner_id", None)
        edges: list[Edge] = []
        if storage is not None and hasattr(storage, "load_all_edges"):
            try:
                edges = storage.load_all_edges(
                    owner,
                    include_global=True,
                    include_self=True,
                    include_quarantine=False,
                )
            except TypeError:
                edges = storage.load_all_edges(owner)
        else:
            edges = list(getattr(self.graph, "edges", {}).values())
        selected: list[Edge] = []
        for edge in edges:
            scope = edge.effective_scope
            if scope == SCOPE_SELF:
                selected.append(edge)
            elif (
                scope == SCOPE_GLOBAL
                and edge.origin == ORIGIN_SYSTEM
                and (
                    edge.metadata.get("seed") == "self_model"
                    or self._touches_self_node(edge)
                )
            ):
                selected.append(edge)
        return selected

    def _touches_self_node(self, edge: Edge) -> bool:
        for node_id in (edge.source_id, edge.target_id):
            node = self._node(node_id)
            if node is not None and node.node_type is NodeType.SELF:
                return True
        return False

    def _node(self, node_id: uuid.UUID) -> Node | None:
        node = getattr(self.graph, "nodes", {}).get(node_id)
        if node is not None:
            return node
        storage = getattr(self.graph, "storage", None)
        if storage is None or not hasattr(storage, "load_all_nodes"):
            return None
        try:
            nodes = storage.load_all_nodes(
                getattr(self.graph, "owner_id", None),
                include_global=True,
                include_self=True,
                include_quarantine=False,
            )
        except TypeError:
            return None
        for candidate in nodes:
            if candidate.id == node_id:
                return candidate
        return None

    def _statement(self, edge: Edge, source: Node, target: Node) -> Statement:
        return Statement(
            subject=Mention(
                lemma=source.name,
                form=source.name,
                pos=str(source.metadata.get("pos") or "NOUN"),
                node_type=source.node_type,
            ),
            relation=edge.relation_type,
            object=Mention(
                lemma=target.name,
                form=target.name,
                pos=str(target.metadata.get("pos") or "NOUN"),
                node_type=target.node_type,
            ),
            label=str(edge.metadata.get("label") or edge.relation_type.label_ru),
            confidence=edge.weight,
            source_text=str(edge.metadata.get("source") or ""),
            metadata=dict(edge.metadata or {}, status=edge.status),
        )

    def facts_for(self, owner_id=None) -> list[Statement]:
        self.calls += 1
        if self._cache is not None:
            return list(self._cache)
        facts: list[Statement] = []
        seen: set[tuple[str, str, str]] = set()
        for edge in self._self_edges():
            if not edge.is_active:
                continue
            source = self._node(edge.source_id)
            target = self._node(edge.target_id)
            if source is None or target is None:
                continue
            statement = self._statement(edge, source, target)
            key = (source.name.casefold(), edge.relation_type.value, target.name.casefold())
            if key in seen:
                continue
            seen.add(key)
            facts.append(statement)
        self._cache = facts
        return list(facts)
