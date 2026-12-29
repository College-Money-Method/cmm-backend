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
from src.schools.cohort_rules import cohort_rule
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
                    is_current_customer=kw.pop("is_current_customer", False), prospect_source=source, **kw)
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


def test_contact_city_and_enrollment_go_on_the_new_school(env):
    assert _contact(env, city=" San Mateo ", enrollment=640).status_code == 201
    [school] = _schools(env)
    assert (school.city, school.enrollment_9_12) == ("San Mateo", 640)


def test_contact_only_fills_gaps_on_a_known_school(env):
    with env.factory() as db:
        _add(db, "St Ignatius College Prep", "CA", city="San Francisco")
        db.commit()
    assert _contact(env, city="Daly City", enrollment=1500).status_code == 201
    [school] = _schools(env)
    assert (school.city, school.enrollment_9_12) == ("San Francisco", 1500)


def test_contact_never_writes_onto_a_placed_school(env):
    with env.factory() as db:
        _add(db, "St Ignatius College Prep", "CA", is_current_customer=True)
        db.commit()
    assert _contact(env, city="Daly City", enrollment=1).status_code == 201
    [school] = _schools(env)
    assert (school.city, school.enrollment_9_12) == (None, None)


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


def test_state_must_be_two_letters_and_enrollment_positive(env):
    assert _contact(env, state="California").status_code == 422
    assert _contact(env, enrollment=0).status_code == 422


# Cohort suggestion

@pytest.mark.parametrize(("city", "state", "code"), [
    ("Pasadena", "CA", "LAISCC"),
    ("San Francisco", "CA", "BAISCC"),
    ("Fresno", "CA", "BAISCC"),
    ("Brooklyn", "NY", "NYC"),
    ("Brooklyn, New York", "NY", "NYC"),
    ("Los Angeles, California", "CA", "LAISCC"),
    ("Rye", "NY", "EAST"),
    ("Chicago", "IL", "EAST"),
    ("Denver", "CO", "MOUNT"),
    ("Providence", "RI", "BOS"),
    ("Nashville", "TN", "TN"),
    ("Seattle", "wa", "SAIS"),
    ("Washington", "DC", "MD"),
])
def test_prd_rules_place_schools_by_city_and_state(city, state, code):
    assert cohort_rule(city, state).cohort_name == code


@pytest.mark.parametrize("state", ["HI", "NV", None])
def test_states_no_rule_covers_are_left_to_paul(state):
    assert cohort_rule("Somewhere", state) is None


def test_suggestion_uses_the_rule_cohort_when_it_exists():
    db = make_session_factory()()
    la, east = Cohort(name="LAISCC"), Cohort(name="EAST")
    db.add_all([la, east])
    db.flush()
    socal, ny, nv = _add(db, "A", "CA", city="Irvine"), _add(db, "B", "NY", city="Albany"), _add(db, "C", "NV")
    bay = _add(db, "D", "CA", city="Oakland")  # BAISCC does not exist here

    picks = suggest_cohorts(db, [socal, ny, nv, bay])

    assert picks[socal.id].cohort_name == "LAISCC"
    assert picks[ny.id].reason == "New York State outside NYC → East Coast"
    assert nv.id not in picks and bay.id not in picks


# Admin list

def _seed_list(client):
    with client.factory() as db:
        west = Cohort(id=uid(1), name="BAISCC")
        db.add(west)
        db.flush()
        _add(db, "Existing CA", "CA", cohort=west)
        lead = _add(db, "Lead High", "CA", source=CONTACT_FORM_SOURCE, city="Palo Alto", enrollment_9_12=320)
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
    assert (lead["enrollment"], lead["enrollment_tier"]) == (320, "250_500")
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
