"""Pure scholarship matcher: student GPA / test scores / home state vs a college's scholarships.

No I/O and no logging: the inputs are student data, used for one response only.

A criteria row (one cell of a published award chart) passes when the GPA meets
``min_gpa`` (if set) and, unless the row is test-optional, the SAT meets ``min_sat``
or the ACT meets ``min_act`` (if either is set). A row that needs an input the
student left blank is "unknown" rather than a fail, so the UI can ask for it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal, Protocol

RowResult = Literal["pass", "fail", "unknown"]


class CriterionLike(Protocol):
    min_gpa: Decimal | None
    min_sat: int | None
    min_act: int | None
    test_optional: bool
    award_amount: Decimal | None
    award_note: str | None


class ScholarshipLike(Protocol):
    selection: str
    residency: str
    criteria: Sequence[CriterionLike]


@dataclass(frozen=True)
class StudentInputs:
    gpa: Decimal | None = None
    sat: int | None = None
    act: int | None = None
    home_state: str | None = None  # USPS code, upper case


@dataclass
class MatchResult:
    status: str
    award_amount: Decimal | None = None
    award_note: str | None = None
    missing: list[str] = field(default_factory=list)


def _row(row: CriterionLike, s: StudentInputs, missing: set[str]) -> RowResult:
    results: list[RowResult] = []
    if row.min_gpa is not None:
        if s.gpa is None:
            missing.add("gpa")
            results.append("unknown")
        else:
            results.append("pass" if s.gpa >= row.min_gpa else "fail")
    if not row.test_optional and (row.min_sat is not None or row.min_act is not None):
        sat_ok = row.min_sat is not None and s.sat is not None and s.sat >= row.min_sat
        act_ok = row.min_act is not None and s.act is not None and s.act >= row.min_act
        # A score the row accepts but the student did not give could still pass it.
        could = (row.min_sat is not None and s.sat is None) or (row.min_act is not None and s.act is None)
        if sat_ok or act_ok:
            results.append("pass")
        elif could:
            missing.add("test")
            results.append("unknown")
        else:
            results.append("fail")
    if "fail" in results:
        return "fail"
    return "unknown" if "unknown" in results else "pass"


def _residency(residency: str, college_state: str, s: StudentInputs) -> RowResult:
    if residency == "any":
        return "pass"
    if s.home_state is None:
        return "unknown"
    in_state = s.home_state == college_state
    return "pass" if in_state == (residency == "in_state") else "fail"


def _best(rows: list[CriterionLike]) -> CriterionLike:
    return max(rows, key=lambda r: r.award_amount if r.award_amount is not None else Decimal(-1))


def match_scholarship(scholarship: ScholarshipLike, college_state: str, s: StudentInputs) -> MatchResult:
    residency = _residency(scholarship.residency, college_state, s)
    if residency == "fail":
        return MatchResult("not_eligible")

    missing: set[str] = set() if residency == "pass" else {"home_state"}
    rows = list(scholarship.criteria)
    results = [(_row(r, s, missing), r) for r in rows]
    passed = [r for res, r in results if res == "pass"]
    any_unknown = any(res == "unknown" for res, _ in results)
    competitive = scholarship.selection == "competitive"

    if not rows:
        if residency == "unknown":
            return MatchResult("unknown", missing=sorted(missing))
        return MatchResult("eligible_to_apply" if competitive else "check_requirements")
    if passed and residency == "pass":
        if competitive:
            return MatchResult("eligible_to_apply")
        best = _best(passed)
        return MatchResult("qualifies", award_amount=best.award_amount, award_note=best.award_note)
    if passed or any_unknown:
        return MatchResult("unknown", missing=sorted(missing))
    return MatchResult("not_eligible" if competitive else "not_yet")
