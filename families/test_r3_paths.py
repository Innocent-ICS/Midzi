"""AC-305/306: ordered paths, reverse, filters, bounds and visibility."""
import uuid
from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from .models import Membership, Workspace, Person, ProfileRevision, Relationship

class ConnectionPathTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_user('path-owner@example.test')
        self.reader=get_user_model().objects.create_user('path-relative@example.test')
        self.w=Workspace.objects.create(name='Fictional paths')
        Membership.objects.create(workspace=self.w,account=self.owner,role='steward')
        Membership.objects.create(workspace=self.w,account=self.reader,role='relative')
        self.client.force_login(self.owner);self.relative=Client();self.relative.force_login(self.reader)
        self.people={}
        for name in ('A','B','C','D','E','Island','Hidden bridge'):
            p=Person.objects.create(workspace=self.w,operation=uuid.uuid4())
            ProfileRevision.objects.create(person=p,number=1,author=self.owner,name=name)
            self.people[name]=p
        self.base=self.w.get_absolute_url()
    def link(self,a,b,kind='parentage',**kw):
        return Relationship.objects.create(workspace=self.w,from_person=self.people[a],to_person=self.people[b],
            kind=kind,source='Private fictional evidence',extended=True,recorded_by=self.owner,**{'shared':True,**kw})
    def query(self,a,b,depth=4,types='parentage,marriage,partnership',client=None):
        c=client or self.relative
        r=c.get(self.base+'paths/',{'path_from':self.people[a].pk,'path_to':self.people[b].pk,'path_depth':depth,'path_links':types})
        self.assertEqual(r.status_code,200)
        return r.context['result'],r
    def test_ac305_ordered_alternatives_reverse_and_marriage(self):
        self.link('B','A',basis='birth',basis_shared=True)
        self.link('B','C','partnership',union_kind='marriage')
        self.link('D','C',basis='adoptive',basis_shared=True)
        self.link('E','A');self.link('D','E')
        result,r=self.query('A','D')
        self.assertEqual(result['status'],'found')
        self.assertEqual([len(p['steps']) for p in result['paths']],[2,3])
        self.assertEqual([s['label'] for s in result['paths'][1]['steps']],['Parent','Spouse','Parent'])
        self.assertEqual([s['basis'] for s in result['paths'][1]['steps']],['Birth','','Adoptive'])
        self.assertNotContains(r,'Private fictional evidence')
        reverse,_=self.query('D','A')
        self.assertEqual([s['label'] for s in reverse['paths'][1]['steps']],['Child','Spouse','Child'])
        self.assertEqual([s['id'] for s in reverse['paths'][1]['steps']],list(reversed([s['id'] for s in result['paths'][1]['steps']])))
        filtered,_=self.query('A','D',types='parentage,partnership')
        self.assertEqual(len(filtered['paths']),1)
        self.assertEqual(len(filtered['paths'][0]['steps']),2)
        evidence=result['paths'][1]['steps'][0]['id']
        self.assertContains(self.relative.get(self.base+f'relationships/{evidence}/?path_from={self.people["A"].pk}&path_to={self.people["D"].pk}&path_depth=4&path_links=parentage,marriage,partnership'),'Return to connection paths')
    def test_ac306_limits_same_and_hidden_graph(self):
        self.link('B','A');self.link('B','C','partnership',union_kind='marriage')
        self.link('D','C');self.link('D','B','partnership',union_kind='marriage')
        self.link('C','Hidden bridge',shared=False);self.link('Hidden bridge','Island',shared=False)
        limited,_=self.query('A','D',depth=1)
        self.assertEqual(limited['status'],'limited')
        found,_=self.query('A','D',depth=3)
        self.assertEqual(found['status'],'found')
        for path in found['paths']:
            ids=[str(p['id']) for p in path['people']]
            self.assertEqual(len(ids),len(set(ids)))
        self.assertEqual(self.query('A','A')[0]['status'],'same')
        result,r=self.query('A','Island',depth=8)
        self.assertEqual(result['status'],'no_path')
        self.assertNotIn('Hidden bridge',str(result))
        self.assertNotContains(r,'Private fictional evidence')
        self.assertEqual(self.query('A','Island',depth=8,client=self.client)[0]['status'],'found')
    def test_former_and_care_visibility(self):
        self.link('A','B','partnership',union_kind='marriage',end_state='ended',period_shared=True)
        self.link('B','C','care',care_kind='informal')
        self.assertEqual(self.query('A','C')[0]['status'],'no_path')
        result,_=self.query('A','C',types='marriage,former,care')
        self.assertEqual([s['label'] for s in result['paths'][0]['steps']],['Former spouse','Person cared for'])
        reverse,_=self.query('C','A',types='marriage,former,care')
        self.assertEqual([s['label'] for s in reverse['paths'][0]['steps']],['Carer','Former spouse'])
        self.assertEqual(self.query('A','C',types='marriage,care')[0]['status'],'no_path')
    def test_resource_cap_and_foreign_or_archived_endpoints(self):
        from unittest.mock import patch
        self.link('B','A');self.link('D','B');self.link('E','A');self.link('D','E')
        with patch('families.paths.MAX_PATHS',1):
            result,_=self.query('A','D')
            self.assertEqual(result['status'],'found')
            self.assertEqual(len(result['paths']),1)
            self.assertTrue(result['limited'])
        with patch('families.paths.MAX_EDGE_READ',1):
            result,_=self.query('A','D')
            self.assertEqual(result['status'],'limited')
        foreign=Workspace.objects.create(name='Other fictional family')
        stranger=Person.objects.create(workspace=foreign,operation=uuid.uuid4())
        ProfileRevision.objects.create(person=stranger,number=1,author=self.owner,name='Foreign private person')
        for ident in (stranger.pk,uuid.uuid4()):
            resp=self.relative.get(self.base+'paths/',{'path_from':self.people['A'].pk,'path_to':ident})
            self.assertEqual(resp.context['result']['status'],'unavailable')
            self.assertNotContains(resp,'Foreign private person')
        from django.utils import timezone
        self.people['B'].archived_at=timezone.now();self.people['B'].save()
        result,_=self.query('A','D');self.assertEqual(len(result['paths']),1)
        self.assertNotIn("'name': 'B'",str(result))
        self.assertEqual(Relationship.objects.count(),4)

    def test_private_period_does_not_exclude_visible_union(self):
        self.link('A','B','partnership',union_kind='marriage',end_state='ended',period_shared=False)
        result,_=self.query('A','B')
        self.assertEqual(result['paths'][0]['steps'][0]['label'],'Spouse')
        self.assertEqual(result['paths'][0]['steps'][0]['period'],'')
        self.assertEqual(self.query('A','B',client=self.client)[0]['status'],'no_path')
