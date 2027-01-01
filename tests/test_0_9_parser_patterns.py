"""Блок 0.9 (P6, DEBT-328): парсер на декларативных pattern-узлах."""

from __future__ import annotations

import ast
import json
import time
from pathlib import Path

import pytest

from griga.config import Config, PerceptionConfig
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.perception.pattern_bank import (
    clear_pattern_bank_cache,
    load_pattern_bank,
)
from griga.perception.pattern_nodes import (
    DEFAULT_PATTERNS_PATH,
    PATTERN_KINDS,
    PATTERN_SCHEMA,
    load_pattern_graph,
    load_patterns_from_graph,
    pattern_from_node,
    pattern_to_metadata,
    sync_pattern_nodes,
)
from griga.perception.parser import PerceptionParser
from griga.storage.memory import MemoryStorage

ROOT = Path(__file__).resolve().parents[1]


def _parser(**kwargs):
    return PerceptionParser(
        Config(perception=PerceptionConfig(use_syntax=False)), **kwargs
    )


def test_node_type_pattern_exists():
    assert NodeType.PATTERN.value == "pattern"
    assert "pattern" in {item.value for item in NodeType}


def test_load_pattern_graph_in_memory_system_nodes():
    graph = load_pattern_graph()
    assert isinstance(graph.storage, MemoryStorage)
    assert graph.owner_id is None and graph.system_context is True
    nodes = [node for node in graph.nodes.values()]
    assert nodes
    assert all(node.node_type is NodeType.PATTERN for node in nodes)
    assert all(node.owner_id is None and node.scope == "global" for node in nodes)
    assert all(node.origin == "system" for node in nodes)
    assert all(node.metadata.get("service") is True for node in nodes)
    assert all(node.metadata.get("schema") == PATTERN_SCHEMA for node in nodes)
    assert all(node.metadata.get("kind") in PATTERN_KINDS for node in nodes)
    assert graph.storage.nodes == graph.nodes


def test_roundtrip_and_file_specs_match():
    bank = load_pattern_bank()
    graph = load_pattern_graph()
    specs = load_patterns_from_graph(graph)
    assert len(specs) == len(bank.patterns) >= 100
    raw = json.loads(DEFAULT_PATTERNS_PATH.read_text(encoding="utf-8"))
    assert raw["schema"] == "griga.parser_patterns.v1"
    assert len(raw["patterns"]) == len(specs)
    by_id = {spec.id: spec for spec in specs}
    for item in raw["patterns"]:
        spec = by_id[item["id"]]
        assert spec.kind == item["kind"]
        node = next(
            node
            for node in graph.nodes.values()
            if node.metadata.get("pattern_id") == item["id"]
        )
        assert pattern_from_node(node).id == item["id"]
        assert pattern_to_metadata(spec, order=spec.order)["pattern_id"] == item["id"]


def test_validation_errors(tmp_path):
    bad_kind = tmp_path / "bad_kind.json"
    bad_kind.write_text(
        json.dumps(
            {
                "schema": "griga.parser_patterns.v1",
                "patterns": [
                    {
                        "id": "lex.x",
                        "kind": "unknown",
                        "language": "ru",
                        "priority": 1,
                        "enabled": True,
                        "match": {},
                        "emit": {},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_pattern_graph(bad_kind)

    dup = tmp_path / "dup.json"
    item = {
        "id": "lex.x",
        "kind": "lexicon",
        "language": "ru",
        "priority": 1,
        "enabled": True,
        "match": {"section": "x"},
        "emit": {"role": "value", "value": ["a"], "value_type": "frozenset"},
    }
    dup.write_text(
        json.dumps(
            {"schema": "griga.parser_patterns.v1", "patterns": [item, item]}
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_pattern_graph(dup)

    bad_regex = tmp_path / "bad_regex.json"
    bad_regex.write_text(
        json.dumps(
            {
                "schema": "griga.parser_patterns.v1",
                "patterns": [
                    {
                        "id": "regex.x",
                        "kind": "regex",
                        "language": "ru",
                        "priority": 1,
                        "enabled": True,
                        "match": {"pattern": "(", "flags": [], "purpose": "_X"},
                        "emit": {"role": "regex", "purpose": "_X"},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_pattern_graph(bad_regex)

    with pytest.raises(ValueError):
        pattern_from_node(Node("x", NodeType.CONCEPT))


def test_sync_is_idempotent(tmp_path):
    source = json.loads(DEFAULT_PATTERNS_PATH.read_text(encoding="utf-8"))
    sample = {
        "schema": source["schema"],
        "bank_version": source["bank_version"],
        "language": "ru",
        "source": "parser_patterns.json",
        "patterns": [
            {
                "id": "lex.custom",
                "kind": "lexicon",
                "language": "ru",
                "priority": 1,
                "enabled": True,
                "match": {"section": "custom"},
                "emit": {
                    "role": "value",
                    "value": ["a", "b"],
                    "value_type": "frozenset",
                },
            }
        ],
    }
    path = tmp_path / "patterns.json"
    path.write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")
    graph = load_pattern_graph(path)
    first = sync_pattern_nodes(graph, path)
    assert first.created == 0 and first.updated == 0 and first.unchanged == 1
    sample["patterns"][0]["priority"] = 5
    path.write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")
    second = sync_pattern_nodes(graph, path)
    assert second.updated == 1 and second.total == 1
    graph2 = load_pattern_graph(path)
    report = sync_pattern_nodes(graph2, path)
    assert report.unchanged == 1


def test_bank_cache_invalidates_on_file_change(tmp_path):
    clear_pattern_bank_cache()
    source = json.loads(DEFAULT_PATTERNS_PATH.read_text(encoding="utf-8"))
    path = tmp_path / "bank.json"
    path.write_text(json.dumps(source, ensure_ascii=False), encoding="utf-8")
    first = load_pattern_bank(path)
    again = load_pattern_bank(path)
    assert again is first
    source["patterns"].append(
        {
            "id": "lex.cache_probe",
            "kind": "lexicon",
            "language": "ru",
            "priority": 9999,
            "enabled": True,
            "match": {"section": "cache_probe"},
            "emit": {
                "role": "value",
                "value": ["проверка"],
                "value_type": "frozenset",
            },
        }
    )
    time.sleep(0.01)
    path.write_text(json.dumps(source, ensure_ascii=False), encoding="utf-8")
    second = load_pattern_bank(path)
    assert second is not first
    assert "проверка" in second.lexicon("cache_probe")


def test_changing_pattern_node_changes_parse_without_code_edits():
    default_parser = _parser()
    assert default_parser.parse("шалом").markers.greeting is None

    graph = load_pattern_graph()
    for node in graph.nodes.values():
        pid = node.metadata.get("pattern_id")
        if pid == "lexicon.greetings":
            node.metadata["emit"]["value"].append("шалом")
            graph.storage.save_node(node)
        elif pid == "lexicon.greeting_lemmas":
            node.metadata["emit"]["value"].append("шалом")
            graph.storage.save_node(node)
    bank = load_pattern_bank(graph=graph)
    custom = _parser(patterns=bank)
    assert custom.parse("шалом").markers.greeting == "шалом"


def test_disabled_pattern_turns_rule_off():
    default_parser = _parser()
    assert default_parser.parse("привет").markers.greeting is not None
    graph = load_pattern_graph()
    for node in graph.nodes.values():
        if node.metadata.get("pattern_id") == "lexicon.greetings":
            node.metadata["enabled"] = False
            graph.storage.save_node(node)
        if node.metadata.get("pattern_id") == "lexicon.greeting_lemmas":
            node.metadata["enabled"] = False
            graph.storage.save_node(node)
    bank = load_pattern_bank(graph=graph)
    custom = _parser(patterns=bank)
    assert custom.parse("привет").markers.greeting is None


def _docstring_ids(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ) and node.body:
            first = node.body[0]
            if (
                isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)
            ):
                ids.add(id(first.value))
    return ids


def test_parser_sources_have_no_hardcoded_regex_or_russian_tables():
    for relative in ("griga/perception/parser.py", "griga/perception/deep_parser.py"):
        source = (ROOT / relative).read_text(encoding="utf-8")
        assert "re.compile" not in source, relative
        tree = ast.parse(source)
        docs = _docstring_ids(tree)
        cyrillic_constants = [
            (node.lineno, node.value)
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docs
            and any("А" <= ch <= "я" or ch in "Ёё" for ch in node.value)
        ]
        assert cyrillic_constants == [], (
            relative,
            cyrillic_constants[:20],
            len(cyrillic_constants),
        )
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr not in {"compile", "search", "match", "split", "findall", "sub"}:
                continue
            for arg in node.args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    assert not any(
                        "А" <= ch <= "я" or ch in "Ёё" for ch in arg.value
                    ), (relative, node.lineno, arg.value)


def test_runtime_words_live_in_pattern_data():
    bank = load_pattern_bank()
    assert bank.constant("_RUNTIME_THIS_WORD") == "это"
    assert bank.constant("_RUNTIME_PREPOSITION_V_SPACE") == "в "
    assert len(bank.patterns) >= 200
    graph = load_pattern_graph()
    ids = {node.metadata.get("pattern_id") for node in graph.nodes.values()}
    for pid in (
        "lexicon.runtime_this_word",
        "lexicon.runtime_property_word",
        "lexicon.runtime_have_relation",
        "lexicon.runtime_if_word",
    ):
        assert pid in ids, pid
