"""Application settings loaded from engine.yaml plus environment variables and .env files."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

from app.store.models import Cardinality, SourceType, Volatility

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_ENGINE_CONFIG_FILENAME = "engine.yaml"
DEFAULT_DB_RELATIVE_PATH = "data/memorymesh.db"
DEFAULT_CACHE_RELATIVE_PATH = ".llm_cache"
DEFAULT_DEMO_DATA_RELATIVE_PATH = "data/demo_world.json"

LLMProviderName = Literal["gemini", "openai", "none"]


def _load_env_files() -> None:
    """Load .env from repository root and backend directory if present."""
    root_env = REPO_ROOT / ".env"
    backend_env = BACKEND_DIR / ".env"
    if root_env.exists():
        load_dotenv(root_env, override=False)
    if backend_env.exists():
        load_dotenv(backend_env, override=False)


def _resolve_path(raw: str, base_dir: Path) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else (base_dir / path)


def _load_yaml_config(config_path: Path) -> dict[str, Any]:
    """Read and parse the engine YAML configuration file."""
    if not config_path.exists():
        raise FileNotFoundError(f"Engine configuration file not found: {config_path}")
    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Engine configuration at {config_path} must be a YAML mapping.")
    return data


class ServerConfig(BaseModel):
    """Server bind host, port, and CORS origins."""

    host: str
    port: int
    cors_origins: list[str]


class LLMConfig(BaseModel):
    """LLM provider defaults, endpoints, temperature, timeout, and retry settings."""

    provider: LLMProviderName
    offline_mode: bool = False
    default_models: dict[str, str]
    provider_urls: dict[str, str]
    temperature: float
    timeout_seconds: float
    max_retries: int


class EmbeddingsConfig(BaseModel):
    """Embedding model selection."""

    model: str


class ThresholdsConfig(BaseModel):
    """Similarity, decision margin, recency bonus, and quarantine thresholds."""

    candidate_similarity: float
    entity_alias_similarity: float
    predicate_similarity: float
    replace_margin: float
    reject_margin: float
    recency_bonus: float
    quarantine_trust_cutoff: float
    poison_score_cutoff: float


class ScoringConfig(BaseModel):
    """Confidence reconfirmation, fallback certainty, poison risk signals, and curve settings."""

    reconfirmation_weight: float
    fallback_certainty: float
    default_claim_confidence: float
    poison_low_trust_cutoff: float
    poison_high_old_conf_cutoff: float
    poison_new_source_max_claims: int
    poison_semantic_distance_scale: float
    poison_weight_low_trust: float
    poison_weight_unverified: float
    poison_weight_high_old_conf: float
    poison_weight_semantic_distance: float
    poison_weight_new_source: float
    confidence_curve_points: int
    confidence_curve_horizon_days: int


class TrustConfig(BaseModel):
    """Beta source trust prior strength, feedback weights, and source type priors."""

    prior_strength: float
    confirm_alpha_delta: float
    refute_beta_delta: float
    source_type_priors: dict[SourceType, float]


class RetrievalConfig(BaseModel):
    """Retrieval ranking status weights, similarity cutoffs, and top_k limit."""

    top_k: int
    min_similarity: float
    relative_similarity_ratio: float
    as_of_valid_weight: float
    status_weights: dict[str, float]


class SSEConfig(BaseModel):
    """Server-Sent Events streaming heartbeat and queue settings."""

    heartbeat_seconds: float
    subscriber_queue_size: int


class DecisionsAPIConfig(BaseModel):
    """Pagination bounds for GET /decisions."""

    default_limit: int
    max_limit: int


class ScopeExtractionConfig(BaseModel):
    """Configurable scope keywords and canonical dimension mappings."""

    default_scoped_subject: str
    dimensions: dict[str, list[str]]
    canonical_values: dict[str, str] = Field(default_factory=dict)


class UnknownPredicateDefaultsConfig(BaseModel):
    """Fallback cardinality and volatility heuristics for unseen predicates."""

    default_cardinality: Cardinality
    default_volatility: Volatility
    many_verb_prefixes: list[str] = Field(default_factory=list)


class PredicateSeedConfig(BaseModel):
    """Single seeded predicate entry from engine.yaml."""

    name: str
    cardinality: Cardinality
    volatility: Volatility = Volatility.MEDIUM
    half_life_days: float | None = None
    aliases: list[str] = Field(default_factory=list)


class EdgeStyleConfig(BaseModel):
    """Visual styling metadata for a claim_links edge kind served via GET /meta."""

    label: str
    stroke: str
    dasharray: str | None = None


class UIMetaConfig(BaseModel):
    """Shared labels, colors, roles, and edge styles exposed via GET /meta."""

    status_colors: dict[str, str] = Field(default_factory=dict)
    status_labels: dict[str, str] = Field(default_factory=dict)
    status_roles: dict[str, list[str]] = Field(default_factory=dict)
    action_labels: dict[str, str] = Field(default_factory=dict)
    action_colors: dict[str, str] = Field(default_factory=dict)
    conflict_labels: dict[str, str] = Field(default_factory=dict)
    edge_styles: dict[str, EdgeStyleConfig] = Field(default_factory=dict)
    review_kind_colors: dict[str, str] = Field(default_factory=dict)
    review_kind_labels: dict[str, str] = Field(default_factory=dict)
    review_resolutions: dict[str, str] = Field(default_factory=dict)


class EngineConfig(BaseModel):
    """Complete typed representation of backend/engine.yaml."""

    server: ServerConfig
    llm: LLMConfig
    embeddings: EmbeddingsConfig
    thresholds: ThresholdsConfig
    scoring: ScoringConfig
    trust: TrustConfig
    volatility_half_lives: dict[Volatility, float | None]
    retrieval: RetrievalConfig
    sse: SSEConfig
    decisions_api: DecisionsAPIConfig
    scope_extraction: ScopeExtractionConfig
    unknown_predicate_defaults: UnknownPredicateDefaultsConfig
    predicates: list[PredicateSeedConfig]
    ui_meta: UIMetaConfig = Field(default_factory=UIMetaConfig)


def load_engine_config(config_path: Path | None = None) -> EngineConfig:
    """Load and validate EngineConfig from YAML."""
    path = config_path or _resolve_path(
        os.getenv("ENGINE_CONFIG_PATH", DEFAULT_ENGINE_CONFIG_FILENAME).strip(),
        BACKEND_DIR,
    )
    raw = _load_yaml_config(path)
    return EngineConfig.model_validate(raw)


class Settings(BaseModel):
    """Typed runtime configuration combining engine.yaml with .env overrides."""

    engine: EngineConfig = Field(default_factory=load_engine_config)
    llm_provider: LLMProviderName | None = None
    offline_mode: bool | None = None
    llm_api_key: str = ""
    gemini_api_key: str = ""
    openai_api_key: str = ""
    openai_base_url: str = ""
    llm_model: str = ""
    db_path: Path = Field(default_factory=lambda: BACKEND_DIR / DEFAULT_DB_RELATIVE_PATH)
    cache_dir: Path = Field(default_factory=lambda: BACKEND_DIR / DEFAULT_CACHE_RELATIVE_PATH)
    prompts_dir: Path = Field(default_factory=lambda: BACKEND_DIR / "prompts")
    demo_data_path: Path = Field(
        default_factory=lambda: BACKEND_DIR / DEFAULT_DEMO_DATA_RELATIVE_PATH
    )
    embedding_model: str | None = None
    cors_origins: list[str] | None = None
    api_host: str | None = None
    api_port: int | None = None

    def model_post_init(self, __context: Any) -> None:
        """Populate optional runtime fields from engine.yaml defaults when omitted."""
        if self.llm_provider is None:
            self.llm_provider = self.engine.llm.provider
        if self.offline_mode is None:
            self.offline_mode = self.engine.llm.offline_mode
        if self.embedding_model is None:
            self.embedding_model = self.engine.embeddings.model
        if self.cors_origins is None:
            self.cors_origins = list(self.engine.server.cors_origins)
        if self.api_host is None:
            self.api_host = self.engine.server.host
        if self.api_port is None:
            self.api_port = self.engine.server.port

    @property
    def thresholds(self) -> ThresholdsConfig:
        """Shortcut to threshold configuration."""
        return self.engine.thresholds

    @property
    def scoring(self) -> ScoringConfig:
        """Shortcut to scoring configuration."""
        return self.engine.scoring

    @property
    def trust(self) -> TrustConfig:
        """Shortcut to source trust configuration."""
        return self.engine.trust

    @property
    def predicate_aliases(self) -> dict[str, str]:
        """Return a flat mapping of alias -> canonical predicate name from config."""
        mapping: dict[str, str] = {}
        for pred in self.engine.predicates:
            for alias in pred.aliases:
                mapping[alias.strip().lower()] = pred.name
        return mapping

    def resolved_api_key(self) -> str:
        """Return the API key for the active LLM provider."""
        if self.llm_provider == "gemini":
            return self.gemini_api_key or self.llm_api_key
        if self.llm_provider == "openai":
            return self.openai_api_key or self.llm_api_key
        return ""

    def resolved_model(self) -> str:
        """Return the active model name, falling back to engine.yaml defaults."""
        if self.llm_model:
            return self.llm_model
        provider = self.llm_provider or self.engine.llm.provider
        return self.engine.llm.default_models[provider]

    @classmethod
    def from_env(cls, config_path: Path | None = None) -> Settings:
        """Construct Settings from engine.yaml plus environment variables and .env files."""
        _load_env_files()
        engine_cfg = load_engine_config(config_path)

        provider_raw = os.getenv("LLM_PROVIDER", engine_cfg.llm.provider).strip().lower()
        if provider_raw not in ("gemini", "openai", "none"):
            raise ValueError(
                f"Invalid LLM_PROVIDER '{provider_raw}'. Expected gemini, openai, or none."
            )
        provider: LLMProviderName = provider_raw  # type: ignore[assignment]

        cors_raw = os.getenv("CORS_ORIGINS", "")
        cors_origins = (
            [origin.strip() for origin in cors_raw.split(",") if origin.strip()]
            if cors_raw
            else list(engine_cfg.server.cors_origins)
        )

        port_raw = os.getenv("API_PORT", "").strip()
        api_port = int(port_raw) if port_raw else engine_cfg.server.port
        offline_raw = os.getenv("OFFLINE_MODE", "").strip().lower()
        offline_mode = (
            offline_raw in ("1", "true", "yes", "on")
            if offline_raw
            else engine_cfg.llm.offline_mode
        )

        return cls(
            engine=engine_cfg,
            llm_provider=provider,
            offline_mode=offline_mode,
            llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
            openai_base_url=os.getenv("OPENAI_BASE_URL", "").strip(),
            llm_model=os.getenv("LLM_MODEL", "").strip(),
            db_path=_resolve_path(
                os.getenv("DB_PATH", DEFAULT_DB_RELATIVE_PATH).strip(), BACKEND_DIR
            ),
            cache_dir=_resolve_path(
                os.getenv("CACHE_DIR", DEFAULT_CACHE_RELATIVE_PATH).strip(), BACKEND_DIR
            ),
            prompts_dir=_resolve_path(
                os.getenv("PROMPTS_DIR", "prompts").strip(), BACKEND_DIR
            ),
            demo_data_path=_resolve_path(
                os.getenv("DEMO_DATA_PATH", DEFAULT_DEMO_DATA_RELATIVE_PATH).strip(),
                BACKEND_DIR,
            ),
            embedding_model=os.getenv(
                "EMBEDDING_MODEL", engine_cfg.embeddings.model
            ).strip(),
            cors_origins=cors_origins,
            api_host=os.getenv("API_HOST", engine_cfg.server.host).strip(),
            api_port=api_port,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings.from_env()
