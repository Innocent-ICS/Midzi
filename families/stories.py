"""MID-202: attributable stories, proposed privately and reviewed explicitly."""
from datetime import date
import uuid

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Exists,F,OuterRef,Q,Subquery
from django.http import Http404
from django.shortcuts import get_object_or_404,redirect,render
from django.urls import reverse
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET,require_http_methods,require_POST

from .access import membership_for
from .forms import PlainLabels
from .models import FamilyStory,StoryRevision,StoryParticipant,StoryPlace,StoryDecision,Person,ErasureReceipt
from .navigation import safe_profiles,public_person

PRECISIONS=(("year","Year"),("approximate","Approximate year"),("range","Between years"),("unknown","Unknown"))


class StoryForm(PlainLabels,forms.Form):
    operation=forms.UUIDField(widget=forms.HiddenInput,initial=uuid.uuid4)
    participants=forms.MultipleChoiceField(label="People in this story",widget=forms.SelectMultiple(attrs={"size":6}),help_text="Choose everyone this account is about. Use the reference to distinguish namesakes.")
    title=forms.CharField(max_length=150,label="Private title")
    narrative=forms.CharField(max_length=8000,label="Original account",widget=forms.Textarea(attrs={"rows":6}))
    narrator=forms.CharField(max_length=200,required=False,label="Narrator / original attribution")
    source=forms.CharField(max_length=500,required=False,label="Private source / citation")
    language=forms.CharField(max_length=80,required=False,label="Language (optional)")
    wording=forms.CharField(max_length=300,label="Original event date wording")
    precision=forms.ChoiceField(choices=PRECISIONS,label="Event date precision")
    start_year=forms.IntegerField(min_value=1,max_value=date.today().year,required=False,label="Year / earliest year")
    end_year=forms.IntegerField(min_value=1,max_value=date.today().year,required=False,label="Latest year")
    recorded_year=forms.IntegerField(min_value=1,max_value=date.today().year,required=False,label="Year this story was recorded",initial=date.today().year)
    places=forms.CharField(max_length=2000,required=False,label="Original places (one per line)",widget=forms.Textarea(attrs={"rows":3}),help_text="Keep the place names as told. Private and not inferred residences.")

    def __init__(self,*args,member,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields["participants"].choices=[
            (str(p["id"]),p["name"]+" · "+p["reference"])
            for p in map(public_person,safe_profiles(member).order_by("name","person_id"))
        ]

    def clean(self):
        data=super().clean()
        a,b,precision=data.get("start_year"),data.get("end_year"),data.get("precision")
        if precision in ("year","approximate") and (not a or b):self.add_error("start_year","Enter one year only.")
        if precision=="range" and (not a or not b or b<a):self.add_error("end_year","Enter earliest and latest years in order.")
        if precision=="unknown" and (a or b):self.add_error("precision","An unknown event date has no numeric years.")
        people=data.get("participants",[])
        if len(people)>20 or len(set(people))!=len(people):self.add_error("participants","Choose up to 20 distinct people.")
        places=[p.strip() for p in data.get("places","").splitlines() if p.strip()]
        if len(places)>10 or any(len(p)>200 for p in places):self.add_error("places","Enter up to ten place names, maximum 200 characters each.")
        data["places"]=places
        return data


class StoryReviewForm(PlainLabels,forms.Form):
    title=forms.CharField(max_length=150,label="Family-visible title")
    excerpt=forms.CharField(max_length=2000,label="Family-visible excerpt",widget=forms.Textarea(attrs={"rows":4}))
    attribution=forms.CharField(max_length=200,required=False,label="Reviewed public attribution (optional)")
    places=forms.CharField(max_length=300,required=False,label="Reviewed broad places (optional)",help_text="Do not include private addresses or precise locations.")
    reason=forms.CharField(max_length=500,label="Reason for approval")


def date_label(precision,start,end):
    if precision=="unknown":return "Date unknown"
    if precision=="approximate":return f"Around {start}"
    if precision=="range":return f"Between {start} and {end}"
    return str(start)


def current_revision(story):
    return story.revisions.get(number=story.revision_number)


def participant_records(revision):
    return revision.participants.select_related("person").order_by("person_id")


def latest_numbers(member,ids):
    # Only active participants from this workspace, no raw profile fields.
    return {str(r["person_id"]): (r["number"],r["person__lifecycle_version"])
            for r in safe_profiles(member).filter(person_id__in=ids).values("person_id","number","person__lifecycle_version")}


def store_revision(story,member,data):
    """Caller holds the workspace lock. The snapshot and all links save together."""
    numbers=latest_numbers(member,data["participants"])
    if set(numbers)!=set(data["participants"]):raise Http404
    rev=StoryRevision.objects.create(story=story,number=story.revision_number,author=member.account,
        **{key:data[key] for key in ("title","narrative","narrator","source","language","wording","precision","start_year","end_year","recorded_year")})
    StoryParticipant.objects.bulk_create([StoryParticipant(revision=rev,person_id=pid,base_revision=number,base_lifecycle=lifecycle) for pid,(number,lifecycle) in numbers.items()])
    StoryPlace.objects.bulk_create([StoryPlace(revision=rev,position=i,wording=place) for i,place in enumerate(data["places"],1)])
    return rev


def fresh(member,revision):
    expected={str(p["person_id"]):(p["base_revision"],p["base_lifecycle"]) for p in revision.participants.values("person_id","base_revision","base_lifecycle")}
    return bool(expected) and latest_numbers(member,list(expected))==expected


def public_decisions(member):
    """Only current approved decisions, and only if all linked people are active."""
    participants=StoryParticipant.objects.filter(revision_id=OuterRef("revision_id"))
    inaccessible=participants.filter(Q(person__archived_at__isnull=False)|~Q(person__workspace_id=member.workspace_id))
    return StoryDecision.objects.filter(story__workspace=member.workspace,story__status="approved",action="approve",
        version=F("story__version"),revision__story=F("story"),revision__number=F("story__revision_number")).filter(Exists(participants),~Exists(inaccessible))


def projection(row,member):
    precision=row["revision__precision"]
    from .temporal import DateEvidence
    return {"date_evidence":DateEvidence(precision,row["revision__start_year"],row["revision__end_year"]),"id":row["story_id"],"url":reverse("story",args=[member.workspace_id,row["story_id"]]),"title":row["title"],
        "excerpt":row["excerpt"],"attribution":row["attribution"],"places":row["places"],
        "date":date_label(precision,row["revision__start_year"],row["revision__end_year"]),"recorded_year":row["revision__recorded_year"],
        "sort":row["revision__start_year"] or 99999,"uncertain":precision!="year"}


PUBLIC_FIELDS=("story_id","title","excerpt","attribution","places","revision__precision","revision__start_year","revision__end_year","revision__recorded_year")


def stories_for(member,person_id):
    rows=public_decisions(member).filter(revision__participants__person_id=person_id).values(*PUBLIC_FIELDS)
    return sorted([projection(row,member) for row in rows],key=lambda r:(r["sort"],str(r["id"])))


def scoped_story(member,story_id):
    row=FamilyStory.objects.filter(workspace=member.workspace,pk=story_id)
    if not member.is_steward:
        row=row.filter(Q(author=member.account,origin_author="")|Q(pk__in=public_decisions(member).values("story_id")))
    return get_object_or_404(row)


def story_context(member,story,**kwargs):
    public=public_decisions(member).filter(story=story).values(*PUBLIC_FIELDS).first()
    c={"workspace":member.workspace,"member":member,"story_id":story.pk,"status":story.get_status_display(),
        "version":story.version,"mine":story.author_id==member.account_id and not story.origin_author,
        "can_revise":story.status in ("returned","stale"),"can_withdraw":story.status in ("pending","returned","stale"),
        "published":projection(public,member) if public else None}
    if public:
        ids=StoryParticipant.objects.filter(revision__story=story,revision__number=story.revision_number).values("person_id")
        c["published_people"]=list(map(public_person,safe_profiles(member).filter(person_id__in=ids).order_by("name","person_id")))
    if member.is_steward:
        revision=current_revision(story)
        ids=revision.participants.values("person_id")
        names={str(r["id"]):r["name"] for r in map(public_person,safe_profiles(member).filter(person_id__in=ids))}
        c.update(private=revision,reviewed_date=date_label(revision.precision,revision.start_year,revision.end_year),private_people=[names.get(str(p.person_id),"Archived / unavailable person") for p in participant_records(revision)],
            private_places=revision.places.order_by("position"),history=story.revisions.select_related("author").prefetch_related("places","participants").order_by("number"),decisions=story.decisions.select_related("actor").order_by("version"),
            is_pending=story.status=="pending",form=StoryReviewForm())
    elif c["mine"] and story.status in ("returned","stale","declined"):
        c["response"]=story.decisions.order_by("-version").values_list("reason",flat=True).first()
    c.update(kwargs)
    return c


@login_required
@require_GET
def stories(request,workspace_id):
    member=membership_for(request,workspace_id)
    public=[projection(row,member) for row in public_decisions(member).values(*PUBLIC_FIELDS)]
    rows=FamilyStory.objects.filter(workspace=member.workspace)
    if not member.is_steward:rows=rows.filter(author=member.account,origin_author="")
    if member.is_steward:
        receipts=rows.annotate(title=Subquery(StoryRevision.objects.filter(story_id=OuterRef("pk"),number=OuterRef("revision_number")).values("title")[:1])).values("pk","status","created_at","title").order_by("-created_at")
    else:
        receipts=rows.values("pk","status","created_at").order_by("-created_at")
    return render(request,"stories.html",{"workspace":member.workspace,"member":member,"published":public,"receipts":receipts})


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def new_story(request,workspace_id):
    member=membership_for(request,workspace_id,lock=request.method=="POST")
    anchor=request.GET.get("person")
    initial={"participants":[anchor]} if anchor else {}
    form=StoryForm(request.POST if request.method=="POST" else None,member=member,initial=initial)
    if request.method=="POST" and form.is_valid():
        operation=form.cleaned_data["operation"]
        if ErasureReceipt.objects.filter(workspace=member.workspace,kind="story",target_record_id=operation).exists():
            form.add_error(None,"This submission was erased. Start a new story if appropriate.")
            return render(request,"story_form.html",{"workspace":member.workspace,"form":form},status=409)
        prior=FamilyStory.objects.filter(pk=operation).first()
        if prior:
            if prior.workspace_id!=member.workspace_id or prior.author_id!=request.user.pk:raise Http404
            return redirect("story",workspace_id,prior.pk)
        story=FamilyStory.objects.create(pk=operation,workspace=member.workspace,author=request.user)
        store_revision(story,member,form.cleaned_data)
        return redirect("story",workspace_id,story.pk)
    return render(request,"story_form.html",{"workspace":member.workspace,"form":form},status=400 if request.method=="POST" else 200)


@login_required
@require_GET
def story(request,workspace_id,story_id):
    member=membership_for(request,workspace_id)
    item=scoped_story(member,story_id)
    from .navigation import return_context
    return render(request,"story.html",story_context(member,item,**return_context(member,request.GET)))


def transition(story,member,action,status,reason="",**public):
    story.version+=1
    story.status=status
    story.save(update_fields=["version","status","revision_number"])
    StoryDecision.objects.create(story=story,revision=current_revision(story),version=story.version,actor=member.account,
                                 action=action,reason=reason,**public)


@sensitive_post_parameters()
@login_required
@require_POST
@transaction.atomic
def review(request,workspace_id,story_id):
    member=membership_for(request,workspace_id,steward=True,lock=True)
    item=get_object_or_404(FamilyStory,workspace=member.workspace,pk=story_id)
    action=request.POST.get("action")
    if action=="approve" and item.status=="approved":return redirect("story",workspace_id,item.pk)
    if item.status!="pending" or str(item.version)!=request.POST.get("version"):
        return render(request,"story.html",story_context(member,item,error="Review is stale. Refresh and decide again."),status=409)
    if action in ("return","decline"):
        reason=request.POST.get("reason","").strip()
        if not reason or len(reason)>500:
            return render(request,"story.html",story_context(member,item,error="Provide a short safe reason for the contributor."),status=400)
        transition(item,member,action,"returned" if action=="return" else "declined",reason)
        return redirect("story",workspace_id,item.pk)
    if action!="approve":
        return render(request,"story.html",story_context(member,item,error="Choose a review decision."),status=400)
    if not fresh(member,current_revision(item)):
        transition(item,member,"stale","stale","A participant profile changed. Review and resubmit.")
        return render(request,"story.html",story_context(member,item,error="Participant context changed. No story was published."),status=409)
    form=StoryReviewForm(request.POST)
    if not form.is_valid():
        return render(request,"story.html",story_context(member,item,form=form),status=400)
    data=form.cleaned_data
    transition(item,member,"approve","approved",data.pop("reason"),**data)
    return redirect("story",workspace_id,item.pk)


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def revise(request,workspace_id,story_id):
    member=membership_for(request,workspace_id,lock=request.method=="POST")
    item=get_object_or_404(FamilyStory,workspace=member.workspace,pk=story_id,author=request.user,origin_author="")
    if item.status not in ("returned","stale"):
        return render(request,"story.html",story_context(member,item,error="This story cannot be revised in its current state."),status=409)
    rev=current_revision(item)
    initial={key:getattr(rev,key) for key in ("title","narrative","narrator","source","language","wording","precision","start_year","end_year","recorded_year")}
    initial.update(participants=[str(p.person_id) for p in participant_records(rev) if not p.person.archived_at],places="\n".join(rev.places.order_by("position").values_list("wording",flat=True)))
    form=StoryForm(request.POST if request.method=="POST" else None,member=member,initial=initial)
    if request.method=="POST":
        if str(item.version)!=request.POST.get("version"):return render(request,"story.html",story_context(member,item,error="This story has changed."),status=409)
        if form.is_valid():
            item.revision_number+=1
            store_revision(item,member,form.cleaned_data)
            transition(item,member,"resubmit","pending")
            return redirect("story",workspace_id,item.pk)
    return render(request,"story_form.html",{"workspace":member.workspace,"form":form,"revising":True,"version":item.version},status=400 if request.method=="POST" else 200)


@login_required
@require_POST
@transaction.atomic
def withdraw(request,workspace_id,story_id):
    member=membership_for(request,workspace_id,lock=True)
    item=get_object_or_404(FamilyStory,workspace=member.workspace,pk=story_id,author=request.user,origin_author="")
    if item.status=="withdrawn":return redirect("story",workspace_id,item.pk)
    if item.status not in ("pending","returned","stale") or str(item.version)!=request.POST.get("version"):
        return render(request,"story.html",story_context(member,item,error="The story cannot be withdrawn now."),status=409)
    transition(item,member,"withdraw","withdrawn")
    return redirect("story",workspace_id,item.pk)
