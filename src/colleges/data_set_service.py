"""Interactive College Data Set logic: profile upsert, scholarship CRUD, public detail, matches.

Failures raise ``HTTPException`` (404 missing); input validation happens in the
Pydantic schemas (422). Student match inputs are never stored or logged.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from src.colleges.data_set_models import (
    CollegeAidProfile,
    CollegeScholarship,
    CollegeScholarshipCriterion,
)
from src.colleges.data_set_schemas import (
    CollegeDataSetOut,
    CollegeProfile,
    CollegeProfileOut,
    PublicCollegeDetailOut,
    Scholarship,
    ScholarshipMatchIn,
    ScholarshipMatchItem,
    ScholarshipMatchListOut,
    ScholarshipOut,
)
from src.colleges.derived_metrics import to_public_item
from src.colleges.latest_query import latest_records_query
from src.colleges.models import College
from src.colleges.scholarship_match import StudentInputs, match_scholarship

logger = logging.getLogger(__name__)


def _college(db: Session, college_id: uuid.UUID) -> College:
    college = db.get(College, college_id)
    if college is None:
        raise HTTPException(status_code=404, detail="College not found")
    return college


def _scholarship(db: Session, scholarship_id: uuid.UUID) -> CollegeScholarship:
    row = db.get(CollegeScholarship, scholarship_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Scholarship not found")
    return row


def _scholarships(db: Session, college_id: uuid.UUID) -> list[CollegeScholarship]:
    return list(
        db.scalars(
            select(CollegeScholarship)
            .where(CollegeScholarship.college_id == college_id)
            .options(selectinload(CollegeScholarship.criteria))
            .order_by(CollegeScholarship.sort_order, CollegeScholarship.name)
        )
    )


def get_data_set(db: Session, college_id: uuid.UUID) -> CollegeDataSetOut:
    _college(db, college_id)
    profile = db.get(CollegeAidProfile, college_id)
    return CollegeDataSetOut(
        profile=CollegeProfileOut.model_validate(profile) if profile else None,
        scholarships=[ScholarshipOut.model_validate(s) for s in _scholarships(db, college_id)],
    )


def put_profile(db: Session, college_id: uuid.UUID, body: CollegeProfile, admin_id: uuid.UUID) -> CollegeProfileOut:
    _college(db, college_id)
    profile = db.get(CollegeAidProfile, college_id) or CollegeAidProfile(college_id=college_id)
    for name, value in body.model_dump().items():
        setattr(profile, name, value)
    profile.updated_by = admin_id
    profile.updated_at = datetime.now(UTC)
    db.add(profile)
    db.commit()
    logger.info("college aid profile %s saved by admin %s", college_id, admin_id)
    return CollegeProfileOut.model_validate(profile)


def _apply_scholarship(row: CollegeScholarship, body: Scholarship, admin_id: uuid.UUID) -> None:
    for name, value in body.model_dump(exclude={"criteria"}).items():
        setattr(row, name, value)
    row.criteria = [
        CollegeScholarshipCriterion(**c.model_dump(), sort_order=i) for i, c in enumerate(body.criteria)
    ]
    row.updated_by = admin_id
    row.updated_at = datetime.now(UTC)


def create_scholarship(db: Session, college_id: uuid.UUID, body: Scholarship, admin_id: uuid.UUID) -> ScholarshipOut:
    _college(db, college_id)
    row = CollegeScholarship(college_id=college_id)
    _apply_scholarship(row, body, admin_id)
    db.add(row)
    db.commit()
    logger.info("college scholarship %s created for %s by admin %s", row.id, college_id, admin_id)
    return ScholarshipOut.model_validate(row)


def update_scholarship(db: Session, scholarship_id: uuid.UUID, body: Scholarship, admin_id: uuid.UUID) -> ScholarshipOut:
    row = _scholarship(db, scholarship_id)
    _apply_scholarship(row, body, admin_id)
    db.commit()
    logger.info("college scholarship %s updated by admin %s", scholarship_id, admin_id)
    return ScholarshipOut.model_validate(row)


def delete_scholarship(db: Session, scholarship_id: uuid.UUID, admin_id: uuid.UUID) -> None:
    row = _scholarship(db, scholarship_id)
    db.delete(row)
    db.commit()
    logger.info("college scholarship %s deleted by admin %s", scholarship_id, admin_id)


def _visible_with_record(db: Session, college_id: uuid.UUID):
    pair = db.execute(latest_records_query().where(College.id == college_id)).first()
    if pair is None:  # unknown, hidden, or no aid record yet: not in the explorer either
        raise HTTPException(status_code=404, detail="College not found")
    return pair


def public_detail(db: Session, college_id: uuid.UUID) -> PublicCollegeDetailOut:
    college, record = _visible_with_record(db, college_id)
    data_set = get_data_set(db, college_id)
    return PublicCollegeDetailOut(
        college=to_public_item(college, record),
        financial_aid_url=college.financial_aid_url,
        net_price_calculator_url=college.net_price_calculator_url,
        profile=data_set.profile,
        scholarships=data_set.scholarships,
    )


def public_matches(db: Session, college_id: uuid.UUID, body: ScholarshipMatchIn) -> ScholarshipMatchListOut:
    college, _ = _visible_with_record(db, college_id)
    student = StudentInputs(
        gpa=body.gpa, sat=body.sat, act=body.act,
        home_state=body.home_state.upper() if body.home_state else None,
    )
    items = []
    for scholarship in _scholarships(db, college_id):
        result = match_scholarship(scholarship, college.state, student)
        items.append(ScholarshipMatchItem(scholarship_id=scholarship.id, **vars(result)))
    return ScholarshipMatchListOut(items=items)
