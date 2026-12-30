"""MID-203: normalized private portrait candidates and reviewed media access."""
import hashlib
import io
import uuid
import warnings
from PIL import Image,ImageOps,UnidentifiedImageError
from django import forms
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404,HttpResponse
from django.shortcuts import get_object_or_404,redirect,render
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET,require_http_methods,require_POST
from .access import membership_for
from .forms import PlainLabels
from .models import Person,PortraitAsset,PortraitDecision,ErasureReceipt

MAX_UPLOAD=3*1024*1024
MAX_PIXELS=12_000_000
MAX_OUTPUT=256*1024


def normalize(upload):
    """Decode bounded raster only; re-encode entirely new bytes, no metadata."""
    if upload.size>MAX_UPLOAD:raise forms.ValidationError("Choose a still PNG or JPEG under 3 MiB.")
    raw=upload.read(MAX_UPLOAD+1)
    if len(raw)>MAX_UPLOAD:raise forms.ValidationError("Choose a smaller portrait.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error",Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as im:
                if im.format not in ("JPEG","PNG") or getattr(im,"n_frames",1)!=1 or im.width*im.height>MAX_PIXELS:
                    raise ValueError("Unsupported image")
                if min(im.size)<16:raise ValueError("Too small")
                im.verify()
            with Image.open(io.BytesIO(raw)) as im:
                im.load()
                im=ImageOps.exif_transpose(im)
                size=min(512,*im.size)
                im=ImageOps.fit(im,(size,size),method=Image.Resampling.LANCZOS).convert("RGBA")
                clean=Image.new("RGB",(size,size),"#f8f6f1")
                clean.paste(im,mask=im.getchannel("A"))
                for quality in (85,75,65):
                    output=io.BytesIO();clean.save(output,format="JPEG",quality=quality,optimize=True)
                    content=output.getvalue()
                    if len(content)<=MAX_OUTPUT:return content,size
                raise ValueError("Too large")
    except (OSError,ValueError,SyntaxError,UnidentifiedImageError,Image.DecompressionBombError,Image.DecompressionBombWarning) as exc:
        raise forms.ValidationError("Choose a valid still PNG or JPEG, at least 16px and at most 12 megapixels.") from exc


class PortraitForm(PlainLabels,forms.Form):
    operation=forms.UUIDField(widget=forms.HiddenInput,initial=uuid.uuid4)
    image=forms.FileField(label="Choose portrait",widget=forms.FileInput(attrs={"accept":"image/png,image/jpeg"}),
                          help_text="Still PNG or JPEG, up to 3 MiB. A centered square is prepared without metadata.")
    source=forms.CharField(max_length=500,required=False,label="Private source / attribution")

    def clean_image(self):
        return normalize(self.cleaned_data["image"])


def person_for(member,person_id):
    return get_object_or_404(Person,workspace=member.workspace,pk=person_id,archived_at=None)


def decisions(person):
    return PortraitDecision.objects.filter(person=person).order_by("-version")


def current(person):
    return decisions(person).first()


def version(person):
    row=current(person)
    return row.version if row else 0


def base_context(member,person):
    profile=person.revisions.order_by("-number").first()
    return {"workspace":member.workspace,"member":member,"person":person,"name":profile.name if profile else "Person"}


def scoped_asset(member,person,asset_id):
    rows=PortraitAsset.objects.filter(person=person,pk=asset_id).defer("image")
    if not member.is_steward:rows=rows.filter(author=member.account,origin_author="")
    return get_object_or_404(rows)


def asset_context(member,person,asset,**extra):
    ctx=base_context(member,person)
    ctx.update(asset_id=asset.pk,status=asset.get_status_display(),pending=asset.status=="pending")
    if member.is_steward:
        ctx.update(source=asset.source,author=asset.origin_author or asset.author.username,
                   reason=asset.review_reason,stale=asset.base_lifecycle!=person.lifecycle_version or asset.base_version!=version(person))
    ctx.update(extra);return ctx


def image_response(asset):
    content=bytes(asset.image)
    if len(content)>MAX_OUTPUT or hashlib.sha256(content).hexdigest()!=asset.sha256:raise Http404
    response=HttpResponse(content,content_type="image/jpeg")
    response["X-Content-Type-Options"]="nosniff"
    response["Content-Disposition"]='inline; filename="portrait.jpg"'
    return response


@login_required
@require_GET
def index(request,workspace_id,person_id):
    member=membership_for(request,workspace_id);person=person_for(member,person_id)
    rows=PortraitAsset.objects.filter(person=person)
    if not member.is_steward:rows=rows.filter(author=member.account,origin_author="")
    chosen=current(person)
    return render(request,"portraits.html",{**base_context(member,person),"assets":rows.values("pk","status","created_at").order_by("-created_at"),
        "current_id":chosen.portrait_id if chosen else None,"version":chosen.version if chosen else 0})


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def new(request,workspace_id,person_id):
    member=membership_for(request,workspace_id,lock=request.method=="POST")
    person=person_for(member,person_id)
    form=PortraitForm(request.POST if request.method=="POST" else None,request.FILES if request.method=="POST" else None)
    if request.method=="POST" and form.is_valid():
        data=form.cleaned_data
        if ErasureReceipt.objects.filter(workspace=member.workspace,subject=person,kind="portrait",target_record_id=data["operation"]).exists():
            form.add_error(None,"This submission was erased. Choose a new portrait if appropriate.")
            return render(request,"portrait_form.html",{**base_context(member,person),"form":form},status=409)
        asset=PortraitAsset.objects.filter(pk=data["operation"]).defer("image").first()
        if asset:
            if asset.person_id!=person.pk or asset.author_id!=request.user.pk:raise Http404
        else:
            image,size=data["image"]
            asset=PortraitAsset.objects.create(pk=data["operation"],person=person,author=request.user,
                image=image,sha256=hashlib.sha256(image).hexdigest(),size=size,source=data["source"],
                base_version=version(person),base_lifecycle=person.lifecycle_version)
        return redirect("portrait-detail",workspace_id,person.pk,asset.pk)
    return render(request,"portrait_form.html",{**base_context(member,person),"form":form},status=400 if request.method=="POST" else 200)


@login_required
@require_GET
def detail(request,workspace_id,person_id,asset_id):
    member=membership_for(request,workspace_id);person=person_for(member,person_id)
    asset=scoped_asset(member,person,asset_id)
    return render(request,"portrait_detail.html",asset_context(member,person,asset))


@login_required
@require_GET
def candidate_image(request,workspace_id,person_id,asset_id):
    member=membership_for(request,workspace_id,steward=True);person=person_for(member,person_id)
    asset=get_object_or_404(PortraitAsset,person=person,pk=asset_id)
    return image_response(asset)


@login_required
@require_GET
def approved_image(request,workspace_id,person_id,asset_id):
    member=membership_for(request,workspace_id);person=person_for(member,person_id)
    chosen=current(person)
    if not chosen or chosen.portrait_id!=asset_id:raise Http404
    asset=get_object_or_404(PortraitAsset,person=person,pk=asset_id,status="approved")
    return image_response(asset)


@sensitive_post_parameters()
@login_required
@require_POST
@transaction.atomic
def review(request,workspace_id,person_id,asset_id):
    member=membership_for(request,workspace_id,steward=True,lock=True)
    person=person_for(member,person_id);asset=scoped_asset(member,person,asset_id)
    action=request.POST.get("action");reason=request.POST.get("reason","").strip()
    if action=="approve" and asset.status=="approved":return redirect("portrait-detail",workspace_id,person.pk,asset.pk)
    def conflict(text,status=409):
        return render(request,"portrait_detail.html",asset_context(member,person,asset,error=text),status=status)
    if action not in ("approve","decline") or not reason or len(reason)>500:return conflict("Choose a decision and provide a short reason.",400)
    if asset.status!="pending":return conflict("This proposal has already been decided.")
    if action=="approve" and (asset.base_lifecycle!=person.lifecycle_version or asset.base_version!=version(person)):
        return conflict("The person or their portrait changed. Submit a new candidate to review.")
    if action=="approve":
        # Validate the exact bytes that were reviewed before publishing.
        try:image_response(PortraitAsset.objects.get(pk=asset.pk))
        except Http404:return conflict("The portrait is unavailable. Submit it again.")
        PortraitDecision.objects.create(person=person,portrait=asset,version=version(person)+1,actor=request.user,reason=reason)
    asset.status="approved" if action=="approve" else "declined"
    asset.review_reason=reason;asset.reviewer=request.user;asset.reviewed_at=timezone.now()
    asset.save(update_fields=["status","review_reason","reviewer","reviewed_at"])
    return redirect("portrait-detail",workspace_id,person.pk,asset.pk)


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def remove(request,workspace_id,person_id):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    person=person_for(member,person_id);chosen=current(person)
    if not chosen or not chosen.portrait_id:raise Http404
    ctx={**base_context(member,person),"current_id":chosen.portrait_id,"version":chosen.version}
    if request.method=="POST":
        reason=request.POST.get("reason","").strip()
        if str(chosen.version)!=request.POST.get("version") or not reason or len(reason)>500:
            return render(request,"portrait_remove.html",{**ctx,"error":"Review the current portrait and provide a reason."},status=409)
        PortraitDecision.objects.create(person=person,portrait=None,version=chosen.version+1,actor=request.user,reason=reason)
        return redirect("portraits",workspace_id,person.pk)
    return render(request,"portrait_remove.html",ctx)
