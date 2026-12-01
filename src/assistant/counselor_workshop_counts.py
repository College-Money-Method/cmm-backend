"""The counselor's own school's registration and attendance figures per workshop.

Counted the way Hub Analytics' workshop table counts them
(``analytics.postgres_queries.get_webinars_for_school_in_range``): every
registration row for that webinar whose ``school_id`` is this school, whatever its
status, and the attended ones among them. Other schools sharing the webinar are
never counted, so an answer matches what the counselor sees in Hub Analytics.

Each workshop is also split by the grade(s) a family picked at sign-up. A family
with two students lists both grades ("9th,11th"), so it counts under each one and
the grade figures can add up to more than the registrations.

Only counts leave this module, never who registered (no names, emails or questions).
One grouped query for the whole list, plus one for the distinct registrants across it.
"""

from __future__ import annotations

import re
import uuid
from collections import Counter
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.workshops.models import WorkshopRegistration

SCHOOL_REGISTERED = "your school's registrations"
SCHOOL_ATTENDED = "your school's live attendees"
NO_GRADE = "grade not given"


def registration_grades(raw: str | None) -> list[str]:
    """The distinct grades one registration lists ("12th,10th" -> ["12th", "10th"]);
    a blank grade counts as ``NO_GRADE``."""
    grades = list(dict.fromkeys(g.strip() for g in (raw or "").split(",") if g.strip()))
    return grades or [NO_GRADE]


def _grade_order(grade: str) -> tuple[int, str]:
    number = re.match(r"\d+", grade)
    return (int(number.group()) if number else 99, grade)


def describe_grades(grades: Counter) -> str:
    """``"9th 2, 12th 5, grade not given 1"``: lowest grade first, unknown last. Empty
    when no registration gave a grade, so a split that says nothing is left out."""
    if not any(n for g, n in grades.items() if g != NO_GRADE):
        return ""
    return ", ".join(f"{g} {grades[g]}" for g in sorted(grades, key=_grade_order) if grades[g])


def _with_grades(text: str, grades: Counter) -> str:
    split = describe_grades(grades)
    return f"{text} (by grade: {split})" if split else text


@dataclass(frozen=True)
class WorkshopCounts:
    registered: int = 0
    attended: int = 0
    registered_by_grade: Counter = field(default_factory=Counter)
    attended_by_grade: Counter = field(default_factory=Counter)

    def describe(self, held: bool) -> str:
        text = _with_grades(f"{SCHOOL_REGISTERED}: {self.registered}", self.registered_by_grade)
        if held:
            text += "; " + _with_grades(f"{SCHOOL_ATTENDED}: {self.attended}", self.attended_by_grade)
        return text


def workshop_counts(
    db: Session, school_id: uuid.UUID, webinar_ids: list[uuid.UUID]
) -> dict[uuid.UUID, WorkshopCounts]:
    """``{webinar_id: WorkshopCounts}`` for this school; a webinar with none counts zeros."""
    if not webinar_ids:
        return {}
    reg = WorkshopRegistration
    rows = db.execute(
        select(reg.webinar_id, reg.grade, reg.attended, func.count(reg.id))
        .where(reg.webinar_id.in_(webinar_ids), reg.school_id == school_id)
        .group_by(reg.webinar_id, reg.grade, reg.attended)
    ).all()
    totals: dict[uuid.UUID, list[int]] = {}
    by_grade: dict[uuid.UUID, tuple[Counter, Counter]] = {}
    for webinar_id, grade, attended, n in rows:
        total = totals.setdefault(webinar_id, [0, 0])
        registered_grades, attended_grades = by_grade.setdefault(webinar_id, (Counter(), Counter()))
        total[0] += n
        for g in registration_grades(grade):
            registered_grades[g] += n
        if attended:
            total[1] += n
            for g in registration_grades(grade):
                attended_grades[g] += n
    return {
        wid: WorkshopCounts(*totals[wid], *by_grade[wid]) if wid in totals else WorkshopCounts()
        for wid in webinar_ids
    }


def distinct_registrants(db: Session, school_id: uuid.UUID, webinar_ids: list[uuid.UUID]) -> int:
    """How many different people (by email, case-insensitive) from this school registered
    for any of these webinars: a family at three workshops counts once."""
    if not webinar_ids:
        return 0
    reg = WorkshopRegistration
    return int(
        db.scalar(
            select(func.count(func.distinct(func.lower(func.trim(reg.email))))).where(
                reg.webinar_id.in_(webinar_ids), reg.school_id == school_id, reg.email.is_not(None)
            )
        )
        or 0
    )
