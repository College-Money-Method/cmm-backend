"""Admin read of the current cohort rate card (cohort × enrollment tier)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter
from pydantic import BaseModel

from src.auth.deps import AdminDep
from src.db.deps import DbDep
from src.sales.rate_card import current_rate_card

router = APIRouter(prefix="/api/v1/cohort-prices", tags=["cohort-prices"])


class CohortRate(BaseModel):
    cohort_id: uuid.UUID
    cohort_name: str
    # Keyed by tier: "under_250", "250_500", "over_500".
    prices: dict[str, float]


class RateCard(BaseModel):
    cycle_id: uuid.UUID | None = None
    cycle_name: str | None = None
    cohorts: list[CohortRate] = []


@router.get("/current", response_model=RateCard)
def get_current_rate_card(_admin: AdminDep, db: DbDep) -> RateCard:
    """The latest cycle's prices. Empty when no rate card has been loaded."""
    cycle, cohorts = current_rate_card(db)
    if cycle is None:
        return RateCard()
    return RateCard(
        cycle_id=cycle.id,
        cycle_name=cycle.name,
        cohorts=[CohortRate(cohort_id=c.id, cohort_name=c.name, prices=p) for c, p in cohorts],
    )
