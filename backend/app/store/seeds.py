"""Seed data for the predicate registry and source type Beta priors."""

from __future__ import annotations

from app.store.db import Database
from app.store.models import Predicate, SourceType, SourceTypePrior

PRIOR_STRENGTH = 4.0

DEFAULT_PREDICATES: list[Predicate] = [
    Predicate(name="python_version", cardinality="ONE", half_life_days=30.0),
    Predicate(name="postgres_version", cardinality="ONE", half_life_days=180.0),
    Predicate(name="owns_service", cardinality="MANY", half_life_days=180.0),
    Predicate(name="uses_package", cardinality="MANY", half_life_days=180.0),
    Predicate(name="region", cardinality="ONE", half_life_days=None),
    Predicate(name="deployed_on", cardinality="ONE", half_life_days=90.0),
    # Three additional infrastructure predicates for the demo domain.
    Predicate(name="runtime_env", cardinality="ONE", half_life_days=90.0),
    Predicate(name="oncall_owner", cardinality="ONE", half_life_days=30.0),
    Predicate(name="depends_on_service", cardinality="MANY", half_life_days=180.0),
]

SOURCE_TYPE_PRIORS: dict[SourceType, SourceTypePrior] = {
    "official": SourceTypePrior(
        type="official",
        prior=0.9,
        alpha=round(0.9 * PRIOR_STRENGTH, 4),
        beta=round(0.1 * PRIOR_STRENGTH, 4),
    ),
    "human": SourceTypePrior(
        type="human",
        prior=0.7,
        alpha=round(0.7 * PRIOR_STRENGTH, 4),
        beta=round(0.3 * PRIOR_STRENGTH, 4),
    ),
    "agent": SourceTypePrior(
        type="agent",
        prior=0.5,
        alpha=round(0.5 * PRIOR_STRENGTH, 4),
        beta=round(0.5 * PRIOR_STRENGTH, 4),
    ),
    "unverified": SourceTypePrior(
        type="unverified",
        prior=0.3,
        alpha=round(0.3 * PRIOR_STRENGTH, 4),
        beta=round(0.7 * PRIOR_STRENGTH, 4),
    ),
}


def seed_defaults(db: Database) -> None:
    """Insert default predicates and source type priors without overwriting custom edits."""
    with db.connection() as conn:
        for pred in DEFAULT_PREDICATES:
            conn.execute(
                """
                INSERT OR IGNORE INTO predicates (name, cardinality, half_life_days)
                VALUES (?, ?, ?)
                """,
                (pred.name, pred.cardinality, pred.half_life_days),
            )
        for prior in SOURCE_TYPE_PRIORS.values():
            conn.execute(
                """
                INSERT OR IGNORE INTO source_type_priors (type, prior, alpha, beta)
                VALUES (?, ?, ?, ?)
                """,
                (prior.type, prior.prior, prior.alpha, prior.beta),
            )
