"""M48 «Азбука»: базовые знания о языке как данные графа (ADR-048).

Азбука — не текст, который Гриша читает, а доверенные факты о типах,
несовместимостях, служебных словах и мета-лексике. Загрузчик идемпотентен
и не перезаписывает пользовательские факты: если такой же триплет уже
есть в графе, он остаётся как есть.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

from griga.graph.edge import (
    ORIGIN_SYSTEM,
    SCOPE_GLOBAL,
    STATUS_CONFIRMED,
    Edge,
)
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
        "context",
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


def _node_type(value: Any, *, field: str) -> NodeType:
    if value is None or str(value).strip() == "":
        return NodeType.CONCEPT
    try:
        return NodeType(str(value).strip())
    except ValueError as error:
        raise ValueError(
            f"azbuka: unknown node type {value!r} for {field}"
        ) from error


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

    for item in data.get("context", []):
        if not isinstance(item, dict):
            raise ValueError("azbuka: context entry must be an object")
        relation = _relation(item.get("relation"))
        yield _Fact(
            _name(item.get("subject"), field="context.subject"),
            relation,
            _name(item.get("object"), field="context.object"),
            str(item.get("label") or relation.label_ru),
            _node_type(
                item.get("subject_type"), field="context.subject_type"
            ),
            _node_type(
                item.get("object_type"), field="context.object_type"
            ),
            {
                "azbuka_section": "context",
                "context_relation": relation.value,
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
        scope=SCOPE_GLOBAL,
        origin=ORIGIN_SYSTEM,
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
        scope=SCOPE_GLOBAL,
        origin=ORIGIN_SYSTEM,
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


@lru_cache(maxsize=1)
def _default_data() -> dict[str, Any]:
    return load_azbuka_data()


def _data(data: dict[str, Any] | None) -> dict[str, Any]:
    return data if data is not None else _default_data()


def _fold(text: str) -> str:
    return " ".join(text.strip().casefold().replace("ё", "е").split())


@lru_cache(maxsize=4)
def _service_index(
    path_key: str | None = None,
) -> tuple[
    frozenset[str],
    dict[str, str],
    frozenset[str],
    frozenset[str],
]:
    """Индекс служебных слов: (простые, точные, классы, междометия)."""
    data = _default_data() if path_key is None else load_azbuka_data(path_key)
    plain: set[str] = set()
    exact: dict[str, str] = {}
    classes: set[str] = set()
    interjections: set[str] = set()
    for item in data.get("service_words", []):
        if not isinstance(item, dict):
            continue
        word = str(item.get("word") or "").strip()
        word_class = str(item.get("class") or "").strip()
        if not word:
            continue
        if word_class:
            classes.add(_fold(word_class))
        if item.get("case_sensitive"):
            exact[word] = word_class
        else:
            plain.add(_fold(word))
            if word_class.casefold() == "междометие":
                interjections.add(_fold(word))
    return (
        frozenset(plain),
        exact,
        frozenset(classes),
        frozenset(interjections),
    )


def azbuka_service_words() -> frozenset[str]:
    """Служебные слова без учёта регистра (кроме сокращений)."""
    return _service_index()[0]


@lru_cache(maxsize=1)
def azbuka_type_words() -> frozenset[str]:
    """Имена типов из азбуки (в нижнем регистре): «человек», «предмет»…"""
    return frozenset(
        _fold(str(item.get("name") or ""))
        for item in _default_data().get("types", [])
        if isinstance(item, dict) and str(item.get("name") or "").strip()
    )


def azbuka_case_sensitive_words() -> dict[str, str]:
    """Сокращения и другие регистрозависимые слова: форма → класс."""
    return dict(_service_index()[1])


def azbuka_abbreviations() -> frozenset[str]:
    """Сокращения из азбуки (точные формы, напр. ``ПО``, ``МГУ``)."""
    return frozenset(
        word
        for word, word_class in _service_index()[1].items()
        if word_class.casefold() == "сокращение"
    )


def azbuka_service_classes() -> frozenset[str]:
    """Классы служебных слов: ``предлог``, ``междометие``, ``союз`` …"""
    return _service_index()[2]


def azbuka_interjections() -> frozenset[str]:
    """Междометия из азбуки (в нижнем регистре)."""
    return _service_index()[3]


def azbuka_service_class(word: str) -> str | None:
    """Класс служебного слова или ``None``."""
    form = word.strip()
    if not form:
        return None
    plain, exact, _, _ = _service_index()
    if form in exact:
        return exact[form]
    if form.casefold() in plain:
        key = _fold(form)
        for item in _default_data().get("service_words", []):
            if isinstance(item, dict) and not item.get("case_sensitive"):
                if _fold(str(item.get("word") or "")) == key:
                    return str(item.get("class") or "")
    return None


@lru_cache(maxsize=1)
def azbuka_meta_words() -> tuple[str, ...]:
    """Мета-лексика из азбуки (фразы и слова, в нижнем регистре)."""
    return tuple(
        _fold(str(word))
        for word in _default_data().get("meta_lexicon", [])
        if str(word).strip()
    )


def azbuka_meta_phrases() -> tuple[str, ...]:
    """Многословные мета-обороты («по сообщению»)."""
    return tuple(phrase for phrase in azbuka_meta_words() if " " in phrase)


def azbuka_meta_single_words() -> frozenset[str]:
    """Однословные мета-лексемы («известно», «по-моему»)."""
    return frozenset(
        word for word in azbuka_meta_words() if " " not in word
    )


def is_azbuka_meta(word: str) -> bool:
    """Слово или оборот из мета-лексики азбуки."""
    return _fold(word) in set(azbuka_meta_words())


def is_azbuka_service_term(word: str) -> bool:
    """Служебное слово, класс или мета-лексема (не факт о мире)."""
    key = _fold(word)
    if not key:
        return False
    plain, exact, classes, _ = _service_index()
    folded_exact = {_fold(form) for form in exact}
    return bool(
        key in plain
        or key in folded_exact
        or key in classes
        or key in set(azbuka_meta_words())
    )


def azbuka_ancestors(graph: KnowledgeGraph, name: str) -> set[str]:
    """Типы узла по цепочке ``is_a`` из азбуки (включая сам узел).

    Служит для проверки совместимости типов при записи ``is_a`` (M48).
    Доверяем только фактам азбуки (``asserted_by="azbuka"``): случайные
    пользовательские ``is_a`` не должны влиять на типизацию.
    """
    wanted = name.strip()
    starts = [
        node
        for node in graph.nodes.values()
        if node.owner_id is None and node.name.strip() == wanted
    ]
    if not starts:
        folded = wanted.casefold()
        starts = [
            node
            for node in graph.nodes.values()
            if node.owner_id is None and node.name.strip().casefold() == folded
        ]
    if not starts:
        return {wanted.casefold()}

    result: set[str] = set()
    seen: set[uuid.UUID] = set()
    queue: list[Node] = list(starts)
    while queue:
        node = queue.pop()
        if node.id in seen:
            continue
        seen.add(node.id)
        result.add(node.name.strip().casefold())
        for edge in graph.get_out_edges(node.id):
            if (
                not edge.is_active
                or edge.relation_type is not RelationType.IS_A
                or edge.metadata.get("asserted_by") != AZBUKA_SOURCE
            ):
                continue
            target = graph.nodes.get(edge.target_id)
            if target is not None and target.id not in seen:
                queue.append(target)
    return result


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
