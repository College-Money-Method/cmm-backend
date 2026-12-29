"""Response and request models for the admin "New schools" list."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel


class LeadSuggestion(BaseModel):
    cohort_id: uuid.UUID
    cohort_name: str
    reason: str


class SchoolLead(BaseModel):
    school_id: uuid.UUID
    school_name: str
    city: str | None = None
    state: str | None = None
    # Grade 9–12 enrollment and its price tier ("under_250", "250_500",
    # "over_500"); null when the school has not told us.
    enrollment: int | None = None
    enrollment_tier: str | None = None
    source: str | None = None
    created_at: datetime | None = None
    guest_contact_id: uuid.UUID | None = None
    contact_name: str | None = None
    email: str | None = None
    role: str | None = None
    message: str | None = None
    suggestion: LeadSuggestion | None = None


class LeadCount(BaseModel):
    count: int


class LeadCohortAssign(BaseModel):
    cohort_id: uuid.UUID
