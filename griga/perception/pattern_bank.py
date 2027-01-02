"""Блок 0.9 (DEBT-328): банк паттернов парсера (кэш, компиляция regex)."""

from __future__ import annotations

import contextvars
import re
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Mapping

from griga.graph.graph import KnowledgeGraph
from griga.perception.pattern_nodes import (
    DEFAULT_PATTERNS_PATH,
    PATTERN_BANK_VERSION,
    PatternSpec,
    load_patterns_from_graph,
)


_MISSING = object()


class _EmptyValue:
    """Пустое значение отключённого lexicon-паттерна: итерируется, но пусто."""

    def __iter__(self):
        return iter(())

    def __len__(self) -> int:
        return 0

    def __contains__(self, item) -> bool:
        return False

    def get(self, key, default=None):
        return default

    def keys(self):
        return ()

    def values(self):
        return ()

    def items(self):
        return ()


def _empty_for_kind(kind: str) -> Any:
    return _EmptyValue()


def _normalize_name(name: str) -> str:
    return str(name).strip().lstrip("_").lower()


def _compile_flags(flags: Any) -> int:
    if isinstance(flags, int):
        return flags
    mapping = {
        "IGNORECASE": re.IGNORECASE,
        "MULTILINE": re.MULTILINE,
        "DOTALL": re.DOTALL,
        "VERBOSE": re.VERBOSE,
    }
    value = 0
    if isinstance(flags, (list, tuple)):
        for item in flags:
            if item not in mapping:
                raise ValueError(f"parser pattern: unknown regex flag {item!r}")
            value |= mapping[str(item)]
    return value


def _decode_value(emit: Mapping[str, Any]) -> Any:
    value = emit.get("value")
    value_type = emit.get("value_type")
    if value_type == "frozenset":
        return frozenset(value or ())
    if value_type == "tuple":
        return tuple(value or ())
    if value_type == "dict":
        return dict(value or {})
    if value_type == "list":
        return list(value or ())
    return value


class PatternBank:
    """Неизменяемое представление банка паттернов с индексами."""

    def __init__(
        self,
        patterns: tuple[PatternSpec, ...],
        *,
        version: str = PATTERN_BANK_VERSION,
        language: str = "ru",
    ) -> None:
        self._patterns = tuple(patterns)
        self.version = version
        self.language = language
        self._values: dict[str, Any] = {}
        self._regex: dict[str, re.Pattern[str]] = {}
        self._templates: dict[str, tuple[str, int]] = {}
        self._lexicon_maps: dict[str, dict[str, Any]] = {}
        self._by_kind: dict[str, tuple[PatternSpec, ...]] = {}
        self._disabled: dict[str, str] = {}
        ordered = sorted(
            self._patterns,
            key=lambda item: (item.order, item.priority, item.id),
        )
        by_kind: dict[str, list[PatternSpec]] = {}
        for spec in ordered:
            if not spec.enabled:
                if spec.kind == "regex":
                    purpose = (
                        spec.match.get("purpose")
                        or spec.emit.get("purpose")
                        or spec.id
                    )
                    self._disabled[_normalize_name(str(purpose))] = "regex"
                else:
                    section = spec.match.get("section") or spec.id
                    self._disabled[_normalize_name(str(section))] = spec.kind
                    name_key = spec.match.get("name")
                    if name_key:
                        self._disabled[_normalize_name(str(name_key))] = spec.kind
                continue
            by_kind.setdefault(spec.kind, []).append(spec)
            if spec.kind == "regex":
                purpose = (
                    spec.match.get("purpose")
                    or spec.emit.get("purpose")
                    or spec.id
                )
                key = _normalize_name(str(purpose))
                pattern = spec.match.get("pattern")
                flags = _compile_flags(spec.match.get("flags") or [])
                if spec.match.get("template"):
                    self._templates[key] = (str(pattern), flags)
                else:
                    self._regex.setdefault(key, re.compile(str(pattern), flags))
            else:
                section = spec.match.get("section") or spec.id
                key = _normalize_name(str(section))
                value = _decode_value(spec.emit)
                self._values[key] = value
                name_key = spec.match.get("name")
                if name_key:
                    self._values[_normalize_name(str(name_key))] = value
                if isinstance(value, dict):
                    self._lexicon_maps[key] = value
        self._by_kind = {
            kind: tuple(items) for kind, items in by_kind.items()
        }

    @property
    def patterns(self) -> tuple[PatternSpec, ...]:
        return self._patterns

    def value(self, name: str, default: Any = None) -> Any:
        key = _normalize_name(name)
        if key in self._values:
            return self._values[key]
        if key in self._regex:
            return self._regex[key]
        if key in self._templates:
            pattern, flags = self._templates[key]
            return re.compile(pattern, flags)
        if key in self._disabled:
            if self._disabled[key] == "regex":
                return re.compile(r"(?!)")
            return _empty_for_kind(self._disabled[key])
        return default

    def require_value(self, name: str) -> Any:
        value = self.value(name, _MISSING)
        if value is _MISSING:
            raise KeyError(f"parser pattern constant not found: {name}")
        return value

    def constant(self, name: str, default: Any = None) -> Any:
        return self.value(name, default)

    def lexicon(self, section: str) -> frozenset[str]:
        value = self.require_value(section)
        if isinstance(value, dict):
            return frozenset(str(key) for key in value)
        if isinstance(value, (frozenset, set, tuple, list)):
            return frozenset(str(item) for item in value)
        if isinstance(value, str):
            return frozenset({value})
        return frozenset()

    def lexicon_map(self, section: str) -> Mapping[str, Any]:
        key = _normalize_name(section)
        value = self.require_value(section)
        _ = key
        if isinstance(value, dict):
            return dict(value)
        return dict(self._lexicon_maps.get(key, {}))

    def regex(self, purpose: str) -> re.Pattern[str]:
        key = _normalize_name(purpose)
        compiled = self._regex.get(key)
        if compiled is None:
            if key in self._templates:
                pattern, flags = self._templates[key]
                compiled = re.compile(pattern, flags)
                self._regex[key] = compiled
            else:
                raise KeyError(f"parser pattern regex not found: {purpose}")
        return compiled

    def regex_from_template(
        self, purpose: str, flags: Any = None, **values: Any
    ) -> re.Pattern[str]:
        key = _normalize_name(purpose)
        template = self._templates.get(key)
        if template is None:
            raise KeyError(f"parser pattern template not found: {purpose}")
        pattern, default_flags = template
        escaped = {name: re.escape(str(value)) for name, value in values.items()}
        compiled = re.compile(
            pattern.format(**escaped),
            _compile_flags(flags) if flags is not None else default_flags,
        )
        return compiled

    def ontology(self) -> tuple[PatternSpec, ...]:
        return self._by_kind.get("ontology", ())

    def syntax_rules(self) -> tuple[PatternSpec, ...]:
        return self._by_kind.get("syntax", ())

    def frames(self) -> tuple[PatternSpec, ...]:
        return self._by_kind.get("frame", ())


_FILE_CACHE: dict[tuple[str, int, int], PatternBank] = {}


def _build_bank(specs: tuple[PatternSpec, ...], *, language: str = "ru") -> PatternBank:
    return PatternBank(specs, language=language)


def _read_file_specs(path: Path) -> tuple[PatternSpec, ...]:
    from griga.perception.pattern_nodes import _read_pattern_file

    return tuple(_read_pattern_file(path))


def load_pattern_bank(
    path: str | Path | None = None,
    *,
    graph: KnowledgeGraph | None = None,
) -> PatternBank:
    if graph is not None:
        specs = load_patterns_from_graph(graph)
        return _build_bank(specs)
    file_path = Path(path) if path is not None else DEFAULT_PATTERNS_PATH
    resolved = file_path.resolve()
    stat = resolved.stat()
    key = (str(resolved), int(stat.st_mtime_ns), int(stat.st_size))
    cached = _FILE_CACHE.get(key)
    if cached is not None:
        return cached
    bank = _build_bank(_read_file_specs(resolved))
    # Инвалидация старого ключа того же пути при изменении файла.
    for old_key in list(_FILE_CACHE):
        if old_key[0] == str(resolved) and old_key != key:
            _FILE_CACHE.pop(old_key, None)
    _FILE_CACHE[key] = bank
    return bank


def clear_pattern_bank_cache() -> None:
    _FILE_CACHE.clear()


_ACTIVE_BANK: contextvars.ContextVar[PatternBank | None] = contextvars.ContextVar(
    "griga_active_pattern_bank", default=None
)
_DEFAULT_BANK: PatternBank | None = None


def current_pattern_bank() -> PatternBank:
    bank = _ACTIVE_BANK.get()
    if bank is not None:
        return bank
    global _DEFAULT_BANK
    if _DEFAULT_BANK is None:
        _DEFAULT_BANK = load_pattern_bank()
    return _DEFAULT_BANK


@contextmanager
def use_pattern_bank(bank: PatternBank | None) -> Iterator[PatternBank]:
    active = bank if bank is not None else load_pattern_bank()
    token = _ACTIVE_BANK.set(active)
    try:
        yield active
    finally:
        _ACTIVE_BANK.reset(token)


def constant(name: str, default: Any = None) -> Any:
    return current_pattern_bank().value(name, default)


def regex(purpose: str) -> re.Pattern[str]:
    return current_pattern_bank().regex(purpose)


def lexicon(section: str) -> frozenset[str]:
    return current_pattern_bank().lexicon(section)


def with_parser_patterns(func):
    """Декоратор: активирует self.patterns на время вызова parse()."""
    import functools

    @functools.wraps(func)
    def wrapper(self, *args, **kwargs):
        bank = getattr(self, "patterns", None) or load_pattern_bank()
        token = _ACTIVE_BANK.set(bank)
        try:
            return func(self, *args, **kwargs)
        finally:
            _ACTIVE_BANK.reset(token)

    return wrapper


__all__ = [
    "PatternBank",
    "clear_pattern_bank_cache",
    "constant",
    "current_pattern_bank",
    "lexicon",
    "load_pattern_bank",
    "regex",
    "use_pattern_bank",
    "with_parser_patterns",
]
