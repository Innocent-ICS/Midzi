"""The date of a shared story is its occurrence, not its recording time."""
from django.test import TestCase
from . import test_stories as stories
from .models import ProfileRevision

class StoryTimingTests(TestCase):
    setUp=stories.StoryTests.setUp
    payload=stories.StoryTests.payload
    submit=stories.StoryTests.submit
    approve=stories.StoryTests.approve

    def test_story_occurrence_and_uncertainty_independent_of_recording_year(self):
        ProfileRevision.objects.filter(person__workspace=self.w).update(birth_year=1940,death_year=2025)
        story=self.submit()
        self.assertEqual(self.approve(story).status_code,302)
        uncertain=self.submit(precision="approximate",start_year=1973,wording="around 1973")
        self.assertEqual(self.approve(uncertain,title="Uncertain family gathering").status_code,302)
        url=self.people[0].get_absolute_url()
        early=self.other.get(url,{"year":1969,"uncertain":"hide"})
        self.assertEqual(early.context["timeline"],[])
        definite=self.other.get(url,{"year":1970,"uncertain":"hide"})
        self.assertEqual(len(definite.context["timeline"]),1)
        self.assertContains(definite,"A family move")
        self.assertNotContains(definite,"Uncertain family gathering")
        show=self.other.get(url,{"year":1970,"uncertain":"show"})
        self.assertContains(show,"Occurrence uncertain")
        self.assertNotContains(show,"Private fictional citation")

    def test_comparison_story_is_one_occurrence_even_with_multiple_people(self):
        from .history_comparison import compare
        from .models import Membership
        ProfileRevision.objects.filter(person__workspace=self.w).update(status="deceased",birth_year=1940,death_year=2025)
        story=self.submit()
        self.assertEqual(self.approve(story).status_code,302)
        member=Membership.objects.filter(workspace=self.w,role="relative").first()
        result=compare(member,1969,1970)
        rows=[x for x in result["definite"] if x["kind"]=="story"]
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["title"],"A family move")
