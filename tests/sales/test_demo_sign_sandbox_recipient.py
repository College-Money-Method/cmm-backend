"""Demo agreements are emailed only to the signed-in admin's team-domain inbox."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from src.sales.demo_sign_router import sandbox_recipient


def test_team_domain_address_becomes_a_plus_alias_of_the_same_inbox():
    # Adobe skips the invitation email when the signer is the sending account itself.
    assert (
        sandbox_recipient("  Tester@CollegeMoneyMethod.com ")
        == "tester+demo-sign@collegemoneymethod.com"
    )


def test_existing_plus_tag_is_replaced_not_stacked():
    assert sandbox_recipient("tester+x@collegemoneymethod.com") == (
        "tester+demo-sign@collegemoneymethod.com"
    )


@pytest.mark.parametrize(
    "email",
    [
        None,
        "",
        "someone@gmail.com",
        "someone@collegemoneymethod.com.evil.io",
        "someone@sub.collegemoneymethod.com",
        "@collegemoneymethod.com",
        "+tag@collegemoneymethod.com",
        "collegemoneymethod.com",
    ],
)
def test_other_addresses_are_refused(email):
    with pytest.raises(HTTPException) as exc:
        sandbox_recipient(email)
    assert exc.value.status_code == 403
