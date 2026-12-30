"""Общий запуск фонового live-визуализатора (блок 0.4).

Сервер поднимается на ``127.0.0.1`` в том же процессе с тем же объектом
``KnowledgeGraph`` (второй граф не создаётся). Если порт уже занят живым
визуализатором — переиспользуем его.
"""

from __future__ import annotations

import urllib.request
import webbrowser

from griga.config import Config
from griga.graph.graph import KnowledgeGraph
from griga.thinking.spreader import WorkingMemory


def _visualizer_is_running(url: str) -> bool:
    try:
        with urllib.request.urlopen(url + "api/health", timeout=1.5) as response:
            return response.status == 200
    except OSError:
        return False


def open_live_visualizer(
    graph: KnowledgeGraph,
    cfg: Config,
    *,
    memory: WorkingMemory | None = None,
    open_browser: bool = True,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> tuple[object | None, str | None]:
    """Запускает/переиспользует фоновый визуализатор и открывает live-срез.

    Возвращает ``(server, url)``; ``server`` — ``None``, если использован
    уже слушающий сервер. При ошибке запуска возвращает ``(None, None)``.
    """
    from griga.visualization import VisualizerServer

    base_url = f"http://{host}:{port}/"
    if _visualizer_is_running(base_url):
        url = base_url + "?owner_id=live"
        if open_browser:
            try:
                webbrowser.open(url)
            except Exception:  # noqa: BLE001 - браузер не должен ломать чат
                pass
        return None, url

    server = None
    try:
        server = VisualizerServer(graph, cfg, host=host, port=port)
        server.start_background()
    except OSError:
        try:
            server = VisualizerServer(graph, cfg, host=host, port=0)
            server.start_background()
        except OSError:
            return None, None
    if memory is not None:
        server.set_memory(memory)
    url = server.url() + "?owner_id=live"
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001 - браузер не должен ломать чат
            pass
    return server, url


__all__ = ["open_live_visualizer"]
