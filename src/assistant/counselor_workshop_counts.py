"""The counselor's own school's registration and attendance figures per workshop.

Counted the way Hub Analytics' workshop table counts them
(``analytics.postgres_queries.get_webinars_for_school_in_range``): every
registration row for that webinar whose ``school_id`` is this school, whatever its
status, and the attended ones among them. Other schools sharing the webinar are
never counted, so an answer matches what the counselor sees in Hub Analytics.
Only counts leave this module, never who registered. One grouped query for the
whole list, plus one for the distinct registrants across it.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from src.workshops.models import WorkshopRegistration

SCHOOL_REGISTERED = "your school's registrations"
SCHOOL_ATTENDED = "your school's live attendees"


@dataclass(frozen=True)
class WorkshopCounts:
    registered: int = 0
    attended: int = 0

    def describe(self, held: bool) -> str:
        text = f"{SCHOOL_REGISTERED}: {self.registered}"
        if held:
            text += f"; {SCHOOL_ATTENDED}: {self.attended}"
        return text


def workshop_counts(
    db: Session, school_id: uuid.UUID, webinar_ids: list[uuid.UUID]
) -> dict[uuid.UUID, WorkshopCounts]:
    """``{webinar_id: WorkshopCounts}`` for this school; a webinar with none counts zeros."""
    if not webinar_ids:
        return {}
    reg = WorkshopRegistration
    rows = db.execute(
        select(
            reg.webinar_id,
            func.count(reg.id),
            func.coalesce(func.sum(case((reg.attended.is_(True), 1), else_=0)), 0),
        )
        .where(reg.webinar_id.in_(webinar_ids), reg.school_id == school_id)
        .group_by(reg.webinar_id)
    ).all()
    found = {wid: WorkshopCounts(int(registered), int(attended)) for wid, registered, attended in rows}
    return {wid: found.get(wid, WorkshopCounts()) for wid in webinar_ids}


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
