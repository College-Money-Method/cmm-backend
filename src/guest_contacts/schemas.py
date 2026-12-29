"""Pydantic schemas for guest contact submissions."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class GuestContactCreate(BaseModel):
    first_name: str = Field(min_length=1, max_length=120)
    last_name: str | None = Field(default=None, max_length=120)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=40)
    role: str | None = Field(default=None, max_length=120)
    school_name: str | None = Field(default=None, max_length=200)
    message: str = Field(min_length=1, max_length=5000)
    # Two-letter state of the school. With a school name it lets a validated
    # enquiry create or find the school (see src/schools/school_leads.py). Kept
    # off the stored row — the school carries it. Optional so a page cached from
    # before the field existed still submits.
    state: str | None = Field(default=None, pattern=r"^[A-Za-z]{2}$", exclude=True)
    # The school's city (picks the cohort in California and New York) and its
    # grade 9–12 enrollment (picks the price tier). Like `state`, they go on the
    # school, not the stored message, and are optional for old cached pages.
    city: str | None = Field(default=None, max_length=120, exclude=True)
    enrollment: int | None = Field(default=None, ge=1, le=10000, exclude=True)

    # Honeypot. The form renders this hidden and empty; a human never sees it,
    # so anything here means a script filled the page in. Named to look like an
    # ordinary field so a bot is tempted to complete it.
    website: str | None = Field(default=None, max_length=200, exclude=True)


class GuestContactReceipt(BaseModel):
    """What the public endpoint hands back — an acknowledgement, nothing more.

    Deliberately omits the spam verdict. Echoing ``is_spam`` would tell a bot
    the moment it was caught and which rule to work around; a quarantined
    submission has to look exactly like an accepted one.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    created_at: datetime | None = None


class GuestContactDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    first_name: str
    last_name: str | None = None
    email: str
    phone: str | None = None
    role: str | None = None
    school_name: str | None = None
    message: str
    created_at: datetime | None = None
    is_spam: bool = False
    spam_reason: str | None = None
    is_parent: bool = False
    parent_reason: str | None = None
    # Null until an admin marks the enquiry answered.
    resolved_at: datetime | None = None
    # Set for landing-page fit-check submissions (source "school_fit_check"):
    # the school matched or created for the visitor, and their quiz answers.
    school_id: uuid.UUID | None = None
    source: str | None = None
    quiz_answers: dict | None = None
