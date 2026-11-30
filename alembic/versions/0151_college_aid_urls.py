"""Colleges: the college's own financial aid office and net price calculator pages

Both come from the federal IPEDS directory file (HD, columns FAIDURL and NPRICURL),
matched by ``colleges.unitid`` and loaded by ``scripts/colleges/import_college_aid_urls.py``.
Null when the college has no UNITID or IPEDS lists no page.

Revision ID: 0151
Revises: 0150
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0151"
down_revision = "0150"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("colleges", sa.Column("financial_aid_url", sa.Text(), nullable=True))
    op.add_column("colleges", sa.Column("net_price_calculator_url", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("colleges", "net_price_calculator_url")
    op.drop_column("colleges", "financial_aid_url")
