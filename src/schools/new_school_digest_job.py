"""Daily 08:00 Pacific email to every super_admin listing schools the website
forms created since the last one.

Same delivery contract as the survey digest (src/surveys/digest_job.py):
claim-before-send on ``schools.lead_digest_sent_at``, released when no admin
could be reached, so each lead is announced exactly once and a run missed
during a deploy is caught up by the next. Nothing is sent on a day with none.
A school that got a cohort or was dismissed before the run is not news and is
left out.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from src.db.base import get_session_factory
from src.emails.admin_recipients import (
    HANDLED_STATUSES,
    EmailResolver,
    supabase_email_resolver,
    super_admin_emails,
)
from src.emails.school_links import email_origin
from src.emails.ses_client import send_email
from src.guest_contacts.models import GuestContact
from src.schools.models import School
from src.schools.new_school_digest_email import LeadLine, render_new_school_digest
from src.schools.school_leads import count_new_leads, new_lead_clause, suggest_cohorts
from src.surveys.digest_email import DIGEST_TIMEZONE
from src.utils import single_writer

logger = logging.getLogger(__name__)

_SOURCE = "new_school_digest"
_LOCK = "new-school-digest"
_JOB_ID = "new_school_digest_daily_morning"


def register_new_school_digest_job(scheduler) -> None:
    """Every day 08:00 Pacific. Idempotent — fixed id, replace_existing."""
    scheduler.add_job(
        run_new_school_digest,
        "cron",
        hour=8,
        minute=0,
        timezone=DIGEST_TIMEZONE,
        id=_JOB_ID,
        replace_existing=True,
        misfire_grace_time=3600,
        coalesce=True,
    )
    logger.info("New school digest job registered — daily 08:00 America/Los_Angeles")


def _claim(db: Session, now: datetime) -> list[School]:
    claimed_ids = list(
        db.scalars(
            update(School)
            .where(new_lead_clause(), School.lead_digest_sent_at.is_(None))
            .values(lead_digest_sent_at=now)
            .returning(School.id)
            .execution_options(synchronize_session=False)
        )
    )
    db.commit()
    if not claimed_ids:
        return []
    return list(db.scalars(select(School).where(School.id.in_(claimed_ids))))


def _release(db: Session, schools: list[School]) -> None:
    db.execute(
        update(School)
        .where(School.id.in_([s.id for s in schools]))
        .values(lead_digest_sent_at=None)
        .execution_options(synchronize_session=False)
    )
    db.commit()


def _lines(db: Session, schools: list[School]) -> dict:
    contacts: dict = {}
    for gc in db.scalars(
        select(GuestContact)
        .where(GuestContact.school_id.in_([s.id for s in schools]), GuestContact.is_spam.is_(False))
        .order_by(GuestContact.created_at.desc())
    ):
        contacts.setdefault(gc.school_id, gc)
    picks = suggest_cohorts(db, schools)
    out = {}
    for s in schools:
        gc = contacts.get(s.id)
        who = ", ".join(p for p in (" ".join(n for n in (gc.first_name, gc.last_name) if n), gc.role) if p) if gc else None
        pick = picks.get(s.id)
        out[s.id] = LeadLine(contact=who or None, suggestion=pick.cohort_name if pick else None)
    return out


def _send_digest(db: Session, resolve: EmailResolver, now: datetime) -> int:
    schools = _claim(db, now)
    if not schools:
        logger.info("New school digest: no new website schools — no email")
        return 0
    try:
        return _deliver(db, schools, resolve, now)
    except Exception:
        db.rollback()
        _release(db, schools)
        raise


def _deliver(db: Session, schools: list[School], resolve: EmailResolver, now: datetime) -> int:
    recipients = super_admin_emails(db, resolve)
    if not recipients:
        logger.error("New school digest: no super_admin email resolved — releasing %d schools", len(schools))
        _release(db, schools)
        return 0

    subject, html, text = render_new_school_digest(
        schools, _lines(db, schools), count_new_leads(db), email_origin(), now
    )
    delivered = 0
    for to in recipients:
        try:
            log = send_email(db, to=to, subject=subject, html=html, text=text, source=_SOURCE)
            if log.status in HANDLED_STATUSES:
                delivered += 1
        except Exception:
            logger.exception("New school digest: send to %s failed", to)
            db.rollback()

    if delivered == 0:
        logger.error("New school digest: every send failed — releasing %d schools", len(schools))
        _release(db, schools)
        return 0
    logger.info("New school digest sent — %d schools to %d/%d admins", len(schools), delivered, len(recipients))
    return delivered


def run_new_school_digest(
    db: Session | None = None,
    resolve_emails: EmailResolver | None = None,
    now: datetime | None = None,
) -> int:
    """Scheduler entry point (and direct test invocation). Returns emails delivered.

    Only the scheduler path takes the leader lock: prod runs two workers, each
    with its own scheduler, and both fire at 08:00.
    """
    resolve = resolve_emails or supabase_email_resolver
    now = now or datetime.now(UTC)
    if db is not None:
        return _send_digest(db, resolve, now)
    if not single_writer.is_leader(_LOCK):
        return 0
    session = get_session_factory()()
    try:
        return _send_digest(session, resolve, now)
    except Exception:
        logger.exception("New school digest run failed")
        return 0
    finally:
        session.close()
