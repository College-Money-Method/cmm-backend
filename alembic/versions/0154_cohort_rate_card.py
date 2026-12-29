"""Sales: cohort rate card, seeded with the 2027–28 prices

``cohort_prices`` holds the list price per school for each cycle, cohort and
grade 9–12 enrollment tier (under 250, 250–500, over 500). Seeded from
"2027-28 CMM rate card.xlsx" for cycle ``2027-2028``.

The seed looks the cycle and cohorts up by name. If any is missing (a fresh or
test database) it skips the seed and only creates the table, so an environment
gets the whole sheet or none of it, and the migration never fails over data.

Revision ID: 0154
Revises: 0153
"""

from __future__ import annotations

import uuid

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0154"
down_revision = "0153"
branch_labels = None
depends_on = None

_CYCLE = "2027-2028"
_TIERS = ("under_250", "250_500", "over_500")
# Cohort: (under 250, 250–500, over 500) annual price in USD.
_RATE_CARD = {
    "BAISCC": (2000, 2500, 2900),
    "BOS": (2750, 3250, 3500),
    "CT": (2250, 2750, 3250),
    "EAST": (2750, 3300, 3750),
    "LAISCC": (2250, 2750, 3250),
    "MD": (2750, 3250, 3750),
    "MN": (2750, 3250, 3750),
    "MOUNT": (2750, 3300, 3850),
    "NYC": (2750, 3250, 3750),
    "SAIS": (1750, 2250, 2750),
    "TN": (2250, 2750, 3250),
    "TX": (2750, 3250, 3750),
}


def upgrade() -> None:
    prices = op.create_table(
        "cohort_prices",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("cycle_id", sa.Uuid(), sa.ForeignKey("cycles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cohort_id", sa.Uuid(), sa.ForeignKey("cohorts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("enrollment_tier", sa.Text(), nullable=False),
        sa.Column("annual_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("created_at", postgresql.TIMESTAMP(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("cycle_id", "cohort_id", "enrollment_tier", name="uq_cohort_prices_cycle_cohort_tier"),
        sa.CheckConstraint(
            "enrollment_tier IN ('under_250', '250_500', 'over_500')", name="ck_cohort_prices_enrollment_tier"
        ),
        sa.CheckConstraint("annual_price >= 0", name="ck_cohort_prices_annual_price"),
    )
    op.create_index("idx_cohort_prices_cohort_id", "cohort_prices", ["cohort_id"])

    conn = op.get_bind()
    cycle_id = conn.execute(sa.text("SELECT id FROM cycles WHERE name = :n"), {"n": _CYCLE}).scalar()
    if cycle_id is None:
        print(f"Rate card seed skipped: cycle {_CYCLE!r} not found")
        return
    cohort_ids = dict(
        conn.execute(
            sa.text("SELECT name, id FROM cohorts WHERE name IN :names").bindparams(
                sa.bindparam("names", expanding=True)
            ),
            {"names": list(_RATE_CARD)},
        ).all()
    )
    missing = sorted(set(_RATE_CARD) - set(cohort_ids))
    if missing:
        print(f"Rate card seed skipped: cohorts not found: {', '.join(missing)}")
        return

    op.bulk_insert(
        prices,
        [
            {
                "id": uuid.uuid4(),
                "cycle_id": cycle_id,
                "cohort_id": cohort_ids[cohort],
                "enrollment_tier": tier,
                "annual_price": price,
            }
            for cohort, row in _RATE_CARD.items()
            for tier, price in zip(_TIERS, row, strict=True)
        ],
    )


def downgrade() -> None:
    op.drop_index("idx_cohort_prices_cohort_id", table_name="cohort_prices")
    op.drop_table("cohort_prices")
