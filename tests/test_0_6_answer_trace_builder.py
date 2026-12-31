"""Блок 0.6 (P1): чистый AnswerTraceBuilder, claim_hash, metadata, лимит N."""

from __future__ import annotations

import hashlib
import json
import uuid

import pytest

from griga.graph.relations import RelationType
from griga.perception.models import Mention, Statement
from griga.speech.plan import (
    EpistemicStatus,
    PlanClaim,
    ResponsePlan,
)
from griga.speech.verifier import ClaimVerdict, VerificationResult
from griga.tracing.builder import (
    AnswerTrace,
    AnswerTraceBuilder,
    LEGACY_GENERATED_SOURCE,
    SERVICE_SKIP_INTENTS,
    TRACE_SCHEMA,
    TraceClaim,
    claim_hash,
)


def _plan(claims=(), intent="ответить_прямо", turn_index=0):
    return ResponsePlan(
        turn_index=turn_index,
        intent=intent,
        construction_id="answer_is_a",
        backend="realizer",
        text="Трава — это растение.",
        claims=tuple(claims),
    )


def _claim(
    subject="трава",
    relation="is_a",
    obj="растение",
    *,
    edge_id=None,
    node_ids=(),
    epistemic=EpistemicStatus.KNOW,
    in_text=True,
    dropped=False,
):
    return PlanClaim(
        subject=subject,
        relation=relation,
        object=obj,
        label="это",
        epistemic=epistemic,
        status="asserted",
        confidence=0.8,
        source_edge_id=edge_id,
        source_node_ids=tuple(node_ids),
        in_text=in_text,
        dropped_by_verifier=dropped,
    )


def _statement(subject="трава", relation="is_a", obj="растение"):
    return Statement(
        subject=Mention(subject, subject, "NOUN"),
        relation=RelationType(relation),
        object=Mention(obj, obj, "NOUN"),
        label="это",
    )


def _verdict(claim, verdict="supported", sentence_index=0):
    return ClaimVerdict(
        claim=claim, verdict=verdict, sentence_index=sentence_index
    )


def _verification(*verdicts, allowed=True):
    return VerificationResult(
        allowed=allowed,
        claims=tuple(verdicts),
        text="Трава — это растение.",
    )


# --- should_trace -----------------------------------------------------


def test_should_trace_table():
    builder = AnswerTraceBuilder()
    edge_id = uuid.uuid4()
    node_ids = (uuid.uuid4(), uuid.uuid4())
    supported = _plan([_claim(edge_id=edge_id, node_ids=node_ids)])
    assert builder.should_trace(supported) is True
    assert builder.should_trace(
        supported,
        _verification(_verdict(_statement(), "supported", 0)),
    ) is True

    bad = _plan(
        [_claim(edge_id=edge_id, node_ids=node_ids, epistemic=EpistemicStatus.UNKNOWN)]
    )
    assert builder.should_trace(
        bad,
        _verification(_verdict(_statement(), "unsupported", 0)),
    ) is True

    # claims_total=0, но Verifier нашёл unsupported-claim вне плана.
    extra = _verification(
        _verdict(_statement("луна", "is_a", "сыр"), "unsupported", 0)
    )
    assert builder.should_trace(_plan([]), extra) is True

    # claims_total=0 без unsupported.
    assert builder.should_trace(_plan([])) is False
    assert builder.should_trace(
        _plan([]),
        _verification(_verdict(_statement(), "supported", 0)),
    ) is False
    assert builder.should_trace(
        _plan([], intent="уточнить"),
        _verification(),
    ) is False

    # Служебная болтовня — даже с claims.
    for intent in SERVICE_SKIP_INTENTS:
        assert builder.should_trace(
            _plan([_claim(edge_id=edge_id, node_ids=node_ids)], intent=intent)
        ) is False
    assert {"small_talk", "dialogue_meta", "поздороваться"} == set(
        SERVICE_SKIP_INTENTS
    )

    assert builder.should_trace(None) is False

    unknown = _plan(
        [
            _claim(
                subject="bioshock",
                relation="—",
                obj="",
                epistemic=EpistemicStatus.UNKNOWN,
            )
        ]
    )
    assert builder.should_trace(unknown) is True


# --- build: поля, сопоставление, агрегаты -----------------------------


def test_build_trace_claim_fields_and_aggregates():
    builder = AnswerTraceBuilder()
    edge_id = uuid.uuid4()
    node_ids = (uuid.uuid4(), uuid.uuid4())
    claim = _claim(edge_id=edge_id, node_ids=node_ids)
    plan = _plan([claim])
    verification = _verification(_verdict(_statement(), "supported", 2))
    activation = {node_ids[0]: 0.12345, node_ids[1]: 0.74123}
    trace = builder.build(
        plan,
        verification,
        owner_id=uuid.uuid4(),
        session_id="s-0-6",
        turn_id=3,
        activation=activation,
    )
    assert isinstance(trace, AnswerTrace)
    assert trace.schema == TRACE_SCHEMA
    assert trace.turn_id == 3
    assert trace.intent == "ответить_прямо"
    assert trace.construction_id == "answer_is_a"
    assert trace.scope == "user"
    assert trace.answer_source == "symbolic"
    assert len(trace.claims) == 1
    item = trace.claims[0]
    assert isinstance(item, TraceClaim)
    assert item.edge_ids == (edge_id,)
    assert item.node_ids == node_ids
    assert item.relation == "is_a"
    assert item.activation == 0.7412
    assert item.verdict == "supported"
    assert item.source == "symbolic"
    assert item.sentence_index == 2
    assert item.epistemic == "know"
    assert item.in_text is True
    assert item.dropped is False
    assert trace.claims_total == 1
    assert trace.claims_supported == 1
    assert trace.claims_unsupported == 0
    assert trace.claims_contradicted == 0
    assert trace.claims_stale == 0
    assert trace.claims_soft == 0
    assert trace.claims_dropped == 0
    assert trace.has_unsupported is False
    assert trace.epistemic_counts_dict == {
        "know": 1,
        "suppose": 0,
        "unknown": 0,
    }
    assert trace.claims_total == (
        trace.claims_supported + trace.claims_unsupported + trace.claims_stale
    )


def test_build_verdict_matching_worst_and_triple_normalization():
    builder = AnswerTraceBuilder()
    edge_id = uuid.uuid4()
    # Регистр/ё в плане и вердикте нормализуются в один триплет.
    claim = _claim(
        subject="Ёлка",
        relation="is_a",
        obj="Растение",
        edge_id=edge_id,
        node_ids=(uuid.uuid4(), uuid.uuid4()),
    )
    plan = _plan([claim])
    verification = _verification(
        _verdict(_statement("елка", "is_a", "растение"), "unsupported", 2),
        _verdict(_statement("ЕЛКА", "is_a", "РАСТЕНИЕ"), "contradicted", 3),
        _verdict(_statement("елка", "is_a", "растение"), "contradicted", 1),
    )
    trace = builder.build(
        plan,
        verification,
        owner_id=None,
        session_id="s",
        turn_id=0,
    )
    item = trace.claims[0]
    assert item.verdict == "contradicted"
    # При равной серьёзности — минимальный sentence_index.
    assert item.sentence_index == 1
    assert trace.claims_unsupported == 1
    assert trace.claims_contradicted == 1
    assert trace.claims_supported == 0
    assert trace.has_unsupported is True

    soft_plan = _plan([claim])
    soft = builder.build(
        soft_plan,
        _verification(
            _verdict(_statement("елка", "is_a", "растение"), "soft", 5),
            _verdict(_statement("елка", "is_a", "растение"), "soft", 4),
        ),
        owner_id=None,
        session_id="s",
        turn_id=0,
    )
    assert soft.claims[0].verdict == "soft"
    assert soft.claims[0].sentence_index == 4
    assert soft.claims_supported == 1
    assert soft.claims_soft == 1


def test_build_unmatched_unknown_and_dropped_verdicts():
    builder = AnswerTraceBuilder()
    edge_id = uuid.uuid4()
    nodes = (uuid.uuid4(), uuid.uuid4())
    unmatched = _claim(edge_id=edge_id, node_ids=nodes)
    trace = builder.build(
        _plan([unmatched]),
        _verification(),
        owner_id=None,
        session_id="s",
        turn_id=0,
    )
    assert trace.claims[0].verdict == "unverified"
    assert trace.claims[0].sentence_index == -1
    assert trace.claims_unsupported == 1
    assert trace.has_unsupported is True

    # verification=None: "—" → supported, иначе unverified.
    dash = _plan(
        [
            _claim(
                subject="bioshock",
                relation="—",
                obj="",
                epistemic=EpistemicStatus.UNKNOWN,
            ),
            _claim(edge_id=edge_id, node_ids=nodes),
        ]
    )
    no_ver = builder.build(
        dash, None, owner_id=None, session_id="s", turn_id=0
    )
    assert no_ver.claims[0].verdict == "supported"
    assert no_ver.claims[0].sentence_index == -1
    assert no_ver.claims[1].verdict == "unverified"

    dropped_claim = _claim(
        edge_id=edge_id, node_ids=nodes, dropped=True, in_text=False
    )
    dropped = builder.build(
        _plan([dropped_claim]),
        _verification(),
        owner_id=None,
        session_id="s",
        turn_id=0,
    )
    assert dropped.claims[0].verdict == "dropped"
    assert dropped.claims[0].dropped is True
    assert dropped.claims_dropped == 1
    assert dropped.claims_unsupported == 1


def test_build_source_symbolic_legacy_and_answer_source():
    builder = AnswerTraceBuilder()
    edge_id = uuid.uuid4()
    nodes = (uuid.uuid4(), uuid.uuid4())
    symbolic = _claim(edge_id=edge_id, node_ids=nodes)
    dash = _claim(
        subject="неведомое",
        relation="—",
        obj="",
        epistemic=EpistemicStatus.UNKNOWN,
    )
    legacy = _claim(subject="фантом", relation="is_a", obj="призрак")
    plan = _plan([symbolic, dash, legacy])
    trace = builder.build(
        plan, None, owner_id=None, session_id="s", turn_id=0
    )
    assert len(trace.claims) == 3
    first_claim, dash_claim, legacy_item = trace.claims
    assert first_claim.source == "symbolic"
    assert first_claim.edge_ids == (edge_id,)
    assert dash_claim.relation == "—"
    assert dash_claim.source == "symbolic"
    assert dash_claim.edge_ids == ()
    assert legacy_item.source == LEGACY_GENERATED_SOURCE
    assert legacy_item.edge_ids == ()
    assert legacy_item.node_ids == ()
    assert legacy_item.verdict == "unsupported"
    assert trace.answer_source == "mixed"
    # Без verification: claim с ребром и relation != "—" → unverified,
    # dash → supported, безопорный → unsupported.
    assert trace.claims_unsupported == 2
    assert trace.has_unsupported is True

    only_legacy = builder.build(
        _plan([legacy]), None, owner_id=None, session_id="s", turn_id=0
    )
    assert only_legacy.answer_source == LEGACY_GENERATED_SOURCE
    assert only_legacy.claims[0].verdict == "unsupported"

    empty = builder.build(
        _plan([]), None, owner_id=None, session_id="s", turn_id=0
    )
    assert empty.answer_source == "symbolic"
    assert empty.claims_total == 0


def test_mixed_source_is_valid_in_metadata_but_not_emitted():
    builder = AnswerTraceBuilder()
    edge_id = uuid.uuid4()
    nodes = (uuid.uuid4(), uuid.uuid4())
    trace = builder.build(
        _plan([_claim(edge_id=edge_id, node_ids=nodes)]),
        None,
        owner_id=uuid.uuid4(),
        session_id="s",
        turn_id=0,
    )
    assert trace.claims[0].source == "symbolic"
    metadata = trace.with_created_at("2026-12-31T12:00:00+00:00").to_metadata(
        max_trace_claims=8
    )
    metadata["claims"][0]["source"] = "mixed"
    loaded = AnswerTrace.from_metadata(metadata)
    assert loaded.claims[0].source == "mixed"
    metadata["claims"][0]["source"] = "неизвестно"
    with pytest.raises(ValueError, match="answer_trace metadata is invalid: source"):
        AnswerTrace.from_metadata(metadata)


def test_claim_hash_properties():
    edge_id = uuid.uuid4()
    nodes = (uuid.uuid4(), uuid.uuid4())
    value = claim_hash(
        source_edge_id=edge_id,
        source_node_ids=nodes,
        relation="is_a",
    )
    assert value.startswith("sha256:")
    assert len(value) == 71
    assert all(ch in "0123456789abcdef" for ch in value[7:])
    assert all(not ("а" <= ch <= "я" or "А" <= ch <= "Я") for ch in value)
    text_material = "трава|is_a|растение"
    assert value != "sha256:" + hashlib.sha256(
        text_material.encode("utf-8")
    ).hexdigest()
    node_value = claim_hash(
        source_edge_id=None, source_node_ids=nodes, relation="is_a"
    )
    assert node_value != "sha256:" + hashlib.sha256(
        text_material.encode("utf-8")
    ).hexdigest()
    # Детерминизм ребровых/узловых.
    assert value == claim_hash(
        source_edge_id=edge_id, source_node_ids=nodes, relation="is_a"
    )
    assert node_value == claim_hash(
        source_edge_id=None,
        source_node_ids=tuple(reversed(nodes)),
        relation="is_a",
    )
    # Безопорный — случайный opaque, повторно отличается.
    random_one = claim_hash(
        source_edge_id=None, source_node_ids=(), relation="is_a"
    )
    random_two = claim_hash(
        source_edge_id=None, source_node_ids=(), relation="is_a"
    )
    assert random_one != random_two
    assert random_one.startswith("sha256:")

    builder = AnswerTraceBuilder()
    plan = _plan([_claim(edge_id=edge_id, node_ids=nodes)])
    first = builder.build(
        plan, None, owner_id=None, session_id="s", turn_id=0
    )
    second = builder.build(
        plan, None, owner_id=None, session_id="s", turn_id=0
    )
    assert first.claims[0].claim_hash == second.claims[0].claim_hash
    legacy_plan = _plan([_claim(subject="фантом", relation="is_a", obj="призрак")])
    legacy_first = builder.build(
        legacy_plan, None, owner_id=None, session_id="s", turn_id=0
    )
    legacy_second = builder.build(
        legacy_plan, None, owner_id=None, session_id="s", turn_id=0
    )
    assert legacy_first.claims[0].claim_hash != legacy_second.claims[0].claim_hash


# --- to_metadata: лимит N, приоритет, приватность ---------------------


def _nine_claim_plan():
    claims = []
    for index in range(7):
        claims.append(
            _claim(
                subject=f"тема{index}",
                relation="is_a",
                obj="растение",
                edge_id=uuid.uuid4(),
                node_ids=(uuid.uuid4(), uuid.uuid4()),
            )
        )
    claims.append(
        _claim(
            subject="луна",
            relation="is_a",
            obj="сыр",
            edge_id=uuid.uuid4(),
            node_ids=(uuid.uuid4(), uuid.uuid4()),
            epistemic=EpistemicStatus.UNKNOWN,
        )
    )
    claims.append(
        _claim(
            subject="вода",
            relation="is_a",
            obj="камень",
            edge_id=uuid.uuid4(),
            node_ids=(uuid.uuid4(), uuid.uuid4()),
            epistemic=EpistemicStatus.UNKNOWN,
        )
    )
    plan = _plan(claims)
    verdicts = []
    # 7 supported с возрастающей активацией, 2 unsupported с низкой.
    activation = {}
    for index, claim in enumerate(claims):
        if index < 7:
            activation[claim.source_node_ids[0]] = 0.1 + index * 0.1
            verdicts.append(
                _verdict(
                    _statement(claim.subject, claim.relation, claim.object),
                    "supported",
                    index,
                )
            )
        else:
            activation[claim.source_node_ids[0]] = 0.01 * (index - 6)
            verdicts.append(
                _verdict(
                    _statement(claim.subject, claim.relation, claim.object),
                    "unsupported",
                    index,
                )
            )
    return plan, _verification(*verdicts), activation


def test_to_metadata_limit_priority_and_n_zero():
    builder = AnswerTraceBuilder()
    plan, verification, activation = _nine_claim_plan()
    trace = builder.build(
        plan,
        verification,
        owner_id=uuid.uuid4(),
        session_id="s",
        turn_id=0,
        activation=activation,
    ).with_created_at("2026-12-31T12:00:00+00:00")

    meta_two = trace.to_metadata(max_trace_claims=2)
    assert meta_two["max_trace_claims"] == 2
    assert meta_two["claims_total"] == 9
    assert len(meta_two["claims"]) == 2
    assert all(
        item["verdict"] in {"unsupported", "contradicted"}
        for item in meta_two["claims"]
    )
    assert meta_two["other_claims_count"] == 7
    assert len(meta_two["other_claim_hashes"]) == 7
    assert all(
        value.startswith("sha256:") for value in meta_two["other_claim_hashes"]
    )
    assert meta_two["claims_unsupported"] == 2
    assert meta_two["claims_supported"] == 7
    assert meta_two["has_unsupported"] is True

    meta_four = trace.to_metadata(max_trace_claims=4)
    assert len(meta_four["claims"]) == 4
    detailed_supported = [
        item for item in meta_four["claims"] if item["verdict"] == "supported"
    ]
    assert len(detailed_supported) == 2
    assert {item["activation"] for item in detailed_supported} == {0.7, 0.6}
    assert meta_four["other_claims_count"] == 5
    assert (
        meta_four["claims_total"]
        == meta_four["claims_supported"]
        + meta_four["claims_unsupported"]
        + meta_four["claims_stale"]
    )

    meta_zero = trace.to_metadata(max_trace_claims=0)
    assert meta_zero["claims"] == []
    assert meta_zero["other_claims_count"] == 9
    assert len(meta_zero["other_claim_hashes"]) == 9
    assert meta_zero["claims_total"] == 9

    three = builder.build(
        _plan(
            [
                _claim(
                    subject=f"т{index}",
                    edge_id=uuid.uuid4(),
                    node_ids=(uuid.uuid4(), uuid.uuid4()),
                )
                for index in range(3)
            ]
        ),
        None,
        owner_id=uuid.uuid4(),
        session_id="s",
        turn_id=0,
    ).with_created_at("2026-12-31T12:00:00+00:00")
    full = three.to_metadata(max_trace_claims=8)
    assert len(full["claims"]) == 3
    assert full["other_claims_count"] == 0
    assert full["other_claim_hashes"] == []


def test_to_metadata_unsupported_more_than_limit():
    builder = AnswerTraceBuilder()
    claims = [
        _claim(
            subject=f"л{index}",
            relation="is_a",
            obj="сыр",
            edge_id=uuid.uuid4(),
            node_ids=(uuid.uuid4(), uuid.uuid4()),
            epistemic=EpistemicStatus.UNKNOWN,
        )
        for index in range(3)
    ]
    plan = _plan(claims)
    verdicts = _verification(
        *[
            _verdict(
                _statement(claim.subject, claim.relation, claim.object),
                "unsupported",
                index,
            )
            for index, claim in enumerate(claims)
        ]
    )
    trace = builder.build(
        plan, verdicts, owner_id=None, session_id="s", turn_id=0
    )
    meta = trace.to_metadata(max_trace_claims=2)
    assert len(meta["claims"]) == 2
    assert meta["claims_unsupported"] == 3
    assert meta["has_unsupported"] is True
    assert meta["other_claims_count"] == 1


def test_to_metadata_no_text_or_glossary_words():
    builder = AnswerTraceBuilder()
    edge_id = uuid.uuid4()
    nodes = (uuid.uuid4(), uuid.uuid4())
    claim = _claim(
        subject="загадочныйпредмет",
        relation="is_a",
        obj="уникальноеслово",
        edge_id=edge_id,
        node_ids=nodes,
    )
    trace = builder.build(
        _plan([claim]),
        None,
        owner_id=uuid.uuid4(),
        session_id="s",
        turn_id=0,
    ).with_created_at("2026-12-31T12:00:00+00:00")
    metadata = trace.to_metadata(max_trace_claims=8)
    raw = json.dumps(metadata, ensure_ascii=False).lower()
    assert "загадочныйпредмет" not in raw
    assert "уникальноеслово" not in raw
    for forbidden_key in ("subject", "object", "label", "text"):
        assert f'"{forbidden_key}"' not in json.dumps(metadata)
    assert "subject" not in metadata
    assert all("subject" not in item for item in metadata["claims"])
    payload = trace.to_log_payload()
    payload_raw = json.dumps(payload, ensure_ascii=False).lower()
    assert "загадочныйпредмет" not in payload_raw
    assert "уникальноеслово" not in payload_raw
    assert "text" not in payload
    assert "claims" not in payload
    assert payload["schema"] == TRACE_SCHEMA
    assert payload["claim_hashes"] == [trace.claims[0].claim_hash]
    assert payload["stored_claims"] == 1


def test_from_metadata_roundtrip_and_validation():
    builder = AnswerTraceBuilder()
    edge_id = uuid.uuid4()
    nodes = (uuid.uuid4(), uuid.uuid4())
    owner = uuid.uuid4()
    trace = builder.build(
        _plan([_claim(edge_id=edge_id, node_ids=nodes)]),
        None,
        owner_id=owner,
        session_id="s",
        turn_id=4,
    ).with_created_at("2026-12-31T12:00:00+00:00")
    metadata = trace.to_metadata(max_trace_claims=8)
    loaded = AnswerTrace.from_metadata(metadata)
    assert loaded.owner_id == owner
    assert loaded.session_id == "s"
    assert loaded.turn_id == 4
    assert loaded.claims_total == trace.claims_total
    assert loaded.created_at == "2026-12-31T12:00:00+00:00"
    assert loaded.claims[0].claim_hash == trace.claims[0].claim_hash
    assert loaded.claims[0].edge_ids == (edge_id,)
    assert loaded.claims[0].node_ids == nodes
    assert TraceClaim.from_dict(trace.claims[0].to_dict()).to_dict() == (
        trace.claims[0].to_dict()
    )

    for key in ("schema", "kind", "service", "source", "owner_id", "session_id", "scope", "turn_id", "claims_total", "claims"):
        broken = dict(metadata)
        broken.pop(key)
        with pytest.raises(ValueError, match="answer_trace metadata is invalid"):
            AnswerTrace.from_metadata(broken)

    wrong_schema = dict(metadata, schema="other")
    with pytest.raises(ValueError, match="answer_trace metadata is invalid: schema"):
        AnswerTrace.from_metadata(wrong_schema)
    wrong_service = dict(metadata, service=False)
    with pytest.raises(ValueError, match="answer_trace metadata is invalid: service"):
        AnswerTrace.from_metadata(wrong_service)
    wrong_kind = dict(metadata, kind="reflection")
    with pytest.raises(ValueError, match="answer_trace metadata is invalid: kind"):
        AnswerTrace.from_metadata(wrong_kind)
