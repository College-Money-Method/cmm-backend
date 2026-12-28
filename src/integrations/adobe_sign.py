"""Adobe Acrobat Sign REST v6 client: send a PDF for signature by email.

Authenticates with an integration key (Bearer). The flow: upload the PDF as a
transient document, then create an agreement from it. Acrobat Sign emails the
signer a "Review and sign" link itself; callers poll the agreement status to
learn when it is signed.
"""

from __future__ import annotations

import logging
from functools import lru_cache

import httpx

from src.config import settings

logger = logging.getLogger(__name__)

_DISCOVERY_URL = "https://api.adobesign.com/api/rest/v6/baseUris"
_TIMEOUT = 30.0


class AdobeSignError(Exception):
    """Acrobat Sign refused a call or is not configured."""


def adobe_sign_enabled() -> bool:
    return bool(settings.adobe_sign_integration_key)


def _headers() -> dict[str, str]:
    if not adobe_sign_enabled():
        raise AdobeSignError("Adobe Sign is not configured")
    return {"Authorization": f"Bearer {settings.adobe_sign_integration_key}"}


def _check(resp: httpx.Response, what: str) -> dict:
    if resp.is_success:
        return resp.json() if resp.content else {}
    try:
        body = resp.json()
        code, message = body.get("code"), body.get("message")
    except ValueError:
        code, message = None, None
    logger.warning("Adobe Sign %s failed: HTTP %s %s", what, resp.status_code, code)
    raise AdobeSignError(f"{what} failed ({resp.status_code} {code or ''}): {message or ''}".strip())


@lru_cache(maxsize=1)
def _api_root() -> str:
    """REST root for the account's shard, e.g. https://api.sg1.adobesign.com/api/rest/v6."""
    base = settings.adobe_sign_api_base.rstrip("/")
    if not base:
        resp = httpx.get(_DISCOVERY_URL, headers=_headers(), timeout=_TIMEOUT)
        base = _check(resp, "base URI lookup")["apiAccessPoint"].rstrip("/")
    return base if base.endswith("/api/rest/v6") else base + "/api/rest/v6"


def upload_transient_document(pdf: bytes, file_name: str) -> str:
    """Uploads a PDF that lives 7 days on Acrobat Sign; returns its transient document id."""
    resp = httpx.post(
        f"{_api_root()}/transientDocuments",
        headers=_headers(),
        data={"File-Name": file_name},
        files={"File": (file_name, pdf, "application/pdf")},
        timeout=_TIMEOUT,
    )
    return _check(resp, "document upload")["transientDocumentId"]


def create_agreement(transient_id: str, name: str, signer_email: str) -> str:
    """Creates an agreement for one signer and has Acrobat Sign email it to them; returns its id."""
    body = {
        "fileInfos": [{"transientDocumentId": transient_id}],
        "name": name,
        "participantSetsInfo": [
            {"memberInfos": [{"email": signer_email}], "order": 1, "role": "SIGNER"}
        ],
        "signatureType": "ESIGN",
        # IN_PROCESS sends it right away; Acrobat Sign's default email options send
        # the signer the invite, reminders and the signed copy.
        "state": "IN_PROCESS",
    }
    resp = httpx.post(f"{_api_root()}/agreements", headers=_headers(), json=body, timeout=_TIMEOUT)
    return _check(resp, "agreement create")["id"]


def agreement_status(agreement_id: str) -> str:
    """Agreement status, e.g. OUT_FOR_SIGNATURE, SIGNED, CANCELLED."""
    resp = httpx.get(f"{_api_root()}/agreements/{agreement_id}", headers=_headers(), timeout=_TIMEOUT)
    return _check(resp, "agreement status")["status"]
