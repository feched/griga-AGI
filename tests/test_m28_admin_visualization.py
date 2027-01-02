"""M28: админ-режим визуализатора — пользователи и переключение миров."""

import json
import urllib.error
import urllib.parse
import urllib.request
import uuid

import pytest

from griga.config import Config, MemoryConfig
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.graph.relations import RelationType
from griga.visualization import VisualizerServer


class AdminStorage:
    """Хранилище с пользователями: визуализатору не нужен PostgreSQL."""

    def __init__(self):
        self.nodes = {}
        self.edges = {}
        self.users = {}

    def load_all_nodes(self, owner_id=None, *, include_global=True):
        return list(self.nodes.values())

    def load_all_edges(self, owner_id=None, *, include_global=True):
        return list(self.edges.values())

    def load_users(self):
        return list(self.users.values())

    def save_node(self, node):
        self.nodes[node.id] = node
        return node.id

    def save_edge(self, edge):
        self.edges[edge.id] = edge
        return edge.id


def add_edge(graph, source, target, owner_id=None):
    return graph.add_edge(
        Edge(
            source_id=source.id,
            target_id=target.id,
            relation_type=RelationType.IS_A,
            weight=0.8,
            owner_id=owner_id,
        )
    )


def make_world():
    storage = AdminStorage()
    sasha = uuid.uuid4()
    stepa = uuid.uuid4()
    storage.users[sasha] = {"id": sasha, "name": "Саша"}
    storage.users[stepa] = {"id": stepa, "name": "Степа"}

    graph = KnowledgeGraph(storage, system_context=True)

    grass = graph.add_node(Node("трава"))
    plant = graph.add_node(Node("растение"))
    add_edge(graph, grass, plant)

    grisha = graph.add_node(Node("Гриша", NodeType.SELF))
    talkative = graph.add_node(Node("разговорчивый", NodeType.PROPERTY))
    add_edge(graph, grisha, talkative)

    ulyana = graph.add_node(Node("ульяна", owner_id=sasha))
    harmful = graph.add_node(
        Node("вредная", NodeType.PROPERTY, owner_id=sasha)
    )
    add_edge(graph, ulyana, harmful, owner_id=sasha)

    stepa_node = graph.add_node(Node("степа", owner_id=stepa))
    graph.add_node(Node("факт степы", NodeType.PROPERTY, owner_id=stepa))
    return storage, graph, sasha, stepa, stepa_node


@pytest.fixture()
def world():
    storage, graph, sasha, stepa, stepa_node = make_world()
    config = Config(memory=MemoryConfig(top_k=5))
    server = VisualizerServer(graph, config, port=0)
    httpd, thread = server.start_background()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        yield server, base, sasha, stepa, stepa_node
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def get_json(url):
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def names(payload):
    return {node["name"] for node in payload["nodes"]}


# --- 1. список пользователей -------------------------------------------


def test_users_endpoint_returns_registry(world):
    _, base, sasha, stepa, _ = world

    status, payload = get_json(f"{base}/api/users")

    assert status == 200
    assert {item["name"] for item in payload} == {"Саша", "Степа"}
    assert {item["id"] for item in payload} == {str(sasha), str(stepa)}


# --- 2. общий мир по умолчанию -----------------------------------------


def test_default_graph_is_global_world_only(world):
    _, base, _, _, _ = world

    _, payload = get_json(f"{base}/api/graph")

    assert payload["meta"]["scope"] == "global"
    assert names(payload) == {
        "трава",
        "растение",
        "Гриша",
        "разговорчивый",
    }
    assert all(edge["source"] and edge["target"] for edge in payload["edges"])
    assert len(payload["edges"]) == 2


def test_global_alias_returns_global_world(world):
    _, base, _, _, _ = world

    _, payload = get_json(f"{base}/api/graph?owner_id=global")

    assert payload["meta"]["scope"] == "global"
    assert names(payload) == {"трава", "растение", "Гриша", "разговорчивый"}


def test_all_scope_returns_all_worlds(world):
    _, base, _, _, _ = world

    _, payload = get_json(f"{base}/api/graph?owner_id=all")

    assert payload["meta"]["scope"] == "all"
    all_names = names(payload)
    assert {
        "трава",
        "растение",
        "Гриша",
        "разговорчивый",
        "ульяна",
        "вредная",
        "степа",
        "факт степы",
    } <= all_names


def test_owner_graph_is_personal_subgraph(world):
    _, base, sasha, _, _ = world

    _, payload = get_json(f"{base}/api/graph?owner_id={sasha}")

    assert payload["meta"]["scope"] == str(sasha)
    assert names(payload) == {"ульяна", "вредная"}
    assert len(payload["edges"]) == 1
    assert payload["edges"][0]["relation"] == "is_a"


def test_owner_graph_does_not_leak_other_users(world):
    _, base, _, stepa, _ = world

    _, payload = get_json(f"{base}/api/graph?owner_id={stepa}")

    assert names(payload) == {"степа", "факт степы"}
    assert "ульяна" not in names(payload)


# --- 3. Self-Model ------------------------------------------------------


def test_self_scope_returns_grisha_and_his_edges(world):
    _, base, _, _, _ = world

    _, payload = get_json(f"{base}/api/graph?owner_id=self")

    assert payload["meta"]["scope"] == "self"
    assert names(payload) == {"Гриша", "разговорчивый"}
    assert len(payload["edges"]) == 1
    assert "трава" not in names(payload)


def test_invalid_owner_id_returns_400(world):
    _, base, _, _, _ = world

    with pytest.raises(urllib.error.HTTPError) as excinfo:
        get_json(f"{base}/api/graph?owner_id=not-a-uuid")

    assert excinfo.value.code == 400
    body = json.loads(excinfo.value.read().decode("utf-8"))
    assert "owner_id" in body["error"]


# --- 4. активация внутри выбранного мира --------------------------------


def test_activate_keeps_owner_scope(world):
    _, base, sasha, _, _ = world
    node = urllib.parse.quote("ульяна")

    _, payload = get_json(
        f"{base}/api/activate?node={node}&owner_id={sasha}"
    )

    assert payload["meta"]["scope"] == str(sasha)
    assert payload["meta"]["active_count"] >= 1
    assert names(payload) == {"ульяна", "вредная"}


# --- 5. админ-панель в статике -----------------------------------------


def test_index_has_admin_panel_and_global_view(world):
    _, base, _, _, _ = world

    with urllib.request.urlopen(f"{base}/", timeout=5) as response:
        html = response.read().decode("utf-8")

    assert 'id="view-global"' in html
    assert 'id="admin-panel"' in html
    assert 'id="view-self"' in html
    assert 'id="view-all"' in html
    assert "Общий мир" in html
    assert "Весь мозг" in html


def test_app_js_switches_views(world):
    _, base, _, _, _ = world

    with urllib.request.urlopen(f"{base}/app.js", timeout=5) as response:
        source = response.read().decode("utf-8")

    assert "switchView" in source
    assert "owner_id" in source
    assert "/api/users" in source


# --- 6. URL-флаг admin --------------------------------------------------


def test_admin_flag_is_checked_in_js(world):
    _, base, _, _, _ = world

    with urllib.request.urlopen(f"{base}/app.js", timeout=5) as response:
        source = response.read().decode("utf-8")

    assert 'params.get("admin")' in source
    assert "admin-panel" in source


def test_server_admin_url_keeps_panel_query():
    storage = AdminStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    server = VisualizerServer(graph, Config(), host="127.0.0.1", port=8765)

    assert server.url() == "http://127.0.0.1:8765/"
    assert server.admin_url() == (
        "http://127.0.0.1:8765/?admin=true&owner_id=global"
    )
    assert server.admin_url("all") == (
        "http://127.0.0.1:8765/?admin=true&owner_id=all"
    )
