"""AC-303/304: explicit lineage, separate role disclosure and designation."""
import uuid
from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from .models import Membership, Workspace, Person, ProfileRevision, Relationship

class FamilyLinesTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_user('line-owner@example.test')
        self.reader=get_user_model().objects.create_user('line-relative@example.test')
        self.w=Workspace.objects.create(name='Fictional lines')
        Membership.objects.create(workspace=self.w,account=self.owner,role='steward')
        Membership.objects.create(workspace=self.w,account=self.reader,role='relative')
        self.client.force_login(self.owner);self.relative=Client();self.relative.force_login(self.reader)
        self.people=[]
        for name in ('Tariro','Farai','Joram','Rudo','Other father','Unspecified role'):
            p=Person.objects.create(workspace=self.w,operation=uuid.uuid4())
            ProfileRevision.objects.create(person=p,number=1,author=self.owner,name=name)
            self.people.append(p)
        self.base=self.w.get_absolute_url()
    def edge(self,parent,child,role='father',basis='birth',shared=True):
        return Relationship.objects.create(workspace=self.w,from_person=parent,to_person=child,kind='parentage',parent_role=role,basis=basis,shared=shared,source='Private fictional evidence',extended=True,recorded_by=self.owner)
    def share(self,edge,**kw):
        r=self.client.post(self.base+f'lines/{edge.pk}/disclosure/',{'role_shared':'on','basis_shared':'on',**kw})
        self.assertEqual(r.status_code,302)
        self.assertEqual(self.client.post(r.url,{'action':'confirm'}).status_code,302)
    def head(self,p,**kw):
        r=self.client.post(self.base+'heads/new/',{'person':p.pk,'source':'Private head evidence','shared':'on',**kw})
        self.assertEqual(r.status_code,302)
        self.assertEqual(self.client.post(r.url,{'action':'confirm'}).status_code,302)
        return r.url
    def graph(self,client,mode,basis='all'):
        r=client.get(self.base+f'tree/?focus={self.people[0].pk}&depth=4&mode={mode}&basis={basis}')
        self.assertEqual(r.status_code,200)
        return r.context['graph']
    def test_ac303_modes_and_independent_head_markers(self):
        t,f,j,r,*_=self.people
        self.share(self.edge(f,t));self.share(self.edge(j,f))
        self.head(r,start_year=1980,end_year=1990)
        self.head(f,start_year=2000)
        a=self.graph(self.relative,'fathers')
        self.assertEqual({n['name'] for n in a['nodes']},{'Tariro','Farai','Joram'})
        self.assertEqual(len(a['edges']),2)
        b=self.graph(self.relative,'heads')
        self.assertEqual({n['name'] for n in b['nodes'] if 'Family head' in n['roles']},{'Rudo','Farai'})
        self.assertEqual(b['edges'],[])
        c=self.graph(self.relative,'combined')
        both=next(n for n in c['nodes'] if n['name']=='Farai')
        self.assertIn('Father line',both['roles']);self.assertIn('Family head',both['roles'])
        self.assertEqual(len([n for n in c['nodes'] if n['name']=='Farai']),1)
        self.assertNotIn('Private head evidence',str(c))
        self.assertNotIn('Private fictional evidence',str(c))
    def test_ac304_branches_filter_gaps_and_privacy(self):
        t,f,j,r,other,unknown=self.people
        self.share(self.edge(f,t))
        self.share(self.edge(other,t,basis='adoptive'))
        self.edge(j,f) # broad link but role private
        self.share(self.edge(unknown,t,role='unspecified'))
        self.head(r,shared='')
        a=self.graph(self.relative,'fathers')
        self.assertEqual({n['name'] for n in a['nodes']},{'Tariro','Farai','Other father'})
        self.assertEqual({e['label'] for e in a['edges']},{'Father · Birth','Father · Adoptive'})
        self.assertTrue(any(g['name']=='Farai' for g in a['gaps']))
        b=self.graph(self.relative,'fathers','birth')
        self.assertEqual({n['name'] for n in b['nodes']},{'Tariro','Farai'})
        self.assertNotIn('Rudo',str(self.graph(self.relative,'heads')))
        self.assertIn('Joram',str(self.graph(self.client,'fathers')))
    def test_review_is_stale_and_confirm_replay_does_not_duplicate(self):
        t,f,*_=self.people
        e=self.edge(f,t)
        url=self.client.post(self.base+f'lines/{e.pk}/disclosure/',{'role_shared':'on'}).url
        e.version+=1;e.save()
        self.assertEqual(self.client.post(url,{'action':'confirm'}).status_code,409)
        e.version-=1;e.save(update_fields=['version'])
        self.assertEqual(self.relative.get(self.base+'heads/new/').status_code,404)
        url=self.head(f)
        self.assertEqual(self.client.post(url,{'action':'confirm'}).status_code,302)
        from .models import HeadDesignation
        self.assertEqual(HeadDesignation.objects.count(),1)
        self.assertEqual(self.client.post(self.base+'backup/',{'action':'download'}).json()['version'],3)
    def test_basis_visibility_and_role_revocation_are_independent(self):
        t,f,*_=self.people
        e=self.edge(f,t,basis='adoptive')
        self.share(e,basis_shared='')
        a=self.graph(self.relative,'fathers')
        self.assertEqual(len(a['edges']),1)
        self.assertEqual(a['edges'][0]['label'],'Father · Basis not shared or unspecified')
        self.assertEqual(self.graph(self.relative,'fathers','adoptive')['edges'],[])
        self.share(e,role_shared='',basis_shared='on')
        self.assertEqual(self.graph(self.relative,'fathers')['edges'],[])
        self.assertEqual(len(self.graph(self.client,'fathers','adoptive')['edges']),1)

    def test_head_only_backup_gate_and_reviewed_archive(self):
        t,f,*_=self.people
        url=self.head(f)
        from .models import HeadDesignation
        h=HeadDesignation.objects.get()
        detail=self.base+f'heads/{h.pk}/'
        self.assertContains(self.client.get(self.base+'backup/'),'Download private archive')
        self.assertEqual(self.client.post(self.base+'backup/',{'action':'download'}).json()['version'],3)
        self.assertEqual(self.relative.get(detail).status_code,200)
        self.assertNotContains(self.relative.get(detail),'Private head evidence')
        r=self.client.post(detail+'archive/',{'source':'Fictional correction'})
        self.assertEqual(r.status_code,302)
        self.assertEqual(self.client.post(r.url,{'action':'confirm'}).status_code,302)
        self.assertEqual(self.client.post(r.url,{'action':'confirm'}).status_code,302)
        self.assertEqual(self.relative.get(detail).status_code,404)
        self.assertContains(self.client.get(self.base+f'tree/?focus={t.pk}&mode=heads'),'Archived designations')
        self.assertEqual(self.client.post(self.base+'backup/',{'action':'download'}).json()['version'],3)
