"""AC-501/502: saved family views, distinct policies and exact membership review."""
import uuid
from django.contrib.auth import get_user_model
from django.test import Client,TestCase
from .models import Membership,Workspace,Person,ProfileRevision,Relationship,HeadDesignation

class SelectionTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_user("selection-owner@example.test")
        self.relative_user=get_user_model().objects.create_user("selection-relative@example.test")
        self.w=Workspace.objects.create(name="Fictional selection")
        Membership.objects.create(workspace=self.w,account=self.owner,role="steward")
        Membership.objects.create(workspace=self.w,account=self.relative_user,role="relative")
        self.client.force_login(self.owner);self.relative=Client();self.relative.force_login(self.relative_user)
        self.people={}
        for n in ("Root","Child","Grandchild","Third","Other","Within","Outside","Unknown","Unrecorded","Care","Partner","Partner child","Private"):
            p=Person.objects.create(workspace=self.w,operation=uuid.uuid4());ProfileRevision.objects.create(person=p,author=self.owner,number=1,name=n)
            self.people[n]=p
        self.link("Root","Child");self.link("Child","Grandchild");self.link("Grandchild","Third")
        for n,origin in (("Within","within"),("Outside","outside"),("Unknown","unknown"),("Unrecorded","")):
            self.link("Root",n,basis="adoptive",origin=origin)
        self.link("Root","Care",kind="care")
        self.link("Root","Partner",kind="partnership");self.link("Partner","Partner child")
        self.link("Root","Private",shared=False)
        self.head=HeadDesignation.objects.create(workspace=self.w,person=self.people["Root"],source="Fictional designation",recorded_by=self.owner,operation=uuid.uuid4(),shared=True)
        self.base=self.w.get_absolute_url()
    def link(self,a,b,kind="parentage",basis="birth",origin="",shared=True):
        first,second=self.people[a],self.people[b]
        if kind=="partnership":first,second=sorted([first,second],key=lambda p:p.pk)
        return Relationship.objects.create(workspace=self.w,from_person=first,to_person=second,kind=kind,
            basis=basis if kind=="parentage" else "",parent_role="father" if kind=="parentage" else "",
            adoption_origin=origin,care_kind="informal" if kind=="care" else "",union_kind="marriage" if kind=="partnership" else "",
            period_key="care:informal:?:?:unknown" if kind=="care" else "union:?:?:unknown" if kind=="partnership" else "",
            extended=True,recorded_by=self.owner,shared=shared,role_shared=shared and kind=="parentage",basis_shared=shared and kind=="parentage",source="Fictional record")
    def payload(self,**kw):
        return {"name":"Fictional family","root":str(self.people["Root"].pk),"direction":"descendants","depth":"2","bases":["birth"],
            "role":"","origins":["all"],"source":"Fictional family selection",**kw}
    def preview(self,url=None,**kw):
        response=self.client.post(url or self.base+"selections/new/",self.payload(**kw))
        self.assertEqual(response.status_code,302,response.content[:300]);review=self.client.get(response.url);self.assertEqual(review.status_code,200)
        return response.url,review
    def confirm(self,url):
        response=self.client.post(url,{"action":"confirm"})
        self.assertEqual(response.status_code,302,response.content[:300]);return response.url
    def names(self,response):return {m["person"]["name"] for m in response.context["result"]["members"]}
    def test_ac501_review_root_head_direction_and_manual_members(self):
        from .models import FamilySelection,FamilySelectionRevision
        review_url,r=self.preview(root="",head=str(self.head.pk),includes=[str(self.people["Other"].pk)],excludes=[str(self.people["Child"].pk)],shared="on")
        self.assertEqual(self.names(r),{"Root","Grandchild","Other"})
        self.assertEqual(FamilySelection.objects.count(),0)
        url=self.confirm(review_url)
        self.assertEqual(self.names(self.relative.get(url)),{"Root","Grandchild","Other"})
        self.assertContains(self.relative.get(url),"Explicit inclusion")
        self.assertEqual(FamilySelectionRevision.objects.count(),1)
        graph=self.relative.get(self.base+"tree/",{"selection":FamilySelection.objects.get().pk})
        self.assertEqual({n["name"] for n in graph.context["graph"]["nodes"]},{"Root","Grandchild","Other"})
        self.assertEqual(graph.context["graph"]["edges"],[])
        edit,r=self.preview(url+"edit/",root=str(self.people["Grandchild"].pk),direction="ancestors",depth="2",version=1,shared="on")
        self.assertEqual(self.names(r),{"Root","Child","Grandchild"})
        self.confirm(edit);self.assertEqual(FamilySelectionRevision.objects.count(),2)
        self.assertEqual(Person.objects.filter(workspace=self.w).count(),13)
        self.assertEqual(Relationship.objects.filter(workspace=self.w).count(),11)
    def test_ac502_distinct_private_filters_one_hop_partner_and_shared_projection(self):
        from .models import FamilySelection
        _,r=self.preview(depth="1",bases=["birth","adoptive"],origins=["within"],care="on",partners="on")
        self.assertEqual(self.names(r),{"Root","Child","Within","Care","Partner","Private"})
        self.assertNotIn("Partner child",self.names(r))
        for origin,name in (("outside","Outside"),("unknown","Unknown"),("unrecorded","Unrecorded")):
            _,r=self.preview(depth="1",bases=["adoptive"],origins=[origin])
            self.assertEqual(self.names(r),{"Root",name})
        u,r=self.preview(depth="1",bases=["adoptive"],origins=["within"],shared="on")
        self.assertEqual(self.names(r),{"Root"})
        shared=self.confirm(u)
        self.assertEqual(self.names(self.relative.get(shared)),{"Root"})
        u,r=self.preview(depth="1",bases=["adoptive"],origins=["within"])
        private=self.confirm(u)
        self.assertEqual(self.relative.get(private).status_code,404)
        self.assertEqual(FamilySelection.objects.count(),2)
    def test_stale_preview_and_limits(self):
        from .models import FamilySelection
        url,r=self.preview(shared="on")
        Relationship.objects.filter(workspace=self.w,from_person=self.people["Child"],to_person=self.people["Grandchild"]).update(archived_at=__import__("django.utils.timezone",fromlist=["now"]).now())
        self.assertEqual(self.client.post(url,{"action":"confirm"}).status_code,409)
        self.assertEqual(FamilySelection.objects.count(),0)
        from unittest.mock import patch
        with patch("families.selection_engine.MAX_MEMBERS",1):
            url,r=self.preview(shared="on")
            self.assertTrue(r.context["result"]["limited"])
            self.assertEqual(self.client.post(url,{"action":"confirm"}).status_code,409)
    def test_manual_exclusion_precedence_and_private_revision(self):
        from .models import FamilySelectionRevision
        url,r=self.preview(root="",direction="manual",includes=[str(self.people["Root"].pk),str(self.people["Other"].pk)],excludes=[str(self.people["Root"].pk)],shared="on")
        self.assertEqual(self.names(r),{"Other"});detail=self.confirm(url)
        self.assertEqual(self.confirm(url),detail)
        self.assertEqual(self.names(self.relative.get(detail)),{"Other"})
        self.assertEqual(self.client.post(self.base+"backup/",{"action":"download"}).json()["version"],5)
        edit,r=self.preview(detail+"edit/",root="",direction="manual",includes=[str(self.people["Other"].pk)],version=1)
        self.confirm(edit)
        self.assertEqual(FamilySelectionRevision.objects.count(),2)
        self.assertEqual(self.relative.get(detail).status_code,404)
    def test_scoped_vocabulary_uses_only_selected_links(self):
        import json
        from .models import FamilySelection,VocabularyEdition,TermPublication
        root=self.people["Root"].pk;grand=self.people["Grandchild"].pk
        url,_=self.preview(excludes=[str(self.people["Child"].pk)],shared="on")
        detail=self.confirm(url);selection=FamilySelection.objects.get()
        r=self.relative.get(detail,{"trace":grand})
        self.assertEqual(len(r.context["witness"]),2)
        self.assertContains(r,"excluded from this view")
        draft=self.client.post(self.base+"terms/new/",{"vocabulary":"Fictional scope","label":"Grandchild","meaning":"Recorded descendant","focus":root,
            "bases":["birth"],"branches":json.dumps([[{"go":"child"},{"go":"child"}]]),"action":"save"})
        self.assertEqual(draft.status_code,302)
        submission=self.client.post(draft.url+"publish/",{"version":1,"change_note":"Fictional review"})
        review=self.client.get(submission.url)
        self.assertEqual(self.client.post(submission.url,{"action":"approve","review_digest":review.context["review_digest"]}).status_code,302)
        edition=VocabularyEdition.objects.get()
        full=self.relative.get(self.base+f"people/{grand}/",{"edition":edition.pk,"focus":root})
        self.assertTrue(full.context["term_labels"])
        scoped=self.relative.get(self.base+f"people/{grand}/",{"edition":edition.pk,"focus":root,"selection":selection.pk})
        self.assertEqual(scoped.context["term_labels"],[])
        published=TermPublication.objects.get()
        why=self.relative.get(self.base+f"terms/published/{published.pk}/",{"focus":root,"selection":selection.pk})
        self.assertEqual(why.context["result"]["matches"],[])
    def test_empty_manual_family_can_be_named_before_members_are_added(self):
        url,r=self.preview(root="",direction="manual",shared="on")
        self.assertEqual(self.names(r),set())
        detail=self.confirm(url)
        self.assertEqual(self.names(self.relative.get(detail)),set())
        self.assertEqual(Person.objects.filter(workspace=self.w).count(),13)
