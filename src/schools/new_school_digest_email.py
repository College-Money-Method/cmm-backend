"""Renders the daily "new schools from the website" email sent to super_admins.

Pure: takes the claimed schools plus their latest contact and cohort suggestion
and returns (subject, html, text). Every visitor-supplied value is HTML-escaped,
since both website forms are public and unauthenticated.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from html import escape

from src.schools.models import School
from src.schools.school_leads import CONTACT_FORM_SOURCE
from src.surveys.digest_email import DIGEST_TIMEZONE

DIGEST_ITEM_CAP = 25


@dataclass(frozen=True)
class LeadLine:
    """What the email shows for one school, beyond the school itself."""

    contact: str | None = None  # "Maria Lopez, Counselor"
    suggestion: str | None = None  # cohort name


def _source_label(school: School) -> str:
    return "Contact form" if school.prospect_source == CONTACT_FORM_SOURCE else "Fit check"


def _place(school: School) -> str:
    return ", ".join(p for p in (school.city, school.state) if p) or "State unknown"


def render_new_school_digest(
    schools: Sequence[School],
    lines: dict[uuid.UUID, LeadLine],
    waiting_total: int,
    origin: str,
    today: datetime,
) -> tuple[str, str, str]:
    """Subject, HTML body and plain-text body for one digest.

    ``schools`` are the ones this run claimed; ``waiting_total`` is everything
    still without a cohort, older leads included.
    """
    count = len(schools)
    noun = "school" if count == 1 else "schools"
    subject = f"{count} new {noun} from the website ({today.astimezone(DIGEST_TIMEZONE):%b %-d})"
    list_url = f"{origin}/admin/schools/leads" if origin else ""
    headline = f"{count} new {noun} · {waiting_total} waiting for a cohort"

    shown = sorted(schools, key=lambda s: s.created_at, reverse=True)[:DIGEST_ITEM_CAP]
    hidden = count - len(shown)

    text_lines = [headline, ""]
    html_items: list[str] = []
    for s in shown:
        line = lines.get(s.id, LeadLine())
        meta = " · ".join([_place(s), _source_label(s)] + ([line.contact] if line.contact else []))
        pick = f"Suggested cohort: {line.suggestion}" if line.suggestion else "No cohort suggestion"
        text_lines += [f"- {s.name} · {meta}", f"  {pick}"]
        html_items.append(
            "<tr><td style='padding:10px 0;border-bottom:1px solid #e5e7eb'>"
            f"<div style='font-size:15px;color:#111827'><strong>{escape(s.name)}</strong></div>"
            f"<div style='font-size:13px;color:#6b7280'>{escape(meta)}</div>"
            f"<div style='font-size:13px;color:#374151;margin-top:2px'>{escape(pick)}</div>"
            "</td></tr>"
        )
    if hidden:
        text_lines.append(f"+{hidden} more")
        html_items.append(f"<tr><td style='padding:10px 0;color:#6b7280'>+{hidden} more</td></tr>")
    if list_url:
        text_lines += ["", f"Choose cohorts: {list_url}"]

    button = (
        f"<p style='margin:20px 0 0'><a href='{escape(list_url, quote=True)}' "
        "style='background:#2563eb;color:#fff;padding:10px 16px;border-radius:6px;"
        "text-decoration:none;font-size:14px'>Choose cohorts</a></p>"
        if list_url else ""
    )
    html = (
        "<div style='font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:600px'>"
        f"<p style='font-size:14px;color:#374151'>{escape(headline)}</p>"
        f"<table style='width:100%;border-collapse:collapse'>{''.join(html_items)}</table>"
        f"{button}</div>"
    )
    return subject, html, "\n".join(text_lines)
