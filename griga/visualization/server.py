"""Локальный HTTP-сервер визуализатора (ADR-015 §5).

Только стандартная библиотека: ``http.server`` + статические файлы.
Сервер по умолчанию слушает ``127.0.0.1`` — наружу ничего не отдаётся.
"""

from __future__ import annotations

import json
import mimetypes
import threading
import uuid
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from griga.config import Config, load_config
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.thinking.spreader import Spreader, WorkingMemory
from griga.visualization.snapshot import (
    GraphSnapshot,
    build_snapshot_from,
)


STATIC_DIR = Path(__file__).resolve().parent / "static"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765

_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
}


def _scope_uuid(scope: str) -> uuid.UUID:
    try:
        return uuid.UUID(scope)
    except (ValueError, AttributeError) as exc:
        raise ValueError(
            "owner_id must be a UUID, 'self' or omitted"
        ) from exc


class VisualizerServer:
    """Состояние визуализатора: граф, рабочая память и последний запрос."""

    def __init__(
        self,
        graph: KnowledgeGraph,
        config: Config | None = None,
        *,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        live: bool = True,
    ) -> None:
        self.graph = graph
        self.config = config or load_config()
        self.host = host
        self.port = port
        # Живой режим: перечитываем граф из хранилища на каждый запрос,
        # чтобы окно графа видело реплики, написанные из другого процесса
        # (ADR-015 §5).
        self.live = live
        self.memory: WorkingMemory | None = None
        self.last_query: str | None = None
        self.reload_error: str | None = None
        # Полный граф (все владельцы) для админ-режима (M28).
        self._all_graph_cache: KnowledgeGraph | None = None
        # Граф «весь мозг»: все миры, включая Self-Model.
        self._brain_graph_cache: KnowledgeGraph | None = None
        # Фоновый HTTP-сервер (для /graph в чате и тестов).
        self._httpd = None

    def set_memory(self, memory: WorkingMemory | None) -> None:
        """Поток-безопасная замена подсветки активации (блок 0.4)."""
        self.memory = memory

    def _reload(self) -> None:
        if not self.live:
            return
        try:
            self.graph.reload()
            self.reload_error = None
        except Exception as exc:  # noqa: BLE001 - показываем старый граф
            self.reload_error = str(exc)

    def _all_graph(self) -> KnowledgeGraph:
        """Граф всех пользователей: нужен для переключения подграфов."""
        if self._all_graph_cache is None:
            self._all_graph_cache = KnowledgeGraph(self.graph.storage)
        elif self.live:
            try:
                self._all_graph_cache.reload()
            except Exception as exc:  # noqa: BLE001
                self.reload_error = str(exc)
        return self._all_graph_cache

    def _brain_graph(self) -> KnowledgeGraph:
        """Граф «весь мозг»: общий мир, пользователи и Self-Model."""
        if self._brain_graph_cache is None:
            self._brain_graph_cache = KnowledgeGraph(
                self.graph.storage, include_self=True
            )
        elif self.live:
            try:
                self._brain_graph_cache.reload()
            except Exception as exc:  # noqa: BLE001
                self.reload_error = str(exc)
        return self._brain_graph_cache

    def users(self) -> list[dict[str, str]]:
        """Список пользователей для админ-панели (M28)."""
        loader = getattr(self.graph.storage, "load_users", None)
        if not callable(loader):
            return []
        return [
            {"id": str(row["id"]), "name": str(row["name"])}
            for row in loader()
        ]

    def snapshot(self, scope: str | None = None) -> GraphSnapshot:
        """Снимок выбранного мира.

        ``scope=None`` — общий мир (owner_id IS NULL), ``"self"`` —
        Self-Model Гриши, UUID — личный подграф пользователя (M28).
        """
        self._reload()
        nodes, edges = self._scope_data(scope)
        meta: dict[str, Any] = {"scope": scope or "global"}
        if scope == "live" and self.memory is not None:
            meta["source"] = "dialogue"
        session_meta = getattr(self.graph, "session_meta", None)
        if session_meta is not None:
            meta["session_id"] = session_meta.session_id
        if self.last_query is not None:
            meta["last_query"] = self.last_query
        if self.reload_error is not None:
            meta["reload_error"] = self.reload_error
        # Блок 0.4: ограничение снимка (защита браузера/JSON).
        total_nodes = len(nodes)
        total_edges = len(edges)
        max_nodes = max(1, int(self.config.visualization.max_nodes))
        truncated = total_nodes > max_nodes
        if truncated:
            nodes = sorted(
                nodes, key=lambda node: node.name.casefold()
            )[:max_nodes]
            keep_ids = {node.id for node in nodes}
            edges = [
                edge
                for edge in edges
                if edge.source_id in keep_ids and edge.target_id in keep_ids
            ]
        meta["total_node_count"] = total_nodes
        meta["total_edge_count"] = total_edges
        meta["truncated"] = truncated
        return build_snapshot_from(nodes, edges, self.memory, meta=meta)

    def activate(
        self, name: str, scope: str | None = None
    ) -> GraphSnapshot | None:
        self._reload()
        node = self._find_scope_node(name, scope)
        if node is None:
            return None
        graph = self.graph if scope == "live" else self._all_graph()
        self.memory = Spreader(graph, self.config).activate(
            [node], top_k=self.config.memory.top_k
        )
        self.last_query = node.name
        return self.snapshot(scope)

    def reset(self, scope: str | None = None) -> GraphSnapshot:
        self.memory = None
        self.last_query = None
        return self.snapshot(scope)

    # --- scopes --------------------------------------------------------

    def _scope_data(
        self, scope: str | None
    ) -> tuple[list[Node], list[Edge]]:
        if scope == "live":
            # Видимый срез KnowledgeGraph текущей сессии (global+user+session).
            return (
                list(self.graph.nodes.values()),
                list(self.graph.edges.values()),
            )
        if scope == "all":
            graph = self._brain_graph()
            return list(graph.nodes.values()), list(graph.edges.values())
        graph = self._all_graph()
        nodes = list(graph.nodes.values())
        edges = list(graph.edges.values())

        if scope == "self":
            return self._self_scope(nodes, edges)
        if scope is None:
            visible = [node for node in nodes if node.owner_id is None]
            visible_ids = {node.id for node in visible}
            return visible, [
                edge
                for edge in edges
                if edge.owner_id is None
                and edge.source_id in visible_ids
                and edge.target_id in visible_ids
            ]

        owner_id = _scope_uuid(scope)
        visible = [node for node in nodes if node.owner_id == owner_id]
        visible_ids = {node.id for node in visible}
        return visible, [
            edge
            for edge in edges
            if edge.owner_id == owner_id
            and edge.source_id in visible_ids
            and edge.target_id in visible_ids
        ]

    @staticmethod
    def _self_scope(
        nodes: list[Node], edges: list[Edge]
    ) -> tuple[list[Node], list[Edge]]:
        by_id = {node.id: node for node in nodes}
        self_nodes = {
            node.id: node
            for node in nodes
            if node.node_type is NodeType.SELF
        }
        if not self_nodes:
            return [], []
        visible: dict[uuid.UUID, Node] = dict(self_nodes)
        visible_edges: list[Edge] = []
        for edge in edges:
            if (
                edge.source_id not in self_nodes
                and edge.target_id not in self_nodes
            ):
                continue
            visible_edges.append(edge)
            for node_id in (edge.source_id, edge.target_id):
                node = by_id.get(node_id)
                if node is not None:
                    visible[node.id] = node
        return list(visible.values()), visible_edges

    def _find_scope_node(
        self, name: str, scope: str | None
    ) -> Node | None:
        wanted = name.strip().casefold()
        if not wanted:
            return None
        nodes, _ = self._scope_data(scope)
        return next(
            (
                node
                for node in nodes
                if node.name.strip().casefold() == wanted
            ),
            None,
        )

    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    def admin_url(self, scope: str = "global") -> str:
        """URL с админ-панелью и выбранным стартовым миром."""
        if scope == "all":
            return f"{self.url()}?admin=true&owner_id=all"
        return f"{self.url()}?admin=true&owner_id=global"

    def serve_forever(
        self,
        *,
        open_browser: bool = True,
        admin: bool = False,
        scope: str = "global",
    ) -> None:
        httpd = self.make_httpd()
        self.port = httpd.server_address[1]
        if admin:
            url = self.admin_url(scope)
        elif scope and scope != "global":
            url = f"{self.url()}?owner_id={scope}"
        else:
            url = self.url()
        print(f"Визуализатор: {url}")
        print("Остановка: Ctrl+C")
        if open_browser:
            webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print()
        finally:
            httpd.server_close()

    def start_background(self) -> tuple[ThreadingHTTPServer, threading.Thread]:
        """Запускает сервер в фоне (для тестов и скриптов)."""
        httpd = self.make_httpd()
        self.port = httpd.server_address[1]
        self._httpd = httpd
        thread = threading.Thread(
            target=httpd.serve_forever, name="griga-visualizer", daemon=True
        )
        thread.start()
        return httpd, thread

    def shutdown(self) -> None:
        """Останавливает фоновый сервер (идемпотентно)."""
        httpd = self._httpd
        if httpd is None:
            return
        self._httpd = None
        try:
            httpd.shutdown()
            httpd.server_close()
        except Exception:  # noqa: BLE001 - остановка не должна падать
            pass

    def make_httpd(self) -> "_VisualizerHTTPServer":
        return _VisualizerHTTPServer((self.host, self.port), _Handler, self)


class _VisualizerHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        address: tuple[str, int],
        handler: type[BaseHTTPRequestHandler],
        visualizer: VisualizerServer,
    ) -> None:
        super().__init__(address, handler)
        self.visualizer = visualizer


class _Handler(BaseHTTPRequestHandler):
    server: _VisualizerHTTPServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        # Тихий лог: не засоряем консоль диалога.
        return

    # --- routing -------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)

        scope = self._scope(parsed.query)

        if parsed.path == "/api/graph":
            try:
                snapshot = self.server.visualizer.snapshot(scope)
            except ValueError as exc:
                self._send_json(
                    {"error": str(exc)},
                    status=HTTPStatus.BAD_REQUEST,
                )
                return
            self._send_json(snapshot.to_dict())
            return

        if parsed.path == "/api/users":
            self._send_json(self.server.visualizer.users())
            return

        if parsed.path == "/api/activate":
            query = parse_qs(parsed.query).get("node", [""])[0].strip()
            if not query:
                self._send_json(
                    {"error": "query parameter 'node' is required"},
                    status=HTTPStatus.BAD_REQUEST,
                )
                return
            try:
                snapshot = self.server.visualizer.activate(query, scope)
            except ValueError as exc:
                self._send_json(
                    {"error": str(exc)},
                    status=HTTPStatus.BAD_REQUEST,
                )
                return
            if snapshot is None:
                self._send_json(
                    {"error": f"node {query!r} not found"},
                    status=HTTPStatus.NOT_FOUND,
                )
                return
            self._send_json(snapshot.to_dict())
            return

        if parsed.path == "/api/health":
            self._send_json({"status": "ok"})
            return

        self._serve_static(parsed.path)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/reset":
            try:
                snapshot = self.server.visualizer.reset(
                    self._scope(parsed.query)
                )
            except ValueError as exc:
                self._send_json(
                    {"error": str(exc)},
                    status=HTTPStatus.BAD_REQUEST,
                )
                return
            self._send_json(snapshot.to_dict())
            return
        self._send_json(
            {"error": "not found"}, status=HTTPStatus.NOT_FOUND
        )

    @staticmethod
    def _scope(query: str) -> str | None:
        raw = parse_qs(query).get("owner_id", [""])[0].strip()
        if raw in ("", "global"):
            return None
        return raw

    # --- responses -----------------------------------------------------

    def _send_json(
        self,
        payload: dict[str, Any] | list[Any],
        *,
        status: HTTPStatus = HTTPStatus.OK,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _serve_static(self, path: str) -> None:
        relative = path.lstrip("/") or "index.html"
        target = (STATIC_DIR / relative).resolve()
        try:
            target.relative_to(STATIC_DIR)
        except ValueError:
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        if not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        content_type = _CONTENT_TYPES.get(
            target.suffix.lower(),
            mimetypes.guess_type(str(target))[0] or "application/octet-stream",
        )
        body = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
