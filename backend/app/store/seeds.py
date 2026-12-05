"""Seed helpers loading default predicates and source type priors from engine.yaml."""

from __future__ import annotations

from app.config import EngineConfig, load_engine_config
from app.store.db import Database
from app.store.models import Predicate, SourceType, SourceTypePrior

# Precision rounding constant for stored Beta prior parameters.
_PRIOR_DECIMAL_PLACES = 4


def build_default_predicates(engine_cfg: EngineConfig | None = None) -> list[Predicate]:
    """Build the seed predicate list from engine.yaml configuration."""
    cfg = engine_cfg or load_engine_config()
    return [
        Predicate(
            name=item.name,
            cardinality=item.cardinality,
            half_life_days=item.half_life_days,
            volatility=item.volatility,
            auto_added=False,
        )
        for item in cfg.predicates
    ]


def build_source_type_priors(
    engine_cfg: EngineConfig | None = None,
) -> dict[SourceType, SourceTypePrior]:
    """Compute Beta alpha/beta prior records from engine.yaml source_type_priors."""
    cfg = engine_cfg or load_engine_config()
    strength = cfg.trust.prior_strength
    priors: dict[SourceType, SourceTypePrior] = {}
    for source_type, prior in cfg.trust.source_type_priors.items():
        priors[source_type] = SourceTypePrior(
            type=source_type,
            prior=prior,
            alpha=round(prior * strength, _PRIOR_DECIMAL_PLACES),
            beta=round((1.0 - prior) * strength, _PRIOR_DECIMAL_PLACES),
        )
    return priors


def seed_defaults(db: Database, engine_cfg: EngineConfig | None = None) -> None:
    """Insert default predicates and source type priors without overwriting custom edits."""
    cfg = engine_cfg or load_engine_config()
    predicates = build_default_predicates(cfg)
    priors = build_source_type_priors(cfg)
    with db.connection() as conn:
        for pred in predicates:
            conn.execute(
                """
                INSERT OR IGNORE INTO predicates
                    (name, cardinality, half_life_days, volatility, auto_added)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    pred.name,
                    pred.cardinality.value,
                    pred.half_life_days,
                    pred.volatility.value,
                    int(pred.auto_added),
                ),
            )
        for prior in priors.values():
            conn.execute(
                """
                INSERT OR IGNORE INTO source_type_priors (type, prior, alpha, beta)
                VALUES (?, ?, ?, ?)
                """,
                (prior.type.value, prior.prior, prior.alpha, prior.beta),
            )
