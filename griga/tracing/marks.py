"""Признаки служебных узлов графа (блок 0.6).

Листовой модуль без импортов из ``griga``: его можно импортировать из
``graph.py``, ``spreader.py``, ``intents.py`` без циклов.
"""

from __future__ import annotations

from typing import Any

ANSWER_TRACE_KIND = "answer_trace"
SERVICE_NODE_KINDS = frozenset({"answer_trace", "session_episode", "reflection"})


def is_service_node(node: Any) -> bool:
    """Служебный узел: явный service=True или известный kind (страховка)."""
    metadata = getattr(node, "metadata", None)
    if not isinstance(metadata, dict):
        return False
    if bool(metadata.get("service")):
        return True
    return str(metadata.get("kind") or "") in SERVICE_NODE_KINDS
