"""AC-703: event time and reviewed evidence, not database timestamps."""
import uuid
from datetime import datetime,timezone
from django.test import TestCase
from . import test_r3_relationships as r3
from .models import ProfileRevision,LifeEvent,LifeClaim,LifeDecision,Membership,Relationship

class ComparisonTests(TestCase):
    setUp=r3.R3RelationshipTests.setUp

    def account(self,person,kind,years,shared=True):
        event=LifeEvent.objects.create(person=person,kind=kind)
        for i,year in enumerate(years,1):
            c=LifeClaim.objects.create(event=event,precision="year",start_year=year,
                wording=str(year),source="Private fictional account",author=self.owner)
            d=LifeDecision.objects.create(event=event,preferred=c,version=i,shared=shared,
                reason="Fictional correction",actor=self.owner,operation=uuid.uuid4())
            LifeClaim.objects.filter(pk=c.pk).update(created_at=datetime(2023+i,1,1,tzinfo=timezone.utc))
            LifeDecision.objects.filter(pk=d.pk).update(created_at=datetime(2023+i,1,1,tzinfo=timezone.utc))
            LifeEvent.objects.filter(pk=event.pk).update(version=i)
        return event

    def test_current_reviewed_occurrence_only_once(self):
        from .history_comparison import compare
        a,b,*_=self.people
        ProfileRevision.objects.filter(person__workspace=self.w).update(status="deceased",birth_year=1940,death_year=2000)
        event=self.account(a,"move",[1972,1970])
        hidden=self.account(b,"move",[1970],False)
        member=Membership.objects.get(workspace=self.w,account=self.reader)
        r=compare(member,1969,1970)
        self.assertEqual([x["id"] for x in r["definite"] if x["kind"]=="life"],[event.pk])
        self.assertNotIn(hidden.pk,[x["id"] for x in r["definite"]+r["uncertain"]])
        self.assertEqual(event.decisions.count(),2)
        self.assertFalse(any(x["id"]==event.pk for x in compare(member,2023,2025)["definite"]))

    def test_definite_care_end_and_uncertain_people_separate(self):
        from .history_comparison import compare
        a,b,*_=self.people
        ProfileRevision.objects.filter(person__in=(a,b)).update(status="deceased",birth_year=1940,death_year=2000)
        edge=Relationship.objects.create(workspace=self.w,from_person=a,to_person=b,kind="care",
            shared=True,period_shared=True,start_year=1960,end_year=1970,end_state="ended")
        member=Membership.objects.get(workspace=self.w,account=self.reader)
        r=compare(member,1969,1970)
        self.assertEqual([(x["id"],x["change"]) for x in r["definite"] if x["kind"]=="relationship"],[(edge.pk,"Ended by later year")])
        self.assertTrue(r["uncertain"])
        self.assertFalse(compare(member,1969,1970,show_uncertain=False)["uncertain"])

    def test_compare_evidence_and_camera_return(self):
        from urllib.parse import parse_qs,urlparse
        a,*_=self.people
        ProfileRevision.objects.filter(person__workspace=self.w).update(status="deceased",birth_year=1940,death_year=2000)
        event=self.account(a,"move",[1972,1970])
        q={"compare_from":1969,"compare_to":1970,"compare_uncertain":"show","focus":a.pk,"z":1.3,"x":22.0,"y":-16.0,"year":1960}
        url=self.base+"compare/"
        r=self.client.get(url,q)
        self.assertEqual(r.status_code,200)
        self.assertContains(r,"Compare family history")
        self.assertEqual([x["id"] for x in r.context["result"]["definite"] if x["kind"]=="life"],[event.pk])
        row=next(x for x in r.context["page"] if x["id"]==event.pk)
        evidence=self.client.get(row["url"])
        self.assertContains(evidence,"1972")
        self.assertContains(evidence,"1970")
        back=evidence.context["return_comparison"]
        params=parse_qs(urlparse(back).query)
        for key,val in q.items():self.assertEqual(params[key],[str(val)])
        self.assertEqual(self.client.get(back).context["dates"]["compare_from"],1969)
        relative=self.relative.get(row["url"])
        self.assertContains(relative,"1970")
        self.assertNotContains(relative,"1972")
        self.assertNotContains(relative,"Private fictional account")
        self.assertEqual(self.client.get(url,{**q,"compare_from":1970}).status_code,400)
        self.assertEqual(self.client.get(url,{**q,"selection":uuid.uuid4()}).status_code,404)
        self.assertEqual(event.decisions.count(),2)
