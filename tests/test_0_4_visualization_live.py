"""Блок 0.4: live-срез, подсветка активации, лимит снимка (P6)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

from griga.config import Config, MemoryConfig, VisualizationConfig
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node
from griga.graph.relations import RelationType
from griga.interfaces.graph_view import open_live_visualizer
from griga.session.time_provider import FakeTimeProvider
from griga.storage.memory import MemoryStorage
from griga.thinking.spreader import Spreader
from griga.visualization import VisualizerServer


ROOT = Path(__file__).resolve().parent.parent


def make_session_graph():
    storage = MemoryStorage()
    owner = uuid.uuid4()
    graph = KnowledgeGraph(storage, owner_id=owner, session_id="s-live")
    grass = graph.add_node(
        Node("трава", scope="global", origin="system")
    )
    plant = graph.add_node(
        Node("растение", scope="global", origin="system")
    )
    personal = graph.add_node(
        Node("кофе", owner_id=owner, scope="user", origin="user")
    )
    edge = graph.add_edge(
        Edge(
            grass.id,
            plant.id,
            RelationType.IS_A,
            weight=0.8,
            metadata={"scope": "global", "origin": "system"},
            scope="global",
            origin="system",
        )
    )
    return storage, owner, graph, grass, plant, personal, edge


def get_json(url: str):
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def test_live_slice_returns_visible_graph():
    _, _, graph, grass, plant, personal, edge = make_session_graph()
    server = VisualizerServer(
        graph, Config(visualization=VisualizationConfig(max_nodes=50))
    )
    snapshot = server.snapshot("live")
    names = {node.name for node in snapshot.nodes}
    assert {"трава", "растение", "кофе"} <= names
    assert snapshot.meta["scope"] == "live"
    assert snapshot.meta["truncated"] is False
    assert snapshot.meta["total_node_count"] == len(snapshot.nodes)
    assert snapshot.meta["total_edge_count"] == len(snapshot.edges)


def test_set_memory_highlights_live_slice():
    _, _, graph, grass, plant, personal, edge = make_session_graph()
    config = Config(
        memory=MemoryConfig(top_k=5),
        visualization=VisualizationConfig(max_nodes=50),
    )
    server = VisualizerServer(graph, config)
    memory = Spreader(graph, config).activate([grass], top_k=5)
    server.set_memory(memory)
    snapshot = server.snapshot("live")
    payload = snapshot.to_dict()
    assert payload["meta"]["source"] == "dialogue"
    by_name = {node["name"]: node for node in payload["nodes"]}
    assert by_name["трава"]["active"] is True
    assert by_name["трава"]["activation"] > 0
    assert by_name["растение"]["active"] is True
    assert payload["edges"][0]["active"] is True

    server.set_memory(None)
    cleared = server.snapshot("live").to_dict()
    assert cleared["meta"]["active_count"] == 0
    assert cleared["meta"].get("source") != "dialogue"


def test_http_live_endpoint_and_old_scopes():
    _, _, graph, grass, plant, personal, edge = make_session_graph()
    config = Config(
        memory=MemoryConfig(top_k=5),
        visualization=VisualizationConfig(max_nodes=50),
    )
    server = VisualizerServer(graph, config, port=0)
    httpd, thread = server.start_background()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        status, payload = get_json(f"{base}/api/graph?owner_id=live")
        assert status == 200
        assert payload["meta"]["scope"] == "live"
        names = {node["name"] for node in payload["nodes"]}
        assert "кофе" in names and "трава" in names

        status, payload = get_json(f"{base}/api/graph")
        assert status == 200
        assert payload["meta"]["scope"] == "global"

        with pytest.raises(urllib.error.HTTPError) as excinfo:
            get_json(f"{base}/api/graph?owner_id=not-a-uuid")
        assert excinfo.value.code == 400
    finally:
        server.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def test_max_nodes_truncates_snapshot():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    for name in ("а", "б", "в", "г", "д"):
        graph.add_node(Node(name, scope="global", origin="system"))
    config = Config(visualization=VisualizationConfig(max_nodes=2))
    server = VisualizerServer(graph, config)
    payload = server.snapshot("live").to_dict()
    assert len(payload["nodes"]) == 2
    assert payload["meta"]["node_count"] == 2
    assert payload["meta"]["total_node_count"] == 5
    assert payload["meta"]["truncated"] is True
    # Сортировка по имени: остаются «а» и «б».
    assert [node["name"] for node in payload["nodes"]] == ["а", "б"]

    ample = VisualizerServer(
        graph, Config(visualization=VisualizationConfig(max_nodes=10))
    )
    full = ample.snapshot("live").to_dict()
    assert full["meta"]["truncated"] is False
    assert full["meta"]["node_count"] == 5


def test_index_and_app_js_support_live():
    html = (
        ROOT / "griga" / "visualization" / "static" / "index.html"
    ).read_text(encoding="utf-8")
    assert 'data-scope="live"' in html
    assert "view-live" in html
    app_js = (
        ROOT / "griga" / "visualization" / "static" / "app.js"
    ).read_text(encoding="utf-8")
    assert "live" in app_js
    assert "owner_id" in app_js
    assert "meta.source" in app_js
    assert "truncated" in app_js


def test_open_live_visualizer_starts_background_and_sets_memory():
    _, _, graph, grass, plant, personal, edge = make_session_graph()
    config = Config(
        memory=MemoryConfig(top_k=5),
        visualization=VisualizationConfig(max_nodes=50),
    )
    memory = Spreader(graph, config).activate([grass], top_k=5)
    server, url = open_live_visualizer(
        graph, config, memory=memory, open_browser=False, port=0
    )
    assert isinstance(server, VisualizerServer)
    assert url is not None and "owner_id=live" in url
    base = f"http://127.0.0.1:{server.port}"
    try:
        status, payload = get_json(f"{base}/api/graph?owner_id=live")
        assert status == 200
        assert payload["meta"]["source"] == "dialogue"
        assert payload["meta"]["active_count"] > 0
    finally:
        server.shutdown()
        httpd = getattr(server, "_httpd", None)
        if httpd is not None:
            httpd.server_close()

    # Живой сервер переиспользуется, второй не создаётся.
    running = VisualizerServer(graph, config, port=0)
    httpd, thread = running.start_background()
    try:
        reused, reused_url = open_live_visualizer(
            graph,
            config,
            open_browser=False,
            port=running.port,
        )
        assert reused is None
        assert reused_url is not None and "owner_id=live" in reused_url
    finally:
        running.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def test_graph_view_does_not_create_second_graph():
    source = (
        ROOT / "griga" / "interfaces" / "graph_view.py"
    ).read_text(encoding="utf-8")
    assert "KnowledgeGraph(" not in source
    cli_source = (ROOT / "griga" / "interfaces" / "cli.py").read_text(
        encoding="utf-8"
    )
    assert "open_live_visualizer" in cli_source
