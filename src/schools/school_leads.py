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
from src.schools.cohort_rules import cohort_rule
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
    """For each school, the cohort the PRD's city and state rules put it in.

    The rule names a cohort by code (see ``cohort_rules``); a school whose rule
    cohort does not exist here, or whose state no rule covers, gets no
    suggestion and Paul picks one himself.
    """
    rules = {s.id: cohort_rule(s.city, s.state) for s in schools}
    names = {r.cohort_name.upper() for r in rules.values() if r}
    if not names:
        return {}
    cohorts = {
        c.name.upper(): c for c in db.scalars(select(Cohort).where(func.upper(Cohort.name).in_(names)))
    }
    out: dict[uuid.UUID, CohortSuggestion] = {}
    for school_id, rule in rules.items():
        cohort = cohorts.get(rule.cohort_name.upper()) if rule else None
        if cohort:
            out[school_id] = CohortSuggestion(cohort.id, cohort.name, rule.reason)
    return out


def school_for_contact(
    db: Session, *, school_name: str, state: str, city: str | None = None, enrollment: int | None = None
) -> School:
    """The school a contact enquiry is about: an existing match, or a new lead.

    Matching is by normalised name plus state, as for the fit check. A dismissed
    lead that writes in again is put back on the list. City and grade 9–12
    enrollment (which sets the price tier) only fill gaps, and only on a school
    still waiting for a cohort: the form is public, so it never overwrites what
    Paul or the school entered and cannot touch a placed school or customer. A new school
    gets no preview and no password — the contact form only asks to talk.
    Flushes but does not commit; a slug race surfaces as IntegrityError on commit.
    """
    match = find_prospect_match(db, school_name, state)
    if match.school is not None:
        school = match.school
        unplaced = school.cohort_id is None and not school.is_current_customer
        if unplaced and school.lead_dismissed_at is not None:
            # Asking again after "Not a fit" is new news: back on the list and
            # in the next morning email.
            school.lead_dismissed_at = None
            school.lead_digest_sent_at = None
        if unplaced:
            school.city = school.city or city
            if school.enrollment_9_12 is None:
                school.enrollment_9_12 = enrollment
        return school
    slug = unique_slug_db(school_name, db)
    if slug in RESERVED_SLUGS:
        slug = unique_slug_db(f"{school_name} school", db)
    school = School(
        name=school_name, slug=slug, city=city, state=state, enrollment_9_12=enrollment,
        is_current_customer=False,
        prospect_source=CONTACT_FORM_SOURCE,
    )
    db.add(school)
    db.flush()
    return school
