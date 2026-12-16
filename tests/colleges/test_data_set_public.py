"""Public college detail and scholarship matches: access, visibility, shapes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.auth.schemas import CurrentUser
from src.colleges.data_set_models import (
    CollegeAidProfile,
    CollegeScholarship,
    CollegeScholarshipCriterion,
)
from src.colleges.data_set_router import public_router
from src.colleges.models import College, CollegeAidRecord
from src.db.deps import get_db
from src.schools.src_session import optional_current_user

BASE = "/api/v1/colleges/public"


@pytest.fixture
def app(db):
    api = FastAPI()
    api.include_router(public_router)
    api.dependency_overrides[get_db] = lambda: db
    api.dependency_overrides[optional_current_user] = lambda: CurrentUser(user_id=uuid.uuid4(), role="super_admin")
    return api


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def alabama(db) -> College:
    c = College(name="Alabama", name_key="alabama", state="AL", region="Southeast", control="public",
                financial_aid_url="https://ua.edu/aid")
    db.add(c)
    db.flush()
    db.add(CollegeAidRecord(college_id=c.id, cds_year="2025-26", release_label="2026-10",
                            coa_in_state=Decimal(32000), coa_out_of_state=Decimal(52000)))
    db.add(CollegeAidProfile(college_id=c.id, merit_available=True, sat_p25=1100))
    s = CollegeScholarship(college_id=c.id, name="Presidential", residency="out_of_state", criteria=[
        CollegeScholarshipCriterion(min_gpa=Decimal("3.5"), min_sat=1330, min_act=30, award_amount=Decimal(28000)),
    ])
    db.add_all([s, CollegeScholarship(college_id=c.id, name="Honors", selection="competitive", sort_order=1)])
    db.commit()
    return c


def test_detail_shape(client, alabama):
    resp = client.get(f"{BASE}/{alabama.id}")
    assert resp.status_code == 200, resp.text
    assert resp.headers["cache-control"] == "private, no-store"
    body = resp.json()
    assert body["college"]["name"] == "Alabama" and body["college"]["coa_out_of_state"] == 52000
    assert body["financial_aid_url"] == "https://ua.edu/aid"
    assert body["profile"]["sat_p25"] == 1100
    assert [s["name"] for s in body["scholarships"]] == ["Presidential", "Honors"]
    assert body["scholarships"][0]["criteria"][0]["min_sat"] == 1330


def test_detail_404_for_unknown_hidden_or_no_record(client, db, alabama):
    assert client.get(f"{BASE}/{uuid.uuid4()}").status_code == 404
    bare = College(name="Bare", name_key="bare", state="AL", region="Southeast", control="public")
    db.add(bare)
    alabama.hidden_at = datetime.now(UTC)
    db.commit()
    assert client.get(f"{BASE}/{bare.id}").status_code == 404
    assert client.get(f"{BASE}/{alabama.id}").status_code == 404


def test_detail_needs_access(app, client, alabama):
    app.dependency_overrides[optional_current_user] = lambda: None
    assert client.get(f"{BASE}/{alabama.id}").status_code == 401


def test_matches(client, alabama):
    resp = client.post(f"{BASE}/{alabama.id}/scholarship-matches",
                       json={"gpa": 3.8, "act": 31, "home_state": "ga"})
    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    assert [(i["status"], i["award_amount"]) for i in items] == [("qualifies", 28000), ("eligible_to_apply", None)]

    items = client.post(f"{BASE}/{alabama.id}/scholarship-matches", json={"gpa": 3.8, "act": 31}).json()["items"]
    assert items[0]["status"] == "unknown" and items[0]["missing"] == ["home_state"]

    in_state = client.post(f"{BASE}/{alabama.id}/scholarship-matches", json={"home_state": "AL"}).json()["items"]
    assert in_state[0]["status"] == "not_eligible"


def test_matches_validation(client, alabama):
    url = f"{BASE}/{alabama.id}/scholarship-matches"
    for bad in ({"gpa": 6}, {"sat": 300}, {"act": 37}, {"home_state": "Georgia"}, {"name": "x"}):
        assert client.post(url, json=bad).status_code == 422, bad
