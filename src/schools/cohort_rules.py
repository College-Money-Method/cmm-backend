"""Which cohort a school belongs to, from its city and state.

These are the assignment rules from the Sales and Operations PRD ("Cohorts and
Date Workflows"). Cohorts are regions named by short code (TX, BOS, EAST…);
a school never switches cohort, so this is only used to suggest one for a new
lead. Paul confirms it. A state no rule covers returns None and is flagged for
Paul to pick.

Known gaps: the one Seattle-area school assigned to Mountain, and Kate School
in the Bay Area cohort, are individual exceptions Paul sets by hand. The
Southern California city list is a starting set until Paul supplies his.
"""

from __future__ import annotations

from dataclasses import dataclass

_SOCAL_CITIES = frozenset({
    "los angeles", "pasadena", "santa monica", "sherman oaks", "san diego", "irvine",
    "long beach", "malibu", "beverly hills", "encino", "studio city", "burbank",
    "glendale", "newport beach", "santa barbara", "la jolla", "ventura", "la canada flintridge",
    "north hollywood", "van nuys", "west hills", "chatsworth", "calabasas", "thousand oaks",
    "orange", "anaheim", "riverside", "palos verdes estates", "rancho palos verdes",
    "torrance", "manhattan beach", "claremont", "san juan capistrano", "mission viejo",
})
# The five boroughs, plus common neighbourhood names people write as the city.
_NYC_CITIES = frozenset({
    "new york", "new york city", "nyc", "manhattan", "brooklyn", "bronx", "the bronx",
    "queens", "staten island", "riverdale", "flushing", "jamaica", "forest hills",
    "long island city", "astoria",
})
_NEW_ENGLAND = frozenset({"MA", "ME", "NH", "VT", "RI"})
_MOUNTAIN = frozenset({"OR", "CO", "NM", "UT", "AZ"})
_OWN_COHORT = frozenset({"TX", "TN", "MN", "MD", "CT"})
# Eastern and Central time zone states with no cohort of their own. New York
# outside the five boroughs is handled separately.
_EAST = frozenset({
    "NJ", "PA", "DE", "VA", "WV", "NC", "SC", "GA", "FL", "OH", "MI", "IN", "KY",
    "AL", "MS", "LA", "AR", "MO", "IA", "IL", "WI", "OK", "KS", "NE", "SD", "ND",
})


@dataclass(frozen=True)
class CohortRule:
    cohort_name: str
    reason: str


_STATE_SUFFIXES = (" california", " ca", " new york", " ny")


def _norm_city(city: str | None) -> str:
    """Lowercase, no periods or commas, single spaces, trailing state dropped."""
    c = " ".join((city or "").lower().replace(".", "").replace(",", " ").split())
    for suffix in _STATE_SUFFIXES:
        if c.endswith(suffix) and len(c) > len(suffix):
            return c.removesuffix(suffix).strip()
    return c


def cohort_rule(city: str | None, state: str | None) -> CohortRule | None:
    """The cohort the PRD rules put this school in, or None when no rule applies."""
    st = (state or "").strip().upper()
    c = _norm_city(city)
    if st == "WA":
        return CohortRule("SAIS", "Washington → Seattle")
    if st == "CA":
        if c in _SOCAL_CITIES:
            return CohortRule("LAISCC", "Southern California city → Los Angeles")
        if not c:
            return CohortRule("BAISCC", "California, city unknown → Bay Area (check)")
        # The SoCal list is a starting set, so an unlisted city may still be LA.
        return CohortRule("BAISCC", "California city not on the LA list → Bay Area (check)")
    if st in _MOUNTAIN:
        return CohortRule("MOUNT", f"{st} → Mountain")
    if st in _OWN_COHORT:
        return CohortRule(st, f"{st} has its own cohort")
    if st == "DC":
        return CohortRule("MD", "Washington, DC → Maryland")
    if st in _NEW_ENGLAND:
        return CohortRule("BOS", f"{st} → Boston")
    if st == "NY":
        if c in _NYC_CITIES:
            return CohortRule("NYC", "One of the five boroughs → New York City")
        return CohortRule("EAST", "New York State outside NYC → East Coast")
    if st in _EAST:
        return CohortRule("EAST", f"{st} (Eastern or Central time) → East Coast")
    return None
