"""Трассировка ходов диалога в ``logs/`` (M30.2).

Каждая сессия ``Dialogue`` с включённой трассировкой получает отдельный
текстовый файл: по нему видно, как парсер понял реплику, какой интент
выбрало ядро, какой план ответа построил realizer и почему Верификатор
пропустил или отклонил ответ.

Логи содержат личные диалоги, поэтому каталог ``logs/`` добавлен в
``.gitignore`` и никогда не коммитится.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from griga.session.time_provider import SystemTimeProvider, TimeProvider


# Логи всегда лежат в корне проекта, а не в текущем каталоге запуска.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LOG_DIR = PROJECT_ROOT / "logs"

TRACE_SCHEMA = "griga.trace.v1"
_SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9_.:/+-]+$")
_MAX_DEPTH = 5
_MAX_LIST_ITEMS = 100
_MAX_DICT_ITEMS = 50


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


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _text_digest(value: Any) -> dict[str, Any]:
    text = "" if value is None else str(value)
    return {"text_len": len(text), "text_sha256": _sha256_text(text)}


def _safe_str(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    if len(value) <= 64 and _SAFE_TOKEN_RE.match(value):
        return value
    return {"len": len(value), "sha256": _sha256_text(value)}


def _sanitize(value: Any, depth: int = 0) -> Any:
    """Общий санитайзер: коды/числа остаются, длинные строки — len+sha256."""
    if depth > _MAX_DEPTH:
        return {"truncated": True, "reason": "depth"}
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return _safe_str(value)
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for index, (key, item) in enumerate(value.items()):
            if index >= _MAX_DICT_ITEMS:
                break
            result[str(key)] = _sanitize(item, depth + 1)
        return result
    if isinstance(value, (list, tuple, set)):
        items = list(value)
        return [
            _sanitize(item, depth + 1)
            for item in items[:_MAX_LIST_ITEMS]
        ]
    return _safe_str(str(value))


def _as_text(data: Any) -> str:
    if data is None:
        return ""
    return data if isinstance(data, str) else str(data)


def _violation_code(item: Any) -> str:
    text = item if isinstance(item, str) else str(item)
    head = text.split(":", 1)[0].strip()
    return head or "violation"


def _sanitize_data(event: str, data: Any) -> dict[str, Any]:
    """Редактирует payload события по таблице контракта 0.4 (§4.3)."""
    if event == "USER_INPUT":
        return _text_digest(data)
    if event == "TURN_MODE":
        if isinstance(data, str):
            if data in {"dialogue", "ingest"}:
                return {"mode": data}
            return {"value": _safe_str(data)}
        if isinstance(data, dict):
            return _sanitize(data)
        return {"value": _sanitize(data)}
    if event == "PARSER_NODES":
        items = list(data) if isinstance(data, (list, tuple)) else []
        types: dict[str, int] = {}
        for item in items:
            if isinstance(item, dict):
                node_type = str(item.get("type") or "unknown")
                types[node_type] = types.get(node_type, 0) + 1
        return {"count": len(items), "types": types}
    if event == "PARSER_STATEMENTS":
        items = list(data) if isinstance(data, (list, tuple)) else []
        relations: dict[str, int] = {}
        questions = 0
        for item in items:
            if isinstance(item, dict):
                relation = str(item.get("r") or "unknown")
                relations[relation] = relations.get(relation, 0) + 1
                if item.get("question"):
                    questions += 1
        return {"count": len(items), "relations": relations, "questions": questions}
    if event == "PARSER_MARKERS":
        if not isinstance(data, dict):
            return {"value": _sanitize(data)}
        scalars: dict[str, Any] = {}
        complex_keys: list[str] = []
        for key, value in data.items():
            if isinstance(value, (str, bool, int, float)) or value is None:
                scalars[str(key)] = _safe_str(value) if isinstance(value, str) else value
            else:
                complex_keys.append(str(key))
        if complex_keys and not scalars:
            return {"keys": sorted(str(key) for key in data.keys())}
        return scalars
    if event == "PARSER_ERROR":
        if isinstance(data, dict):
            result: dict[str, Any] = {}
            for key in ("code", "message", "kind", "type"):
                if key in data:
                    result[key] = _sanitize(data.get(key))
            if not result:
                result = _sanitize(data)
            return result
        return {"value": _sanitize(data)}
    if event == "GRAPH_APPLIED":
        if isinstance(data, dict):
            return {
                key: _sanitize(data.get(key))
                for key in ("nodes", "edges", "conflicts")
                if key in data
            }
        return {"value": _sanitize(data)}
    if event == "ACTIVATION":
        items = list(data) if isinstance(data, (list, tuple)) else []
        payload_items: list[dict[str, Any]] = []
        max_activation = 0.0
        for item in items:
            if not isinstance(item, dict):
                continue
            try:
                activation = float(item.get("activation") or 0.0)
            except (TypeError, ValueError):
                activation = 0.0
            payload_items.append(
                {
                    "type": str(item.get("type") or "unknown"),
                    "activation": round(activation, 4),
                }
            )
            if activation > max_activation:
                max_activation = activation
        return {
            "count": len(items),
            "items": payload_items,
            "max_activation": round(max_activation, 4),
        }
    if event == "INTENT":
        if isinstance(data, str):
            return {"value": data[:64]}
        if isinstance(data, dict):
            return _sanitize(data)
        return {"value": _sanitize(data)}
    if event in {
        "SYMBOLIC_RESPONSE",
        "FINAL_RESPONSE",
    }:
        return _text_digest(data)
    if event == "VERIFIER_RESULT":
        if not isinstance(data, dict):
            return {"value": _sanitize(data)}
        violations = data.get("violations")
        violation_list = (
            list(violations) if isinstance(violations, (list, tuple)) else []
        )
        message = data.get("message")
        result = {
            "allowed": bool(data.get("allowed")),
            "reason": _sanitize(data.get("reason")),
            "message_len": len(_as_text(message)),
            "message_sha256": _sha256_text(_as_text(message)),
            "violations_count": len(violation_list),
            "violation_codes": [
                _violation_code(item) for item in violation_list
            ],
        }
        if "attempt" in data:
            result["attempt"] = _sanitize(data.get("attempt"))
        return result
    if event == "VERIFIER_DROP":
        if not isinstance(data, dict):
            return {"value": _sanitize(data)}
        dropped = data.get("dropped_sentences")
        text = data.get("text")
        return {
            "dropped_count": (
                len(dropped) if isinstance(dropped, (list, tuple)) else 0
            ),
            "text_len": len(_as_text(text)),
        }
    if event == "RESPONSE_PLAN":
        if not isinstance(data, dict):
            return {"value": _sanitize(data)}
        # include_text=false: только счётчики/коды (без имён и лемм)
        return {
            "schema": _sanitize(data.get("schema")),
            "intent": _sanitize(data.get("intent")),
            "construction_id": _sanitize(data.get("construction_id")),
            "backend": _sanitize(data.get("backend")),
            "fallback": _sanitize(data.get("fallback")),
            "claims_count": _sanitize(data.get("claims_count")),
            "epistemic_counts": _sanitize(data.get("epistemic_counts")),
            "in_text_count": _sanitize(data.get("in_text_count")),
            "dropped_count": _sanitize(data.get("dropped_count")),
            "tone": _sanitize(data.get("tone")),
            "effort": _sanitize(data.get("effort")),
        }
    if event == "REALIZER_FALLBACK":
        if not isinstance(data, dict):
            return {"value": _sanitize(data)}
        return {
            key: _sanitize(data.get(key))
            for key in (
                "reason",
                "has_topic",
                "construction_id",
                "epistemic_counts",
                "allowed",
                "verifier_reason",
            )
            if key in data
        }
    if event == "ANSWER_TRACE":
        if not isinstance(data, dict):
            return {"value": _sanitize(data)}
        result: dict[str, Any] = {}
        for key in (
            "schema",
            "intent",
            "construction_id",
            "turn_id",
            "answer_source",
            "claims_total",
            "claims_supported",
            "claims_unsupported",
            "claims_contradicted",
            "claims_stale",
            "claims_soft",
            "claims_dropped",
            "has_unsupported",
            "epistemic_counts",
            "claim_hashes",
            "stored_claims",
            "other_claims_count",
            "fallback",
        ):
            if key not in data:
                continue
            value = data.get(key)
            if key == "claim_hashes" and isinstance(value, (list, tuple)):
                result[key] = [
                    item
                    if (
                        isinstance(item, str)
                        and item.startswith("sha256:")
                        and len(item) <= 71
                    )
                    else _sanitize(item)
                    for item in value
                ]
            else:
                result[key] = _sanitize(value)
        return result
    if event == "DEEP_PARSE":
        if isinstance(data, dict):
            return {
                key: _sanitize(data.get(key))
                for key in ("sentences", "facts")
                if key in data
            }
        return {"value": _sanitize(data)}
    if event == "REFLECTION" and isinstance(data, dict):
        return _sanitize(data)
    # Неизвестные/новые шаги — общий санитайзер.
    if isinstance(data, dict):
        return _sanitize(data)
    if isinstance(data, list):
        return {"items": _sanitize(data)}
    return {"value": _sanitize(data)}


def _json_compatible(value: Any) -> Any:
    """Приводит payload к JSON-объекту (для include_text=true)."""
    serialized = json.dumps(value, ensure_ascii=False, default=str)
    return json.loads(serialized)


class StructuredLogger:
    """Пишет шаги диалога в ``logs/session_<ts>.jsonl`` (schema v1)."""

    def __init__(
        self,
        log_dir: str | os.PathLike[str] = DEFAULT_LOG_DIR,
        *,
        clock: TimeProvider | None = None,
        session_id: str | None = None,
        channel: str | None = None,
        include_text: bool = False,
        max_event_chars: int = 8192,
        base_name: str | None = None,
    ) -> None:
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.clock: TimeProvider = clock or SystemTimeProvider()
        self.session_id = session_id
        self.channel = channel
        self.include_text = bool(include_text)
        self.max_event_chars = int(max_event_chars)
        if base_name is None:
            started = self.clock.now()
            base_name = f"session_{started:%Y-%m-%d_%H-%M-%S}"
        self.filepath = self._unique_path(base_name)
        self.seq = 0
        self.turn = 0
        self._prev_ts: datetime | None = None
        self.filepath.touch()

    def _unique_path(self, base: str) -> Path:
        path = self.log_dir / f"{base}.jsonl"
        counter = 2
        while path.exists():
            path = self.log_dir / f"{base}_{counter}.jsonl"
            counter += 1
        return path

    def _payload(self, event: str, data: Any) -> dict[str, Any]:
        if self.include_text:
            converted = _json_compatible(data)
            if isinstance(converted, dict):
                return converted
            if isinstance(converted, list):
                return {"items": converted}
            return {"value": converted}
        return _sanitize_data(event, data)

    def log(self, step: str, data: Any) -> None:
        self.seq += 1
        event = str(step).upper()
        if event == "USER_INPUT":
            self.turn += 1
        now = self.clock.now()
        if self._prev_ts is None:
            dt_ms = 0
        else:
            dt_ms = max(
                0, int(round((now - self._prev_ts).total_seconds() * 1000))
            )
        self._prev_ts = now
        payload = self._payload(event, data)
        record = {
            "schema": TRACE_SCHEMA,
            "seq": self.seq,
            "ts": now.isoformat(),
            "session_id": self.session_id,
            "channel": self.channel,
            "turn": self.turn,
            "event": event,
            "dt_ms": dt_ms,
            "data": payload,
        }
        line = json.dumps(record, ensure_ascii=False, default=str)
        if len(line) > self.max_event_chars:
            original_len = len(line)
            record["data"] = {
                "truncated": True,
                "original_chars": original_len,
            }
            line = json.dumps(record, ensure_ascii=False, default=str)
            if len(line) > self.max_event_chars:
                record["data"] = {"truncated": True}
                line = json.dumps(record, ensure_ascii=False, default=str)
        with self.filepath.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    def close(self) -> None:
        """Совместимость с интерфейсом логгера."""


class SessionLogger:
    """Композит: текстовый TraceLogger + структурированный JSONL."""

    def __init__(
        self,
        log_dir: str | os.PathLike[str] = DEFAULT_LOG_DIR,
        *,
        clock: TimeProvider | None = None,
        session_id: str | None = None,
        channel: str | None = None,
        include_text: bool = False,
        max_event_chars: int = 8192,
    ) -> None:
        self.text = TraceLogger(log_dir)
        self.structured = StructuredLogger(
            log_dir,
            clock=clock,
            session_id=session_id,
            channel=channel,
            include_text=include_text,
            max_event_chars=max_event_chars,
            base_name=self.text.filepath.stem,
        )

    @property
    def filepath(self) -> Path:
        return self.text.filepath

    @property
    def jsonl_path(self) -> Path:
        return self.structured.filepath

    def log(self, step: str, data: Any) -> None:
        self.text.log(step, data)
        self.structured.log(step, data)

    def close(self) -> None:
        self.text.close() if hasattr(self.text, "close") else None
        self.structured.close()
