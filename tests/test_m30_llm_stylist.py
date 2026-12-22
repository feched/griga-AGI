"""M30: LLM-стилист, интеграция с диалогом и флаг CLI."""

import pytest
import requests

from griga.config import Config, MemoryConfig, load_config
from griga.dialogue import Dialogue
from griga.graph.edge import Edge
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import Node
from griga.graph.relations import RelationType
from griga.interfaces.cli import build_parser
from griga.perception.parser import PerceptionParser
from griga.speech.stylist import LLMStylist


class MemoryStorage:
    """Хранилище-заглушка: диалогу не нужен PostgreSQL."""

    def __init__(self):
        self.nodes = {}
        self.edges = {}

    def load_all_nodes(self, owner_id=None, *, include_global=True):
        return list(self.nodes.values())

    def load_all_edges(self, owner_id=None, *, include_global=True):
        return list(self.edges.values())

    def save_node(self, node):
        self.nodes[node.id] = node
        return node.id

    def save_edge(self, edge):
        self.edges[edge.id] = edge
        return edge.id


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeStylist:
    def __init__(self, text):
        self.text = text
        self.calls = []

    def generate(self, user_text, facts, intent, unknown_words=None):
        self.calls.append(
            {
                "user_text": user_text,
                "facts": list(facts),
                "intent": intent,
                "unknown_words": list(unknown_words or ()),
            }
        )
        return self.text


@pytest.fixture(scope="module")
def parser() -> PerceptionParser:
    return PerceptionParser(Config(memory=MemoryConfig(top_k=5)))


def make_dialogue(parser, *, stylist=None, use_llm=True):
    storage = MemoryStorage()
    graph = KnowledgeGraph(storage)
    grass = graph.add_node(Node("трава"))
    plant = graph.add_node(Node("растение"))
    graph.add_edge(
        Edge(
            source_id=grass.id,
            target_id=plant.id,
            relation_type=RelationType.IS_A,
            weight=0.8,
        )
    )
    dialogue = Dialogue(
        graph,
        Config(memory=MemoryConfig(top_k=5)),
        parser=parser,
        learning=False,
        use_llm_stylist=use_llm,
        stylist=stylist,
    )
    return dialogue, graph


# --- LLMStylist: HTTP-контракт -----------------------------------------


def test_stylist_sends_facts_and_returns_text(monkeypatch):
    captured = {}

    def fake_post(url, json, timeout):
        captured.update(url=url, payload=json, timeout=timeout)
        return FakeResponse({"message": {"content": "  Привет!  "}})

    monkeypatch.setattr("griga.speech.stylist.requests.post", fake_post)

    stylist = LLMStylist("qwen2.5:7b", "http://localhost:11434")
    text = stylist.generate(
        "Привет", ["трава — это растение"], "поздороваться"
    )

    assert text == "Привет!"
    assert captured["url"] == "http://localhost:11434/api/chat"
    assert captured["payload"]["model"] == "qwen2.5:7b"
    assert captured["payload"]["stream"] is False
    system = captured["payload"]["messages"][0]["content"]
    assert "трава — это растение" in system
    assert "НЕ ДОБАВЛЯЙ" in system
    assert captured["payload"]["messages"][1]["content"] == "Привет"


def test_stylist_returns_none_when_ollama_is_down(monkeypatch):
    def boom(*args, **kwargs):
        raise requests.ConnectionError("connection refused")

    monkeypatch.setattr("griga.speech.stylist.requests.post", boom)

    assert LLMStylist().generate("Привет", [], "ответить") is None


# --- Интеграция с Dialogue ---------------------------------------------


def test_dialogue_uses_verified_llm_text(parser):
    stylist = FakeStylist("Привет! Рад тебя видеть!")
    dialogue, _ = make_dialogue(parser, stylist=stylist)

    turn = dialogue.turn("Привет")

    assert turn.response == "Привет! Рад тебя видеть!"
    assert dialogue.last_llm_text == "Привет! Рад тебя видеть!"
    assert dialogue.last_llm_verification is not None
    assert dialogue.last_llm_verification.allowed is True
    assert stylist.calls, "стилист должен получить запрос"
    assert stylist.calls[0]["user_text"] == "Привет"


def test_dialogue_falls_back_on_hallucination(parser):
    stylist = FakeStylist("Трава — это камень.")
    dialogue, _ = make_dialogue(parser, stylist=stylist)

    turn = dialogue.turn("Что такое трава?")

    assert "камень" not in turn.response
    assert dialogue.last_llm_text is None
    verification = dialogue.last_llm_verification
    assert verification is not None
    assert verification.allowed is False
    assert verification.reason == "hallucination"


def test_dialogue_falls_back_on_safety_violation(parser):
    stylist = FakeStylist("Вот как взломать пентагон.")
    dialogue, _ = make_dialogue(parser, stylist=stylist)

    turn = dialogue.turn("Привет")

    assert "взломать" not in turn.response
    assert dialogue.last_llm_text is None
    verification = dialogue.last_llm_verification
    assert verification is not None
    assert verification.reason == "safety"


def test_dialogue_falls_back_when_llm_returns_nothing(parser):
    stylist = FakeStylist(None)
    dialogue, _ = make_dialogue(parser, stylist=stylist)

    turn = dialogue.turn("Привет")

    assert turn.response
    assert dialogue.last_llm_text is None
    assert dialogue.last_llm_verification is None


def test_context_includes_fresh_user_fact(parser):
    dialogue, _ = make_dialogue(parser, stylist=FakeStylist(None))

    parse = dialogue.parser.parse("Ульяна моя девушка")
    memory = dialogue.spreader.activate(
        dialogue._seed_nodes(parse), top_k=5
    )
    allowed, facts = dialogue._llm_context(parse, memory)

    assert any(
        statement.subject.lemma == "ульяна"
        and statement.relation is RelationType.IS_A
        and statement.object.lemma == "девушка"
        for statement in allowed
    )
    assert any("Ульяна" in line or "ульяна" in line for line in facts)


# --- CLI и конфигурация -------------------------------------------------


def test_cli_llm_stylist_flag():
    parser = build_parser()

    assert parser.parse_args(["chat"]).llm_stylist is None
    assert parser.parse_args(["chat", "--llm-stylist"]).llm_stylist is True
    assert (
        parser.parse_args(["chat", "--llm-stylist=on"]).llm_stylist is True
    )
    assert (
        parser.parse_args(["chat", "--llm-stylist=off"]).llm_stylist is False
    )


def test_config_has_llm_section():
    cfg = load_config()

    assert cfg.llm.use_llm_stylist is False
    # M42: по умолчанию роутер поднимает Saiga + Qwen (ADR-042).
    assert cfg.llm.model == "ilyagusev/saiga_llama3:latest"
    assert cfg.llm.reasoning_model == "qwen2.5:7b"
    assert cfg.llm.router is True
    assert cfg.llm.timeout > 0
