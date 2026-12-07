"""Трассировка ходов диалога в ``logs/`` (M30.2).

Каждая сессия ``Dialogue`` с включённой трассировкой получает отдельный
текстовый файл: по нему видно, как парсер понял реплику, какой интент
выбрало ядро, что ушло в Ollama и почему Верификатор пропустил или
отклонил ответ.

Логи содержат личные диалоги, поэтому каталог ``logs/`` добавлен в
``.gitignore`` и никогда не коммитится.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any


# Логи всегда лежат в корне проекта, а не в текущем каталоге запуска.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LOG_DIR = PROJECT_ROOT / "logs"


class TraceLogger:
    """Пишет шаги одного диалога в ``logs/session_<дата>_<время>.txt``."""

    def __init__(self, log_dir: str | os.PathLike[str] = DEFAULT_LOG_DIR) -> None:
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)

        started = datetime.now()
        base = f"session_{started:%Y-%m-%d_%H-%M-%S}"
        self.filepath = self._unique_path(base)

        with self.filepath.open("w", encoding="utf-8") as handle:
            handle.write("=== ГРИША ТРАССИРОВКА ===\n")
            handle.write(
                f"Дата старта: {started:%Y-%m-%d %H:%M:%S}\n\n"
            )

    def _unique_path(self, base: str) -> Path:
        """Не перезаписывает лог, если две сессии стартовали в одну секунду."""
        path = self.log_dir / f"{base}.txt"
        counter = 2
        while path.exists():
            path = self.log_dir / f"{base}_{counter}.txt"
            counter += 1
        return path

    def log(self, step: str, data: Any) -> None:
        """Дописывает один шаг трассировки."""
        with self.filepath.open("a", encoding="utf-8") as handle:
            handle.write(f"\n--- [{step.upper()}] ---\n")
            if isinstance(data, (dict, list, tuple)):
                handle.write(
                    json.dumps(
                        data,
                        ensure_ascii=False,
                        indent=2,
                        default=str,
                    )
                    + "\n"
                )
            else:
                handle.write(str(data) + "\n")
            handle.write("-" * 30 + "\n")
