"""Deterministic confidence decay, reconfirmation, and poison scoring formulas."""

from __future__ import annotations

import re
from datetime import datetime, time, timezone

from app.config import Settings
from app.store.models import Claim, RelationType, utc_now_iso

# Calendar unit conversion constant: seconds in one 24-hour day.
_SECONDS_PER_DAY = 86400.0
# Exponential decay base for half-life formula (PRD section 8: 0.5 ** (age_days / half_life)).
_HALF_LIFE_DECAY_BASE = 0.5
# ISO-8601 date-only pattern (YYYY-MM-DD) for end-of-day as_of interpretation.
_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_iso_timestamp(raw: str | datetime) -> datetime:
    """Parse an ISO-8601 date or timestamp into a timezone-aware UTC datetime."""
    if isinstance(raw, datetime):
        if raw.tzinfo is None:
            return raw.replace(tzinfo=timezone.utc)
        return raw.astimezone(timezone.utc)
    cleaned = raw.strip()
    if cleaned.endswith("Z"):
        cleaned = f"{cleaned[:-1]}+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def parse_as_of_timestamp(raw: str | datetime) -> datetime:
    """Parse an as_of boundary; date-only inputs map to end-of-day UTC."""
    if isinstance(raw, datetime):
        return parse_iso_timestamp(raw)
    cleaned = raw.strip()
    if _DATE_ONLY_RE.match(cleaned):
        base = datetime.fromisoformat(cleaned).date()
        return datetime.combine(base, time.max, tzinfo=timezone.utc)
    return parse_iso_timestamp(cleaned)


def effective_confidence(
    claim: Claim,
    now: str | datetime | None = None,
    *,
    as_of: str | datetime | None = None,
) -> float:
    """Compute effective confidence after exponential half-life decay (PRD section 8).

    Accepts an injectable clock value via `now` (or `as_of`) so tests can fast-forward time.
    """
    if claim.half_life_days is None or claim.half_life_days <= 0.0:
        return float(claim.confidence)
    ref_raw = now if now is not None else (as_of if as_of is not None else utc_now_iso())
    ref_dt = parse_iso_timestamp(ref_raw)
    last_confirmed_dt = parse_iso_timestamp(claim.last_confirmed_at)
    age_days = max(0.0, (ref_dt - last_confirmed_dt).total_seconds() / _SECONDS_PER_DAY)
    if age_days == 0.0:
        return float(claim.confidence)
    decayed = claim.confidence * (_HALF_LIFE_DECAY_BASE ** (age_days / claim.half_life_days))
    return max(0.0, min(1.0, float(decayed)))


def reinforced_confidence(
    old_confidence: float,
    source_trust: float,
    settings: Settings,
) -> float:
    """Update base confidence on reconfirmation (PRD section 8)."""
    weight = settings.scoring.reconfirmation_weight
    updated = 1.0 - (1.0 - old_confidence) * (1.0 - weight * source_trust)
    return max(0.0, min(1.0, float(updated)))


def compute_poison_score(
    source_trust: float,
    old_effective_conf: float,
    relation: RelationType,
    settings: Settings,
) -> float:
    """Compute bounded [0, 1] poison risk score for low-trust contradictory updates."""
    if relation != RelationType.CONTRADICTS:
        return 0.0
    sc = settings.scoring
    untrust = max(0.0, 1.0 - source_trust)
    low_trust_attack = (
        1.0
        if (
            source_trust < sc.poison_low_trust_threshold
            and old_effective_conf >= sc.poison_high_old_conf_threshold
        )
        else 0.0
    )
    score = (
        sc.poison_weight_untrust * untrust
        + sc.poison_weight_old_conf * old_effective_conf
        + sc.poison_weight_low_trust_flag * low_trust_attack
    )
    return max(0.0, min(1.0, float(score)))
