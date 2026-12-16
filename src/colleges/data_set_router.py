"""Interactive College Data Set routes: admin profile/scholarship editing and the public detail page.

Admin routes share the ``/api/v1/colleges/admin`` prefix with the other admin routers
(super_admin only). Public routes use the same access rule as ``GET /colleges/public``.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Response, status

from src.auth.deps import AdminDep
from src.colleges import data_set_service as service
from src.colleges.access_token import CollegeAidAccessDep
from src.colleges.data_set_schemas import (
    CollegeDataSetOut,
    CollegeProfile,
    CollegeProfileOut,
    PublicCollegeDetailOut,
    Scholarship,
    ScholarshipMatchIn,
    ScholarshipMatchListOut,
    ScholarshipOut,
)
from src.db.deps import DbDep

admin_router = APIRouter(prefix="/api/v1/colleges/admin", tags=["college-aid-admin"])
public_router = APIRouter(prefix="/api/v1/colleges/public", tags=["colleges"])

NO_STORE = "private, no-store"


@admin_router.get("/{college_id}/data-set", response_model=CollegeDataSetOut)
def get_data_set(college_id: uuid.UUID, db: DbDep, _admin: AdminDep):
    return service.get_data_set(db, college_id)


@admin_router.put("/{college_id}/profile", response_model=CollegeProfileOut)
def put_profile(college_id: uuid.UUID, body: CollegeProfile, db: DbDep, admin: AdminDep):
    return service.put_profile(db, college_id, body, admin.user_id)


@admin_router.post("/{college_id}/scholarships", response_model=ScholarshipOut, status_code=status.HTTP_201_CREATED)
def create_scholarship(college_id: uuid.UUID, body: Scholarship, db: DbDep, admin: AdminDep):
    return service.create_scholarship(db, college_id, body, admin.user_id)


@admin_router.put("/scholarships/{scholarship_id}", response_model=ScholarshipOut)
def update_scholarship(scholarship_id: uuid.UUID, body: Scholarship, db: DbDep, admin: AdminDep):
    return service.update_scholarship(db, scholarship_id, body, admin.user_id)


@admin_router.delete("/scholarships/{scholarship_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_scholarship(scholarship_id: uuid.UUID, db: DbDep, admin: AdminDep):
    service.delete_scholarship(db, scholarship_id, admin.user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@public_router.get("/{college_id}", response_model=PublicCollegeDetailOut, dependencies=[CollegeAidAccessDep])
def get_public_detail(college_id: uuid.UUID, db: DbDep, response: Response):
    """One college: latest aid facts, need/merit profile and scholarships with their award charts."""
    response.headers["Cache-Control"] = NO_STORE
    return service.public_detail(db, college_id)


@public_router.post(
    "/{college_id}/scholarship-matches", response_model=ScholarshipMatchListOut, dependencies=[CollegeAidAccessDep]
)
def match_scholarships(college_id: uuid.UUID, body: ScholarshipMatchIn, db: DbDep, response: Response):
    """Scholarship status for the student's own GPA / scores / home state.

    The inputs arrive in the POST body (kept out of access logs), are used for this
    response only, and are never stored or logged.
    """
    response.headers["Cache-Control"] = NO_STORE
    return service.public_matches(db, college_id, body)
