"""Общие слэш-команды для CLI-интерфейсов (блок 0.4)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AgentCommand:
    name: str
    argument: str = ""


def parse_command(text: str) -> AgentCommand | None:
    """``/status 5`` → AgentCommand, обычный текст → None."""
    stripped = text.strip()
    if not stripped.startswith("/"):
        return None
    head, _, tail = stripped.partition(" ")
    return AgentCommand(head.casefold(), tail.strip())
