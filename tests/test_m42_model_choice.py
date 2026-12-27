"""M42: битва моделей и роутер Saiga/Qwen (ADR-042).

Бенчмарк (4 промпта, один и тот же граф и seed-текст) дал:

* Qwen 2.5 7B — 0 языковых дрейфов, 1/4 ответов прошёл Верификатор,
  среднее время 1.02 s; факт «Мауи-Кекуа» выдуман и не был пойман.
* Saiga Llama3 8B — 0 дрейфов, 2/4 прошли Верификатор, среднее время
  9.10 s; ответы чище по фактам и живее по эмпатии, но в ~9 раз медленнее.

Решение — вариант B: Saiga отвечает за живой чат и факты, Qwen — за
быстрые «почему»-рассуждения. Тесты проверяют маршрутизацию, мягкий
откат и конфиг, не обращаясь к Ollama.
"""

import requests

from griga.config import Config, LLMConfig, MemoryConfig, load_config
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.perception import PerceptionParser
from griga.speech.stylist import (
    DEFAULT_MODEL,
    DEFAULT_REASONING_MODEL,
    LLMStylist,
    REASONING_INTENTS,
    normalize_intent,
)

CHAT_MODEL = "ilyagusev/saiga_llama3:latest"
REASONING_MODEL = "qwen2.5:7b"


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


def reply(text):
    return FakeResponse({"message": {"content": text}})


class CapturingStylist:
    """Стилист-заглушка: запоминает, что передал Dialogue."""

    def __init__(self):
        self.calls = []

    def generate(
        self,
        user_text,
        facts,
        intent,
        unknown_words=None,
        *,
        language="ru",
        retry_note=None,
        intent_name=None,
    ):
        self.calls.append(
            {
                "user_text": user_text,
                "intent": intent,
                "intent_name": intent_name,
                "language": language,
            }
        )
        return None


# --- константы и имена интентов -----------------------------------------


def test_adr_042_defaults_are_two_models():
    assert DEFAULT_MODEL == CHAT_MODEL
    assert DEFAULT_REASONING_MODEL == REASONING_MODEL
    assert "answer_why" in REASONING_INTENTS
    assert "tell_story" not in REASONING_INTENTS


def test_normalize_intent_strips_prompt_markers():
    assert normalize_intent("answer_why") == "answer_why"
    assert normalize_intent("answer_why (вопрос)") == "answer_why"
    assert normalize_intent("ответить_прямо (эмоция, вопрос)") == "ответить_прямо"
    assert normalize_intent(None) == ""
    assert normalize_intent("") == ""


# --- выбор модели --------------------------------------------------------


def test_router_picks_reasoning_model_for_why():
    stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434")

    assert stylist.choose_model("answer_why") == REASONING_MODEL
    assert stylist.choose_model("answer_why (вопрос)") == REASONING_MODEL


def test_router_picks_chat_model_for_dialogue():
    stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434")

    assert stylist.choose_model("tell_story") == CHAT_MODEL
    assert stylist.choose_model("ответить_прямо") == CHAT_MODEL
    assert stylist.choose_model("признать_незнание") == CHAT_MODEL
    assert stylist.choose_model(None) == CHAT_MODEL


def test_router_can_be_disabled():
    stylist = LLMStylist(
        CHAT_MODEL, "http://localhost:11434", router=False
    )

    assert stylist.choose_model("answer_why") == CHAT_MODEL


# --- HTTP-контракт -------------------------------------------------------


def test_generate_sends_reasoning_model_for_why(monkeypatch):
    captured = {}

    def fake_post(url, json, timeout):
        captured.update(url=url, payload=json, timeout=timeout)
        return reply("Магма поднимается из глубины Земли.")

    monkeypatch.setattr("griga.speech.stylist.requests.post", fake_post)

    stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434")
    text = stylist.generate(
        "Почему происходит извержение?",
        ["магма поднимается из глубины Земли"],
        "answer_why",
        intent_name="answer_why",
    )

    assert text == "Магма поднимается из глубины Земли."
    assert captured["payload"]["model"] == REASONING_MODEL
    assert stylist.last_model_name == REASONING_MODEL


def test_generate_sends_chat_model_for_story(monkeypatch):
    captured = {}

    def fake_post(url, json, timeout):
        captured.update(payload=json)
        return reply("Вулкан — это геологическое образование.")

    monkeypatch.setattr("griga.speech.stylist.requests.post", fake_post)

    stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434")
    stylist.generate(
        "Расскажи что-нибудь про вулканы",
        ["вулкан — это геологическое образование"],
        "tell_story",
        intent_name="tell_story",
    )

    assert captured["payload"]["model"] == CHAT_MODEL
    assert stylist.last_model_name == CHAT_MODEL


def test_generate_falls_back_to_chat_model(monkeypatch):
    calls = []

    def fake_post(url, json, timeout):
        model = json["model"]
        calls.append(model)
        if model == REASONING_MODEL:
            raise requests.ConnectionError("qwen is not pulled")
        return reply("Потому что магма поднимается из глубины Земли.")

    monkeypatch.setattr("griga.speech.stylist.requests.post", fake_post)

    stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434")
    text = stylist.generate(
        "Почему происходит извержение?",
        ["магма поднимается"],
        "answer_why",
        intent_name="answer_why",
    )

    assert text is not None
    assert calls == [REASONING_MODEL, CHAT_MODEL]
    assert stylist.last_model_name == CHAT_MODEL


def test_generate_returns_none_when_both_models_are_down(monkeypatch):
    def fake_post(url, json, timeout):
        raise requests.ConnectionError("ollama is down")

    monkeypatch.setattr("griga.speech.stylist.requests.post", fake_post)

    stylist = LLMStylist(CHAT_MODEL, "http://localhost:11434")

    assert (
        stylist.generate(
            "Привет", [], "поздороваться", intent_name="поздороваться"
        )
        is None
    )


# --- интеграция с Dialogue и конфигом -----------------------------------


def make_dialogue(stylist=None, config=None, learning=False):
    config = config or Config(memory=MemoryConfig(top_k=5))
    return Dialogue(
        KnowledgeGraph(MemoryStorage()),
        config,
        parser=PerceptionParser(config),
        learning=learning,
        use_llm_stylist=stylist is not None,
        stylist=stylist,
        language="ru",
    )


def test_dialogue_creates_router_from_config():
    config = Config(
        llm=LLMConfig(
            use_llm_stylist=True,
            model=CHAT_MODEL,
            reasoning_model=REASONING_MODEL,
            router=True,
        )
    )
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage()),
        config,
        parser=PerceptionParser(config),
        learning=False,
        language="ru",
    )

    assert dialogue.stylist is not None
    assert dialogue.stylist.model_name == CHAT_MODEL
    assert dialogue.stylist.reasoning_model_name == REASONING_MODEL
    assert dialogue.stylist.choose_model("answer_why") == REASONING_MODEL
    assert dialogue.stylist.choose_model("tell_story") == CHAT_MODEL


def test_dialogue_routes_why_to_reasoning_model(monkeypatch):
    models = []

    def fake_post(url, json, timeout):
        models.append(json["model"])
        return reply("Магма поднимается из глубины Земли.")

    monkeypatch.setattr("griga.speech.stylist.requests.post", fake_post)

    config = Config(
        llm=LLMConfig(
            use_llm_stylist=True,
            model=CHAT_MODEL,
            reasoning_model=REASONING_MODEL,
            router=True,
        ),
        memory=MemoryConfig(top_k=5),
    )
    dialogue = Dialogue(
        KnowledgeGraph(MemoryStorage()),
        config,
        parser=PerceptionParser(config),
        learning=True,
        language="ru",
    )
    dialogue.turn(
        "Магма поднимается из глубины Земли, поэтому происходит извержение."
    )
    dialogue.turn("Почему происходит извержение?")

    # Seed-реплика — живой чат (Saiga), вопрос «почему» — Qwen.
    assert models[-1] == REASONING_MODEL
    assert CHAT_MODEL in models


def test_dialogue_passes_intent_name_to_stylist():
    stylist = CapturingStylist()
    dialogue = make_dialogue(stylist=stylist, learning=True)
    dialogue.turn(
        "Магма поднимается из глубины Земли, поэтому происходит извержение."
    )
    dialogue.turn("Почему происходит извержение?")

    assert stylist.calls, "стилист не был вызван"
    why_calls = [
        call for call in stylist.calls if call["intent_name"] == "answer_why"
    ]
    assert why_calls, stylist.calls
    assert why_calls[-1]["language"] == "ru"


def test_config_validates_reasoning_model(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(
        '[llm]\nmodel = "chat"\nreasoning_model = ""\nrouter = true\n',
        encoding="utf-8",
    )

    try:
        load_config(path)
    except ValueError as exc:
        assert "reasoning_model" in str(exc)
    else:  # pragma: no cover - защита от регрессии
        raise AssertionError("пустая reasoning_model должна отвергаться")


def test_config_ships_two_models():
    cfg = load_config()

    assert cfg.llm.model == CHAT_MODEL
    assert cfg.llm.reasoning_model == REASONING_MODEL
    assert cfg.llm.router is True
    # BUG-012: таймаут снижен с 60 с до 20 с; проверяем новый предел.
    assert cfg.llm.timeout >= 20.0
