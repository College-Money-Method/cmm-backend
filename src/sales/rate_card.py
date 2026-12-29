"""The cohort rate card: list price per school by cohort and grade 9–12 tier.

Rows live in ``cohort_prices`` (one per cycle, cohort and tier). The "current"
card is the latest cycle that has any prices, which is the cycle proposals are
being quoted for (2027–28 when it was seeded in December 2026).
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.cycles.models import Cohort, Cycle
from src.sales.models import ENROLLMENT_TIERS, CohortPrice


def enrollment_tier(enrollment_9_12: int | None) -> str | None:
    """Price tier for an upper school enrollment; same bands as ``schools.enrollment_range``."""
    if enrollment_9_12 is None:
        return None
    if enrollment_9_12 < 250:
        return ENROLLMENT_TIERS[0]
    if enrollment_9_12 <= 500:
        return ENROLLMENT_TIERS[1]
    return ENROLLMENT_TIERS[2]


def current_rate_card(db: Session) -> tuple[Cycle | None, list[tuple[Cohort, dict[str, float]]]]:
    """The newest priced cycle and, per cohort on it, ``{tier: annual price}``."""
    cycle = db.scalars(
        select(Cycle)
        .join(CohortPrice, CohortPrice.cycle_id == Cycle.id)
        .order_by(Cycle.end_date.desc().nulls_last(), Cycle.name.desc())
        .limit(1)
    ).first()
    if cycle is None:
        return None, []
    rows = db.execute(
        select(Cohort, CohortPrice.enrollment_tier, CohortPrice.annual_price)
        .join(CohortPrice, CohortPrice.cohort_id == Cohort.id)
        .where(CohortPrice.cycle_id == cycle.id)
        .order_by(Cohort.name)
    ).all()
    by_cohort: dict[object, tuple[Cohort, dict[str, float]]] = {}
    for cohort, tier, price in rows:
        by_cohort.setdefault(cohort.id, (cohort, {}))[1][tier] = float(price)
    return cycle, list(by_cohort.values())
