"""Who receives the admin digests: every super_admin's login email.

Shared by the daily digest jobs (survey feedback, new website schools).
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.auth.models import UserRole

logger = logging.getLogger(__name__)

EmailResolver = Callable[[list[uuid.UUID]], list[str]]

# A send that reached SES, or was intentionally withheld (sandbox/suppressed),
# counts as handled. Only "failed" means the admin did not get it.
HANDLED_STATUSES = {"sent", "sandboxed", "suppressed", "dry_run"}


def supabase_email_resolver(user_ids: list[uuid.UUID]) -> list[str]:
    """Look up each admin's login email. Admins are few, so one call each is fine."""
    from src.db.client import get_supabase  # lazy: no Supabase client at import time

    supabase = get_supabase()
    emails: list[str] = []
    for user_id in user_ids:
        try:
            resp = supabase.auth.admin.get_user_by_id(str(user_id))
            email = resp.user.email if resp and resp.user else None
        except Exception:
            logger.exception("Admin digest: could not resolve email for admin %s", user_id)
            continue
        if email:
            emails.append(email)
    return emails


def super_admin_emails(db: Session, resolve: EmailResolver) -> list[str]:
    user_ids = list(db.scalars(select(UserRole.user_id).where(UserRole.role == "super_admin").distinct()))
    return sorted(set(resolve(user_ids))) if user_ids else []
