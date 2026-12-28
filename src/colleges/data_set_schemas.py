"""Request/response shapes for the Interactive College Data Set (profile, scholarships, matches).

One model serves as both input and output where the shapes match. Money is dollars,
fractions are 0..1, dates are ISO, null means "not reported". A blank string from a
form is treated as null. Inputs forbid unknown fields so a typo fails loudly.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
    model_validator,
)

from src.colleges.public_schemas import CollegeAidItem


def _blank_to_none(value: object) -> object:
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def _http_url(value: str) -> str:
    if not value.lower().startswith(("http://", "https://")):
        raise ValueError("must start with http:// or https://")
    return value


def _opt_str(max_length: int, *checks: object, pattern: str | None = None) -> object:
    """Optional string: blank becomes null, constraints apply only to a real string."""
    inner = Annotated[str, StringConstraints(max_length=max_length, pattern=pattern), *checks]
    return Annotated[inner | None, BeforeValidator(_blank_to_none)]


_AsFloat = PlainSerializer(float, return_type=float, when_used="json")
Text = _opt_str(2000)
ShortText = _opt_str(200)
Url = _opt_str(500, AfterValidator(_http_url))
Money = Annotated[Decimal, Field(ge=0, le=10_000_000), _AsFloat]
Fraction = Annotated[Decimal, Field(ge=0, le=1), _AsFloat]
Gpa = Annotated[Decimal, Field(ge=0, le=5), _AsFloat]
Sat = Annotated[int, Field(ge=400, le=1600)]
Act = Annotated[int, Field(ge=1, le=36)]

ScholarshipKind = Literal["merit", "talent", "honors", "major", "other"]
Selection = Literal["automatic", "competitive"]
AwardForm = Literal["dollars", "full_tuition", "full_ride", "other"]
Residency = Literal["any", "in_state", "out_of_state"]
StudentLevel = Literal["first_year", "transfer", "any"]
GpaType = Literal["weighted", "unweighted", "recalculated"]
MatchStatus = Literal["qualifies", "eligible_to_apply", "not_yet", "not_eligible", "unknown", "check_requirements"]
MissingInput = Literal["gpa", "test", "home_state"]


class CollegeProfile(BaseModel):
    """Full replace on PUT: an omitted field is stored as null."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    need_source_url: Url = None
    need_verified_on: date | None = None
    pct_need_met_with_grants: Fraction | None = None
    no_loan: bool | None = None
    avg_need_based_grant: Money | None = None
    avg_debt_at_graduation: Money | None = None
    income_promise: Text = None
    income_promise_income_max: Money | None = None
    income_promise_url: Url = None
    home_equity_policy: Text = None
    noncustodial_policy: Text = None
    business_farm_assets_policy: Text = None
    sibling_policy: Text = None
    need_blind_policy: Text = None
    outside_scholarship_policy: Text = None
    appeal_policy: Text = None
    grant_consistency_policy: Text = None
    aid_deadlines: Text = None
    merit_source_url: Url = None
    merit_verified_on: date | None = None
    merit_available: bool | None = None
    gpa_avg: Gpa | None = None
    sat_p25: Sat | None = None
    sat_p75: Sat | None = None
    act_p25: Act | None = None
    act_p75: Act | None = None
    merit_test_policy: Text = None
    gpa_recalculation_policy: Text = None
    scholarship_page_url: Url = None
    internal_scholarships: bool | None = None
    internal_scholarships_url: Url = None
    central_scholarship_application: Text = None


class CollegeProfileOut(CollegeProfile):
    model_config = ConfigDict(extra="ignore", from_attributes=True)

    updated_at: datetime | None = None


class ScholarshipCriterion(BaseModel):
    """One cell of a published award chart."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    min_gpa: Gpa | None = None
    gpa_type: GpaType | None = None
    min_sat: Sat | None = None
    min_act: Act | None = None
    test_optional: bool = False
    award_amount: Money | None = None
    award_note: ShortText = None


class Scholarship(BaseModel):
    """Full replace on PUT, criteria included (list order is the display order)."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    name: Annotated[str, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v),
                    Field(min_length=1, max_length=200)]
    kind: ScholarshipKind = "merit"
    selection: Selection = "automatic"
    description: Text = None
    amount_min: Money | None = None
    amount_max: Money | None = None
    award_form: AwardForm = "dollars"
    number_awarded: Annotated[int, Field(ge=0, le=100_000)] | None = None
    residency: Residency = "any"
    student_level: StudentLevel = "first_year"
    required_major: ShortText = None
    separate_application: bool | None = None
    essay_or_interview: bool | None = None
    early_action_required: bool | None = None
    stacks_with_need_aid: bool | None = None
    deadline: ShortText = None
    steps_to_apply: Text = None
    renewal_gpa: Gpa | None = None
    renewal_years: Annotated[int, Field(ge=1, le=8)] | None = None
    source_url: Url = None
    academic_year: _opt_str(7, pattern=r"^\d{4}-\d{2}$") = None  # type: ignore[valid-type]
    verified_on: date | None = None
    sort_order: Annotated[int, Field(ge=0, le=10_000)] = 0
    criteria: Annotated[list[ScholarshipCriterion], Field(max_length=100)] = []

    @model_validator(mode="after")
    def _amount_range(self) -> Scholarship:
        if self.amount_min is not None and self.amount_max is not None and self.amount_min > self.amount_max:
            raise ValueError("amount_min must not exceed amount_max")
        return self


class ScholarshipOut(Scholarship):
    model_config = ConfigDict(extra="ignore", from_attributes=True)

    id: uuid.UUID


class CollegeDataSetOut(BaseModel):
    profile: CollegeProfileOut | None
    scholarships: list[ScholarshipOut]


class PublicCollegeDetailOut(CollegeDataSetOut):
    college: CollegeAidItem
    financial_aid_url: str | None
    net_price_calculator_url: str | None


class ScholarshipMatchIn(BaseModel):
    """Student inputs: used for one response, never stored or logged."""

    model_config = ConfigDict(extra="forbid")

    gpa: Gpa | None = None
    sat: Sat | None = None
    act: Act | None = None
    home_state: _opt_str(2, pattern=r"^[A-Za-z]{2}$") = None  # type: ignore[valid-type]


class ScholarshipMatchItem(BaseModel):
    scholarship_id: uuid.UUID
    status: MatchStatus
    award_amount: Money | None = None
    award_note: str | None = None
    missing: list[MissingInput] = []


class ScholarshipMatchListOut(BaseModel):
    items: list[ScholarshipMatchItem]
