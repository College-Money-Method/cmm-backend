"""Sales demo: embedded Acrobat Sign signing of a School Curriculum Agreement PDF.

    POST /api/v1/admin/sales-demo/sign/agreements        multipart PDF → { agreement_id, signing_url }
    GET  /api/v1/admin/sales-demo/sign/agreements/{id}   → { status }

The demo has no real school contacts, so the signer is always the Acrobat Sign
account the integration key belongs to, and every Acrobat Sign email is off.
Nothing leaves the test account. Admin only, so the public demo page can't be
used to create agreements.
"""

from __future__ import annotations

import re

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from src.auth.deps import AdminDep
from src.integrations.adobe_sign import (
    AdobeSignError,
    account_email,
    adobe_sign_enabled,
    agreement_status,
    create_agreement,
    signing_url,
    upload_transient_document,
)

router = APIRouter(prefix="/api/v1/admin/sales-demo/sign", tags=["admin-sales-demo"])

_MAX_PDF_BYTES = 10 * 1024 * 1024
_AGREEMENT_ID = re.compile(r"^[A-Za-z0-9_\-*]{10,120}$")


class SignSession(BaseModel):
    agreement_id: str
    signing_url: str


class SignStatus(BaseModel):
    status: str


def _require_enabled() -> None:
    if not adobe_sign_enabled():
        raise HTTPException(status_code=503, detail="Adobe Sign is not configured on this server")


@router.post("/agreements", response_model=SignSession)
def start_signing(
    _admin: AdminDep,
    file: UploadFile = File(...),
    name: str = Form(..., min_length=1, max_length=200),
) -> SignSession:
    """Uploads the agreement PDF, sends it to the test account and returns its signing URL."""
    _require_enabled()
    pdf = file.file.read(_MAX_PDF_BYTES + 1)
    if len(pdf) > _MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="The PDF is larger than 10 MB")
    if not pdf.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="The file is not a PDF")
    try:
        transient = upload_transient_document(pdf, file.filename or "agreement.pdf")
        agreement_id = create_agreement(transient, name.strip(), account_email())
        return SignSession(agreement_id=agreement_id, signing_url=signing_url(agreement_id))
    except AdobeSignError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/agreements/{agreement_id}", response_model=SignStatus)
def signing_status(agreement_id: str, _admin: AdminDep) -> SignStatus:
    """Agreement status, so the page can tell when the signer finished."""
    _require_enabled()
    if not _AGREEMENT_ID.match(agreement_id):
        raise HTTPException(status_code=400, detail="Invalid agreement id")
    try:
        return SignStatus(status=agreement_status(agreement_id))
    except AdobeSignError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
