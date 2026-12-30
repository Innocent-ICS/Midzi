"""End-of-year projection algebra for already permitted date evidence.

This module never reads records, interprets free text, infers hidden facts or
mutates an accepted record. UNKNOWN is not equivalent to ongoing.
"""
from dataclasses import dataclass
from enum import Enum


class TemporalState(str, Enum):
    INCLUDED = "included"
    EXCLUDED = "excluded"
    UNCERTAIN = "uncertain"

    def visible(self, show_uncertain: bool) -> bool:
        return self == self.INCLUDED or (show_uncertain and self == self.UNCERTAIN)


@dataclass(frozen=True)
class DateEvidence:
    precision: str = "unknown"
    start: int | None = None
    end: int | None = None

    @classmethod
    def year(cls, year: int | None):
        return cls("year", year) if year is not None else cls()


INCLUDED = TemporalState.INCLUDED
EXCLUDED = TemporalState.EXCLUDED
UNCERTAIN = TemporalState.UNCERTAIN


def _valid_year(value):
    return type(value) is int and 1 <= value <= 9999


def occurred(year: int, evidence: DateEvidence) -> TemporalState:
    """Has the occurrence taken effect by December 31 of the chosen year?

    'day' accepts only the permitted year of the day; callers never need to
    pass the exact date into the shared graph. Approximate dates without
    explicit bounds are uncertain at every cutoff.
    """
    if not _valid_year(year):
        raise ValueError("Choose a valid historical year.")
    low = evidence.start
    if evidence.precision in ("year", "day") and _valid_year(low):
        return INCLUDED if low <= year else EXCLUDED
    if evidence.precision == "range" and _valid_year(low) and _valid_year(evidence.end) and low <= evidence.end:
        if evidence.end <= year:
            return INCLUDED
        if low > year:
            return EXCLUDED
    return UNCERTAIN


def combine(*states: TemporalState) -> TemporalState:
    """Conjunction: an excluded dependency prevents the derived result."""
    if EXCLUDED in states:
        return EXCLUDED
    return UNCERTAIN if UNCERTAIN in states else INCLUDED


def interval_at(year: int, start: DateEvidence, end: DateEvidence, end_state: str) -> TemporalState:
    """A known start is inclusive; a known end is exclusive at year cutoff.

    A missing end is certain only for an explicitly ongoing interval. A
    recorded end takes precedence over an inconsistent open-end designation.
    """
    started = occurred(year, start)
    ended = occurred(year, end)
    if ended == INCLUDED:
        active_end = EXCLUDED
    elif ended == EXCLUDED:
        active_end = INCLUDED
    elif end_state == "ongoing" and end == DateEvidence():
        active_end = INCLUDED
    else:
        active_end = UNCERTAIN
    return combine(started, active_end)


@dataclass(frozen=True)
class PersonAtYear:
    presence: TemporalState
    death: TemporalState


def person_at(year: int, birth: DateEvidence, death: DateEvidence) -> PersonAtYear:
    """Death never excludes the identity or its parentage from history."""
    return PersonAtYear(occurred(year, birth), occurred(year, death))
