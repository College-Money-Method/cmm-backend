"""Admin "New schools" list: website leads waiting for a cohort.

Registered before the main schools router so ``/leads`` is not parsed as a
``/{school_id}``.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from src.auth.deps import AdminDep
from src.cycles.models import Cohort
from src.db.deps import DbDep
from src.guest_contacts.models import GuestContact
from src.sales.rate_card import enrollment_tier
from src.schools.models import School
from src.schools.school_lead_schemas import (
    LeadCohortAssign,
    LeadCount,
    LeadSuggestion,
    SchoolLead,
)
from src.schools.school_leads import count_new_leads, new_lead_clause, suggest_cohorts

router = APIRouter(prefix="/api/v1/schools/leads", tags=["school-leads"])

_MESSAGE_PREVIEW = 500


def _latest_contacts(db, school_ids: list[uuid.UUID]) -> dict[uuid.UUID, GuestContact]:
    """Newest non-spam enquiry per school."""
    if not school_ids:
        return {}
    rows = db.scalars(
        select(GuestContact)
        .where(GuestContact.school_id.in_(school_ids), GuestContact.is_spam.is_(False))
        .order_by(GuestContact.created_at.desc())
    )
    out: dict[uuid.UUID, GuestContact] = {}
    for gc in rows:
        out.setdefault(gc.school_id, gc)
    return out


@router.get("", response_model=list[SchoolLead])
def list_school_leads(
    _admin: AdminDep, db: DbDep, limit: int = Query(default=100, ge=1, le=200)
) -> list[SchoolLead]:
    """Website leads still waiting on a cohort, newest first."""
    schools = list(
        db.scalars(select(School).where(new_lead_clause()).order_by(School.created_at.desc()).limit(limit))
    )
    contacts = _latest_contacts(db, [s.id for s in schools])
    suggestions = suggest_cohorts(db, schools)
    out: list[SchoolLead] = []
    for s in schools:
        gc = contacts.get(s.id)
        pick = suggestions.get(s.id)
        name = " ".join(p for p in (gc.first_name, gc.last_name) if p) if gc else None
        out.append(SchoolLead(
            school_id=s.id, school_name=s.name, city=s.city, state=s.state, source=s.prospect_source,
            enrollment=s.enrollment_9_12, enrollment_tier=enrollment_tier(s.enrollment_9_12),
            created_at=s.created_at, guest_contact_id=gc.id if gc else None, contact_name=name or None,
            email=gc.email if gc else None, role=gc.role if gc else None,
            message=gc.message[:_MESSAGE_PREVIEW] if gc else None,
            suggestion=LeadSuggestion(cohort_id=pick.cohort_id, cohort_name=pick.cohort_name, reason=pick.reason)
            if pick else None,
        ))
    return out


@router.get("/count", response_model=LeadCount)
def school_lead_count(_admin: AdminDep, db: DbDep) -> LeadCount:
    """Badge count for the admin nav."""
    return LeadCount(count=count_new_leads(db))


def _school(db, school_id: uuid.UUID) -> School:
    school = db.get(School, school_id)
    if school is None:
        raise HTTPException(status_code=404, detail="School not found")
    return school


@router.post("/{school_id}/cohort", status_code=status.HTTP_204_NO_CONTENT)
def assign_lead_cohort(school_id: uuid.UUID, body: LeadCohortAssign, _admin: AdminDep, db: DbDep) -> None:
    """Put the school in a cohort, which takes it out of the list."""
    school = _school(db, school_id)
    if db.get(Cohort, body.cohort_id) is None:
        raise HTTPException(status_code=404, detail="Cohort not found")
    school.cohort_id = body.cohort_id
    db.commit()


@router.post("/{school_id}/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def dismiss_lead(school_id: uuid.UUID, _admin: AdminDep, db: DbDep) -> None:
    """Take the school out of the list without a cohort (not a fit, duplicate…)."""
    school = _school(db, school_id)
    school.lead_dismissed_at = school.lead_dismissed_at or datetime.now(UTC)
    db.commit()
