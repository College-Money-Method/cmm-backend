"""Sales demo: send a School Curriculum Agreement PDF through Acrobat Sign by email.

    POST /api/v1/admin/sales-demo/sign/agreements        multipart PDF → { agreement_id, recipient_email }
    GET  /api/v1/admin/sales-demo/sign/agreements/{id}   → { status }

The demo has no real school contacts, so the signer is always the signed-in
admin, and only when that address is on the team domain: Acrobat Sign emails the
agreement to that sandbox inbox and nowhere else. Admin only, so the public demo
page can't be used to create agreements.
"""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from src.auth.deps import AdminDep
from src.emails.ses_client import SANDBOX_DOMAIN
from src.integrations.adobe_sign import (
    AdobeSignError,
    adobe_sign_enabled,
    agreement_status,
    create_agreement,
    upload_transient_document,
)

router = APIRouter(prefix="/api/v1/admin/sales-demo/sign", tags=["admin-sales-demo"])

_MAX_PDF_BYTES = 10 * 1024 * 1024
_AGREEMENT_ID = re.compile(r"^[A-Za-z0-9_\-*]{10,120}$")


class SentAgreement(BaseModel):
    agreement_id: str
    recipient_email: str


class SignStatus(BaseModel):
    status: str


def _require_enabled() -> None:
    if not adobe_sign_enabled():
        raise HTTPException(status_code=503, detail="Adobe Sign is not configured on this server")


# Acrobat Sign sends no invitation when the signer is the account that sends the
# agreement (it lands in that account's own "Action required" queue instead). The
# admin may own the Adobe account, so the signer is a plus alias of their address:
# Adobe treats it as someone else and emails it, and Google Workspace delivers
# plus addresses to the same inbox.
_SIGNER_ALIAS_TAG = "demo-sign"


def sandbox_recipient(email: str | None) -> str:
    """A plus alias of the admin's team-domain address; anything off the domain is refused."""
    addr = (email or "").strip().lower()
    local, _, domain = addr.rpartition("@")
    base = local.split("+", 1)[0]
    if not base or domain != SANDBOX_DOMAIN:
        raise HTTPException(
            status_code=403,
            detail=f"Demo agreements only go to @{SANDBOX_DOMAIN} addresses. "
            f"Sign in with your @{SANDBOX_DOMAIN} account.",
        )
    return f"{base}+{_SIGNER_ALIAS_TAG}@{domain}"


@router.post("/agreements", response_model=SentAgreement)
def send_agreement(
    admin: AdminDep,
    file: Annotated[UploadFile, File()],
    name: Annotated[str, Form(min_length=1, max_length=200)],
) -> SentAgreement:
    """Uploads the agreement PDF and has Acrobat Sign email it to the admin's sandbox inbox."""
    _require_enabled()
    recipient = sandbox_recipient(admin.email)
    pdf = file.file.read(_MAX_PDF_BYTES + 1)
    if len(pdf) > _MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="The PDF is larger than 10 MB")
    if not pdf.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="The file is not a PDF")
    try:
        transient = upload_transient_document(pdf, file.filename or "agreement.pdf")
        agreement_id = create_agreement(transient, name.strip(), recipient)
    except AdobeSignError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return SentAgreement(agreement_id=agreement_id, recipient_email=recipient)


@router.get("/agreements/{agreement_id}", response_model=SignStatus)
def signing_status(agreement_id: str, _admin: AdminDep) -> SignStatus:
    """Agreement status, so the demo can tell when the signer finished."""
    _require_enabled()
    if not _AGREEMENT_ID.match(agreement_id):
        raise HTTPException(status_code=400, detail="Invalid agreement id")
    try:
        return SignStatus(status=agreement_status(agreement_id))
    except AdobeSignError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
