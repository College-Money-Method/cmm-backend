"""Schools: website leads wait for a cohort or a dismissal, and are emailed once

``lead_dismissed_at`` takes a school out of the admin "New schools" list without a
cohort. ``lead_digest_sent_at`` is the daily new-school email's claim stamp.

Website prospects that already exist are stamped as announced, so the first
digest after deploy does not list every past fit-check school. They still show
in the list until they get a cohort or are dismissed.

``email_send_log`` accepts source ``new_school_digest`` (same shape as 0139);
downgrade deletes those log rows before re-narrowing.

Revision ID: 0153
Revises: 0152
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0153"
down_revision = "0152"
branch_labels = None
depends_on = None

_TS = postgresql.TIMESTAMP(timezone=True)
_SOURCES_BEFORE = (
    "'broadcast', 'pre_workshop', 'followup', 'post_workshop', 'video_pipeline', "
    "'survey_digest', 'webinar_host_digest', 'paul_booking'"
)


def _set_email_sources(sources: str) -> None:
    op.drop_constraint("ck_email_send_log_source", "email_send_log", type_="check")
    op.create_check_constraint("ck_email_send_log_source", "email_send_log", f"source IN ({sources})")


def upgrade() -> None:
    op.add_column("schools", sa.Column("lead_dismissed_at", _TS, nullable=True))
    op.add_column("schools", sa.Column("lead_digest_sent_at", _TS, nullable=True))
    op.execute(
        "UPDATE schools SET lead_digest_sent_at = now() "
        "WHERE prospect_source IN ('landing_fit_check', 'contact_form')"
    )
    _set_email_sources(f"{_SOURCES_BEFORE}, 'new_school_digest'")


def downgrade() -> None:
    op.execute("DELETE FROM email_send_log WHERE source = 'new_school_digest'")
    _set_email_sources(_SOURCES_BEFORE)
    op.drop_column("schools", "lead_digest_sent_at")
    op.drop_column("schools", "lead_dismissed_at")
