"""Colleges are found in free text by the names counselors actually write."""

from __future__ import annotations

import uuid

import pytest

from src.colleges.name_mentions import MentionIndex

NAMES = [
    "Purdue University - West Lafayette", "University of California - Berkeley",
    "University of California - Los Angeles", "University of California - Davis", "University of California - Irvine",
    "University of Texas - Austin", "Massachusetts Institute of Technology", "New York University",
    "Wheaton College (IL)", "Wheaton College (MA)", "St. John's College - Annapolis",
    "Ohio State University - Columbus", "Ohio University", "Hope College", "University of Chicago",
    "University of Notre Dame", "Texas A & M University", "The College of New Jersey",
    "Brigham Young University(2)", "Butler University", "University of Miami", "Miami University (Ohio)",
    "University of Florida",
]
IDS = {name: uuid.uuid4() for name in NAMES}
INDEX = MentionIndex([(i, n) for n, i in IDS.items()])


def found(text: str, limit: int = 3) -> list[str]:
    by_id = {i: n for n, i in IDS.items()}
    return [by_id[i] for i in INDEX.find(text, limit)]


@pytest.mark.parametrize("text,expected", [
    ("What merit aid does Purdue give?", ["Purdue University - West Lafayette"]),
    ("Is UC Berkeley need-blind?", ["University of California - Berkeley"]),
    ("UCLA, NYU or MIT?", ["University of California - Los Angeles", "New York University",
                           "Massachusetts Institute of Technology"]),
    ("net price at the University of Texas at Austin", ["University of Texas - Austin"]),
    ("St. John's College Annapolis deadlines", ["St. John's College - Annapolis"]),
    ("Saint Johns College annapolis", ["St. John's College - Annapolis"]),
    ("Ohio State vs Ohio University", ["Ohio State University - Columbus", "Ohio University"]),
    ("What about Notre Dame?", ["University of Notre Dame"]),
    ("Texas A&M merit", ["Texas A & M University"]),
    ("the College of New Jersey", ["The College of New Jersey"]),
    ("BYU", ["Brigham Young University(2)"]),
    ("Butler", ["Butler University"]),
    ("I'm applying to UF and UM", ["University of Florida", "University of Miami"]),
    ("University of Miami or Miami University?", ["University of Miami", "Miami University (Ohio)"]),
])
def test_finds_everyday_names(text, expected):
    assert found(text) == expected


def test_a_name_shared_by_two_colleges_lists_both():
    assert found("Wheaton College deadlines") == ["Wheaton College (IL)", "Wheaton College (MA)"]


@pytest.mark.parametrize("text", [
    "Hope this helps",  # an everyday word
    "colleges in Ohio near Chicago",  # a state, a city
    "the butler did it",  # one word, not capitalized
    "you must apply early",  # initials only in capitals
    "University of California campuses",  # names four campuses: says nothing
    "How does the CSS Profile work?",
    "colleges near Miami",  # a city naming two different colleges
    "um, what about aid?",  # short names only in capitals
])
def test_ignores_words_that_are_not_a_college(text):
    assert found(text) == []


def test_limit_caps_the_list():
    assert len(found("Purdue, Butler, MIT and NYU", limit=2)) == 2
