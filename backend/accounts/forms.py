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
    whatsapp_number = forms.RegexField(r"^\+[1-9]\d{7,14}$", required=False,
                                       widget=forms.TextInput(attrs={"type": "tel", "dir": "ltr", "placeholder": "+212600000000"}))
    language = forms.ChoiceField(choices=[("fr", "Français"), ("ar", "العربية")])

    def __init__(self, payload, plan, language, initial):
        super().__init__(payload, initial=initial)
        self.plan = plan
        self.ui_language = language
        self.fields["channels"].choices = [("email", tr(language, "alerts.email")), ("telegram", "Telegram"),
                                            ("whatsapp", "WhatsApp")]
        self.fields["whatsapp_number"].error_messages["invalid"] = tr(language, "alerts.number")

    def clean_whatsapp_number(self):
        number = self.cleaned_data["whatsapp_number"]
        if "whatsapp" in self.cleaned_data.get("channels", []) and not number:
            raise forms.ValidationError(tr(self.ui_language, "alerts.number"))
        return number

    def save(self, workspace):
        fields = ("channels", "language", "whatsapp_number")
        for field in fields:
            setattr(workspace, field, self.cleaned_data[field])
        workspace.save(update_fields=fields)

    def clean_channels(self):
        channels = self.cleaned_data["channels"]
        if self.plan.key == "essentiel" and len(channels) != 1:
            raise forms.ValidationError(tr(self.ui_language, "alerts.single"))
        return channels


class RecipientForm(forms.Form):
    email = forms.EmailField(widget=forms.EmailInput(attrs={"dir": "ltr"}))

    def clean_email(self):
        return self.cleaned_data["email"].casefold()
