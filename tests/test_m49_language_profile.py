"""M49 (v0.8.0): язык профиля, CLI/agent и языковой выбор арбитра."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from griga.config import Config, MemoryConfig
from griga.dialogue import Dialogue
from griga.graph.graph import KnowledgeGraph
from griga.graph.node import NodeType
from griga.graph.relations import RelationType
from griga.interfaces.agent import (
    HELP_LINES,
    build_parser as build_agent_parser,
    format_banner,
    format_status,
)
from griga.interfaces.cli import (
    _run_language,
    build_parser as build_cli_parser,
)
from griga.memory.users import User, UserDirectory, _as_user
from griga.perception import PerceptionParser
from griga.perception.models import Mention, Statement
from griga.speech.generator import GeneratedResponse
from griga.speech.intents import Intent
from griga.speech.language import (
    DEFAULT_LANGUAGE,
    SUPPORTED_LANGUAGES,
    coerce_language,
    detect_language,
    normalize_language,
)
from griga.speech.verifier import VerificationResult, Verifier
from griga.storage.memory import MemoryStorage


class FakeUserStorage:
    """Мини-хранилище для UserDirectory: только users и узлы."""

    def __init__(self):
        self.users: dict = {}
        self.nodes: dict = {}
        self.edges: dict = {}

    def save_user(self, user_id, name, metadata=None):
        self.users[user_id] = {
            "id": user_id,
            "name": name,
            "metadata": dict(metadata or {}),
        }
        return user_id

    def load_users(self):
        return list(self.users.values())

    def save_node(self, node):
        self.nodes[node.id] = node
        return node.id

    def load_all_nodes(self, owner_id=None, *, include_global=True):
        return list(self.nodes.values())

    def load_all_edges(self, owner_id=None, *, include_global=True):
        return list(self.edges.values())


class FakeStylist:
    def __init__(self, outputs=()):
        self.outputs = list(outputs)
        self.calls = []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        if not self.outputs:
            return None
        return self.outputs.pop(0)


def make_dialogue(*, language="ru", stylist=None):
    config = Config(memory=MemoryConfig(top_k=5))
    return Dialogue(
        KnowledgeGraph(MemoryStorage()),
        config,
        parser=PerceptionParser(config),
        learning=False,
        use_llm_stylist=stylist is not None,
        stylist=stylist,
        language=language,
    )


def mention(lemma: str) -> Mention:
    return Mention(
        lemma=lemma, form=lemma, pos="NOUN", node_type=NodeType.CONCEPT
    )


def fact(subject: str, relation: RelationType, obj: str) -> Statement:
    return Statement(
        subject=mention(subject),
        relation=relation,
        object=mention(obj),
        label="тест",
    )


# --- нормализация языка ------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("ru", "ru"),
        ("RU", "ru"),
        ("en-US", "en"),
        ("en_GB", "en"),
        ("zh_CN", "zh"),
        ("English", "en"),
        ("китайский", "zh"),
        ("  fr ", None),
        ("de", None),
        (None, "ru"),
        ("", "ru"),
    ],
)
def test_normalize_language(raw, expected):
    if expected is None:
        with pytest.raises(ValueError):
            normalize_language(raw)
    else:
        assert normalize_language(raw) == expected


def test_supported_languages_and_coerce_fallback():
    assert SUPPORTED_LANGUAGES == ("ru", "en", "zh")
    assert DEFAULT_LANGUAGE == "ru"
    assert coerce_language("en-US") == "en"
    assert coerce_language("de") == "ru"
    assert coerce_language(None) == "ru"


# --- профиль ------------------------------------------------------------


def test_user_directory_creates_user_with_chosen_language():
    storage = FakeUserStorage()
    directory = UserDirectory(storage)

    user = directory.ensure("Ann", language="en-US")

    assert user.language == "en"
    assert storage.users[user.id]["metadata"]["language"] == "en"
    assert storage.users[user.id]["metadata"]["role"] == "owner"


def test_user_directory_set_language_preserves_metadata_and_persists():
    storage = FakeUserStorage()
    directory = UserDirectory(storage)
    user = directory.ensure("Алиса")
    user.metadata["custom"] = "keep"

    updated = directory.set_language(user, "zh_CN")

    assert updated.language == "zh"
    assert updated.metadata["custom"] == "keep"
    assert updated.metadata["language"] == "zh"
    assert updated.metadata["role"] == "owner"
    assert storage.users[user.id]["metadata"]["language"] == "zh"
    assert storage.users[user.id]["metadata"]["custom"] == "keep"


def test_user_directory_set_language_by_name_and_reload():
    storage = FakeUserStorage()
    directory = UserDirectory(storage)
    directory.ensure("Ann")

    updated = directory.set_language("Ann", "en")

    assert updated.language == "en"
    assert directory.find("Ann").language == "en"


def test_user_directory_set_language_rejects_bad_input():
    storage = FakeUserStorage()
    directory = UserDirectory(storage)
    user = directory.ensure("Ann")

    with pytest.raises(ValueError):
        directory.set_language(user, "de")
    with pytest.raises(ValueError):
        directory.set_language(user, "   ")
    with pytest.raises(ValueError):
        directory.set_language("Нет такого", "en")


def test_as_user_coerces_broken_profile_language():
    base = {"id": None, "name": "Ann", "metadata": {}}
    assert _as_user(base).language == "ru"
    assert _as_user({**base, "metadata": {"language": "EN-us"}}).language == "en"
    assert _as_user({**base, "metadata": {"language": "de"}}).language == "ru"


# --- Dialogue и Верификатор --------------------------------------------


def test_dialogue_normalizes_language_and_updates_verifier_on_switch():
    dialogue = make_dialogue(
        language="en-US", stylist=FakeStylist(["Hello!"])
    )

    assert dialogue.language == "en"
    assert dialogue.verifier is not None
    assert dialogue.verifier.language == "en"

    dialogue.language = "zh_CN"

    assert dialogue.language == "zh"
    assert dialogue.verifier.language == "zh"


def test_verifier_normalizes_language_code():
    verifier = Verifier(language="EN-us")

    assert verifier.language == "en"
    assert verifier.verify("I am Giga.", []).allowed is True


# --- выбор языка в CLI и agent ------------------------------------------


def test_cli_language_command_and_chat_option():
    parser = build_cli_parser()

    command = parser.parse_args(["language", "en", "--user", "Алиса"])
    assert command.command == "language"
    assert command.value == "en"
    assert command.user == "Алиса"

    chat = parser.parse_args(
        ["chat", "--text", "Hello", "--language", "zh"]
    )
    assert chat.command == "chat"
    assert chat.language == "zh"
    assert chat.text == "Hello"


def test_cli_language_command_validates_before_storage(capsys):
    assert _run_language(None, None) == 2
    assert "Укажи язык" in capsys.readouterr().out

    assert _run_language("Алиса", "de") == 2
    assert "не поддерживается" in capsys.readouterr().out


def test_agent_language_option_and_status(capsys):
    parser = build_agent_parser()
    args = parser.parse_args(["--language", "en"])
    assert args.language == "en"

    status = format_status(
        node_count=3,
        edge_count=2,
        turn_index=1,
        user_name="Ann",
        last_intent="answer",
        learning=True,
        language="en",
    )
    assert "язык:              en" in status

    banner = format_banner("Ann", 3, 2, language="en")
    assert "язык: en" in banner
    assert any(name == "/language [код]" for name, _ in HELP_LINES)


# --- арбитр в не-русской сессии -----------------------------------------


def test_arbiter_prefers_allowed_llm_when_symbolic_in_wrong_language():
    dialogue = make_dialogue(language="en", stylist=FakeStylist(["Hello!"]))
    trace: list[tuple[str, dict]] = []
    dialogue._trace = lambda step, payload: trace.append((step, payload))
    allowed = [fact("grass", RelationType.IS_A, "plant")]

    chosen = dialogue._choose_response(
        "Я не знаю, что такое трава.",
        "I don't know what grass is, sorry.",
        VerificationResult(allowed=True),
        GeneratedResponse(
            text="Я не знаю, что такое трава.",
            intent=Intent.ADMIT_IGNORANCE,
            construction_id="test",
        ),
        SimpleNamespace(),
        allowed=allowed,
    )

    assert chosen == "I don't know what grass is, sorry."
    assert detect_language(chosen) == "en"
    assert trace == [
        (
            "ARBITER",
            {
                "winner": "llm",
                "coverage_symbolic": 0,
                "coverage_llm": 0,
                "reason": "language",
            },
        )
    ]


def test_arbiter_language_guard_beats_symbolic_first_intent():
    dialogue = make_dialogue(language="en", stylist=FakeStylist(["Hello!"]))
    trace: list[tuple[str, dict]] = []
    dialogue._trace = lambda step, payload: trace.append((step, payload))

    chosen = dialogue._choose_response(
        "Ты — Саша.",
        "You are Sasha.",
        VerificationResult(allowed=True),
        GeneratedResponse(
            text="Ты — Саша.",
            intent=Intent.ANSWER_IDENTITY,
            construction_id="test",
        ),
        SimpleNamespace(),
        allowed=[],
    )

    assert chosen == "You are Sasha."
    assert trace[0][1]["reason"] == "language"


def test_arbiter_does_not_apply_language_guard_to_russian_session():
    dialogue = make_dialogue(language="ru", stylist=FakeStylist(["Привет!"]))
    trace: list[tuple[str, dict]] = []
    dialogue._trace = lambda step, payload: trace.append((step, payload))

    chosen = dialogue._choose_response(
        "Трава — это растение.",
        "Grass is a plant.",
        VerificationResult(allowed=True),
        GeneratedResponse(
            text="Трава — это растение.",
            intent=Intent.ANSWER_DIRECTLY,
            construction_id="test",
        ),
        SimpleNamespace(),
        allowed=[fact("трава", RelationType.IS_A, "растение")],
    )

    assert chosen == "Трава — это растение."
    assert trace[0][1]["winner"] == "symbolic"
