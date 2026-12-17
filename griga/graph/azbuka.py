"""M48 «Азбука»: базовые знания о языке как данные графа (ADR-048).

Азбука — не текст, который Гриша читает, а доверенные факты о типах,
несовместимостях, служебных словах и мета-лексике. Загрузчик идемпотентен
и не перезаписывает пользовательские факты: если такой же триплет уже
есть в графе, он остаётся как есть.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from griga.graph.edge import STATUS_CONFIRMED, Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType

AZBUKA_SOURCE = "azbuka"
DEFAULT_AZBUKA_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "azbuka.json"
)
_TYPE_INCOMPATIBILITY = "type_incompatibility"


@dataclass(frozen=True)
class AzbukaLoadResult:
    """Сколько узлов и рёбер создано; сколько фактов уже было."""

    nodes_created: int
    edges_created: int
    edges_skipped: int
    facts_total: int

    @property
    def changed(self) -> bool:
        return bool(self.nodes_created or self.edges_created)


@dataclass(frozen=True)
class _Fact:
    subject: str
    relation: RelationType
    object: str
    label: str
    subject_type: NodeType
    object_type: NodeType
    metadata: dict[str, Any]


def load_azbuka_data(path: str | Path | None = None) -> dict[str, Any]:
    """Читает и валидирует ``data/azbuka.json``."""
    target = Path(path) if path is not None else DEFAULT_AZBUKA_PATH
    raw = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("azbuka: root must be an object")
    if raw.get("version") != 1:
        raise ValueError("azbuka: unsupported version")
    for section in (
        "types",
        "definitions",
        "incompatibilities",
        "service_words",
        "meta_lexicon",
    ):
        value = raw.get(section, [])
        if not isinstance(value, list):
            raise ValueError(f"azbuka: {section} must be a list")
    return raw


def _name(value: Any, *, field: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise ValueError(f"azbuka: empty {field}")
    return text


def _relation(value: Any) -> RelationType:
    try:
        return RelationType(str(value))
    except ValueError as error:
        raise ValueError(f"azbuka: unknown relation {value!r}") from error


def _facts(data: dict[str, Any]) -> Iterable[_Fact]:
    for item in data.get("types", []):
        if not isinstance(item, dict):
            raise ValueError("azbuka: type entry must be an object")
        parent = item.get("parent")
        if parent:
            yield _Fact(
                _name(item.get("name"), field="type.name"),
                RelationType.IS_A,
                _name(parent, field="type.parent"),
                RelationType.IS_A.label_ru,
                NodeType.CONCEPT,
                NodeType.CONCEPT,
                {
                    "azbuka_section": "type",
                    "pos": str(item.get("pos") or "NOUN"),
                },
            )

    for item in data.get("definitions", []):
        if not isinstance(item, dict):
            raise ValueError("azbuka: definition entry must be an object")
        relation = _relation(item.get("relation") or RelationType.IS_A.value)
        yield _Fact(
            _name(item.get("subject"), field="definition.subject"),
            relation,
            _name(item.get("object"), field="definition.object"),
            str(item.get("label") or relation.label_ru),
            NodeType.CONCEPT,
            NodeType.CONCEPT,
            {"azbuka_section": "definition"},
        )

    for item in data.get("incompatibilities", []):
        if not isinstance(item, dict):
            raise ValueError("azbuka: incompatibility entry must be an object")
        relation = _relation(item.get("relation") or RelationType.IS_A.value)
        yield _Fact(
            _name(item.get("subject"), field="incompatibility.subject"),
            RelationType.RELATED_TO,
            _name(item.get("object"), field="incompatibility.object"),
            "несовместимо_с",
            NodeType.CONCEPT,
            NodeType.CONCEPT,
            {
                "azbuka_section": "incompatibility",
                "rule": _TYPE_INCOMPATIBILITY,
                "for_relation": relation.value,
            },
        )

    for item in data.get("service_words", []):
        if not isinstance(item, dict):
            raise ValueError("azbuka: service word entry must be an object")
        case_sensitive = bool(item.get("case_sensitive"))
        node_type = NodeType.PROPERTY if case_sensitive else NodeType.CONCEPT
        yield _Fact(
            _name(item.get("word"), field="service_word.word"),
            RelationType.IS_A,
            _name(item.get("class"), field="service_word.class"),
            RelationType.IS_A.label_ru,
            node_type,
            NodeType.CONCEPT,
            {
                "azbuka_section": "service_word",
                "word_class": str(item.get("class") or ""),
                "case_sensitive": case_sensitive,
            },
        )

    for word in data.get("meta_lexicon", []):
        yield _Fact(
            _name(word, field="meta_lexicon.word"),
            RelationType.IS_A,
            "мета_лексика",
            RelationType.IS_A.label_ru,
            NodeType.CONCEPT,
            NodeType.CONCEPT,
            {"azbuka_section": "meta_lexicon"},
        )


def _find_global_node(
    graph: KnowledgeGraph, name: str, node_type: NodeType
) -> Node | None:
    key = name.strip().casefold()
    for node in graph.nodes.values():
        if (
            node.owner_id is None
            and node.node_type is node_type
            and node.name.strip().casefold() == key
        ):
            return node
    return None


def _ensure_global_node(
    graph: KnowledgeGraph,
    name: str,
    node_type: NodeType,
    metadata: dict[str, Any],
) -> tuple[Node, bool]:
    existing = _find_global_node(graph, name, node_type)
    if existing is not None:
        return existing, False
    node = Node(
        name,
        node_type,
        owner_id=None,
        metadata={
            **metadata,
            "source": AZBUKA_SOURCE,
            "azbuka": True,
        },
    )
    if graph.owner_id is None:
        return graph.add_node(node), True
    # Азбука всегда глобальная: в пользовательском представлении графа
    # add_node мог бы вернуть личный узел с тем же именем.
    node.id = graph.storage.save_node(node)
    graph._index_node(node)
    graph._audit(
        "node",
        node.id,
        "create",
        after=node.to_row(),
        source=AZBUKA_SOURCE,
    )
    return node, True


def _ensure_azbuka_edge(
    graph: KnowledgeGraph,
    fact: _Fact,
    source: Node,
    target: Node,
) -> tuple[Edge, bool]:
    existing = graph.find_edge(source.id, target.id, fact.relation)
    if existing is not None:
        return existing, False
    edge = Edge(
        source.id,
        target.id,
        fact.relation,
        weight=1.0,
        metadata={
            "label": fact.label,
            "source": AZBUKA_SOURCE,
            "asserted_by": AZBUKA_SOURCE,
            "status": STATUS_CONFIRMED,
            "azbuka": True,
            **fact.metadata,
        },
    )
    return graph.add_edge(edge), True


def load_azbuka(
    graph: KnowledgeGraph, path: str | Path | None = None
) -> AzbukaLoadResult:
    """Загружает азбуку в граф как доверенные факты.

    Повторный вызов ничего не создаёт. Если триплет уже существует
    (например, пользователь сказал то же самое), он не перезаписывается.
    """
    data = load_azbuka_data(path)
    facts = list(_facts(data))
    nodes_created = 0
    edges_created = 0
    edges_skipped = 0

    # Сначала типы: на них ссылаются определения и классы служебных слов.
    for item in data.get("types", []):
        if not isinstance(item, dict):
            raise ValueError("azbuka: type entry must be an object")
        _, created = _ensure_global_node(
            graph,
            _name(item.get("name"), field="type.name"),
            NodeType.CONCEPT,
            {
                "azbuka_section": "type",
                "pos": str(item.get("pos") or "NOUN"),
            },
        )
        nodes_created += int(created)

    for fact in facts:
        source, source_created = _ensure_global_node(
            graph, fact.subject, fact.subject_type, fact.metadata
        )
        target, target_created = _ensure_global_node(
            graph, fact.object, fact.object_type, fact.metadata
        )
        nodes_created += int(source_created) + int(target_created)
        _, edge_created = _ensure_azbuka_edge(graph, fact, source, target)
        edges_created += int(edge_created)
        edges_skipped += int(not edge_created)

    return AzbukaLoadResult(
        nodes_created=nodes_created,
        edges_created=edges_created,
        edges_skipped=edges_skipped,
        facts_total=len(facts),
    )


def azbuka_incompatibilities(
    graph: KnowledgeGraph,
) -> set[tuple[str, str, str]]:
    """Несовместимости из азбуки: ``(subject_type, relation, object_type)``."""
    result: set[tuple[str, str, str]] = set()
    for edge in graph.edges.values():
        if (
            not edge.is_active
            or edge.metadata.get("asserted_by") != AZBUKA_SOURCE
            or edge.metadata.get("rule") != _TYPE_INCOMPATIBILITY
        ):
            continue
        source = graph.nodes.get(edge.source_id)
        target = graph.nodes.get(edge.target_id)
        if source is None or target is None:
            continue
        result.add(
            (
                source.name.strip().casefold(),
                str(edge.metadata.get("for_relation") or "is_a"),
                target.name.strip().casefold(),
            )
        )
    return result
