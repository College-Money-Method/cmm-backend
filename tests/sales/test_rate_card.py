"""Cohort rate card: tier bands and the admin "current card" endpoint."""

from __future__ import annotations

from datetime import date

import pytest

from src.auth.deps import require_admin
from src.cycles.models import Cohort, Cycle
from src.main import app
from src.sales.models import CohortPrice
from src.sales.rate_card import enrollment_tier
from tests.schools.src_test_support import install, make_session_factory


@pytest.mark.parametrize(("n", "tier"), [
    (None, None), (1, "under_250"), (249, "under_250"), (250, "250_500"), (500, "250_500"), (501, "over_500"),
])
def test_tiers_match_the_rate_card_bands(n, tier):
    assert enrollment_tier(n) == tier


@pytest.fixture
def env():
    factory = make_session_factory()
    client = install(factory)
    app.dependency_overrides[require_admin] = lambda: object()
    client.factory = factory
    yield client
    app.dependency_overrides.clear()


def _price(cycle, cohort, tier, amount):
    return CohortPrice(cycle_id=cycle.id, cohort_id=cohort.id, enrollment_tier=tier, annual_price=amount)


def test_current_card_is_the_newest_priced_cycle(env):
    with env.factory() as db:
        # SQLite applies the one-current-cycle index to every row, so only two cycles.
        old = Cycle(name="2026-2027", end_date=date(2027, 6, 30), is_current=True)
        new = Cycle(name="2027-2028", end_date=date(2028, 6, 30))
        tx, bos = Cohort(name="TX"), Cohort(name="BOS")
        db.add_all([old, new, tx, bos])
        db.flush()
        db.add_all([
            _price(old, tx, "under_250", 2500),
            _price(new, tx, "under_250", 2750), _price(new, tx, "250_500", 3250), _price(new, tx, "over_500", 3750),
            _price(new, bos, "over_500", 3500),
        ])
        db.commit()

    body = env.get("/api/v1/cohort-prices/current").json()

    assert body["cycle_name"] == "2027-2028"
    assert [(c["cohort_name"], c["prices"]) for c in body["cohorts"]] == [
        ("BOS", {"over_500": 3500.0}),
        ("TX", {"under_250": 2750.0, "250_500": 3250.0, "over_500": 3750.0}),
    ]


def test_no_rate_card_returns_an_empty_card(env):
    assert env.get("/api/v1/cohort-prices/current").json() == {"cycle_id": None, "cycle_name": None, "cohorts": []}


def test_rate_card_requires_admin(env):
    app.dependency_overrides.pop(require_admin)
    assert env.get("/api/v1/cohort-prices/current").status_code in (401, 403)
