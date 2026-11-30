"""IPEDS aid page URLs are cleaned into safe absolute links before they are stored."""

from __future__ import annotations

import pytest

from src.colleges.aid_urls import normalize_aid_url


@pytest.mark.parametrize("raw,expected", [
    ("undergrad.osu.edu/cost-and-aid/financial-aid", "https://undergrad.osu.edu/cost-and-aid/financial-aid"),
    ("https://www.uab.edu/cost-aid/", "https://www.uab.edu/cost-aid/"),
    ("http://www.example.edu", "http://www.example.edu/"),
    ("  WWW.Example.EDU/Aid  ", "https://www.example.edu/Aid"),
    ("https://www2.amridgeuniversity.edu:9091/", "https://www2.amridgeuniversity.edu:9091/"),
    ("tcc.ruffalonl.com/Alabama State University/Freshman-Students",
     "https://tcc.ruffalonl.com/Alabama%20State%20University/Freshman-Students"),
    ("example.edu/npc?school=A B&x=1", "https://example.edu/npc?school=A%20B&x=1"),
    ("example.edu/a%20b", "https://example.edu/a%20b"),
    ("example.edu/aid_(new)", "https://example.edu/aid_%28new%29"),
])
def test_normalize_aid_url_cleans(raw, expected):
    assert normalize_aid_url(raw) == expected


@pytest.mark.parametrize("raw", [
    None, "", "   ", "-", "N/A", "localhost/aid", "javascript:alert(1)", "ftp://example.edu/aid",
    "https://user:pw@example.edu/", "https://exa mple.edu/", "example.edu/\naid", "example.edu/" + "a" * 2100,
])
def test_normalize_aid_url_drops_unusable(raw):
    assert normalize_aid_url(raw) is None
