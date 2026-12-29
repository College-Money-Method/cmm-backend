"""Website school leads: the contact form creating or linking a school, the
admin "New schools" list, cohort suggestions, assign and dismiss."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from src.auth.deps import require_admin
from src.auth.rate_limit import _hits
from src.cycles.models import Cohort
from src.guest_contacts.models import GuestContact
from src.main import app
from src.schools.models import School
from src.schools.school_leads import (
    CONTACT_FORM_SOURCE,
    FIT_CHECK_SOURCE,
    suggest_cohorts,
)
from tests.schools.src_test_support import install, make_session_factory, uid

CONTACT = {
    "first_name": "Patricia",
    "last_name": "Davico",
    "email": "patricia@example.com",
    "role": "Director of College Counseling",
    "school_name": "St. Ignatius College Prep",
    "state": "ca",
    "message": (
        "I direct college counselling here and would like to talk about bringing "
        "your financial aid sessions to our school this year."
    ),
}


@pytest.fixture
def env():
    _hits.clear()
    factory = make_session_factory()
    client = install(factory)
    app.dependency_overrides[require_admin] = lambda: object()
    client.factory = factory
    yield client
    app.dependency_overrides.clear()
    _hits.clear()


def _contact(client, **over):
    return client.post("/api/v1/guest-contacts", json={**CONTACT, **over}, headers={"x-forwarded-for": "203.0.113.9"})


def _schools(client) -> list[School]:
    with client.factory() as db:
        return list(db.scalars(select(School)))


def _add(db, name, state, *, cohort=None, source=None, **kw) -> School:
    school = School(name=name, slug=name.lower().replace(" ", "-"), state=state, cohort_id=cohort.id if cohort else None,
                    is_current_customer=False, prospect_source=source, **kw)
    db.add(school)
    db.flush()
    return school


# Contact form intake

def test_validated_contact_creates_a_school_lead_and_links_the_message(env):
    assert _contact(env).status_code == 201
    [school] = _schools(env)
    assert (school.name, school.state, school.prospect_source) == ("St. Ignatius College Prep", "CA", CONTACT_FORM_SOURCE)
    assert school.cohort_id is None and school.cmm_website_password is None
    with env.factory() as db:
        assert db.scalar(select(GuestContact)).school_id == school.id


def test_contact_for_a_known_school_links_instead_of_duplicating(env):
    with env.factory() as db:
        existing = _add(db, "St Ignatius College Prep", "CA")
        db.commit()
    assert _contact(env).status_code == 201
    assert [s.id for s in _schools(env)] == [existing.id]
    with env.factory() as db:
        assert db.scalar(select(GuestContact)).school_id == existing.id


def test_dismissed_school_writing_in_again_is_back_on_the_list(env):
    with env.factory() as db:
        dismissed = _add(db, "St Ignatius College Prep", "CA", source=CONTACT_FORM_SOURCE,
                         lead_dismissed_at=datetime(2026, 10, 1, tzinfo=UTC),
                         lead_digest_sent_at=datetime(2026, 9, 30, tzinfo=UTC))
        db.commit()
    assert _contact(env).status_code == 201
    with env.factory() as db:
        school = db.get(School, dismissed.id)
        assert school.lead_dismissed_at is None and school.lead_digest_sent_at is None
    assert env.get("/api/v1/schools/leads/count").json() == {"count": 1}


@pytest.mark.parametrize("over", [
    {"state": None},  # an old cached page without the State field
    {"website": "http://spam.example"},  # honeypot
    {"role": "Parent", "message": "My son is a senior and we did not get the aid package we expected."},
    {"school_name": None},
])
def test_contact_without_a_trustworthy_school_creates_none(env, over):
    assert _contact(env, **over).status_code == 201
    assert _schools(env) == []
    with env.factory() as db:
        assert db.scalar(select(GuestContact)).school_id is None


def test_state_must_be_two_letters(env):
    assert _contact(env, state="California").status_code == 422


# Cohort suggestion

def test_suggestion_is_the_cohort_with_most_schools_in_the_state_ties_by_name():
    db = make_session_factory()()
    west, bay, east = Cohort(name="West"), Cohort(name="Bay Area"), Cohort(name="East")
    db.add_all([west, bay, east])
    db.flush()
    _add(db, "A", "CA", cohort=west)
    _add(db, "B", "ca", cohort=bay)
    _add(db, "C", "NY", cohort=east)
    lead_ca, lead_tx, lead_none = _add(db, "New CA", "CA"), _add(db, "New TX", "TX"), _add(db, "No state", None)

    picks = suggest_cohorts(db, [lead_ca, lead_tx, lead_none])

    assert picks[lead_ca.id].cohort_name == "Bay Area"  # 1-1 tie → alphabetical
    assert picks[lead_ca.id].reason == "1 CA school already in Bay Area"
    assert lead_tx.id not in picks and lead_none.id not in picks

    _add(db, "D", "CA", cohort=west)
    assert suggest_cohorts(db, [lead_ca])[lead_ca.id].cohort_name == "West"


# Admin list

def _seed_list(client):
    with client.factory() as db:
        west = Cohort(id=uid(1), name="West")
        db.add(west)
        db.flush()
        _add(db, "Existing CA", "CA", cohort=west)
        lead = _add(db, "Lead High", "CA", source=CONTACT_FORM_SOURCE)
        fit = _add(db, "Fit Prep", "TX", source=FIT_CHECK_SOURCE)
        _add(db, "Placed", "CA", cohort=west, source=CONTACT_FORM_SOURCE)
        converted = _add(db, "Customer", "CA", source=FIT_CHECK_SOURCE)
        converted.is_current_customer = True
        _add(db, "Manual", "CA")  # admin-created, never a lead
        db.add(GuestContact(first_name="Ana", last_name="Ruiz", email="ana@example.com", role="Counselor",
                            message="Hello there", school_id=lead.id))
        db.commit()
        return lead.id, fit.id, west.id


def test_list_shows_only_waiting_website_schools_with_contact_and_suggestion(env):
    lead_id, fit_id, west_id = _seed_list(env)
    rows = env.get("/api/v1/schools/leads").json()
    assert {r["school_id"] for r in rows} == {str(lead_id), str(fit_id)}
    lead = next(r for r in rows if r["school_id"] == str(lead_id))
    assert (lead["contact_name"], lead["role"], lead["message"]) == ("Ana Ruiz", "Counselor", "Hello there")
    assert lead["suggestion"]["cohort_id"] == str(west_id)
    assert next(r for r in rows if r["school_id"] == str(fit_id))["suggestion"] is None
    assert env.get("/api/v1/schools/leads/count").json() == {"count": 2}


def test_assign_cohort_and_dismiss_take_schools_off_the_list(env):
    lead_id, fit_id, west_id = _seed_list(env)
    assert env.post(f"/api/v1/schools/leads/{lead_id}/cohort", json={"cohort_id": str(west_id)}).status_code == 204
    assert env.post(f"/api/v1/schools/leads/{fit_id}/dismiss").status_code == 204
    assert env.get("/api/v1/schools/leads").json() == []
    assert env.get("/api/v1/schools/leads/count").json() == {"count": 0}
    with env.factory() as db:
        assert db.get(School, lead_id).cohort_id == west_id
        assert db.get(School, fit_id).lead_dismissed_at is not None


def test_unknown_school_or_cohort_is_404(env):
    lead_id, _fit, _west = _seed_list(env)
    assert env.post(f"/api/v1/schools/leads/{uid(99)}/dismiss").status_code == 404
    assert env.post(f"/api/v1/schools/leads/{lead_id}/cohort", json={"cohort_id": str(uid(98))}).status_code == 404


def test_leads_endpoints_require_admin(env):
    app.dependency_overrides.pop(require_admin)
    assert env.get("/api/v1/schools/leads/count").status_code in (401, 403)
