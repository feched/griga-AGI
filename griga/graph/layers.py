"""Слой и происхождение новых записей (блок 0.4).

Помогает вычислить непустые ``scope``/``origin`` для узлов и рёбер,
создаваемых в обход штатной миграции 0.2. Явно заданные значения не
перетираются; ACL/карантин/канон+зеркало не меняются.
"""

from __future__ import annotations

from typing import Any

from griga.graph.edge import (
    ORIGIN_LEGACY,
    ORIGIN_SYSTEM,
    ORIGIN_USER,
    SCOPE_GLOBAL,
    SCOPE_USER,
)

_SYSTEM_SOURCES = frozenset({"self_model", "azbuka", "synonyms", "seed"})


def _default_origin(item: Any) -> str:
    meta = item.metadata or {}
    if (
        meta.get("seed") == "self_model"
        or meta.get("azbuka")
        or meta.get("source") in _SYSTEM_SOURCES
        or meta.get("seed") in _SYSTEM_SOURCES
    ):
        return ORIGIN_SYSTEM
    if item.owner_id is not None:
        return ORIGIN_USER
    return ORIGIN_LEGACY


def default_node_layer(node: Any) -> tuple[str, str]:
    """scope, origin по умолчанию для узла, если не заданы явно."""
    scope = (
        node.scope
        or str(node.metadata.get("scope") or "")
        or (SCOPE_GLOBAL if node.owner_id is None else SCOPE_USER)
    )
    origin = (
        node.origin
        or (
            str(node.metadata.get("origin"))
            if node.metadata.get("origin")
            else None
        )
        or _default_origin(node)
    )
    return scope, origin


def default_edge_layer(edge: Any) -> tuple[str, str]:
    """scope, origin по умолчанию для ребра, если не заданы явно."""
    scope = (
        edge.scope
        or str(edge.metadata.get("scope") or "")
        or (SCOPE_GLOBAL if edge.owner_id is None else SCOPE_USER)
    )
    origin = (
        edge.origin
        or (
            str(edge.metadata.get("origin"))
            if edge.metadata.get("origin")
            else None
        )
        or _default_origin(edge)
    )
    return scope, origin
