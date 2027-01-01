"""Блок 0.9 (P1): мёртвый код — xpos сохранён, working_ttl_turns удалён."""

from __future__ import annotations

from pathlib import Path

import griga.graph.azbuka as azbuka
import griga.graph.graph as graph_module
import griga.perception.models as models
import griga.perception.parser as parser
import griga.perception.syntax as syntax
import griga.speech.verifier as verifier
from griga.config import Config, MemoryConfig, load_config
from griga.perception.syntax import parse_conllu

ROOT = Path(__file__).resolve().parents[1]


def _conllu(word: str, xpos: str = "NOUN") -> str:
    return (
        "# sent_id = 1\n"
        "# text = слово\n"
        "1\tслово\tслово\tNOUN\t" + xpos + "\tCase=Nom\t0\troot\t_\t_\n\n"
    )


def test_syntax_token_keeps_xpos():
    tree = parse_conllu(_conllu("слово", "S"))
    assert tree is not None
    assert tree.tokens[0].xpos == "S"
    assert syntax.SyntaxToken(
        id=1,
        form="x",
        lemma="x",
        upos="NOUN",
        xpos="S",
        feats={},
        head=0,
        deprel="root",
    ).xpos == "S"


def test_working_ttl_turns_removed_everywhere():
    assert not hasattr(MemoryConfig(), "working_ttl_turns")
    assert not hasattr(Config().memory, "working_ttl_turns")
    assert not hasattr(load_config().memory, "working_ttl_turns")
    config_toml = (ROOT / "config.toml").read_text(encoding="utf-8")
    assert "working_ttl_turns" not in config_toml
    assert "top_k" in config_toml


def test_deleted_symbols_are_gone():
    assert not hasattr(azbuka, "_data")
    assert not hasattr(azbuka, "azbuka_case_sensitive_words")
    assert not hasattr(graph_module.KnowledgeGraph, "for_owner")
    assert not hasattr(graph_module.KnowledgeGraph, "neighbors")
    assert not hasattr(models, "SELF_NAME_LABEL")
    assert not hasattr(models, "EVENT_TIME_LABEL")
    assert not hasattr(parser.PerceptionParser, "_best_event_object")
    assert not hasattr(syntax.SyntaxTree, "adjectives_of")
    assert not hasattr(verifier.Verifier, "_numeric_claims")


def test_import_candidates_removed_from_sources():
    checks = {
        "griga/learning/forgetting.py": "from griga.graph.edge import Edge",
        "griga/speech/constructions.py": "from functools import lru_cache",
        "griga/speech/generator.py": "GraphPattern",
        "scripts/demo_validation.py": "RelationType",
    }
    for relative, needle in checks.items():
        source = (ROOT / relative).read_text(encoding="utf-8")
        assert needle not in source, (relative, needle)


def test_excluded_dynamic_attributes_not_touched():
    dialogue = (ROOT / "griga/dialogue.py").read_text(encoding="utf-8")
    assert "last_activation" in dialogue
    assert "last_memory" in dialogue
    node_py = (ROOT / "griga/graph/node.py").read_text(encoding="utf-8")
    assert "CONSTRUCTION" in node_py
    server = (ROOT / "griga/visualization/server.py").read_text(encoding="utf-8")
    for attr in ("daemon_threads", "allow_reuse_address", "log_message", "do_GET", "do_POST"):
        assert attr in server
