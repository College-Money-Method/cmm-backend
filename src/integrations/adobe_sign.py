"""Adobe Acrobat Sign REST v6 client: send a PDF for signature and embed signing.

Authenticates with an integration key (Bearer). The flow for an embedded signature:
upload the PDF as a transient document, create an agreement from it with emails
turned off, then fetch the signer's signing URL and show it in an iframe. Acrobat
Sign needs a few seconds to process a new agreement, so the signing URL is polled.
"""

from __future__ import annotations

import logging
import time
from functools import lru_cache

import httpx

from src.config import settings

logger = logging.getLogger(__name__)

_DISCOVERY_URL = "https://api.adobesign.com/api/rest/v6/baseUris"
_TIMEOUT = 30.0
# Agreements usually become signable within 2-6 seconds of creation.
_SIGNING_URL_ATTEMPTS = 15
_SIGNING_URL_DELAY = 1.5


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


def account_email() -> str:
    """Email of the Acrobat Sign user the integration key belongs to."""
    resp = httpx.get(f"{_api_root()}/users/me", headers=_headers(), timeout=_TIMEOUT)
    return _check(resp, "user lookup")["email"]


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
    """Creates an agreement for one signer with all Acrobat Sign emails off; returns its id."""
    body = {
        "fileInfos": [{"transientDocumentId": transient_id}],
        "name": name,
        "participantSetsInfo": [
            {"memberInfos": [{"email": signer_email}], "order": 1, "role": "SIGNER"}
        ],
        "signatureType": "ESIGN",
        "state": "IN_PROCESS",
        # Signing happens embedded in our page, so nobody needs an invite email.
        "emailOption": {
            "sendOptions": {"initEmails": "NONE", "inFlightEmails": "NONE", "completionEmails": "NONE"}
        },
    }
    resp = httpx.post(f"{_api_root()}/agreements", headers=_headers(), json=body, timeout=_TIMEOUT)
    return _check(resp, "agreement create")["id"]


def signing_url(agreement_id: str) -> str:
    """The first signer's e-sign URL, waiting while Acrobat Sign processes the document."""
    url = f"{_api_root()}/agreements/{agreement_id}/signingUrls"
    for _ in range(_SIGNING_URL_ATTEMPTS):
        resp = httpx.get(url, headers=_headers(), timeout=_TIMEOUT)
        # 404 AGREEMENT_NOT_EXPOSED means "still processing"; anything else is final.
        if resp.status_code == 404:
            time.sleep(_SIGNING_URL_DELAY)
            continue
        sets = _check(resp, "signing URL")["signingUrlSetInfos"]
        return sets[0]["signingUrls"][0]["esignUrl"]
    raise AdobeSignError("The agreement was not ready to sign in time. Try again.")


def agreement_status(agreement_id: str) -> str:
    """Agreement status, e.g. OUT_FOR_SIGNATURE, SIGNED, CANCELLED."""
    resp = httpx.get(f"{_api_root()}/agreements/{agreement_id}", headers=_headers(), timeout=_TIMEOUT)
    return _check(resp, "agreement status")["status"]
