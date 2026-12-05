"""Temporal validity helpers implementing as_of(date) point-in-time filtering."""

from __future__ import annotations

from datetime import datetime

from app.engine.scoring import parse_as_of_timestamp, parse_iso_timestamp
from app.store.models import Claim, Status
from app.store.repositories import Store

# Statuses that represent claims accepted as believed truth during their validity window.
_BELIEVED_VALID_STATUSES = frozenset(
    {Status.CURRENT, Status.SCOPED, Status.HISTORICAL}
)


def is_claim_valid_as_of(claim: Claim, as_of_dt: datetime) -> bool:
    """Return True if a claim was believed valid at as_of_dt (PRD section 6 F4)."""
    if claim.status not in _BELIEVED_VALID_STATUSES:
        return False
    valid_from_dt = parse_iso_timestamp(claim.valid_from)
    if valid_from_dt > as_of_dt:
        return False
    if claim.valid_to is not None:
        valid_to_dt = parse_iso_timestamp(claim.valid_to)
        if valid_to_dt <= as_of_dt:
            return False
    return True


def filter_claims_as_of(
    claims: list[Claim],
    as_of: str | datetime,
) -> list[Claim]:
    """Filter a list of claims to those believed valid at the given as_of date/timestamp."""
    as_of_dt = parse_as_of_timestamp(as_of)
    return [claim for claim in claims if is_claim_valid_as_of(claim, as_of_dt)]


def claims_as_of(store: Store, as_of: str | datetime) -> list[Claim]:
    """Return all claims from SQLite that were believed valid at the given as_of date."""
    return filter_claims_as_of(store.claims.list_all(), as_of)
