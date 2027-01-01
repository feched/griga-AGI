"""Загрузка параметров v0.1 из config.toml.

Числа из ADR-003 (decay, threshold, eta, max_depth и т.д.) живут в конфиге,
а не в коде: их нужно калибровать на диалогах без правки модулей.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib


DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.toml"


@dataclass(frozen=True)
class ActivationConfig:
    decay: float = 0.85
    threshold: float = 0.1
    max_depth: int = 3
    clamp: float = 1.0
    fan_effect: bool = True
    # M50 (ADR-050): затухание и порог остаточной активации между ходами.
    lingering_decay: float = 0.5
    lingering_threshold: float = 0.02
    lingering_max_depth: int = 8


@dataclass(frozen=True)
class LearningConfig:
    eta: float = 0.05
    min_weight: float = 0.05
    max_weight: float = 1.0
    supervised_delta: float = 0.2
    forgetting_factor: float = 0.99
    forgetting_every_turns: int = 1000


@dataclass(frozen=True)
class GenerationConfig:
    max_attempts: int = 3


@dataclass(frozen=True)
class GeneratorConfig:
    """Блок 0.5: backend генератора ответа (после P4 — только realizer)."""

    backend: str = "realizer"


@dataclass(frozen=True)
class EpistemicConfig:
    """Блок 0.5: пороги know/suppose для плана ответа realizer'а."""

    know_threshold: float = 0.7
    suppose_threshold: float = 0.3


@dataclass(frozen=True)
class StorageConfig:
    backend: str = "postgres"
    database_url_env: str = "GRIGA_DATABASE_URL"


@dataclass(frozen=True)
class MemoryConfig:
    top_k: int = 5
    working_ttl_turns: int = 20


@dataclass(frozen=True)
class PerceptionConfig:
    """ADR-002: локальный синтаксический парсер, без внешних API."""

    use_syntax: bool = True
    udpipe_model: str = "data/models/russian-syntagrus-ud-2.5-191206.udpipe"


@dataclass(frozen=True)
class SafetyConfig:
    """ADR-010: пороги аномалий и предел запрещённых попыток."""

    max_new_nodes_per_turn: int = 40
    max_new_edges_per_turn: int = 20
    max_conflicts_per_turn: int = 1
    max_forbidden_attempts: int = 3


@dataclass(frozen=True)
class TrustPolicy:
    """Блок 0.2/0.8: доверительная политика промоушена и начальные trust."""

    trust_threshold: float = 0.7
    min_distinct_owners: int = 2
    distinct_owner_weight: float = 0.5
    conflict_penalty: float = 0.5
    # Блок 0.8: начальные значения trust по origin (живые, меняются событиями).
    initial_system: float = 1.0
    initial_user: float = 0.5
    initial_legacy: float = 0.5
    initial_promoted: float = 0.8
    initial_inferred: float = 0.5

    def __post_init__(self) -> None:
        if not 0.0 < self.distinct_owner_weight <= 1.0:
            raise ValueError("distinct_owner_weight must be in (0, 1]")
        if not 0.0 < self.conflict_penalty <= 1.0:
            raise ValueError("conflict_penalty must be in (0, 1]")
        if not 0.0 <= self.trust_threshold <= 1.0:
            raise ValueError("trust_threshold must be in [0, 1]")
        if self.min_distinct_owners < 2:
            raise ValueError(
                "min_distinct_owners must be >= 2: one owner cannot promote"
            )
        for name in (
            "initial_system",
            "initial_user",
            "initial_legacy",
            "initial_promoted",
            "initial_inferred",
        ):
            value = getattr(self, name)
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"trust.{name} must be in [0, 1]")


@dataclass(frozen=True)
class PromotionConfig:
    """Блок 0.2: правила промоушена quarantine → global."""

    auto_promote: bool = True
    require_manual_confirm: bool = False
    system_sources: tuple[str, ...] = (
        "self_model",
        "azbuka",
        "synonyms",
        "seed",
    )


DEFAULT_SYSTEM_SOURCES = ("self_model", "azbuka", "synonyms", "seed")


@dataclass(frozen=True)
class SessionConfig:
    """Блок 0.3: порог простоя, дефолтные квоты и глобальный пул."""

    idle_threshold_seconds: float = 1800.0
    idle_check_interval_seconds: float = 60.0
    default_slots_limit: int = 4
    default_disk_limit_mb: float = 512.0
    global_slots_limit: int = 16
    global_disk_limit_mb: float = 4096.0


@dataclass(frozen=True)
class VisualizationConfig:
    """Блок 0.4: предел узлов в снимке D3-визуализатора."""

    max_nodes: int = 500


@dataclass(frozen=True)
class LoggingConfig:
    """Блок 0.4: структурированный JSONL-лог (без сырых текстов по умолчанию)."""

    include_text: bool = False
    max_event_chars: int = 8192


@dataclass(frozen=True)
class TracingConfig:
    """Блок 0.6: семантическая трассировка ответа (answer_trace)."""

    enabled: bool = True
    max_trace_claims: int = 8
    retention_days: int = 7


@dataclass(frozen=True)
class ReflectionConfig:
    """Блок 0.7: рефлексия v1 (гештальты, фон, сон-реплей, агрегаты)."""

    enabled: bool = True
    max_open_gestalts: int = 200
    itch_tension_weight: float = 1.0
    itch_occurrence_weight: float = 0.5
    itch_age_weight: float = 0.1
    itch_age_cap_hours: float = 168.0
    priority_threshold: float = 1.0
    dream_enabled: bool = True
    dream_min_open_gestalts: int = 1
    dream_supported_boost: float = 1.05
    dream_contradiction_penalty: float = 0.95
    dream_min_supported_mentions: int = 2
    dream_max_ops: int = 50
    background_enabled: bool = True
    background_min_itch: float = 1.0
    general_enabled: bool = True


@dataclass(frozen=True)
class Config:
    activation: ActivationConfig = ActivationConfig()
    learning: LearningConfig = LearningConfig()
    generation: GenerationConfig = GenerationConfig()
    generator: GeneratorConfig = GeneratorConfig()
    epistemic: EpistemicConfig = EpistemicConfig()
    storage: StorageConfig = StorageConfig()
    memory: MemoryConfig = MemoryConfig()
    perception: PerceptionConfig = PerceptionConfig()
    safety: SafetyConfig = SafetyConfig()
    trust: TrustPolicy = TrustPolicy()
    promotion: PromotionConfig = PromotionConfig()
    sessions: SessionConfig = SessionConfig()
    visualization: VisualizationConfig = VisualizationConfig()
    logging: LoggingConfig = LoggingConfig()
    tracing: TracingConfig = TracingConfig()
    reflection: ReflectionConfig = ReflectionConfig()


_KNOWN_SECTIONS = frozenset(
    {
        "activation",
        "learning",
        "generation",
        "generator",
        "epistemic",
        "storage",
        "memory",
        "perception",
        "safety",
        "trust",
        "promotion",
        "sessions",
        "visualization",
        "logging",
        "tracing",
        "reflection",
    }
)


def _section(data: dict, name: str) -> dict:
    value = data.get(name, {})
    if not isinstance(value, dict):
        raise ValueError(f"config: section [{name}] must be a table")
    return value


def _number(section: dict, key: str, default: float) -> float:
    value = section.get(key, default)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValueError(f"config: {key} must be a number")
    return float(value)


def _integer(section: dict, key: str, default: int) -> int:
    value = section.get(key, default)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"config: {key} must be an integer")
    return value


def load_config(path: str | Path | None = None) -> Config:
    """Читает config.toml и возвращает типизированный снимок параметров."""
    config_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    with config_path.open("rb") as fh:
        data = tomllib.load(fh)
    unknown_sections = sorted(set(data) - _KNOWN_SECTIONS)
    if unknown_sections:
        raise ValueError(
            f"config: unknown section [{unknown_sections[0]}]"
        )

    activation = _section(data, "activation")
    learning = _section(data, "learning")
    generation = _section(data, "generation")
    generator_section = _section(data, "generator")
    epistemic = _section(data, "epistemic")
    storage = _section(data, "storage")
    memory = _section(data, "memory")
    perception = _section(data, "perception")
    safety = _section(data, "safety")
    trust = _section(data, "trust")
    promotion = _section(data, "promotion")
    sessions = _section(data, "sessions")
    visualization = _section(data, "visualization")
    logging_section = _section(data, "logging")
    tracing = _section(data, "tracing")
    reflection = _section(data, "reflection")

    raw_tracing_enabled = tracing.get("enabled", True)
    if not isinstance(raw_tracing_enabled, bool):
        raise ValueError("tracing.enabled must be a boolean")

    reflection_bools: dict[str, bool] = {}
    for key in (
        "enabled",
        "dream_enabled",
        "background_enabled",
        "general_enabled",
    ):
        raw = reflection.get(key, True)
        if not isinstance(raw, bool):
            raise ValueError(f"reflection.{key} must be a boolean")
        reflection_bools[key] = raw

    raw_sources = promotion.get("system_sources", list(DEFAULT_SYSTEM_SOURCES))
    if not isinstance(raw_sources, (list, tuple)) or not all(
        isinstance(item, str) and item.strip() for item in raw_sources
    ):
        raise ValueError("promotion.system_sources must be a list of strings")

    cfg = Config(
        activation=ActivationConfig(
            decay=_number(activation, "decay", 0.85),
            threshold=_number(activation, "threshold", 0.1),
            max_depth=_integer(activation, "max_depth", 3),
            clamp=_number(activation, "clamp", 1.0),
            fan_effect=bool(activation.get("fan_effect", True)),
            lingering_decay=_number(
                activation, "lingering_decay", 0.5
            ),
            lingering_threshold=_number(
                activation, "lingering_threshold", 0.02
            ),
            lingering_max_depth=_integer(
                activation, "lingering_max_depth", 8
            ),
        ),
        learning=LearningConfig(
            eta=_number(learning, "eta", 0.05),
            min_weight=_number(learning, "min_weight", 0.05),
            max_weight=_number(learning, "max_weight", 1.0),
            supervised_delta=_number(learning, "supervised_delta", 0.2),
            forgetting_factor=_number(learning, "forgetting_factor", 0.99),
            forgetting_every_turns=_integer(learning, "forgetting_every_turns", 1000),
        ),
        generation=GenerationConfig(
            max_attempts=_integer(generation, "max_attempts", 3),
        ),
        generator=GeneratorConfig(
            backend=str(generator_section.get("backend", "realizer"))
            .strip()
            .lower(),
        ),
        epistemic=EpistemicConfig(
            know_threshold=_number(epistemic, "know_threshold", 0.7),
            suppose_threshold=_number(epistemic, "suppose_threshold", 0.3),
        ),
        storage=StorageConfig(
            backend=str(storage.get("backend", "postgres")),
            database_url_env=str(storage.get("database_url_env", "GRIGA_DATABASE_URL")),
        ),
        memory=MemoryConfig(
            top_k=_integer(memory, "top_k", 5),
            working_ttl_turns=_integer(memory, "working_ttl_turns", 20),
        ),
        perception=PerceptionConfig(
            use_syntax=bool(perception.get("use_syntax", True)),
            udpipe_model=str(
                perception.get(
                    "udpipe_model",
                    "data/models/russian-syntagrus-ud-2.5-191206.udpipe",
                )
            ),
        ),
        safety=SafetyConfig(
            max_new_nodes_per_turn=_integer(
                safety, "max_new_nodes_per_turn", 40
            ),
            max_new_edges_per_turn=_integer(
                safety, "max_new_edges_per_turn", 20
            ),
            max_conflicts_per_turn=_integer(
                safety, "max_conflicts_per_turn", 1
            ),
            max_forbidden_attempts=_integer(
                safety, "max_forbidden_attempts", 3
            ),
        ),
        trust=TrustPolicy(
            trust_threshold=_number(trust, "trust_threshold", 0.7),
            min_distinct_owners=_integer(
                trust, "min_distinct_owners", 2
            ),
            distinct_owner_weight=_number(
                trust, "distinct_owner_weight", 0.5
            ),
            conflict_penalty=_number(trust, "conflict_penalty", 0.5),
            initial_system=_number(trust, "initial_system", 1.0),
            initial_user=_number(trust, "initial_user", 0.5),
            initial_legacy=_number(trust, "initial_legacy", 0.5),
            initial_promoted=_number(trust, "initial_promoted", 0.8),
            initial_inferred=_number(trust, "initial_inferred", 0.5),
        ),
        promotion=PromotionConfig(
            auto_promote=bool(promotion.get("auto_promote", True)),
            require_manual_confirm=bool(
                promotion.get("require_manual_confirm", False)
            ),
            system_sources=tuple(str(item).strip() for item in raw_sources),
        ),
        sessions=SessionConfig(
            idle_threshold_seconds=_number(
                sessions, "idle_threshold_seconds", 1800.0
            ),
            idle_check_interval_seconds=_number(
                sessions, "idle_check_interval_seconds", 60.0
            ),
            default_slots_limit=_integer(
                sessions, "default_slots_limit", 4
            ),
            default_disk_limit_mb=_number(
                sessions, "default_disk_limit_mb", 512.0
            ),
            global_slots_limit=_integer(
                sessions, "global_slots_limit", 16
            ),
            global_disk_limit_mb=_number(
                sessions, "global_disk_limit_mb", 4096.0
            ),
        ),
        visualization=VisualizationConfig(
            max_nodes=_integer(visualization, "max_nodes", 500),
        ),
        logging=LoggingConfig(
            include_text=bool(logging_section.get("include_text", False)),
            max_event_chars=_integer(
                logging_section, "max_event_chars", 8192
            ),
        ),
        tracing=TracingConfig(
            enabled=raw_tracing_enabled,
            max_trace_claims=_integer(tracing, "max_trace_claims", 8),
            retention_days=_integer(tracing, "retention_days", 7),
        ),
        reflection=ReflectionConfig(
            enabled=reflection_bools["enabled"],
            max_open_gestalts=_integer(reflection, "max_open_gestalts", 200),
            itch_tension_weight=_number(
                reflection, "itch_tension_weight", 1.0
            ),
            itch_occurrence_weight=_number(
                reflection, "itch_occurrence_weight", 0.5
            ),
            itch_age_weight=_number(reflection, "itch_age_weight", 0.1),
            itch_age_cap_hours=_number(
                reflection, "itch_age_cap_hours", 168.0
            ),
            priority_threshold=_number(
                reflection, "priority_threshold", 1.0
            ),
            dream_enabled=reflection_bools["dream_enabled"],
            dream_min_open_gestalts=_integer(
                reflection, "dream_min_open_gestalts", 1
            ),
            dream_supported_boost=_number(
                reflection, "dream_supported_boost", 1.05
            ),
            dream_contradiction_penalty=_number(
                reflection, "dream_contradiction_penalty", 0.95
            ),
            dream_min_supported_mentions=_integer(
                reflection, "dream_min_supported_mentions", 2
            ),
            dream_max_ops=_integer(reflection, "dream_max_ops", 50),
            background_enabled=reflection_bools["background_enabled"],
            background_min_itch=_number(
                reflection, "background_min_itch", 1.0
            ),
            general_enabled=reflection_bools["general_enabled"],
        ),
    )
    _validate(cfg)
    return cfg


def _validate(cfg: Config) -> None:
    if not 0.0 < cfg.activation.decay <= 1.0:
        raise ValueError("activation.decay must be in (0, 1]")
    if cfg.activation.threshold <= 0.0:
        raise ValueError("activation.threshold must be > 0")
    if cfg.activation.max_depth < 1:
        raise ValueError("activation.max_depth must be >= 1")
    if not 0.0 < cfg.activation.lingering_decay <= 1.0:
        raise ValueError(
            "activation.lingering_decay must be in (0, 1]"
        )
    if cfg.activation.lingering_threshold <= 0.0:
        raise ValueError("activation.lingering_threshold must be > 0")
    if cfg.activation.lingering_max_depth < 1:
        raise ValueError("activation.lingering_max_depth must be >= 1")
    if cfg.learning.eta <= 0.0:
        raise ValueError("learning.eta must be > 0")
    if not 0.0 <= cfg.learning.min_weight < cfg.learning.max_weight:
        raise ValueError("learning min_weight must be < max_weight")
    if cfg.generation.max_attempts < 1:
        raise ValueError("generation.max_attempts must be >= 1")
    if cfg.generator.backend != "realizer":
        raise ValueError(
            "generator.backend must be 'realizer' "
            f"(got {cfg.generator.backend!r}; old backend is no longer supported)"
        )
    if not (
        0.0
        <= cfg.epistemic.suppose_threshold
        <= cfg.epistemic.know_threshold
        <= 1.0
    ):
        raise ValueError(
            "epistemic thresholds must satisfy "
            "0 <= suppose_threshold <= know_threshold <= 1"
        )
    if cfg.memory.top_k < 1:
        raise ValueError("memory.top_k must be >= 1")
    if cfg.storage.backend != "postgres":
        raise ValueError("v0.1 supports only PostgreSQL (ADR-015)")
    if cfg.safety.max_new_nodes_per_turn < 1:
        raise ValueError("safety.max_new_nodes_per_turn must be >= 1")
    if cfg.safety.max_new_edges_per_turn < 1:
        raise ValueError("safety.max_new_edges_per_turn must be >= 1")
    if cfg.safety.max_conflicts_per_turn < 0:
        raise ValueError("safety.max_conflicts_per_turn must be >= 0")
    if cfg.safety.max_forbidden_attempts < 1:
        raise ValueError("safety.max_forbidden_attempts must be >= 1")
    if cfg.sessions.idle_threshold_seconds <= 0.0:
        raise ValueError("sessions.idle_threshold_seconds must be > 0")
    if cfg.sessions.idle_check_interval_seconds <= 0.0:
        raise ValueError("sessions.idle_check_interval_seconds must be > 0")
    if cfg.sessions.default_slots_limit < 1:
        raise ValueError("sessions.default_slots_limit must be >= 1")
    if cfg.sessions.default_disk_limit_mb <= 0.0:
        raise ValueError("sessions.default_disk_limit_mb must be > 0")
    if (
        cfg.sessions.global_slots_limit
        < cfg.sessions.default_slots_limit
    ):
        raise ValueError(
            "sessions.global_slots_limit must be >= default_slots_limit"
        )
    if (
        cfg.sessions.global_disk_limit_mb
        < cfg.sessions.default_disk_limit_mb
    ):
        raise ValueError(
            "sessions.global_disk_limit_mb must be >= default_disk_limit_mb"
        )
    if cfg.visualization.max_nodes < 1:
        raise ValueError("visualization.max_nodes must be >= 1")
    if cfg.logging.max_event_chars < 256:
        raise ValueError("logging.max_event_chars must be >= 256")
    if cfg.tracing.max_trace_claims < 0:
        raise ValueError("tracing.max_trace_claims must be >= 0")
    if cfg.tracing.retention_days < 1:
        raise ValueError("tracing.retention_days must be >= 1")
    if cfg.reflection.max_open_gestalts < 1:
        raise ValueError("reflection.max_open_gestalts must be >= 1")
    for name in (
        "itch_tension_weight",
        "itch_occurrence_weight",
        "itch_age_weight",
        "itch_age_cap_hours",
    ):
        if getattr(cfg.reflection, name) < 0.0:
            raise ValueError(f"reflection.{name} must be >= 0")
    if cfg.reflection.priority_threshold < 0.0:
        raise ValueError("reflection.priority_threshold must be >= 0")
    if cfg.reflection.background_min_itch < 0.0:
        raise ValueError("reflection.background_min_itch must be >= 0")
    if cfg.reflection.dream_min_open_gestalts < 1:
        raise ValueError(
            "reflection.dream_min_open_gestalts must be >= 1"
        )
    if cfg.reflection.dream_min_supported_mentions < 1:
        raise ValueError(
            "reflection.dream_min_supported_mentions must be >= 1"
        )
    if cfg.reflection.dream_max_ops < 1:
        raise ValueError("reflection.dream_max_ops must be >= 1")
    if cfg.reflection.dream_supported_boost <= 0.0:
        raise ValueError("reflection.dream_supported_boost must be > 0")
    if not (
        0.0 < cfg.reflection.dream_contradiction_penalty <= 1.0
    ):
        raise ValueError(
            "reflection.dream_contradiction_penalty must be in (0, 1]"
        )
