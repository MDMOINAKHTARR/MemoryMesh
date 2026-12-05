"""Deterministic confidence decay, reconfirmation, poison scoring, and decay curve generation."""

from __future__ import annotations

import re
from datetime import datetime, time, timedelta, timezone

from pydantic import BaseModel, Field

from app.config import Settings
from app.store.models import (
    Claim,
    FeedbackOutcome,
    RelationType,
    SourceType,
    Status,
    utc_now_iso,
)
from app.store.repositories import Store

# Calendar unit conversion constant: seconds in one 24-hour day.
_SECONDS_PER_DAY = 86400.0
# Exponential decay base for half-life formula (PRD section 8: 0.5 ** (age_days / half_life)).
_HALF_LIFE_DECAY_BASE = 0.5
# ISO-8601 date-only pattern (YYYY-MM-DD) for end-of-day as_of interpretation.
_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Precision rounding constant for confidence curve values.
_CURVE_DECIMAL_PLACES = 4


class ConfidenceCurvePoint(BaseModel):
    """Single timestamped confidence sample on a claim's decay curve."""

    timestamp: str
    date_label: str
    day_offset: float
    confidence: float
    event_kind: str


class ConfidenceCurveResponse(BaseModel):
    """Full decay curve response returned by GET /claims/{id}/confidence-curve."""

    claim_id: str
    subject: str
    predicate: str
    object: str
    status: Status
    base_confidence: float
    effective_confidence: float
    half_life_days: float | None = None
    observed_at: str
    last_confirmed_at: str
    points: list[ConfidenceCurvePoint] = Field(default_factory=list)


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
    source_type: SourceType,
    old_status: Status,
    old_effective_conf: float,
    semantic_distance: float,
    source_claim_count: int,
    relation: RelationType,
    settings: Settings,
) -> float:
    """Compute a bounded [0, 1] poison risk score from five weighted signals in engine.yaml.

    Only contradictory updates carry poison risk (non-contradictory relations return 0.0).
    All cutoffs and weights are read from `settings.scoring` (backed by backend/engine.yaml):

    1. Low source trust (`poison_weight_low_trust`, default 0.30):
       1.0 when `source_trust < poison_low_trust_cutoff` (default 0.40), else 0.0.
       Captures untrusted or previously refuted sources attempting to overwrite facts.
    2. Unverified source type (`poison_weight_unverified`, default 0.20):
       1.0 when `source_type == SourceType.UNVERIFIED`, else 0.0.
       Captures anonymous web/chat/scraper provenance that lacks institutional verification.
    3. Overwriting a high-confidence CURRENT claim (`poison_weight_high_old_conf`, default 0.20):
       1.0 when `old_status == Status.CURRENT` and `old_effective_conf > poison_high_old_conf_cutoff`
       (default 0.70), else 0.0. Protects strongly established live facts from sudden hijacking.
    4. Large semantic distance between old and new objects (`poison_weight_semantic_distance`, default 0.15):
       `min(1.0, max(0.0, semantic_distance) / poison_semantic_distance_scale)` where
       `semantic_distance = 1 - cosine_similarity(embed(old_object), embed(new_object))`.
       Flags drastic anomalous value jumps relative to minor incremental updates.
    5. New source with few claims (`poison_weight_new_source`, default 0.15):
       1.0 when `source_claim_count < poison_new_source_max_claims` (default 3), else 0.0.
       Raises scrutiny on brand-new sources with no track record in the store.
    """
    if relation != RelationType.CONTRADICTS:
        return 0.0
    sc = settings.scoring
    sig_low_trust = 1.0 if source_trust < sc.poison_low_trust_cutoff else 0.0
    sig_unverified = 1.0 if source_type == SourceType.UNVERIFIED else 0.0
    sig_high_old_conf = (
        1.0
        if (
            old_status == Status.CURRENT
            and old_effective_conf > sc.poison_high_old_conf_cutoff
        )
        else 0.0
    )
    scale = sc.poison_semantic_distance_scale if sc.poison_semantic_distance_scale > 0.0 else 1.0
    sig_distance = max(0.0, min(1.0, max(0.0, semantic_distance) / scale))
    sig_new_source = 1.0 if source_claim_count < sc.poison_new_source_max_claims else 0.0

    score = (
        sc.poison_weight_low_trust * sig_low_trust
        + sc.poison_weight_unverified * sig_unverified
        + sc.poison_weight_high_old_conf * sig_high_old_conf
        + sc.poison_weight_semantic_distance * sig_distance
        + sc.poison_weight_new_source * sig_new_source
    )
    return max(0.0, min(1.0, float(score)))


def _decay_value(base: float, elapsed_days: float, half_life: float | None) -> float:
    if half_life is None or half_life <= 0.0 or elapsed_days <= 0.0:
        return max(0.0, min(1.0, float(base)))
    return max(0.0, min(1.0, float(base * (_HALF_LIFE_DECAY_BASE ** (elapsed_days / half_life)))))


def build_confidence_curve(
    claim_id: str,
    store: Store,
    settings: Settings,
    *,
    now: str | datetime | None = None,
) -> ConfidenceCurveResponse:
    """Build timestamped confidence decay curve points including reconfirmation spikes."""
    claim = store.claims.get(claim_id)
    if claim is None:
        raise KeyError(f"Claim not found: {claim_id}")

    ref_dt = parse_iso_timestamp(now if now is not None else utc_now_iso())
    start_dt = parse_iso_timestamp(claim.observed_at)
    half_life = claim.half_life_days

    # Gather reconfirmation events (REINFORCE provenance + CONFIRMED feedback events).
    reconfirm_events: list[tuple[datetime, float]] = []
    sources_by_id = {s.id: s for s in store.sources.list_all()}
    for prov in store.provenance.list_for_claim(claim.id):
        prov_dt = parse_iso_timestamp(prov.observed_at)
        src = sources_by_id.get(prov.source_id)
        trust_val = src.trust if src is not None else 0.5
        if prov_dt >= start_dt:
            reconfirm_events.append((prov_dt, trust_val))
    for tev in store.trust_events.list_all():
        if tev.claim_id == claim.id and tev.outcome == FeedbackOutcome.CONFIRMED:
            ev_dt = parse_iso_timestamp(tev.created_at)
            if ev_dt >= start_dt:
                reconfirm_events.append((ev_dt, tev.trust_after))
    reconfirm_events.sort(key=lambda pair: pair[0])

    # Reconstruct initial confidence prior to reconfirmations so spikes match stored base confidence.
    current_base = float(claim.confidence)
    initial_base = current_base
    weight = settings.scoring.reconfirmation_weight
    for _, trust_val in reversed(reconfirm_events):
        factor = 1.0 - weight * trust_val
        if factor > 0.0:
            initial_base = max(0.0, min(1.0, 1.0 - (1.0 - initial_base) / factor))

    horizon_days = max(
        float(settings.scoring.confidence_curve_horizon_days),
        float(half_life * 2.0) if half_life else float(settings.scoring.confidence_curve_horizon_days),
    )
    end_dt = max(ref_dt, start_dt + timedelta(days=horizon_days))
    if reconfirm_events:
        end_dt = max(end_dt, reconfirm_events[-1][0] + timedelta(days=horizon_days / 2.0))

    total_days = max(1.0, (end_dt - start_dt).total_seconds() / _SECONDS_PER_DAY)
    sample_count = max(2, settings.scoring.confidence_curve_points)

    # Build chronological sample timestamps merged with exact reconfirmation and `now` timestamps.
    sample_dts: list[tuple[datetime, str]] = []
    for idx in range(sample_count + 1):
        frac = idx / sample_count
        dt = start_dt + timedelta(days=total_days * frac)
        kind = "initial" if idx == 0 else ("projected" if dt > ref_dt else "decay")
        sample_dts.append((dt, kind))

    if start_dt <= ref_dt <= end_dt:
        sample_dts.append((ref_dt, "now"))

    # Simulate piecewise decay across reconfirmation events so spikes render clearly.
    points: list[ConfidenceCurvePoint] = []
    reconfirm_idx = 0
    active_base = initial_base
    last_reset_dt = start_dt

    sample_dts.sort(key=lambda item: item[0])

    def _emit_point(dt: datetime, conf: float, kind: str) -> None:
        day_off = round((dt - start_dt).total_seconds() / _SECONDS_PER_DAY, 2)
        points.append(
            ConfidenceCurvePoint(
                timestamp=dt.isoformat().replace("+00:00", "Z"),
                date_label=dt.strftime("%Y-%m-%d"),
                day_offset=day_off,
                confidence=round(conf, _CURVE_DECIMAL_PLACES),
                event_kind=kind,
            )
        )

    for dt, kind in sample_dts:
        while reconfirm_idx < len(reconfirm_events) and reconfirm_events[reconfirm_idx][0] <= dt:
            rec_dt, rec_trust = reconfirm_events[reconfirm_idx]
            elapsed_before = max(0.0, (rec_dt - last_reset_dt).total_seconds() / _SECONDS_PER_DAY)
            pre_conf = _decay_value(active_base, elapsed_before, half_life)
            _emit_point(rec_dt, pre_conf, "decay")
            active_base = reinforced_confidence(active_base, rec_trust, settings)
            last_reset_dt = rec_dt
            _emit_point(rec_dt, active_base, "reconfirmed")
            reconfirm_idx += 1

        elapsed = max(0.0, (dt - last_reset_dt).total_seconds() / _SECONDS_PER_DAY)
        conf = _decay_value(active_base, elapsed, half_life)
        _emit_point(dt, conf, kind)

    eff_now = effective_confidence(claim, now=ref_dt)
    return ConfidenceCurveResponse(
        claim_id=claim.id,
        subject=claim.subject,
        predicate=claim.predicate,
        object=claim.object,
        status=claim.status,
        base_confidence=round(claim.confidence, _CURVE_DECIMAL_PLACES),
        effective_confidence=round(eff_now, _CURVE_DECIMAL_PLACES),
        half_life_days=claim.half_life_days,
        observed_at=claim.observed_at,
        last_confirmed_at=claim.last_confirmed_at,
        points=points,
    )
