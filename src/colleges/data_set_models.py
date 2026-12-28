"""Interactive College Data Set: per-college aid profile, scholarships and their criteria grids.

All keyed by ``colleges.id`` and current-values only (no per-year versioning yet).
Provenance is per section: the need half and merit half of a profile each carry a
source URL and verified-on date, and so does every scholarship.

- ``college_aid_profiles``: one row per college, need-based policies + merit attributes.
- ``college_scholarships``: admission-linked scholarships (automatic, competitive, honors...).
- ``college_scholarship_criteria``: one row per cell of a published GPA/test award chart.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    Numeric,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from src.colleges.models import _in_list
from src.db.base import Base

SCHOLARSHIP_KINDS = ("merit", "talent", "honors", "major", "other")
SELECTIONS = ("automatic", "competitive")
AWARD_FORMS = ("dollars", "full_tuition", "full_ride", "other")
RESIDENCIES = ("any", "in_state", "out_of_state")
STUDENT_LEVELS = ("first_year", "transfer", "any")
GPA_TYPES = ("weighted", "unweighted", "recalculated")


def _money() -> Mapped[Decimal | None]:
    return mapped_column(Numeric(10, 2))


class CollegeAidProfile(Base):
    __tablename__ = "college_aid_profiles"

    college_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("colleges.id", ondelete="CASCADE"), primary_key=True
    )
    # Need section
    need_source_url: Mapped[str | None] = mapped_column(Text)
    need_verified_on: Mapped[date | None] = mapped_column(Date)
    pct_need_met_with_grants: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))  # fraction 0..1
    no_loan: Mapped[bool | None] = mapped_column(Boolean)
    avg_need_based_grant: Mapped[Decimal | None] = _money()
    avg_debt_at_graduation: Mapped[Decimal | None] = _money()
    income_promise: Mapped[str | None] = mapped_column(Text)  # coverage + fine print, as published
    income_promise_income_max: Mapped[Decimal | None] = _money()
    income_promise_url: Mapped[str | None] = mapped_column(Text)
    home_equity_policy: Mapped[str | None] = mapped_column(Text)
    noncustodial_policy: Mapped[str | None] = mapped_column(Text)
    business_farm_assets_policy: Mapped[str | None] = mapped_column(Text)
    sibling_policy: Mapped[str | None] = mapped_column(Text)
    need_blind_policy: Mapped[str | None] = mapped_column(Text)
    outside_scholarship_policy: Mapped[str | None] = mapped_column(Text)
    appeal_policy: Mapped[str | None] = mapped_column(Text)
    grant_consistency_policy: Mapped[str | None] = mapped_column(Text)
    aid_deadlines: Mapped[str | None] = mapped_column(Text)
    # Merit section
    merit_source_url: Mapped[str | None] = mapped_column(Text)
    merit_verified_on: Mapped[date | None] = mapped_column(Date)
    merit_available: Mapped[bool | None] = mapped_column(Boolean)
    gpa_avg: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    sat_p25: Mapped[int | None] = mapped_column(Integer)
    sat_p75: Mapped[int | None] = mapped_column(Integer)
    act_p25: Mapped[int | None] = mapped_column(Integer)
    act_p75: Mapped[int | None] = mapped_column(Integer)
    merit_test_policy: Mapped[str | None] = mapped_column(Text)
    gpa_recalculation_policy: Mapped[str | None] = mapped_column(Text)
    scholarship_page_url: Mapped[str | None] = mapped_column(Text)
    internal_scholarships: Mapped[bool | None] = mapped_column(Boolean)
    internal_scholarships_url: Mapped[str | None] = mapped_column(Text)
    central_scholarship_application: Mapped[str | None] = mapped_column(Text)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)  # admin user id
    updated_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))

    __table_args__ = (
        CheckConstraint(
            "pct_need_met_with_grants IS NULL OR pct_need_met_with_grants BETWEEN 0 AND 1",
            name="ck_college_aid_profiles_pct_grants",
        ),
    )


class CollegeScholarship(Base):
    __tablename__ = "college_scholarships"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    college_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False, default="merit")
    selection: Mapped[str] = mapped_column(Text, nullable=False, default="automatic")
    description: Mapped[str | None] = mapped_column(Text)
    amount_min: Mapped[Decimal | None] = _money()  # per year
    amount_max: Mapped[Decimal | None] = _money()
    award_form: Mapped[str] = mapped_column(Text, nullable=False, default="dollars")
    number_awarded: Mapped[int | None] = mapped_column(Integer)
    residency: Mapped[str] = mapped_column(Text, nullable=False, default="any")
    student_level: Mapped[str] = mapped_column(Text, nullable=False, default="first_year")
    required_major: Mapped[str | None] = mapped_column(Text)
    separate_application: Mapped[bool | None] = mapped_column(Boolean)
    essay_or_interview: Mapped[bool | None] = mapped_column(Boolean)
    early_action_required: Mapped[bool | None] = mapped_column(Boolean)
    stacks_with_need_aid: Mapped[bool | None] = mapped_column(Boolean)
    deadline: Mapped[str | None] = mapped_column(Text)
    steps_to_apply: Mapped[str | None] = mapped_column(Text)
    renewal_gpa: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    renewal_years: Mapped[int | None] = mapped_column(Integer)
    source_url: Mapped[str | None] = mapped_column(Text)
    academic_year: Mapped[str | None] = mapped_column(Text)  # 'YYYY-YY'
    verified_on: Mapped[date | None] = mapped_column(Date)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(TIMESTAMP(timezone=True))

    criteria: Mapped[list[CollegeScholarshipCriterion]] = relationship(
        cascade="all, delete-orphan", order_by="CollegeScholarshipCriterion.sort_order"
    )

    __table_args__ = (
        CheckConstraint(_in_list("kind", SCHOLARSHIP_KINDS), name="ck_college_scholarships_kind"),
        CheckConstraint(_in_list("selection", SELECTIONS), name="ck_college_scholarships_selection"),
        CheckConstraint(_in_list("award_form", AWARD_FORMS), name="ck_college_scholarships_award_form"),
        CheckConstraint(_in_list("residency", RESIDENCIES), name="ck_college_scholarships_residency"),
        CheckConstraint(_in_list("student_level", STUDENT_LEVELS), name="ck_college_scholarships_level"),
    )


class CollegeScholarshipCriterion(Base):
    __tablename__ = "college_scholarship_criteria"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    scholarship_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("college_scholarships.id", ondelete="CASCADE"), nullable=False, index=True
    )
    min_gpa: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    gpa_type: Mapped[str | None] = mapped_column(Text)
    min_sat: Mapped[int | None] = mapped_column(Integer)
    min_act: Mapped[int | None] = mapped_column(Integer)
    test_optional: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    award_amount: Mapped[Decimal | None] = _money()  # per year
    award_note: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    __table_args__ = (
        CheckConstraint(f"gpa_type IS NULL OR {_in_list('gpa_type', GPA_TYPES)}", name="ck_scholarship_criteria_gpa_type"),
    )
