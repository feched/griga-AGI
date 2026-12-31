"""Блок 0.4: Environment и BackgroundLoop — только интерфейсы и заглушки."""

from griga.environment.protocols import (
    BackgroundLoop,
    Environment,
    EnvironmentEvent,
    LoopReport,
)
from griga.environment.stubs import ManualEnvironment, NoopBackgroundLoop

__all__ = [
    "BackgroundLoop",
    "Environment",
    "EnvironmentEvent",
    "LoopReport",
    "ManualEnvironment",
    "NoopBackgroundLoop",
]
