"""Find which colleges a piece of free text mentions, by the names people actually use.

Counselors write "Purdue", "UC Berkeley", "UCLA" or "Wheaton College", not the
explorer's display names ("Purdue University - West Lafayette", "Wheaton College
(IL)"). ``MentionIndex`` builds those everyday forms from each display name:

- the full name, with or without the campus dash ("University of Texas Austin",
  "University of Texas at Austin"), "St."/"Saint" and "&"/"and" treated alike;
- the name before the campus ("Purdue University"), without a leading "The";
- the name without "University"/"College" ("Purdue", "Ohio State"), or without a
  leading "University of"/"College of" when more than one word is left ("Notre
  Dame"; not "Chicago", a city first);
- system short forms with the campus ("UC Berkeley", "UT Austin", "UMass Boston");
- the initials ("UCLA", "MIT", "NYU");
- a few short names too short to be initials ("UM", "UF"), from ``_SHORT_NAMES``.

A one-word form only counts when written capitalized ("Purdue", not "purdue"), and
initials only in capitals, so everyday words ("butler", "fit") do not match; a
one-word form that is a state or an everyday word ("Ohio", "Hope") never counts. A form
shared by more than three colleges, or a one-word form or initials shared by two,
says nothing and is dropped. A longer match wins over a shorter one inside it.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

_WORD = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?")
_ALIASES = {"st": "saint", "u": "university", "univ": "university"}
_GENERIC_ENDINGS = ("university", "college", "colleges")
_SYSTEM_SHORT = {
    ("university", "of", "california"): "uc",
    ("university", "of", "texas"): "ut",
    ("university", "of", "massachusetts"): "umass",
    ("university", "of", "north", "carolina"): "unc",
}
_INITIALS_SKIP = {"of", "the", "and", "at"}
_US_STATES = {
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut", "delaware",
    "florida", "georgia", "hawaii", "idaho", "illinois", "indiana", "iowa", "kansas", "kentucky",
    "louisiana", "maine", "maryland", "massachusetts", "michigan", "minnesota", "mississippi",
    "missouri", "montana", "nebraska", "nevada", "ohio", "oklahoma", "oregon", "pennsylvania",
    "tennessee", "texas", "utah", "vermont", "virginia", "washington", "wisconsin", "wyoming",
}
# One-word forms that are mostly not the college: "Hope this helps", "American families",
# or a city that names a different college ("Miami" is far more often the University of Miami
# than Miami University in Ohio; the full names still match).
_COMMON_WORDS = {"hope", "union", "american", "catholic", "temple", "pace", "kings", "miami"}
# Two-letter names counselors write, as written (capitals) -> a word form of the college.
# Kept to names with one common meaning in counselors' messages.
_SHORT_NAMES = {
    "UM": ("university", "of", "miami"),
    "UF": ("university", "of", "florida"),
}
MAX_SHARED = 3  # a multi-word form naming more colleges than this is dropped


def _tokens(text: str) -> list[tuple[str, str]]:
    """``(normalized, as written)`` words: lowercase, apostrophes dropped, "&" kept as "and"."""
    out = []
    for raw in _WORD.findall(text.replace("&", " and ")):
        norm = raw.lower().replace("'", "")
        out.append((_ALIASES.get(norm, norm), raw))
    return out


def _words(text: str) -> tuple[str, ...]:
    return tuple(norm for norm, _ in _tokens(text))


def name_forms(name: str) -> tuple[set[tuple[str, ...]], set[str]]:
    """``(word forms, initials)`` a display name is known by; see the module docstring."""
    name = re.sub(r"\(\d+\)\s*$", "", name).strip()  # "Brigham Young University(2)"
    main = re.sub(r"\([^)]*\)", " ", name)  # "Wheaton College (IL)" -> "Wheaton College"
    head, _, campus = (part.strip() for part in main.partition(" - "))
    head_w, campus_w = _words(head), _words(campus)
    heads = {head_w, head_w[1:] if head_w[:1] == ("the",) else head_w}
    forms: set[tuple[str, ...]] = set()
    for h in heads:
        forms.add(h + campus_w)
        if campus_w:
            forms.update({h + ("at",) + campus_w, h})
            if h in _SYSTEM_SHORT:
                forms.add((_SYSTEM_SHORT[h],) + campus_w)
        if len(h) > 1 and h[-1] in _GENERIC_ENDINGS:
            forms.add(h[:-1])
        if len(h) > 3 and h[:2] in (("university", "of"), ("college", "of")):
            forms.add(h[2:])
    forms = {f for f in forms if f and not (len(f) == 1 and f[0] in _US_STATES | _COMMON_WORDS)}
    initials = {
        "".join(w[0] for w in words if w not in _INITIALS_SKIP)
        for words in (head_w + campus_w, head_w)
    }
    return forms, {i for i in initials if len(i) >= 3}


@dataclass(frozen=True)
class _Key:
    words: tuple[str, ...]
    initials: bool = False


class MentionIndex:
    """Built once from ``(college_id, display name)`` pairs; ``find`` scans text."""

    def __init__(self, colleges: list[tuple[uuid.UUID, str]]):
        seen: dict[_Key, list[uuid.UUID]] = {}
        for college_id, name in colleges:
            forms, initials = name_forms(name)
            keys = {_Key(f) for f in forms} | {_Key((i,), initials=True) for i in initials}
            for key in keys:
                seen.setdefault(key, []).append(college_id)
        self._keys = {
            key: ids for key, ids in seen.items()
            if len(ids) == 1 or (len(key.words) > 1 and not key.initials and len(ids) <= MAX_SHARED)
        }
        self._longest = max((len(k.words) for k in self._keys), default=0)
        self._short = {
            short: ids for short, form in _SHORT_NAMES.items()
            if (ids := self._keys.get(_Key(form))) and len(ids) == 1
        }

    def find(self, text: str, limit: int) -> list[uuid.UUID]:
        """Colleges mentioned in ``text``, in order of first mention, at most ``limit``."""
        tokens = _tokens(text)
        found: list[uuid.UUID] = []
        i = 0
        while i < len(tokens) and len(found) < limit:
            step = 1
            for n in range(min(self._longest, len(tokens) - i), 0, -1):
                ids = self._match(tokens[i:i + n])
                if ids:
                    found += [c for c in ids if c not in found]
                    step = n
                    break
            i += step
        return found[:limit]

    def _match(self, window: list[tuple[str, str]]) -> list[uuid.UUID] | None:
        words = tuple(norm for norm, _ in window)
        if len(words) > 1:
            return self._keys.get(_Key(words))
        raw = window[0][1]
        if raw in self._short:
            return self._short[raw]
        if raw.isupper() and len(raw) >= 3 and (ids := self._keys.get(_Key(words, initials=True))):
            return ids
        return self._keys.get(_Key(words)) if raw[:1].isupper() else None
