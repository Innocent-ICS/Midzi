"""Reviewed historical effective-date evidence, using fictional records."""
import uuid
from django.test import TestCase
from . import test_r3_relationships as r3
from .models import Relationship, RelationshipTimingRevision
from .relationship_timing import permitted_timing


class TimingTests(TestCase):
    setUp = r3.R3RelationshipTests.setUp
    prepare = r3.R3RelationshipTests.prepare
    confirm = r3.R3RelationshipTests.confirm

    def make(self, kind="adoption", **kwargs):
        return self.confirm(self.prepare(*self.people[:2],kind,**kwargs)).url

    def draft(self, url, **options):
        return self.client.post(url+"timing/", {
            "start_precision":"year","start_low":1990,"start_wording":"1990",
            "end_precision":"unknown","end_state":"unknown",
            "source":"Private fictional timing register","shared":"on",**options})

    def test_review_is_atomic_idempotent_and_provenance_preserved(self):
        url=self.make(basis_shared="on")
        link=Relationship.objects.get()
        response=self.draft(url)
        self.assertEqual(response.status_code,302)
        self.assertEqual(RelationshipTimingRevision.objects.count(),0)
        self.assertContains(self.client.get(response.url),"1990")
        self.confirm(response.url)
        self.confirm(response.url)
        timing=RelationshipTimingRevision.objects.get()
        self.assertEqual(timing.relationship,link)
        self.assertEqual(timing.start["low"],1990)
        self.assertEqual(timing.actor,self.owner)
        self.assertEqual(timing.version,1)
        link.refresh_from_db()
        self.assertIsNone(link.start_year)
        self.assertEqual(link.basis,"adoptive")
        self.assertContains(self.relative.get(url),"1990")
        self.assertNotContains(self.relative.get(url),"Private fictional timing register")
        self.assertContains(self.client.get(url),"Private fictional timing register")
        self.assertEqual(self.client.post(self.base+"backup/",{"action":"download"}).json()["version"],6)

    def test_private_current_revision_never_resurrects_older_shared_date(self):
        url=self.make(basis_shared="on")
        self.confirm(self.draft(url).url)
        self.confirm(self.draft(url,start_low=1992,start_wording="1992",shared="").url)
        self.assertEqual(RelationshipTimingRevision.objects.count(),2)
        from .models import Membership
        member=Membership.objects.get(account=self.reader,workspace=self.w)
        self.assertIsNone(permitted_timing(member,Relationship.objects.get()))
        page=self.relative.get(url)
        self.assertNotContains(page,"1990")
        self.assertNotContains(page,"1992")
        self.assertContains(self.client.get(url),"1992")
        self.assertContains(self.client.get(url),"1990")

    def test_relative_cannot_submit_or_confirm_and_stale_review_fails(self):
        url=self.make()
        self.assertEqual(self.relative.get(url+"timing/").status_code,404)
        draft=self.draft(url)
        self.assertEqual(self.relative.post(draft.url,{"action":"confirm"}).status_code,404)
        link=Relationship.objects.get()
        Relationship.objects.filter(pk=link.pk).update(version=link.version+1)
        self.assertEqual(self.client.post(draft.url,{"action":"confirm"}).status_code,409)
        self.assertEqual(RelationshipTimingRevision.objects.count(),0)

    def test_ranges_are_not_guessed_and_impossible_intervals_fail(self):
        url=self.make("union",union_kind="marriage",start_year=1980,end_state="unknown",period_shared="on")
        bad=self.draft(url,start_precision="range",start_low=1995,start_high=1999,
                       start_wording="between 1995 and 1999",end_precision="year",
                       end_low=1992,end_state="ended",end_wording="1992")
        self.assertEqual(bad.status_code,400)
        good=self.draft(url,start_precision="range",start_low=1988,start_high=1992,
                        start_wording="between 1988 and 1992",end_precision="approximate",
                        end_low=2001,end_state="ended",end_wording="around 2001")
        self.assertEqual(good.status_code,302)
        self.confirm(good.url)
        row=RelationshipTimingRevision.objects.get()
        self.assertEqual(row.start["high"],1992)
        self.assertEqual(row.end["precision"],"approximate")
        self.assertContains(self.relative.get(url),"Between 1988 and 1992")
        self.assertContains(self.relative.get(url),"Around 2001")
        self.assertNotContains(self.relative.get(url),"Private fictional timing register")

    def test_exact_day_never_shared(self):
        url=self.make()
        draft=self.draft(url,start_precision="day",start_low="",start_day="1990-05-17",
                         start_wording="17 May 1990")
        self.assertEqual(draft.status_code,302)
        self.confirm(draft.url)
        self.assertContains(self.relative.get(url),"1990")
        self.assertNotContains(self.relative.get(url),"17 May")
        self.assertNotContains(self.relative.get(url),"1990-05-17")
        self.assertContains(self.client.get(url),"17 May 1990")
