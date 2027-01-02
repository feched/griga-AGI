"""M51 (ADR-051): unit-тесты Reflection v0 без парсера и внешних сервисов."""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest

from griga.graph.edge import (
    STATUS_ASSERTED,
    STATUS_CONFIRMED,
    STATUS_STALE,
    Edge,
)
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.learning import episode as episode_module
from griga.learning import reflection as reflection_module
from griga.learning.episode import SessionEpisode, TurnRecord
from griga.learning.reflection import (
    OPERATIONS,
    Reflection,
    ReflectionReport,
)
from griga.storage.memory import MemoryStorage


# --- вспомогательное -------------------------------------------------------


def make_graph() -> KnowledgeGraph:
    return KnowledgeGraph(MemoryStorage(), system_context=True)


def add_node(
    graph: KnowledgeGraph,
    name: str,
    node_type: NodeType = NodeType.CONCEPT,
) -> Node:
    return graph.add_node(Node(name, node_type))


def add_edge(
    graph: KnowledgeGraph,
    source: Node,
    target: Node,
    relation: RelationType = RelationType.RELATED_TO,
    *,
    weight: float = 0.55,
    metadata: dict | None = None,
) -> Edge:
    return graph.add_edge(
        Edge(
            source_id=source.id,
            target_id=target.id,
            relation_type=relation,
            weight=weight,
            metadata=dict(metadata or {}),
        )
    )


def make_episode(
    session_id: str,
    turns: list[dict],
) -> SessionEpisode:
    episode = SessionEpisode(session_id=session_id)
    for index, turn in enumerate(turns, start=1):
        episode.turns.append(
            TurnRecord(
                turn_id=index,
                created_edge_ids=list(turn.get("created", ())),
                updated_edges=list(turn.get("updated", ())),
                user_text=turn.get("user_text", ""),
                assistant_text=turn.get("assistant_text", ""),
                intent=turn.get("intent", ""),
            )
        )
    episode.close()
    return episode


def reflection_events(graph: KnowledgeGraph) -> list[Node]:
    return [
        node
        for node in graph.nodes.values()
        if node.node_type is NodeType.EVENT
        and (node.metadata or {}).get("kind") == "reflection"
    ]


# --- 1. repeat -------------------------------------------------------------


def test_repeat_boosts_and_confirms_edge_touched_twice():
    graph = make_graph()
    user = add_node(graph, "пользователь", NodeType.USER)
    coffee = add_node(graph, "кофе")
    edge = add_edge(
        graph,
        user,
        coffee,
        weight=0.55,
        metadata={"label": "любить", "status": STATUS_ASSERTED},
    )
    episode = make_episode(
        "s-repeat",
        [
            {"created": [edge.id], "user_text": "я люблю кофе"},
            {
                "updated": [(edge.id, 0.55, 0.55)],
                "user_text": "я люблю кофе",
            },
        ],
    )
    report = Reflection(graph).run(episode)

    assert isinstance(report, ReflectionReport)
    assert report.episode_id == episode.episode_id
    assert edge.weight == pytest.approx(0.55 * 1.10)
    assert edge.status == STATUS_CONFIRMED
    assert report.operations["repeat"] == 1
    assert len(report.modified) == 1
    change = report.modified[0]
    assert change.operation == "repeat"
    assert change.edge_id == edge.id
    assert change.before_weight == pytest.approx(0.55)
    assert change.after_weight == pytest.approx(0.605)
    assert change.before_status == STATUS_ASSERTED
    assert change.after_status == STATUS_CONFIRMED
    assert report.created == ()
    # Повторный запуск идемпотентен: то же событие и никакого двойного буста.
    again = Reflection(graph).run(episode)
    assert again.event_id == report.event_id
    assert edge.weight == pytest.approx(0.605)
    assert len(reflection_events(graph)) == 1


# --- 2. conflict_triple ----------------------------------------------------


def test_conflict_triple_marks_and_penalizes_both_edges():
    graph = make_graph()
    user = add_node(graph, "пользователь", NodeType.USER)
    moscow = add_node(graph, "Москва")
    piter = add_node(graph, "питер")
    tea = add_node(graph, "чай")
    first = add_edge(
        graph, user, moscow, weight=0.55, metadata={"label": "жить_в"}
    )
    second = add_edge(
        graph, user, piter, weight=0.55, metadata={"label": "жить_в"}
    )
    unrelated = add_edge(
        graph, user, tea, weight=0.55, metadata={"label": "любить"}
    )
    episode = make_episode(
        "s-conflict",
        [
            {"created": [first.id], "user_text": "я живу в Москве"},
            {"created": [second.id], "user_text": "я живу в Питере"},
        ],
    )
    report = Reflection(graph).run(episode)

    for edge in (first, second):
        assert edge.metadata.get("validation") == "conflict"
        assert edge.weight == pytest.approx(0.55 * 0.95)
        assert edge.is_active
    assert unrelated.metadata.get("validation") is None
    assert unrelated.weight == pytest.approx(0.55)
    assert report.operations["conflict_triple"] == 2
    assert {change.edge_id for change in report.modified} == {
        first.id,
        second.id,
    }
    assert all(
        change.operation == "conflict_triple" for change in report.modified
    )


# --- 3. conflict_slot ------------------------------------------------------


def test_conflict_slot_stales_old_value_and_asserts_new():
    graph = make_graph()
    user = add_node(graph, "пользователь", NodeType.USER)
    old_place = add_node(graph, "старое место")
    new_place = add_node(graph, "новое место")
    other = add_node(graph, "иное")
    old_edge = add_edge(
        graph,
        user,
        old_place,
        weight=0.55,
        metadata={"label": "работать_в"},
    )
    new_edge = add_edge(
        graph,
        user,
        new_place,
        weight=0.55,
        metadata={"label": "работать_в"},
    )
    # Другой слот того же пользователя не должен считаться конфликтом.
    unrelated = add_edge(
        graph, user, other, weight=0.55, metadata={"label": "любить"}
    )
    episode = make_episode(
        "s-slot",
        [{"created": [new_edge.id], "user_text": "я работаю в школе"}],
    )
    report = Reflection(graph).run(episode)

    assert old_edge.status == STATUS_STALE
    assert not old_edge.is_active
    assert new_edge.status == STATUS_ASSERTED
    assert new_edge.is_active
    assert new_edge.weight == pytest.approx(0.55)
    assert unrelated.status == STATUS_ASSERTED
    assert report.operations["conflict_slot"] == 2
    assert report.operations["conflict_triple"] == 0
    changes = {change.edge_id: change for change in report.modified}
    assert changes[old_edge.id].after_status == STATUS_STALE
    assert changes[new_edge.id].after_status == STATUS_ASSERTED
    assert all(
        change.operation == "conflict_slot" for change in report.modified
    )
    # Старое значение осталось в графе как история.
    assert old_edge.id in graph.edges


# --- 4. reaction -----------------------------------------------------------


def test_reaction_penalizes_self_edge_after_negative_user_reply():
    graph = make_graph()
    grisha = add_node(graph, "Гриша", NodeType.SELF)
    event = add_node(graph, "обидел_2026-12-25", NodeType.EVENT)
    user = add_node(graph, "пользователь", NodeType.USER)
    wrong = add_node(graph, "нечто")
    self_edge = add_edge(
        graph, grisha, event, weight=0.55, metadata={"label": "совершил"}
    )
    user_edge = add_edge(
        graph, user, wrong, weight=0.55, metadata={"label": "любить"}
    )
    episode = make_episode(
        "s-reaction",
        [
            {
                "created": [self_edge.id, user_edge.id],
                "user_text": "ты меня обидел",
                "assistant_text": "тогда не ной",
            },
            {"user_text": "мне грустно"},
        ],
    )
    report = Reflection(graph).run(episode)

    assert self_edge.weight == pytest.approx(0.55 * 0.90)
    assert user_edge.weight == pytest.approx(0.55)
    assert report.operations["reaction"] == 1
    change = report.modified[0]
    assert change.edge_id == self_edge.id
    assert change.operation == "reaction"

    # Без негативного маркера в следующей реплике реакции нет.
    graph2 = make_graph()
    grisha2 = add_node(graph2, "Гриша", NodeType.SELF)
    event2 = add_node(graph2, "обидел_2026-12-25", NodeType.EVENT)
    self_edge2 = add_edge(
        graph2, grisha2, event2, weight=0.55, metadata={"label": "совершил"}
    )
    episode2 = make_episode(
        "s-reaction-calm",
        [
            {"created": [self_edge2.id], "assistant_text": "тогда не ной"},
            {"user_text": "расскажи про горы"},
        ],
    )
    report2 = Reflection(graph2).run(episode2)
    assert report2.operations["reaction"] == 0
    assert self_edge2.weight == pytest.approx(0.55)


# --- 5. is_a_closure -------------------------------------------------------


def test_is_a_closure_creates_inferred_edge():
    graph = make_graph()
    sparrow = add_node(graph, "воробей")
    bird = add_node(graph, "птица")
    animal = add_node(graph, "животное")
    first = add_edge(
        graph, sparrow, bird, RelationType.IS_A, weight=0.6,
        metadata={"label": "это"},
    )
    second = add_edge(
        graph, bird, animal, RelationType.IS_A, weight=0.5,
        metadata={"label": "это"},
    )
    episode = make_episode(
        "s-isa",
        [
            {"created": [first.id], "user_text": "воробей — это птица"},
            {"created": [second.id], "user_text": "птица — это животное"},
        ],
    )
    report = Reflection(graph).run(episode)

    inferred = graph.find_edge(
        sparrow.id, animal.id, RelationType.IS_A
    )
    assert inferred is not None
    assert inferred is not first and inferred is not second
    assert inferred.metadata.get("inferred") is True
    assert inferred.status == STATUS_ASSERTED
    assert inferred.weight == pytest.approx(min(0.6, 0.5))
    assert report.operations["is_a_closure"] == 1
    assert len(report.created) == 1
    created = report.created[0]
    assert created.operation == "is_a_closure"
    assert created.edge_id == inferred.id
    assert created.before_status is None
    assert created.after_status == STATUS_ASSERTED
    # Повторный прогон не плодит дубль inferred-ребра.
    again = Reflection(graph).run(episode)
    assert again.event_id == report.event_id
    closure_edges = [
        edge
        for edge in graph.edges.values()
        if edge.relation_type is RelationType.IS_A
        and edge.source_id == sparrow.id
        and edge.target_id == animal.id
    ]
    assert len(closure_edges) == 1


# --- 6. is_a_depth_limit ---------------------------------------------------


def _chain_graph():
    graph = make_graph()
    nodes = [add_node(graph, name) for name in ("A", "B", "C", "D", "E")]
    a, b, c, d, e = nodes
    add_edge(graph, a, b, RelationType.IS_A, weight=0.6)
    add_edge(graph, b, c, RelationType.IS_A, weight=0.6)
    seed = add_edge(graph, c, d, RelationType.IS_A, weight=0.55)
    add_edge(graph, d, e, RelationType.IS_A, weight=0.6)
    episode = make_episode(
        "s-depth", [{"created": [seed.id], "user_text": "C — это D"}]
    )
    return graph, nodes, episode


def test_is_a_depth_limit():
    graph, (a, b, c, d, e), episode = _chain_graph()
    report = Reflection(graph, max_is_a_depth=2).run(episode)

    assert graph.find_edge(b.id, d.id, RelationType.IS_A) is not None
    assert graph.find_edge(c.id, e.id, RelationType.IS_A) is not None
    # Цепочки длиннее 2 не замыкаются.
    assert graph.find_edge(a.id, d.id, RelationType.IS_A) is None
    assert graph.find_edge(b.id, e.id, RelationType.IS_A) is None
    assert graph.find_edge(a.id, e.id, RelationType.IS_A) is None
    assert report.operations["is_a_closure"] == 2

    graph3, (a3, b3, c3, d3, e3), episode3 = _chain_graph()
    Reflection(graph3, max_is_a_depth=3).run(episode3)
    assert graph3.find_edge(a3.id, d3.id, RelationType.IS_A) is not None
    assert graph3.find_edge(b3.id, e3.id, RelationType.IS_A) is not None
    assert graph3.find_edge(a3.id, e3.id, RelationType.IS_A) is None


# --- 7. без внешних backend-ов ---------------------------------------------


def _imported_roots(source: str) -> set[str]:
    tree = ast.parse(source)
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".")[0].lower())
                roots.add(alias.name.lower())
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0].lower())
            roots.add(node.module.lower())
    return roots


def test_reflection_has_no_external_backends():
    forbidden = {
        "olla" + "ma",
        "reque" + "sts",
        "httpx",
        "openai",
        "aiohttp",
        "litell" + "m",
        "urllib",
    }
    for module in (reflection_module, episode_module):
        source = Path(module.__file__).read_text(encoding="utf-8")
        imported = _imported_roots(source)
        assert not (imported & forbidden), imported & forbidden
        assert not any(("l" + "lm") in name for name in imported), imported
        lowered = source.lower()
        for token in (
            "import olla" + "ma",
            "import reque" + "sts",
            "olla" + "ma.",
            "reque" + "sts.",
        ):
            assert token not in lowered


# --- 8. no_hardcoded_topics ------------------------------------------------


def test_no_hardcoded_topics():
    source = Path(reflection_module.__file__).read_text(encoding="utf-8")
    lowered = source.lower()
    for word in ("работа", "уволил", "москв", "питер", "кофе"):
        assert word not in lowered, word


# --- 9. parameters_not_constants -------------------------------------------


def test_parameters_not_constants():
    params = inspect.signature(Reflection.__init__).parameters
    assert params["repeat_boost"].default == pytest.approx(1.10)
    assert params["conflict_penalty"].default == pytest.approx(0.95)
    assert params["reaction_penalty"].default == pytest.approx(0.90)
    assert params["max_is_a_depth"].default == 2
    for name in (
        "repeat_boost",
        "conflict_penalty",
        "reaction_penalty",
        "max_is_a_depth",
    ):
        assert params[name].kind is inspect.Parameter.KEYWORD_ONLY

    # Коэффициенты реально берутся из конструктора.
    graph = make_graph()
    user = add_node(graph, "пользователь", NodeType.USER)
    coffee = add_node(graph, "кофе")
    edge = add_edge(
        graph, user, coffee, weight=0.5, metadata={"label": "любить"}
    )
    episode = make_episode(
        "s-params-repeat",
        [{"created": [edge.id]}, {"updated": [(edge.id, 0.5, 0.5)]}],
    )
    Reflection(graph, repeat_boost=1.2).run(episode)
    assert edge.weight == pytest.approx(0.6)

    graph_c = make_graph()
    user_c = add_node(graph_c, "пользователь", NodeType.USER)
    one = add_node(graph_c, "один")
    two = add_node(graph_c, "два")
    e1 = add_edge(
        graph_c, user_c, one, weight=0.5, metadata={"label": "жить_в"}
    )
    e2 = add_edge(
        graph_c, user_c, two, weight=0.5, metadata={"label": "жить_в"}
    )
    episode_c = make_episode(
        "s-params-conflict",
        [{"created": [e1.id]}, {"created": [e2.id]}],
    )
    Reflection(graph_c, conflict_penalty=0.5).run(episode_c)
    assert e1.weight == pytest.approx(0.25)
    assert e2.weight == pytest.approx(0.25)

    graph_r = make_graph()
    grisha = add_node(graph_r, "Гриша", NodeType.SELF)
    event = add_node(graph_r, "событие", NodeType.EVENT)
    self_edge = add_edge(
        graph_r, grisha, event, weight=0.5, metadata={"label": "совершил"}
    )
    episode_r = make_episode(
        "s-params-reaction",
        [
            {"created": [self_edge.id], "assistant_text": "тогда не ной"},
            {"user_text": "мне грустно"},
        ],
    )
    Reflection(graph_r, reaction_penalty=0.5).run(episode_r)
    assert self_edge.weight == pytest.approx(0.25)

    graph_d = make_graph()
    a = add_node(graph_d, "A")
    b = add_node(graph_d, "B")
    c = add_node(graph_d, "C")
    add_edge(graph_d, a, b, RelationType.IS_A, weight=0.6)
    seed = add_edge(graph_d, b, c, RelationType.IS_A, weight=0.6)
    episode_d = make_episode("s-params-depth", [{"created": [seed.id]}])
    Reflection(graph_d, max_is_a_depth=1).run(episode_d)
    assert graph_d.find_edge(a.id, c.id, RelationType.IS_A) is None


# --- 10. empty_episode -----------------------------------------------------


def test_empty_episode_reports_zero_operations_and_writes_event():
    graph = make_graph()
    episode = make_episode("s-empty", [])
    report = Reflection(graph).run(episode)

    assert report.episode_id == episode.episode_id
    assert report.modified == ()
    assert report.created == ()
    assert set(report.operations) == set(OPERATIONS)
    assert all(count == 0 for count in report.operations.values())
    assert report.event_id is not None
    events = reflection_events(graph)
    assert len(events) == 1
    event = events[0]
    assert event.id == report.event_id
    assert event.metadata.get("episode_id") == episode.episode_id
    assert event.metadata.get("operations") == {
        name: 0 for name in OPERATIONS
    }
    assert event.metadata.get("modified_edge_ids") == []
    assert event.metadata.get("created_edge_ids") == []
    assert event.metadata.get("timestamp")

    again = Reflection(graph).run(episode)
    assert again.event_id == report.event_id
    assert len(reflection_events(graph)) == 1
