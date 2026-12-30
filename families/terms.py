"""Private vocabulary draft editor; preview cannot publish a family definition."""
import json,uuid
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction,IntegrityError
from django.shortcuts import get_object_or_404,redirect,render
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET,require_http_methods
from .access import membership_for
from .models import TermDraft
from .navigation import safe_profiles,public_person
from .forms import PlainLabels
from .term_engine import evaluate,RuleError,STEPS,ROLES,SEX,BASES
from .term_rules import normalize_rules
from .recognition import options_for
from .term_exceptions import apply_reviewed

class TermForm(PlainLabels,forms.Form):
    vocabulary=forms.CharField(label="Vocabulary name",max_length=100)
    language=forms.CharField(label="Language or local variant (optional)",max_length=80,required=False)
    label=forms.CharField(label="Display word",max_length=80)
    meaning=forms.CharField(label="Meaning of this sense",max_length=300,widget=forms.Textarea(attrs={"rows":2}))
    focus=forms.ChoiceField(label="From the perspective of",choices=())
    bases=forms.MultipleChoiceField(label="Eligible parentage bases",choices=BASES,widget=forms.CheckboxSelectMultiple)
    branches=forms.CharField(max_length=16000,widget=forms.HiddenInput)
    definitions=forms.CharField(max_length=32000,required=False,widget=forms.HiddenInput)
    disabled_branches=forms.CharField(max_length=100,required=False,widget=forms.HiddenInput)
    compare_saved=forms.BooleanField(label="Compare with saved version and its saved focus",required=False)
    compare_sense=forms.ChoiceField(label="Compare another private sense",choices=(),required=False)
    known_positive=forms.ChoiceField(label="Expected match (optional)",choices=(),required=False)
    known_exclusion=forms.ChoiceField(label="Expected exclusion (optional)",choices=(),required=False)
    version=forms.IntegerField(min_value=1,required=False,widget=forms.HiddenInput)
    operation=forms.UUIDField(required=False,widget=forms.HiddenInput)
    def __init__(self,*args,member,draft=None,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields["focus"].choices=[("", "Choose a person"),*((str(p["id"]),f'{p["name"]} · {p["reference"]}') for p in map(public_person,safe_profiles(member).order_by("name","person_id")))]
        self.fields["known_positive"].choices=self.fields["known_exclusion"].choices=self.fields["focus"].choices
        self.draft=draft
        self.senses={str(t.pk):t for t in TermDraft.objects.filter(workspace=member.workspace,author=member.account_id).exclude(pk=draft.pk if draft else None).order_by("-updated_at")[:100]}
        self.fields["compare_sense"].choices=[("","No other sense"),*((key,f"{t.vocabulary} · {t.label} · {t.meaning}") for key,t in self.senses.items())]
    def clean(self):
        d=super().clean()
        sense=self.senses.get(d.get("compare_sense"))
        if sense and (sense.vocabulary!=d.get("vocabulary") or sense.language!=d.get("language")):
            self.add_error("compare_sense","Choose a sense in the same vocabulary and language.")
        if d.get("compare_saved") and not self.draft:self.add_error("compare_saved","Save a private draft first.")
        if d.get("known_positive") and d["known_positive"]==d.get("known_exclusion"):self.add_error("known_exclusion","Choose a different person for the exclusion check.")
        if d.get("branches") and d.get("bases"):
            try:d["branches"],d["bases"],d["definitions"],d["disabled_branches"],_=normalize_rules(json.loads(d["branches"]),d["bases"],json.loads(d["definitions"] or "[]"),json.loads(d["disabled_branches"] or "[]"))
            except (ValueError,TypeError,RecursionError) as e:self.add_error("branches",str(e) if isinstance(e,RuleError) else "Choose valid relationship steps.")
        return d

@login_required
@require_GET
def index(request,workspace_id):
    member=membership_for(request,workspace_id)
    drafts=TermDraft.objects.filter(workspace=member.workspace,author=request.user).order_by("-updated_at")[:100]
    from .models import TermVocabulary,TermPublication
    from .publications import current_edition
    vocabularies=[{"vocabulary":v,"edition":current_edition(v),"editions":v.editions.order_by("-number")[:100]} for v in TermVocabulary.objects.filter(workspace=member.workspace).order_by("name","language")[:100]]
    submissions=TermPublication.objects.filter(workspace=member.workspace,author=request.user,draft__isnull=False).order_by("-created_at")[:100]
    return render(request,"terms.html",{"workspace":member.workspace,"member":member,"drafts":drafts,"vocabularies":vocabularies,"submissions":submissions})

@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def editor(request,workspace_id,draft_id=None):
    member=membership_for(request,workspace_id,lock=request.method=="POST")
    draft=get_object_or_404(TermDraft,workspace=member.workspace,author=request.user,pk=draft_id) if draft_id else None
    # All stored draft state is authored privately. Preview uses supplied typed data only.
    initial={"definitions":"[]","disabled_branches":"[]","bases":["all"],"branches":json.dumps([[{"go":"parent","role":"","sex":"","shared_parents":1}]]),
        "operation":uuid.uuid4(),"focus":request.GET.get("focus","")}
    if draft:
        initial.update({key:getattr(draft,key) for key in ("vocabulary","language","label","meaning","bases","version")})
        initial.update(branches=json.dumps(draft.branches),definitions=json.dumps(draft.definitions),disabled_branches=json.dumps(draft.disabled_branches),focus=str(draft.focus_id),operation=draft.operation)
    form=TermForm(request.POST if request.method=="POST" else None,member=member,draft=draft,initial=initial)
    result=None;status=200;branch_data=json.loads(initial["branches"]);definition_data=json.loads(initial["definitions"]);disabled_data=json.loads(initial["disabled_branches"])
    if request.method=="POST":
        if form.is_valid():
            d=form.cleaned_data;branch_data=d["branches"];definition_data=d["definitions"];disabled_data=d["disabled_branches"]
            action=request.POST.get("action")
            if action=="preview":
                from .term_explanations import explain_preview
                result=explain_preview(member,draft,d,form.senses.get(d["compare_sense"]))
            elif action=="save":
                payload={k:d[k] for k in ("vocabulary","language","label","meaning","bases","branches","definitions","disabled_branches")}
                payload["focus_id"]=d["focus"]
                if draft:
                    if draft.version!=d["version"]:
                        form.add_error(None,"This draft changed. Reopen it before saving.");status=409
                    else:
                        for k,v in payload.items():setattr(draft,k,v)
                        draft.version+=1;draft.save();return redirect("term-edit",workspace_id,draft.pk)
                else:
                    op=d["operation"] or uuid.uuid4()
                    existing=TermDraft.objects.filter(workspace=member.workspace,author=request.user,operation=op).first()
                    if existing:return redirect("term-edit",workspace_id,existing.pk)
                    try:
                        with transaction.atomic():draft=TermDraft.objects.create(workspace=member.workspace,author=request.user,operation=op,**payload)
                    except IntegrityError:
                        form.add_error(None,"This draft could not be saved. Reopen the editor and try again.");status=409
                    else:return redirect("term-edit",workspace_id,draft.pk)
            else:form.add_error(None,"Choose Preview or Save draft.");status=400
        else:
            status=400
            # Render only validated-shaped routes; never reflect arbitrary structures as editor inputs.
            try:branch_data,_,definition_data,disabled_data,_=normalize_rules(json.loads(request.POST.get("branches","")),request.POST.getlist("bases"),json.loads(request.POST.get("definitions") or "[]"),json.loads(request.POST.get("disabled_branches") or "[]"),strict=False)
            except (ValueError,TypeError,RecursionError):pass
    return render(request,"term_editor.html",{"workspace":member.workspace,"form":form,"draft":draft,"result":result,
        "branch_data":branch_data,"definition_data":definition_data,"disabled_data":disabled_data,"recognition_options":options_for(member),"exceptions":draft.exception_requests.order_by("-created_at")[:100] if draft else [],"step_options":STEPS,"role_options":ROLES,"sex_options":SEX},status=status)
