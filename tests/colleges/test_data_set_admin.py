"""Admin profile upsert and scholarship CRUD (with criteria grids) on the data-set routes."""

from __future__ import annotations

import uuid

from src.colleges.data_set_models import CollegeScholarshipCriterion
from tests.colleges.admin_helpers import ADMIN_ID, BASE_URL

SCHOLARSHIP = {
    "name": "Presidential Scholarship",
    "residency": "out_of_state",
    "amount_min": 10000,
    "amount_max": 28000,
    "academic_year": "2026-27",
    "source_url": "https://ua.edu/scholarships",
    "criteria": [
        {"min_gpa": 3.5, "min_sat": 1330, "min_act": 30, "award_amount": 28000, "gpa_type": "unweighted"},
        {"min_gpa": 3.5, "min_sat": 1200, "min_act": 27, "award_amount": 10000},
    ],
}


def test_data_set_empty_then_profile_saved(client, college):
    url = f"{BASE_URL}/{college.id}"
    assert client.get(f"{url}/data-set").json() == {"profile": None, "scholarships": []}

    resp = client.put(f"{url}/profile", json={
        "pct_need_met_with_grants": 0.9, "no_loan": True, "home_equity_policy": "Not counted",
        "need_source_url": "https://adelphi.edu/aid", "need_verified_on": "2026-11-30", "sat_p25": 1100,
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["pct_need_met_with_grants"] == 0.9 and body["no_loan"] is True and body["updated_at"]

    # Full replace: a field left out is cleared.
    client.put(f"{url}/profile", json={"home_equity_policy": "Capped at 2x income"})
    profile = client.get(f"{url}/data-set").json()["profile"]
    assert profile["home_equity_policy"] == "Capped at 2x income" and profile["no_loan"] is None


def test_profile_validation(client, college):
    url = f"{BASE_URL}/{college.id}/profile"
    for bad in ({"pct_need_met_with_grants": 1.5}, {"sat_p25": 2000}, {"need_source_url": "javascript:x"},
                {"unknown_field": 1}):
        assert client.put(url, json=bad).status_code == 422, bad


def test_profile_unknown_college_404(client):
    assert client.put(f"{BASE_URL}/{uuid.uuid4()}/profile", json={}).status_code == 404


def test_scholarship_crud_replaces_criteria(client, college, db):
    resp = client.post(f"{BASE_URL}/{college.id}/scholarships", json=SCHOLARSHIP)
    assert resp.status_code == 201, resp.text
    created = resp.json()
    assert created["kind"] == "merit" and created["selection"] == "automatic"
    assert [c["award_amount"] for c in created["criteria"]] == [28000, 10000]

    sid = created["id"]
    edited = {**SCHOLARSHIP, "name": "Presidential", "criteria": [{"min_gpa": 3.0, "award_amount": 5000}]}
    resp = client.put(f"{BASE_URL}/scholarships/{sid}", json=edited)
    assert resp.status_code == 200 and resp.json()["name"] == "Presidential"
    assert db.query(CollegeScholarshipCriterion).count() == 1

    listed = client.get(f"{BASE_URL}/{college.id}/data-set").json()["scholarships"]
    assert [s["id"] for s in listed] == [sid]

    assert client.delete(f"{BASE_URL}/scholarships/{sid}").status_code == 204
    assert db.query(CollegeScholarshipCriterion).count() == 0
    assert client.delete(f"{BASE_URL}/scholarships/{sid}").status_code == 404


def test_scholarship_validation(client, college):
    url = f"{BASE_URL}/{college.id}/scholarships"
    for bad in ({**SCHOLARSHIP, "name": " "}, {**SCHOLARSHIP, "amount_min": 5, "amount_max": 1},
                {**SCHOLARSHIP, "residency": "nowhere"}, {**SCHOLARSHIP, "academic_year": "2026"},
                {**SCHOLARSHIP, "criteria": [{"min_act": 40}]}):
        assert client.post(url, json=bad).status_code == 422, bad


def test_deleting_college_cascades(client, college, db):
    client.put(f"{BASE_URL}/{college.id}/profile", json={"no_loan": True})
    client.post(f"{BASE_URL}/{college.id}/scholarships", json=SCHOLARSHIP)
    assert client.delete(f"{BASE_URL}/{college.id}").status_code == 204


def test_non_admin_forbidden(client, college, acting_as):
    from src.auth.schemas import CurrentUser

    acting_as.user = CurrentUser(user_id=ADMIN_ID, role="hub_user", school_id=None)
    assert client.get(f"{BASE_URL}/{college.id}/data-set").status_code == 403
