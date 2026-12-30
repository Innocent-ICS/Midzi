"""AC-307: immediate and extended lists share one permitted graph."""
import uuid
from django.contrib.auth import get_user_model
from django.test import TestCase,Client
from .models import Membership,Workspace,Person,ProfileRevision,Relationship

class FamilyListTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_user('lists-owner@example.test')
        self.reader=get_user_model().objects.create_user('lists-relative@example.test')
        self.w=Workspace.objects.create(name='Fictional family lists')
        Membership.objects.create(workspace=self.w,account=self.owner,role='steward')
        Membership.objects.create(workspace=self.w,account=self.reader,role='relative')
        self.client.force_login(self.owner);self.relative=Client();self.relative.force_login(self.reader)
        self.people={}
        for name in ('Focus','Parent','Child','Partner','Sibling','Grandparent','Aunt','Cousin','In-law','Island','Care only','Recognized only','Hidden branch'):
            self.person(name)
        self.base=self.w.get_absolute_url()
    def person(self,name):
        p=Person.objects.create(workspace=self.w,operation=uuid.uuid4())
        ProfileRevision.objects.create(person=p,number=1,author=self.owner,name=name)
        self.people[name]=p;return p
    def edge(self,a,b,kind='parentage',**kw):
        return Relationship.objects.create(workspace=self.w,from_person=self.people[a],to_person=self.people[b],
            kind=kind,extended=True,recorded_by=self.owner,source='Private fictional source',**{'shared':True,**kw})
    def fixture(self):
        self.edge('Parent','Focus');self.edge('Focus','Child');self.edge('Parent','Sibling')
        self.edge('Grandparent','Parent');self.edge('Grandparent','Aunt');self.edge('Aunt','Cousin')
        self.edge('Focus','Partner','partnership',union_kind='marriage')
        self.edge('In-law','Partner')
        self.edge('Care only','Focus','care',care_kind='informal')
        self.edge('Focus','Recognized only','recognized',recognized_label='Private term')
        self.edge('Cousin','Hidden branch',shared=False)
    def request(self,scope='immediate',types='parentage,marriage,partnership',page=1,client=None,**kw):
        c=client or self.relative
        r=c.get(self.base+'family-list/',{'family_focus':self.people['Focus'].pk,'family_scope':scope,'family_links':types,'family_page':page,**kw})
        self.assertEqual(r.status_code,200)
        return r
    def names(self,r):return {p['name'] for p in r.context['records']}
    def test_ac307_disjoint_complete_and_marriage_toggle(self):
        self.fixture()
        a=self.request();b=self.request('extended')
        self.assertEqual(self.names(a),{'Parent','Child','Partner','Sibling'})
        self.assertEqual(self.names(b),{'Grandparent','Aunt','Cousin','In-law'})
        self.assertFalse(self.names(a)&self.names(b))
        sibling=next(p for p in a.context['records'] if p['name']=='Sibling')
        self.assertEqual([p['name'] for p in sibling['shared_parents']],['Parent'])
        inlaw=next(p for p in b.context['records'] if p['name']=='In-law')
        self.assertTrue(inlaw['via_marriage']);self.assertEqual(inlaw['distance'],2)
        self.assertNotContains(b,'Private fictional source')
        self.assertEqual(self.names(self.request('extended',types='parentage,partnership')),{'Grandparent','Aunt','Cousin'})
        self.assertEqual(self.names(self.request(types='parentage,care,recognized')),{'Parent','Child','Sibling','Care only','Recognized only'})
    def test_pagination_dedup_and_filters_preserved(self):
        self.fixture()
        for i in range(35):
            name=f'Descendant {i:02d}';self.person(name);self.edge('Child',name)
        p1=self.request('extended',types='parentage',page=1);p2=self.request('extended',types='parentage',page=2)
        self.assertEqual(p1.context['page'].paginator.count,38)
        self.assertEqual(len(self.names(p1)),30);self.assertEqual(len(self.names(p2)),8)
        self.assertFalse(self.names(p1)&self.names(p2))
        self.assertContains(p1,'family_links=parentage')
    def test_bounds_are_explicit_and_no_misclassification(self):
        from unittest.mock import patch
        self.fixture()
        with patch('families.family_lists.MAX_IMMEDIATE_EDGES',1):
            r=self.request('extended')
            self.assertTrue(r.context['coverage']['limited'])
            self.assertEqual(self.names(r),set())
        with patch('families.family_lists.DEFAULT_BUDGET',4):
            r=self.request('extended')
            self.assertTrue(r.context['coverage']['limited'])
            self.assertContains(r,'Incomplete')
        self.assertEqual(Relationship.objects.filter(workspace=self.w).count(),11)
    def test_long_route_witness_and_return_from_path(self):
        previous='Focus'
        for i in range(12):
            name=f'Long chain {i:02d}';self.person(name);self.edge(previous,name);previous=name
        r=self.request('extended',types='parentage')
        last=next(p for p in r.context['records'] if p['name']==previous)
        self.assertEqual(last['distance'],12)
        proof=self.relative.get(self.base+'family-list/'+last['witness_url'])
        self.assertEqual(proof.context['trace']['length'],12)
        self.assertEqual(len(proof.context['trace']['steps']),12)
        self.assertEqual(proof.context['trace']['steps'][0]['from_person']['name'],'Focus')
        self.assertEqual(proof.context['trace']['steps'][-1]['to_person']['name'],previous)
        nearer=next(p for p in r.context['records'] if p['name']=='Long chain 01')
        path=self.relative.get(nearer['path_url'])
        self.assertContains(path,'Return to family list')
        self.assertEqual(path.context['result']['status'],'found')

    def test_archived_hidden_and_private_end_state_excluded_correctly(self):
        from django.utils import timezone
        self.edge('Focus','Partner','partnership',union_kind='marriage',end_state='ended',period_shared=False)
        self.edge('In-law','Partner')
        self.edge('Focus','Hidden branch',shared=False)
        self.edge('Focus','Child')
        self.people['Child'].archived_at=timezone.now();self.people['Child'].save()
        self.assertEqual(self.names(self.request()),{'Partner'})
        self.assertEqual(self.names(self.request('extended')),{'In-law'})
        self.assertEqual(self.names(self.request(client=self.client)),{'Hidden branch'})
        self.assertEqual(self.names(self.request('extended',client=self.client)),set())
