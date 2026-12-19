from django import forms
from django.contrib.auth import get_user_model, password_validation

from portal.ui import tr

User = get_user_model()


class LoginForm(forms.Form):
    email = forms.EmailField(max_length=150, widget=forms.EmailInput(attrs={"autocomplete": "email", "dir": "ltr"}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}), max_length=256, strip=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].widget.attrs["placeholder"] = "vous@exemple.ma"
        self.fields["password"].widget.attrs["placeholder"] = "••••••••••"

    def clean_email(self):
        return self.cleaned_data["email"].casefold()


class SignupForm(LoginForm):
    name = forms.CharField(max_length=120, widget=forms.TextInput(attrs={"autocomplete": "name"}))
    organisation = forms.CharField(max_length=120, widget=forms.TextInput(attrs={"autocomplete": "organization"}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}), max_length=256, strip=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["name"].widget.attrs["placeholder"] = "Amine Alaoui"
        self.fields["organisation"].widget.attrs["placeholder"] = "Atlas Marine"
        self.fields["email"].widget.attrs["placeholder"] = "amine@exemple.ma"

    def clean(self):
        data = super().clean()
        if "password" in data:
            applicant = User(username=data.get("email", ""), email=data.get("email", ""), first_name=data.get("name", ""))
            try:
                password_validation.validate_password(data["password"], applicant)
            except forms.ValidationError as error:
                self.add_error("password", error)
        return data


class ChannelForm(forms.Form):
    channels = forms.MultipleChoiceField(widget=forms.CheckboxSelectMultiple)
    language = forms.ChoiceField(choices=[("fr", "Français"), ("ar", "العربية")])

    def __init__(self, payload, plan, language, initial):
        super().__init__(payload, initial=initial)
        self.plan = plan
        self.ui_language = language
        self.fields["channels"].choices = [("email", tr(language, "alerts.email")), ("telegram", "Telegram")]

    def clean_channels(self):
        channels = self.cleaned_data["channels"]
        if self.plan.key == "essentiel" and len(channels) != 1:
            raise forms.ValidationError(tr(self.ui_language, "alerts.single"))
        return channels


class RecipientForm(forms.Form):
    email = forms.EmailField(widget=forms.EmailInput(attrs={"dir": "ltr"}))

    def clean_email(self):
        return self.cleaned_data["email"].casefold()
