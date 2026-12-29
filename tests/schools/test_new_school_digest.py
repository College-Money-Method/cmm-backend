"""Daily new-school email: who gets it, what is in it, and exactly-once delivery."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from src.auth.models import UserRole
from src.cycles.models import Cohort
from src.emails.models import EmailSendLog
from src.schools import new_school_digest_job
from src.schools.models import School
from src.schools.new_school_digest_email import (
    DIGEST_ITEM_CAP,
    LeadLine,
    render_new_school_digest,
)
from src.schools.new_school_digest_job import run_new_school_digest
from src.schools.school_leads import CONTACT_FORM_SOURCE, FIT_CHECK_SOURCE
from tests.schools.src_test_support import make_session_factory

ADMIN_A = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
ADMIN_B = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
DIRECTOR = uuid.UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")
EMAILS = {ADMIN_A: "a@example.com", ADMIN_B: "b@example.com", DIRECTOR: "director@example.com"}
MORNING = datetime(2026, 10, 13, 15, 0, tzinfo=UTC)  # 08:00 Pacific


def resolver(user_ids):
    return [EMAILS[u] for u in user_ids]


@pytest.fixture
def session():
    s = make_session_factory()()
    s.add_all([
        UserRole(user_id=ADMIN_A, role="super_admin"),
        UserRole(user_id=ADMIN_B, role="super_admin"),
        UserRole(user_id=DIRECTOR, role="hub_admin"),
    ])
    s.commit()
    return s


def _lead(session, name, source=CONTACT_FORM_SOURCE, state="CA", **kw) -> School:
    school = School(name=name, slug=name.lower().replace(" ", "-"), state=state, is_current_customer=False,
                    prospect_source=source, **kw)
    session.add(school)
    session.commit()
    return school


def _logs(session) -> list[EmailSendLog]:
    return list(session.scalars(select(EmailSendLog).where(EmailSendLog.source == "new_school_digest")))


def test_no_new_schools_sends_nothing(session):
    _lead(session, "Manual School", source=None)
    assert run_new_school_digest(session, resolver, MORNING) == 0
    assert _logs(session) == []


def test_each_super_admin_gets_one_email_and_schools_are_stamped(session):
    lead = _lead(session, "Lead High")
    fit = _lead(session, "Fit Prep", source=FIT_CHECK_SOURCE)

    assert run_new_school_digest(session, resolver, MORNING) == 2

    logs = _logs(session)
    assert sorted(log.recipient_email for log in logs) == ["a@example.com", "b@example.com"]
    assert all(log.subject.startswith("2 new schools from the website") for log in logs)
    session.expire_all()
    assert session.get(School, lead.id).lead_digest_sent_at is not None
    assert session.get(School, fit.id).lead_digest_sent_at is not None


def test_each_school_is_announced_once(session):
    _lead(session, "Lead High")
    run_new_school_digest(session, resolver, MORNING)
    assert run_new_school_digest(session, resolver, MORNING) == 0

    _lead(session, "Next Day Academy")
    assert run_new_school_digest(session, resolver, MORNING) == 2
    assert [log.subject for log in _logs(session)][-1].startswith("1 new school from the website")


def test_school_placed_or_dismissed_before_the_run_is_not_news(session):
    cohort = Cohort(name="West")
    session.add(cohort)
    session.commit()
    _lead(session, "Placed", cohort_id=cohort.id)
    _lead(session, "Dismissed", lead_dismissed_at=MORNING)
    assert run_new_school_digest(session, resolver, MORNING) == 0


def test_no_resolvable_admin_releases_the_claim(session):
    lead = _lead(session, "Lead High")
    assert run_new_school_digest(session, lambda _ids: [], MORNING) == 0
    session.expire_all()
    assert session.get(School, lead.id).lead_digest_sent_at is None


def test_all_sends_failing_releases_the_claim(session, monkeypatch):
    lead = _lead(session, "Lead High")

    def boom(*_a, **_k):
        raise RuntimeError("SES down")

    monkeypatch.setattr(new_school_digest_job, "send_email", boom)
    assert run_new_school_digest(session, resolver, MORNING) == 0
    session.expire_all()
    assert session.get(School, lead.id).lead_digest_sent_at is None


def test_job_registered_daily_at_eight_pacific():
    class FakeScheduler:
        def add_job(self, func, trigger, **kw):
            self.call = (func, trigger, kw)

    sched = FakeScheduler()
    new_school_digest_job.register_new_school_digest_job(sched)
    func, trigger, kw = sched.call
    assert func is run_new_school_digest and trigger == "cron"
    assert (kw["hour"], kw["minute"], str(kw["timezone"])) == (8, 0, "America/Los_Angeles")
    assert "day_of_week" not in kw


def _school(name, n=0) -> School:
    return School(id=uuid.UUID(int=n + 1), name=name, slug=f"s{n}", state="CA", prospect_source=CONTACT_FORM_SOURCE,
                  created_at=datetime(2026, 10, 12, tzinfo=UTC))


def test_render_escapes_visitor_text_and_links_to_the_list():
    s = _school("<script>alert(1)</script> High")
    subject, html, text = render_new_school_digest(
        [s], {s.id: LeadLine(contact="Eve <img src=x>", suggestion="West")}, 3, "https://app.example.com", MORNING
    )
    assert subject == "1 new school from the website (Oct 13)"
    assert "<script>" not in html and "<img" not in html
    assert "&lt;script&gt;" in html
    assert "https://app.example.com/admin/schools/leads" in html and "https://app.example.com/admin/schools/leads" in text
    assert "1 new school · 3 waiting for a cohort" in text
    assert "Suggested cohort: West" in text and "Contact form" in text


def test_render_caps_the_list():
    schools = [_school(f"School {i}", i) for i in range(DIGEST_ITEM_CAP + 3)]
    _subject, html, text = render_new_school_digest(schools, {}, len(schools), "", MORNING)
    assert "+3 more" in html and "+3 more" in text
    assert "/admin/schools/leads" not in html  # no origin configured → no broken link
