"""Pure matcher rules: criteria rows, residency, missing inputs, automatic vs competitive."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from src.colleges.scholarship_match import StudentInputs, match_scholarship


@dataclass
class Row:
    min_gpa: Decimal | None = None
    min_sat: int | None = None
    min_act: int | None = None
    test_optional: bool = False
    award_amount: Decimal | None = None
    award_note: str | None = None


@dataclass
class Sch:
    selection: str = "automatic"
    residency: str = "any"
    criteria: list[Row] = field(default_factory=list)


GRID = [
    Row(min_gpa=Decimal("3.5"), min_sat=1200, min_act=26, award_amount=Decimal(10000)),
    Row(min_gpa=Decimal("3.8"), min_sat=1400, min_act=31, award_amount=Decimal(20000), award_note="Presidential"),
    Row(min_gpa=Decimal("3.9"), test_optional=True, award_amount=Decimal(8000)),
]


def _m(sch: Sch, **student) -> object:
    return match_scholarship(sch, "AL", StudentInputs(**student))


def test_highest_passing_row_wins():
    r = _m(Sch(criteria=GRID), gpa=Decimal("3.95"), sat=1450)
    assert (r.status, r.award_amount, r.award_note) == ("qualifies", Decimal(20000), "Presidential")


def test_act_alone_can_pass_a_row():
    r = _m(Sch(criteria=GRID), gpa=Decimal("3.6"), act=27)
    assert (r.status, r.award_amount) == ("qualifies", Decimal(10000))


def test_test_optional_row_needs_no_score():
    r = _m(Sch(criteria=GRID), gpa=Decimal("3.9"))
    assert (r.status, r.award_amount) == ("qualifies", Decimal(8000))


def test_missing_scores_is_unknown_not_a_fail():
    r = _m(Sch(criteria=GRID[:2]), gpa=Decimal("3.6"))
    assert r.status == "unknown" and r.missing == ["test"]


def test_missing_gpa_is_unknown():
    r = _m(Sch(criteria=GRID[:1]), sat=1300)
    assert r.status == "unknown" and r.missing == ["gpa"]


def test_below_every_row_is_not_yet():
    assert _m(Sch(criteria=GRID), gpa=Decimal("3.0"), sat=1000, act=20).status == "not_yet"


def test_no_rows_automatic_is_check_requirements():
    assert _m(Sch(), gpa=Decimal("4.0")).status == "check_requirements"


def test_residency_mismatch_is_not_eligible():
    assert _m(Sch(residency="in_state", criteria=GRID), gpa=Decimal(4), sat=1500, home_state="GA").status == "not_eligible"
    assert _m(Sch(residency="out_of_state"), home_state="AL").status == "not_eligible"


def test_residency_needs_home_state():
    r = _m(Sch(residency="out_of_state", criteria=GRID), gpa=Decimal(4), sat=1500)
    assert r.status == "unknown" and r.missing == ["home_state"]
    r = _m(Sch(residency="out_of_state", criteria=GRID), gpa=Decimal(4), sat=1500, home_state="GA")
    assert r.status == "qualifies"


def test_competitive():
    assert _m(Sch(selection="competitive")).status == "eligible_to_apply"
    assert _m(Sch(selection="competitive", criteria=GRID[:1]), gpa=Decimal(4), sat=1300).status == "eligible_to_apply"
    assert _m(Sch(selection="competitive", criteria=GRID[:1]), gpa=Decimal(3), sat=1300).status == "not_eligible"
