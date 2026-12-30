"""Bounded, typed contribution input. Never use arbitrary client-supplied operations."""
import uuid
from django import forms
from .access import display_profile, profiles_for
from .forms import PlainLabels, ProfileForm

KINDS = (("new", "New person"), ("linked_new", "New relative"),
         ("linked_existing", "Connect existing people"), ("correction", "Correct a name"))
DIRECTIONS = (("parent", "Parent of the selected person"),
              ("child", "Child of the selected person"), ("partner", "Partner of the selected person"))
PARENT_ROLES = (("unspecified", "Not specified"), ("mother", "Mother"), ("father", "Father"),
                ("other", "Other parent role"))
BASES = (("unspecified", "Not specified"), ("birth", "Birth parentage"),
         ("adoptive", "Adoptive parentage"), ("other", "Other family-defined parentage"))


def choices_for(member):
    items = []
    for row in profiles_for(member).order_by("name", "person_id"):
        r = display_profile(row, member)
        if member.is_steward:
            ident, reference, name, aliases, status = r.person_id, r.person.logical_id, r.name, r.aliases, r.get_status_display()
        else:
            ident, reference, name, aliases, status = r["person_id"], r["logical_id"], r["name"], r["shared"].get("Also known as", ""), r["life_status"]
        # Stable short identity suffix distinguishes namesakes without private dates.
        items.append((str(ident), f"{name}{' · ' + aliases if aliases else ''} · {status} · {str(reference)[:8]}"))
    return items


class ProposalForm(PlainLabels, forms.Form):
    operation = forms.UUIDField(widget=forms.HiddenInput, initial=uuid.uuid4)
    kind = forms.ChoiceField(choices=KINDS, widget=forms.HiddenInput)
    anchor = forms.ChoiceField(label="Person already in the family", choices=(), required=False)
    existing = forms.ChoiceField(label="Second existing person", choices=(), required=False)
    direction = forms.ChoiceField(label="Relationship", choices=DIRECTIONS, required=False)
    union_kind = forms.ChoiceField(label="Partnership type (if applicable)", choices=[("","Not specified"),("marriage","Marriage"),("partnership","Other partnership")], required=False)
    parent_role = forms.ChoiceField(choices=PARENT_ROLES, required=False,
        help_text="Role of the parent, not the child. Leave unspecified if unknown.")
    basis = forms.ChoiceField(label="Parentage basis", choices=BASES, required=False)
    name = forms.CharField(label="Display name", max_length=120, required=False)
    placeholder = forms.BooleanField(label="I don’t know their name yet", required=False)
    aliases = forms.CharField(label="Also known as", max_length=200, required=False)
    status = ProfileForm.base_fields["status"]
    birth_year = ProfileForm.base_fields["birth_year"]
    death_year = ProfileForm.base_fields["death_year"]
    acknowledge_years = forms.BooleanField(label="Keep this account even though the death year precedes the birth year", required=False)
    source = ProfileForm.base_fields["source"]
    private_note = ProfileForm.base_fields["private_note"]

    def __init__(self, *args, member, kind, revising=False, **kwargs):
        initial = kwargs.setdefault("initial", {})
        initial["kind"] = kind
        if revising:
            initial.setdefault("operation", uuid.uuid4())
        super().__init__(*args, **kwargs)
        self.fields["anchor"].choices = [("", "Select a person"), *choices_for(member)]
        self.fields["existing"].choices = self.fields["anchor"].choices
        self.fields["parent_role"].initial = "unspecified"
        self.fields["basis"].initial = "unspecified"
        if kind == "new":
            discard = ("anchor","existing","direction","parent_role","basis","union_kind")
        elif kind == "linked_new":
            discard = ("existing",)
        elif kind == "linked_existing":
            discard = ("name","placeholder","aliases","status","birth_year","death_year","private_note","acknowledge_years")
        else:
            discard = ("existing","direction","parent_role","basis","union_kind","placeholder","status","birth_year","death_year","private_note","acknowledge_years")
        for field in discard:
            self.fields.pop(field, None)
        if kind != "new":
            self.fields["anchor"].required = True
        if kind == "linked_existing":
            self.fields["existing"].required = True
        if kind.startswith("linked"):
            self.fields["direction"].required = True
        if kind == "correction":
            self.fields["name"].required = True
        if revising:
            self.fields.pop("operation")

    def clean(self):
        data = super().clean()
        kind = data.get("kind")
        if kind in ("new","linked_new"):
            fields = {name: self.data.get(name, "") for name in ProfileForm.base_fields}
            form = ProfileForm(fields)
            if not form.is_valid():
                for name, errors in form.errors.items():
                    self.add_error(name if name in self.fields else None, errors)
            else:
                data.update(form.cleaned_data)
                if form.cleaned_data["birth_year"] and form.cleaned_data["death_year"] and form.cleaned_data["birth_year"] > form.cleaned_data["death_year"]:
                    if not data.get("acknowledge_years"):
                        self.add_error("death_year", "Check the years, or acknowledge the discrepancy below.")
        data["source"] = data.get("source") or "Unknown"
        if kind == "linked_existing" and data.get("anchor") == data.get("existing"):
            self.add_error("existing", "Select two different people.")
        if kind and kind.startswith("linked"):
            data["parent_role"] = data.get("parent_role") or "unspecified"
            data["basis"] = data.get("basis") or "unspecified"
            if data.get("direction") == "partner":
                data["parent_role"] = data["basis"] = ""
            else:
                data["union_kind"] = ""
        return data
