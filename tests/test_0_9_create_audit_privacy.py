"""Блок 0.9 (P4): create-аудит без сырых metadata/source."""

from __future__ import annotations

import json
import uuid

from griga.graph.edge import Edge, RelationType
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node, NodeType
from griga.memory.retention import delete_user_data
from griga.storage.memory import MemoryStorage


def test_create_node_audit_has_no_raw_metadata_or_name():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    node = graph.add_node(
        Node(
            "личное имя",
            NodeType.CONCEPT,
            scope="global",
            origin="system",
            metadata={
                "source": "сырая личная фраза",
                "phrase": "ещё текст",
                "description": "секрет",
            },
        )
    )
    event = next(
        item
        for item in storage.events
        if item["action"] == "create" and str(item["entity_id"]) == str(node.id)
    )
    serialized = json.dumps(event, ensure_ascii=False, default=str)
    assert "сырая личная фраза" not in serialized
    assert "ещё текст" not in serialized
    assert "секрет" not in serialized
    assert "личное имя" not in serialized
    after = event["after"]
    assert "metadata" not in after
    assert "name" not in after
    assert after["metadata_keys"] == ["description", "phrase", "source"]
    assert len(after["metadata_sha256"]) == 64
    assert event["source"] == "redacted"


def test_create_edge_audit_has_no_raw_metadata_or_phrase():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    a = graph.add_node(Node("A", scope="global", origin="system"))
    b = graph.add_node(Node("B", scope="global", origin="system"))
    edge = graph.add_edge(
        Edge(
            source_id=a.id,
            target_id=b.id,
            relation_type=RelationType.IS_A,
            weight=0.5,
            scope="global",
            origin="system",
            metadata={"source": "сырая личная фраза", "label": "метка"},
        )
    )
    event = next(
        item
        for item in storage.events
        if item["action"] == "create" and str(item["entity_id"]) == str(edge.id)
    )
    serialized = json.dumps(event, ensure_ascii=False, default=str)
    assert "сырая личная фраза" not in serialized
    assert "метка" not in serialized
    assert event["source"] == "redacted"
    assert event["after"]["relation_type"] == "is_a"
    assert event["after"]["metadata_keys"] == ["label", "source"]
    assert "metadata" not in event["after"]


def test_short_source_codes_are_preserved():
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage, system_context=True)
    for code in ("answer_trace", "gestalt", "dream_replay", "reflection"):
        node = graph.add_node(
            Node(
                f"n_{code}",
                NodeType.EVENT,
                scope="global",
                origin="system",
                metadata={"source": code},
            )
        )
        event = next(
            item
            for item in storage.events
            if str(item["entity_id"]) == str(node.id) and item["action"] == "create"
        )
        assert event["source"] == code


def test_delete_user_removes_pre_existing_raw_create_event_only_for_owner():
    storage = MemoryStorage()
    owner = uuid.uuid4()
    other = uuid.uuid4()
    storage.save_user(owner, "alice")
    storage.save_user(other, "bob")
    graph = KnowledgeGraph(storage, owner_id=owner)
    node = graph.add_node(
        Node("n", NodeType.CONCEPT, owner_id=owner, scope="user", origin="user")
    )
    storage.log_event(
        "node",
        node.id,
        "create",
        after={"metadata": {"source": "сырая личная фраза"}},
        source="сырая личная фраза",
        owner_id=owner,
        scope="user",
    )
    storage.log_event(
        "node",
        uuid.uuid4(),
        "create",
        after={"metadata": {"source": "сырая личная фраза"}},
        source="сырая личная фраза",
        owner_id=other,
        scope="user",
    )
    report = delete_user_data(storage, owner, dry_run=False)
    assert report.remaining_orphans == 0
    remaining = json.dumps(storage.events, ensure_ascii=False, default=str)
    assert "сырая личная фраза" in remaining  # событие другого владельца
    assert not any(event.get("owner_id") == owner for event in storage.events)
