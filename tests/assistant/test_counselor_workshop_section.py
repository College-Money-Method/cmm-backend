"""The school's workshop prompt section: scoping, window, cap, and what it never leaks."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from src.assistant import counselor_workshop_section as section
from src.assistant.counselor_workshop_section import (
    CAPPED_NOTE,
    MAX_WORKSHOPS,
    NEXT_MARK,
    school_workshop_section,
)
from src.cycles.models import Cycle
from src.schools.models import School
from src.workshops.models import WorkshopRegistration
from tests.assistant.counselor_test_support import add_webinar, make_counselor_factory

NOW = datetime(2026, 11, 10, 15, 0, tzinfo=UTC)
ZOOM = "https://zoom.example/j/1"


@pytest.fixture
def db():
    with make_counselor_factory()() as session:
        yield session


@pytest.fixture
def school(db):
    row = School(id=uuid.uuid4(), name="A High", slug="a-high", state="TX", cmm_website_password="secret-pw-xyz")
    db.add(row)
    db.commit()
    return row


@pytest.fixture(autouse=True)
def origin(monkeypatch):
    monkeypatch.setattr(section, "email_origin", lambda: "https://cmm.example")


def test_other_schools_webinar_is_excluded(db, school):
    other = School(id=uuid.uuid4(), name="B High", slug="b-high")
    db.add(other)
    db.commit()
    add_webinar(db, other.id, NOW + timedelta(days=5), name="Other School Night")
    add_webinar(db, school.id, NOW + timedelta(days=6), name="Our Night")
    text = school_workshop_section(db, school, NOW)
    assert "Our Night" in text and "Other School Night" not in text


def test_window_bounds_and_empty_message(db, school):
    add_webinar(db, school.id, NOW - timedelta(days=31), name="Too Old")
    add_webinar(db, school.id, NOW + timedelta(days=366), name="Too Far")
    assert "(no workshops scheduled for this school in this window)" in school_workshop_section(db, school, NOW)
    add_webinar(db, school.id, NOW - timedelta(days=29), name="Recent")
    add_webinar(db, school.id, NOW + timedelta(days=200), name="Soon Enough")
    text = school_workshop_section(db, school, NOW)
    assert "Recent" in text and "Soon Enough" in text and "Too Old" not in text and "Too Far" not in text


def test_cap_limits_listed_workshops(db, school):
    for i in range(MAX_WORKSHOPS + 3):
        add_webinar(db, school.id, NOW + timedelta(days=i + 1), name=f"Night {i:02d}")
    text = school_workshop_section(db, school, NOW)
    assert text.count("\n- ") == MAX_WORKSHOPS
    assert text.endswith(CAPPED_NOTE)


def test_upcoming_listed_before_past_and_past_marked(db, school):
    add_webinar(db, school.id, NOW - timedelta(days=3), name="Earlier")
    add_webinar(db, school.id, NOW + timedelta(days=3), name="Later")
    text = school_workshop_section(db, school, NOW)
    assert text.index("Later") < text.index("Earlier")
    assert "(already held)" in text.split("Earlier")[1]
    assert "(already held)" not in text.split("Earlier")[0]
    assert text.count(NEXT_MARK) == 1 and NEXT_MARK in text.split("Earlier")[0]


def test_no_next_mark_when_only_past_workshops(db, school):
    add_webinar(db, school.id, NOW - timedelta(days=3), name="Earlier")
    assert NEXT_MARK not in school_workshop_section(db, school, NOW)


def test_school_override_grades_win(db, school):
    add_webinar(db, school.id, NOW + timedelta(days=3), grades="12", override={"suggested_grades": "9"})
    assert "9th" in school_workshop_section(db, school, NOW)


def test_password_never_appears(db, school):
    add_webinar(db, school.id, NOW + timedelta(days=3))
    assert "secret-pw-xyz" not in school_workshop_section(db, school, NOW)


def test_link_uses_school_slug_when_origin_set(db, school):
    add_webinar(db, school.id, NOW + timedelta(days=3))
    assert "https://cmm.example/school/a-high/workshops/" in school_workshop_section(db, school, NOW)


def test_link_falls_back_to_zoom_without_origin(db, school, monkeypatch):
    monkeypatch.setattr(section, "email_origin", lambda: "")
    add_webinar(db, school.id, NOW + timedelta(days=3))
    text = school_workshop_section(db, school, NOW)
    assert ZOOM in text and "/school/a-high" not in text


def test_upcoming_workshop_survives_a_full_past_month(db, school):
    _current_cycle(db, (NOW - timedelta(days=MAX_WORKSHOPS + 10)).date())
    for i in range(MAX_WORKSHOPS + 2):
        add_webinar(db, school.id, NOW - timedelta(days=i + 1), name=f"Past {i:02d}")
    add_webinar(db, school.id, NOW + timedelta(days=60), name="Next Up")
    text = school_workshop_section(db, school, NOW)
    assert text.count("\n- ") == MAX_WORKSHOPS
    assert "Next Up" in text and "Past 00" in text and f"Past {MAX_WORKSHOPS + 1:02d}" not in text


def _register(db, webinar, school_id, *, attended=False, n=1, email=None, grade=None):
    db.add_all(
        WorkshopRegistration(
            webinar_id=webinar.id, school_id=school_id,
            email=email or f"p{uuid.uuid4().hex[:8]}@example.com",
            first_name="Pat", last_name="Parent", attended=attended, grade=grade,
        )
        for _ in range(n)
    )
    db.commit()


def test_upcoming_workshop_counts_only_this_schools_registrations(db, school):
    """Matches Hub Analytics: a shared webinar shows this school's rows only."""
    other = School(id=uuid.uuid4(), name="B High", slug="b-high")
    db.add(other)
    db.commit()
    webinar = add_webinar(db, school.id, NOW + timedelta(days=3), name="Shared Night")
    db.add(section.PortalMapping(school_id=other.id, webinar_id=webinar.id))
    _register(db, webinar, school.id, n=2)
    _register(db, webinar, other.id, n=3)
    _register(db, webinar, None)  # no school on record: not this school's
    text = school_workshop_section(db, school, NOW)
    assert "your school's registrations: 2" in text
    assert "attendees" not in text.split("\n- ", 1)[1]  # not held yet: no attendance on the line
    assert "Pat" not in text and "Parent" not in text and "@example.com" not in text and "B High" not in text


def test_held_workshop_adds_this_schools_attendance(db, school):
    other = School(id=uuid.uuid4(), name="B High", slug="b-high")
    db.add(other)
    webinar = add_webinar(db, school.id, NOW - timedelta(days=3))
    _register(db, webinar, school.id, attended=True, n=2)
    _register(db, webinar, school.id)
    _register(db, webinar, other.id, attended=True)
    text = school_workshop_section(db, school, NOW)
    assert "your school's registrations: 3; your school's live attendees: 2" in text


def test_lines_and_summary_split_this_schools_counts_by_grade(db, school):
    other = School(id=uuid.uuid4(), name="B High", slug="b-high")
    db.add(other)
    held = add_webinar(db, school.id, NOW - timedelta(days=3), name="Held Night")
    soon = add_webinar(db, school.id, NOW + timedelta(days=3), name="Soon Night")
    _register(db, held, school.id, n=2, grade="12th", attended=True)
    _register(db, held, school.id, grade="12th,10th", attended=True)  # two students: counts under both
    _register(db, held, school.id, grade=" 9th ")
    _register(db, held, school.id)  # no grade given
    _register(db, held, other.id, n=5, grade="11th", attended=True)  # never counted here
    _register(db, soon, school.id, grade="11th")
    text = school_workshop_section(db, school, NOW)
    held_line = next(line for line in text.splitlines() if line.startswith("- Held Night"))
    assert (
        "your school's registrations: 5 (by grade: 9th 1, 10th 1, 12th 3, grade not given 1);"
        " your school's live attendees: 3 (by grade: 10th 1, 12th 3)"
    ) in held_line
    soon_line = next(line for line in text.splitlines() if line.startswith("- Soon Night"))
    assert "your school's registrations: 1 (by grade: 11th 1)" in soon_line
    summary = text.splitlines()[1]
    assert "Registrations by grade across all listed: 9th 1, 10th 1, 11th 1, 12th 3, grade not given 1." in summary
    assert "Live attendees by grade across the held: 10th 1, 12th 3." in summary
    assert "Pat" not in text and "@example.com" not in text


def test_workshop_with_no_registrations_shows_zeros(db, school):
    add_webinar(db, school.id, NOW + timedelta(days=3))
    assert "your school's registrations: 0" in school_workshop_section(db, school, NOW)


def _current_cycle(db, began):
    db.add(Cycle(id=uuid.uuid4(), name="2026-27", beginning_date=began, is_current=True))
    db.commit()


def test_past_window_reaches_back_to_the_current_cycle_start(db, school):
    _current_cycle(db, (NOW - timedelta(days=70)).date())
    add_webinar(db, school.id, NOW - timedelta(days=60), name="September Night")
    add_webinar(db, school.id, NOW - timedelta(days=80), name="Last Cycle Night")
    text = school_workshop_section(db, school, NOW)
    assert "September Night" in text and "Last Cycle Night" not in text


def test_past_window_is_at_least_thirty_days_and_at_most_a_year(db, school):
    _current_cycle(db, (NOW - timedelta(days=5)).date())
    assert section.past_window_start(db, NOW) == NOW - timedelta(days=section.PAST_DAYS)
    db.query(Cycle).update({Cycle.beginning_date: (NOW - timedelta(days=900)).date()})
    db.commit()
    assert section.past_window_start(db, NOW) == NOW - timedelta(days=section.MAX_PAST_DAYS)


def test_ahead_window_runs_to_the_cycle_end_within_bounds(db, school):
    db.add(Cycle(id=uuid.uuid4(), name="2026-27", end_date=(NOW + timedelta(days=200)).date(), is_current=True))
    db.commit()
    add_webinar(db, school.id, NOW + timedelta(days=190), name="Spring Night")
    add_webinar(db, school.id, NOW + timedelta(days=230), name="Next Cycle Night")
    text = school_workshop_section(db, school, NOW)
    assert "Spring Night" in text and "Next Cycle Night" not in text
    # Near a cycle's end the next months still show.
    db.query(Cycle).update({Cycle.end_date: (NOW + timedelta(days=5)).date()})
    db.commit()
    assert section.ahead_window_end(db, NOW) == NOW + timedelta(days=section.AHEAD_DAYS)


def test_summary_totals_this_schools_counts_and_names_the_most_registered(db, school):
    other = School(id=uuid.uuid4(), name="B High", slug="b-high")
    db.add(other)
    popular = add_webinar(db, school.id, NOW - timedelta(days=3), name="Popular Night")
    quiet = add_webinar(db, school.id, NOW + timedelta(days=3), name="Quiet Night")
    add_webinar(db, school.id, NOW + timedelta(days=9), name="Later Night")
    _register(db, popular, school.id, n=4, attended=True)
    _register(db, popular, school.id)
    _register(db, quiet, school.id, n=2)
    _register(db, quiet, other.id, n=9)  # another school's crowd never ranks or totals here
    summary = school_workshop_section(db, school, NOW).splitlines()[1]
    assert summary.startswith("Summary: 1 held so far this cycle and 2 upcoming are listed below.")
    assert "Your school's totals across all 3 listed: 7 registrations from 7 different people (by email)" in summary
    assert "across the 1 held: 5 registrations and 4 live attendees." in summary
    assert "Most registered: Popular Night" in summary and "(your school's registrations: 5)" in summary
    assert "Best attended of those held: Popular Night" in summary and "(4 live attendees of 5 registrations)" in summary


def test_summary_marks_an_upcoming_top_workshop_and_names_the_best_attended_held_one(db, school):
    held = add_webinar(db, school.id, NOW - timedelta(days=3), name="Held Night")
    big = add_webinar(db, school.id, NOW + timedelta(days=3), name="Big Night")
    _register(db, held, school.id, n=2, attended=True)
    _register(db, held, school.id)
    _register(db, big, school.id, n=6)
    summary = school_workshop_section(db, school, NOW).splitlines()[1]
    assert "Most registered: Big Night" in summary
    assert "(your school's registrations: 6; upcoming, not held yet)" in summary
    assert "Best attended of those held: Held Night" in summary and "(2 live attendees of 3 registrations)" in summary


def test_summary_counts_a_family_at_several_workshops_once(db, school):
    first = add_webinar(db, school.id, NOW + timedelta(days=3), name="First Night")
    second = add_webinar(db, school.id, NOW + timedelta(days=9), name="Second Night")
    _register(db, first, school.id, email="family@example.com")
    _register(db, second, school.id, email=" Family@Example.com ")
    _register(db, second, school.id)
    summary = school_workshop_section(db, school, NOW).splitlines()[1]
    assert "3 registrations from 2 different people" in summary
    assert "held:" not in summary  # nothing held yet


def test_summary_names_no_top_workshop_without_registrations(db, school):
    add_webinar(db, school.id, NOW + timedelta(days=3))
    text = school_workshop_section(db, school, NOW)
    assert "Most registered" not in text
    assert "0 registrations from 0 different people" in text
