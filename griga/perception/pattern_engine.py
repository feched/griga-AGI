"""Блок 0.9 (DEBT-328): язык-независимый движок сопоставления паттернов.

Не содержит русских слов/регулярок/онтологических таблиц: только
алгоритмы сопоставления и сборки результатов по декларативным
``match``/``emit`` из pattern-узлов.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

from griga.perception.models import Mention, Polarity, Statement


@dataclass
class PatternContext:
    sentence: str
    tree: Any = None
    words: tuple[str, ...] = ()
    morphology: Any = None
    source: str = "user"
    is_first_person: Callable[[str], bool] | None = None
    is_second_person: Callable[[str], bool] | None = None
    clock: Any = None
    bank: Any = None
    extra: dict[str, Any] = field(default_factory=dict)


def _spec_attr(spec: Any, name: str, default: Any = None) -> Any:
    if isinstance(spec, Mapping):
        return spec.get(name, default)
    return getattr(spec, name, default)


def _match_dict(spec: Any) -> dict[str, Any]:
    value = _spec_attr(spec, "match", {})
    return dict(value) if isinstance(value, Mapping) else {}


def _emit_dict(spec: Any) -> dict[str, Any]:
    value = _spec_attr(spec, "emit", {})
    return dict(value) if isinstance(value, Mapping) else {}


def _bank(context: PatternContext, spec: Any = None) -> Any:
    if context.bank is not None:
        return context.bank
    from griga.perception.pattern_bank import current_pattern_bank

    return current_pattern_bank()


def match_lexicon(spec: Any, context: PatternContext) -> list[str]:
    match = _match_dict(spec)
    section = match.get("section") or _spec_attr(spec, "id")
    bank = _bank(context, spec)
    words = bank.lexicon(str(section))
    if match.get("lemma") and context.morphology is not None:
        candidates = []
        for word in context.words:
            norm = context.morphology.normal_form(word)
            candidates.append(norm or word)
        return [word for word in candidates if word in words]
    return [word for word in context.words if word in words]


def match_regex(spec: Any, context: PatternContext) -> re.Match[str] | None:
    match = _match_dict(spec)
    pattern = match.get("pattern")
    if not isinstance(pattern, str):
        return None
    flags = 0
    for name in match.get("flags") or ():
        flags |= getattr(re, str(name), 0)
    return re.search(pattern, context.sentence, flags)


def match_ontology(spec: Any, context: PatternContext) -> bool:
    match = _match_dict(spec)
    needed = match.get("words") or match.get("lemmas") or ()
    wanted = {str(item) for item in needed}
    if wanted:
        return any(word in wanted for word in context.words)
    return bool(match)


def match_syntax(spec: Any, context: PatternContext) -> bool:
    match = _match_dict(spec)
    tokens = match.get("tokens")
    if not isinstance(tokens, list) or context.tree is None:
        return False
    tree_tokens = getattr(context.tree, "tokens", ())
    if len(tokens) > len(tree_tokens):
        return False
    for rule, token in zip(tokens, tree_tokens):
        if not isinstance(rule, Mapping):
            continue
        for key, value in rule.items():
            if getattr(token, str(key), None) != value:
                return False
    return True


def match_frames(spec: Any, context: PatternContext) -> bool:
    match = _match_dict(spec)
    required = match.get("requires") or ()
    if not required:
        return False
    checks = {
        "first_person": bool(
            context.is_first_person and context.is_first_person(context.sentence)
        ),
        "second_person": bool(
            context.is_second_person and context.is_second_person(context.sentence)
        ),
        "question": "?" in context.sentence,
        "source_user": context.source == "user",
    }
    return all(checks.get(str(item), False) for item in required)


MATCHERS: dict[str, Callable[[Any, PatternContext], Any]] = {
    "lexicon": match_lexicon,
    "regex": match_regex,
    "ontology": match_ontology,
    "syntax": match_syntax,
    "frame": match_frames,
}


def match(spec: Any, context: PatternContext) -> Any:
    kind = str(_spec_attr(spec, "kind", ""))
    matcher = MATCHERS.get(kind)
    if matcher is None:
        return None
    return matcher(spec, context)


def emit_statement(
    spec: Any,
    *,
    subject: Mention,
    predicate: str,
    obj: Mention | None = None,
    polarity: Polarity = Polarity.POSITIVE,
) -> Statement:
    return Statement(
        subject=subject,
        predicate=str(predicate),
        object=obj,
        polarity=polarity,
    )


def emit_mention(spec: Any, text: str, **kwargs: Any) -> Mention:
    return Mention(text=text, **kwargs)


def emit(spec: Any, context: PatternContext, **parts: Any) -> Any:
    payload = _emit_dict(spec)
    role = payload.get("role")
    if role == "mention":
        return emit_mention(spec, parts.get("text", context.sentence), **parts)
    if role == "statement":
        return emit_statement(spec, **parts)
    if role == "value":
        return payload.get("value")
    return payload


__all__ = [
    "MATCHERS",
    "PatternContext",
    "emit",
    "emit_mention",
    "emit_statement",
    "match",
    "match_frames",
    "match_lexicon",
    "match_ontology",
    "match_regex",
    "match_syntax",
]
