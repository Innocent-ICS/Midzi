"""Explicit steward export and private-copy restore. Never persist the upload."""
import uuid
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError,transaction
from django.http import HttpResponse
from django.shortcuts import redirect,render
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods
from .access import membership_for
from .archives import ArchiveError,MAX_BYTES,build_archive,restore,unpack
from .forms import PlainLabels
from .models import Membership,Workspace,ErasureReceipt,Relationship,HeadDesignation


class RestoreForm(PlainLabels,forms.Form):
    operation=forms.UUIDField(widget=forms.HiddenInput,initial=uuid.uuid4)
    file=forms.FileField(label="Private Midzi archive",widget=forms.FileInput(attrs={"accept":".json,application/json"}))
    acknowledge=forms.BooleanField(label="Create a new private workspace. Do not replace any existing family or transfer access.")
    def clean_file(self):
        source=self.cleaned_data["file"]
        if source.size>MAX_BYTES:raise forms.ValidationError("The archive exceeds the supported 12 MiB limit.")
        return source


@login_required
@require_http_methods(["GET","POST"])
@transaction.atomic
def backup(request,workspace_id):
    member=membership_for(request,workspace_id,steward=True,lock=request.method=="POST")
    if request.method=="GET":
        return render(request,"backup.html",{"workspace":member.workspace,"erasures":ErasureReceipt.objects.filter(workspace=member.workspace).order_by("-created_at")[:20]})
    if request.POST.get("action")!="download":
        return render(request,"backup.html",{"workspace":member.workspace,"error":"Choose Download private archive."},status=400)
    try:raw=build_archive(member.workspace)
    except ArchiveError as exc:
        return render(request,"backup.html",{"workspace":member.workspace,"error":str(exc)},status=409)
    response=HttpResponse(raw,content_type="application/json")
    response["Content-Disposition"]='attachment; filename="midzi-private-archive.json"'
    return response


@sensitive_post_parameters()
@login_required
@require_http_methods(["GET","POST"])
def restore_archive(request):
    form=RestoreForm(request.POST if request.method=="POST" else None,
                     request.FILES if request.method=="POST" else None)
    if form.is_valid():
        operation=form.cleaned_data["operation"]
        try:
            raw=form.cleaned_data["file"].read(MAX_BYTES+1)
            payload=unpack(raw)
            workspace=restore(payload,request.user,operation)
        except ArchiveError as exc:
            form.add_error("file",str(exc))
        except (DatabaseError,RuntimeError):
            # Duplicate concurrent submission is a successful replay only if
            # the actor is already an active steward of the restored copy.
            existing=Workspace.objects.filter(restore_operation=operation).first()
            if existing and Membership.objects.filter(workspace=existing,account=request.user,active=True,role="steward").exists():
                return redirect(existing)
            form.add_error("file","Restore could not be completed. Existing families remain unchanged.")
        else:
            messages.success(request,"Private copy restored. You are its only initial steward. Invite relatives again if you choose.")
            return redirect(workspace)
    return render(request,"restore_archive.html",{"form":form},status=400 if request.method=="POST" else 200)
