"""Clean the college aid page URLs that IPEDS publishes before they are stored.

IPEDS HD URLs are typed in by each college: many have no scheme
("finaid.uah.edu/"), some contain spaces ("tcc.ruffalonl.com/Alabama State
University/Freshman-Students"). These URLs end up as Markdown links in assistant
answers, so anything that could break a link, such as spaces, parentheses or
angle brackets, is percent-encoded. A value without a real host is dropped.
"""

from __future__ import annotations

import re
from urllib.parse import quote, urlsplit, urlunsplit

MAX_URL_LENGTH = 2048
_HOST = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)+(:\d{1,5})?")
# Kept as is in the path, query and fragment; everything else is percent-encoded.
# "%" stays so existing escapes are not double-encoded; "(", ")" are left out on purpose.
_SAFE = "/:@!$&'*+,;=-._~%?"


def normalize_aid_url(raw: str | None) -> str | None:
    """Return an absolute http(s) URL, or None when the value is blank or not a usable URL."""
    text = (raw or "").strip()
    if not text or any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        return None
    if not re.match(r"^[a-z][a-z0-9+.-]*://", text, re.IGNORECASE):
        text = f"https://{text}"
    try:
        parts = urlsplit(text)
    except ValueError:
        return None
    host = parts.netloc.lower()
    if parts.scheme.lower() not in ("http", "https") or not _HOST.fullmatch(host):
        return None  # also rejects user:pass@ and spaces in the host
    url = urlunsplit((
        parts.scheme.lower(),
        host,
        quote(parts.path or "/", safe=_SAFE),
        quote(parts.query, safe=_SAFE),
        quote(parts.fragment, safe=_SAFE),
    ))
    return url if len(url) <= MAX_URL_LENGTH else None
