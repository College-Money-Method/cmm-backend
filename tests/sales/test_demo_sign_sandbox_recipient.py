"""Demo agreements are emailed only to the signed-in admin's team-domain inbox."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from src.sales.demo_sign_router import sandbox_recipient


def test_team_domain_address_is_allowed_and_normalised():
    assert sandbox_recipient("  Tester@CollegeMoneyMethod.com ") == "tester@collegemoneymethod.com"


@pytest.mark.parametrize(
    "email",
    [
        None,
        "",
        "someone@gmail.com",
        "someone@collegemoneymethod.com.evil.io",
        "someone@sub.collegemoneymethod.com",
        "@collegemoneymethod.com",
        "collegemoneymethod.com",
    ],
)
def test_other_addresses_are_refused(email):
    with pytest.raises(HTTPException) as exc:
        sandbox_recipient(email)
    assert exc.value.status_code == 403
