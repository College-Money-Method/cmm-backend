"""Colleges: Interactive College Data Set (need/merit profile, scholarships, award-chart criteria)

All keyed by ``colleges.id`` and current-values only. ``college_aid_profiles`` is one
row per college; ``college_scholarships`` lists admission-linked scholarships and
``college_scholarship_criteria`` holds one row per cell of a published GPA/test chart.

Revision ID: 0152
Revises: 0151
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0152"
down_revision = "0151"
branch_labels = None
depends_on = None

_TS = postgresql.TIMESTAMP(timezone=True)
_UUID = postgresql.UUID(as_uuid=True)


def _text(*names: str) -> list[sa.Column]:
    return [sa.Column(n, sa.Text(), nullable=True) for n in names]


def _money(*names: str) -> list[sa.Column]:
    return [sa.Column(n, sa.Numeric(10, 2), nullable=True) for n in names]


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def upgrade() -> None:
    op.create_table(
        "college_aid_profiles",
        sa.Column("college_id", _UUID, sa.ForeignKey("colleges.id", ondelete="CASCADE"), primary_key=True),
        *_text("need_source_url"),
        sa.Column("need_verified_on", sa.Date(), nullable=True),
        sa.Column("pct_need_met_with_grants", sa.Numeric(5, 4), nullable=True),
        sa.Column("no_loan", sa.Boolean(), nullable=True),
        *_money("avg_need_based_grant", "avg_debt_at_graduation"),
        *_text("income_promise"),
        *_money("income_promise_income_max"),
        *_text(
            "income_promise_url", "home_equity_policy", "noncustodial_policy", "business_farm_assets_policy",
            "sibling_policy", "need_blind_policy", "outside_scholarship_policy", "appeal_policy",
            "grant_consistency_policy", "aid_deadlines", "merit_source_url",
        ),
        sa.Column("merit_verified_on", sa.Date(), nullable=True),
        sa.Column("merit_available", sa.Boolean(), nullable=True),
        sa.Column("gpa_avg", sa.Numeric(3, 2), nullable=True),
        *[sa.Column(n, sa.Integer(), nullable=True) for n in ("sat_p25", "sat_p75", "act_p25", "act_p75")],
        *_text("merit_test_policy", "gpa_recalculation_policy", "scholarship_page_url"),
        sa.Column("internal_scholarships", sa.Boolean(), nullable=True),
        *_text("internal_scholarships_url", "central_scholarship_application"),
        sa.Column("updated_by", _UUID, nullable=True),
        sa.Column("updated_at", _TS, nullable=True),
        sa.CheckConstraint(
            "pct_need_met_with_grants IS NULL OR pct_need_met_with_grants BETWEEN 0 AND 1",
            name="ck_college_aid_profiles_pct_grants",
        ),
    )

    op.create_table(
        "college_scholarships",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column("college_id", _UUID, sa.ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False, server_default="merit"),
        sa.Column("selection", sa.Text(), nullable=False, server_default="automatic"),
        *_text("description"),
        *_money("amount_min", "amount_max"),
        sa.Column("award_form", sa.Text(), nullable=False, server_default="dollars"),
        sa.Column("number_awarded", sa.Integer(), nullable=True),
        sa.Column("residency", sa.Text(), nullable=False, server_default="any"),
        sa.Column("student_level", sa.Text(), nullable=False, server_default="first_year"),
        *_text("required_major"),
        *[
            sa.Column(n, sa.Boolean(), nullable=True)
            for n in ("separate_application", "essay_or_interview", "early_action_required", "stacks_with_need_aid")
        ],
        *_text("deadline", "steps_to_apply"),
        sa.Column("renewal_gpa", sa.Numeric(3, 2), nullable=True),
        sa.Column("renewal_years", sa.Integer(), nullable=True),
        *_text("source_url", "academic_year"),
        sa.Column("verified_on", sa.Date(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_by", _UUID, nullable=True),
        sa.Column("created_at", _TS, server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", _TS, nullable=True),
        sa.CheckConstraint(_in("kind", ("merit", "talent", "honors", "major", "other")),
                           name="ck_college_scholarships_kind"),
        sa.CheckConstraint(_in("selection", ("automatic", "competitive")), name="ck_college_scholarships_selection"),
        sa.CheckConstraint(_in("award_form", ("dollars", "full_tuition", "full_ride", "other")),
                           name="ck_college_scholarships_award_form"),
        sa.CheckConstraint(_in("residency", ("any", "in_state", "out_of_state")),
                           name="ck_college_scholarships_residency"),
        sa.CheckConstraint(_in("student_level", ("first_year", "transfer", "any")),
                           name="ck_college_scholarships_level"),
    )
    op.create_index("ix_college_scholarships_college_id", "college_scholarships", ["college_id"])

    op.create_table(
        "college_scholarship_criteria",
        sa.Column("id", _UUID, primary_key=True),
        sa.Column(
            "scholarship_id", _UUID, sa.ForeignKey("college_scholarships.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("min_gpa", sa.Numeric(3, 2), nullable=True),
        sa.Column("gpa_type", sa.Text(), nullable=True),
        sa.Column("min_sat", sa.Integer(), nullable=True),
        sa.Column("min_act", sa.Integer(), nullable=True),
        sa.Column("test_optional", sa.Boolean(), nullable=False, server_default="false"),
        *_money("award_amount"),
        *_text("award_note"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint(
            "gpa_type IS NULL OR " + _in("gpa_type", ("weighted", "unweighted", "recalculated")),
            name="ck_scholarship_criteria_gpa_type",
        ),
    )
    op.create_index("ix_college_scholarship_criteria_scholarship_id", "college_scholarship_criteria", ["scholarship_id"])


def downgrade() -> None:
    op.drop_index("ix_college_scholarship_criteria_scholarship_id", table_name="college_scholarship_criteria")
    op.drop_table("college_scholarship_criteria")
    op.drop_index("ix_college_scholarships_college_id", table_name="college_scholarships")
    op.drop_table("college_scholarships")
    op.drop_table("college_aid_profiles")
