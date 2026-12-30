from datetime import date

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password

from .models import ProfileRevision, Workspace


class PlainLabels:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, label_suffix="", **kwargs)


class EmailField(forms.EmailField):
    def __init__(self):
        super().__init__(label="Email address", max_length=150, widget=forms.EmailInput(attrs={
            "autocomplete": "username", "autocapitalize": "none", "placeholder": "you@example.com",
        }))

    def clean(self, value):
        return super().clean(value).lower()


class SignInForm(PlainLabels, AuthenticationForm):
    username = EmailField()
    error_messages = {**AuthenticationForm.error_messages,
                      "invalid_login": "Check your email address and password and try again."}


class RegistrationForm(PlainLabels, forms.Form):
    email = EmailField()
    password = forms.CharField(strip=False, max_length=256, widget=forms.PasswordInput(
        attrs={"autocomplete": "new-password"}))

    def clean_email(self):
        email = self.cleaned_data["email"]
        if get_user_model().objects.filter(username=email).exists():
            raise forms.ValidationError("This email is already registered. Sign in instead.")
        return email

    def clean_password(self):
        password = self.cleaned_data["password"]
        email = self.cleaned_data.get("email", "")
        validate_password(password, get_user_model()(username=email, email=email))
        return password


class WorkspaceForm(PlainLabels, forms.ModelForm):
    class Meta:
        model = Workspace
        fields = ["name"]
        labels = {"name": "Workspace name"}
        widgets = {"name": forms.TextInput(attrs={"placeholder": "e.g. The Moyo family"})}
        error_messages = {"name": {"required": "Enter a workspace name."}}


class ProfileForm(PlainLabels, forms.Form):
    name = forms.CharField(label="Display name", max_length=120, required=False)
    placeholder = forms.BooleanField(label="I don’t know their name yet", required=False)
    aliases = forms.CharField(label="Also known as", max_length=200, required=False)
    status = forms.ChoiceField(label="Life status", choices=ProfileRevision.Status.choices,
                               initial="unknown", required=False)
    birth_year = forms.IntegerField(min_value=1, required=False)
    death_year = forms.IntegerField(min_value=1, required=False)
    source = forms.CharField(max_length=300, required=False, widget=forms.TextInput(
        attrs={"placeholder": "e.g. A conversation with a relative"}))
    private_note = forms.CharField(max_length=2000, required=False,
                                   widget=forms.Textarea(attrs={"rows": 3}))

    def clean(self):
        data = super().clean()
        data["status"] = data.get("status") or "unknown"
        data["source"] = data.get("source") or "Unknown"
        if data.get("placeholder"):
            data["name"] = "Unnamed person"
        elif not data.get("name") and "name" not in self.errors:
            self.add_error("name", "Enter a name or select the unnamed person option.")
        for field in ("birth_year", "death_year"):
            if data.get(field) and data[field] > date.today().year:
                self.add_error(field, "Enter a year up to the current year.")
        if data.get("death_year") and data["status"] != "deceased":
            self.add_error("death_year", "Choose Deceased to include a death year.")
        return data


class InvitationForm(PlainLabels, forms.Form):
    email = EmailField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].widget.attrs.update({
            "autocomplete": "off", "placeholder": "relative@example.com",
        })


class JoinForm(PlainLabels, forms.Form):
    code = forms.CharField(
        label="Invitation code", max_length=64,
        widget=forms.PasswordInput(attrs={
            "autocomplete": "one-time-code", "autocapitalize": "characters",
            "spellcheck": "false", "placeholder": "Paste the code from your email",
        }),
    )
