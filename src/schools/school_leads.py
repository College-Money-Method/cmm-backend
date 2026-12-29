"""Website school leads: which schools wait in the admin "New schools" list,
which cohort to suggest for them, and creating one from a contact enquiry.

A lead is a school one of the public website forms created (the fit check opens
a preview, the contact form does not). It waits until it has a cohort, however
that cohort was set, or until Paul dismisses it. Deriving "waiting" from the
cohort rather than a separate flag means setting the cohort on the school edit
page clears the list too.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from src.cycles.models import Cohort
from src.schools.models import School
from src.schools.prospect_matching import find_prospect_match
from src.schools.slug_utils import RESERVED_SLUGS, unique_slug_db

FIT_CHECK_SOURCE = "landing_fit_check"
CONTACT_FORM_SOURCE = "contact_form"
WEBSITE_LEAD_SOURCES = (FIT_CHECK_SOURCE, CONTACT_FORM_SOURCE)


def new_lead_clause():
    """SQL condition for a school still waiting on Paul."""
    return and_(
        School.prospect_source.in_(WEBSITE_LEAD_SOURCES),
        School.cohort_id.is_(None),
        School.lead_dismissed_at.is_(None),
        School.is_current_customer.is_(False),
    )


def count_new_leads(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(School).where(new_lead_clause())) or 0


@dataclass(frozen=True)
class CohortSuggestion:
    cohort_id: uuid.UUID
    cohort_name: str
    reason: str


def suggest_cohorts(db: Session, schools: list[School]) -> dict[uuid.UUID, CohortSuggestion]:
    """For each school, the cohort that already holds the most schools in its state.

    Cohorts carry no region of their own, so where their schools are is the only
    signal. Ties go to the alphabetically first cohort so the pick is stable.
    A school with no state, or a state no cohort covers, gets no suggestion.
    """
    states = {s.state.upper() for s in schools if s.state}
    if not states:
        return {}
    state_col = func.upper(School.state)
    rows = db.execute(
        select(state_col, Cohort.id, Cohort.name, func.count())
        .join(Cohort, School.cohort_id == Cohort.id)
        .where(state_col.in_(states))
        .group_by(state_col, Cohort.id, Cohort.name)
    ).all()
    # Most schools first, then name, so the first row seen per state is the pick.
    best: dict[str, tuple[int, str, uuid.UUID]] = {}
    for state, cohort_id, name, count in sorted(rows, key=lambda r: (-r[3], r[2].lower())):
        best.setdefault(state, (count, name, cohort_id))
    out: dict[uuid.UUID, CohortSuggestion] = {}
    for s in schools:
        pick = best.get((s.state or "").upper())
        if pick:
            count, name, cohort_id = pick
            noun = "school" if count == 1 else "schools"
            out[s.id] = CohortSuggestion(cohort_id, name, f"{count} {s.state.upper()} {noun} already in {name}")
    return out


def school_for_contact(db: Session, *, school_name: str, state: str) -> School:
    """The school a contact enquiry is about: an existing match, or a new lead.

    Matching is by normalised name plus state, as for the fit check. A dismissed
    lead that writes in again is put back on the list. A new school
    gets no preview and no password — the contact form only asks to talk.
    Flushes but does not commit; a slug race surfaces as IntegrityError on commit.
    """
    match = find_prospect_match(db, school_name, state)
    if match.school is not None:
        school = match.school
        if school.lead_dismissed_at is not None and school.cohort_id is None and not school.is_current_customer:
            # Asking again after "Not a fit" is new news: back on the list and
            # in the next morning email.
            school.lead_dismissed_at = None
            school.lead_digest_sent_at = None
        return school
    slug = unique_slug_db(school_name, db)
    if slug in RESERVED_SLUGS:
        slug = unique_slug_db(f"{school_name} school", db)
    school = School(
        name=school_name, slug=slug, state=state, is_current_customer=False,
        prospect_source=CONTACT_FORM_SOURCE,
    )
    db.add(school)
    db.flush()
    return school
