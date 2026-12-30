"""AC-701/702: one date algebra for historical projections."""
from django.test import SimpleTestCase

from .temporal import (
    DateEvidence, TemporalState, occurred, interval_at, person_at, combine,
)

YES = TemporalState.INCLUDED
NO = TemporalState.EXCLUDED
MAYBE = TemporalState.UNCERTAIN


class TemporalPolicyTests(SimpleTestCase):
    def test_end_of_year_includes_birth_and_death_boundaries(self):
        birth = DateEvidence.year(1980)
        death = DateEvidence.year(2001)
        self.assertEqual(person_at(1979, birth, death).presence, NO)
        self.assertEqual(person_at(1989, birth, death).presence, YES)
        self.assertEqual(person_at(1990, birth, death).death, NO)
        self.assertEqual(person_at(2001, birth, death).presence, YES)
        self.assertEqual(person_at(2001, birth, death).death, YES)

    def test_care_ends_and_adoption_begins_at_same_boundary(self):
        for year, care, adoption in ((1979,NO,NO),(1989,YES,NO),(1990,NO,YES),(2001,NO,YES)):
            with self.subTest(year=year):
                self.assertEqual(interval_at(year, DateEvidence.year(1980),
                                              DateEvidence.year(1990), "ended"), care)
                self.assertEqual(occurred(year, DateEvidence.year(1990)), adoption)

    def test_bounded_range_has_three_distinct_states(self):
        event = DateEvidence("range", 1988, 1992)
        self.assertEqual(occurred(1987, event),NO)
        self.assertEqual(occurred(1988, event),MAYBE)
        self.assertEqual(occurred(1991, event),MAYBE)
        self.assertEqual(occurred(1992, event),YES)

    def test_approximate_and_unknown_never_invent_tolerance(self):
        for year in (1,1979,1980,1981,9999):
            for evidence in (DateEvidence("approximate",1980),DateEvidence()):
                self.assertEqual(occurred(year,evidence),MAYBE)

    def test_uncertain_interval_and_open_end(self):
        start=DateEvidence("range",1985,1995)
        self.assertEqual(interval_at(1980,start,DateEvidence(),"ongoing"),NO)
        self.assertEqual(interval_at(1990,start,DateEvidence(),"ongoing"),MAYBE)
        self.assertEqual(interval_at(1995,start,DateEvidence(),"ongoing"),YES)
        self.assertEqual(interval_at(1995,start,DateEvidence(),"unknown"),MAYBE)
        self.assertEqual(interval_at(1995,start,DateEvidence(),"ended"),MAYBE)
        self.assertEqual(interval_at(1995,start,DateEvidence.year(1995),"ended"),NO)

    def test_uncertainty_propagates_through_dependencies(self):
        self.assertEqual(combine(YES,YES),YES)
        self.assertEqual(combine(YES,MAYBE,YES),MAYBE)
        self.assertEqual(combine(MAYBE,NO),NO)
        self.assertTrue(MAYBE.visible(True))
        self.assertFalse(MAYBE.visible(False))
        self.assertFalse(NO.visible(True))
        self.assertTrue(YES.visible(False))

    def test_missing_birth_and_death_are_not_inferred(self):
        p=person_at(1990,DateEvidence(),DateEvidence())
        self.assertEqual(p.presence,MAYBE)
        self.assertEqual(p.death,MAYBE)
        self.assertEqual(person_at(1990,DateEvidence.year(1980),DateEvidence()).presence,YES)

    def test_malformed_ranges_fail_closed(self):
        for evidence in (DateEvidence("range",1992,1988),DateEvidence("year",None),
                         DateEvidence("day",0),DateEvidence("unrecognized",1980)):
            self.assertEqual(occurred(1990,evidence),MAYBE)
