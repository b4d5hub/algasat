import base64
from io import BytesIO
from zoneinfo import available_timezones

from django import forms
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.db import transaction
from django.shortcuts import redirect
from PIL import Image, ImageOps

from accounts.forms import ChannelForm
from billing.services import PLANS
from .ui import tr


class ProfileForm(forms.Form):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150, required=False)
    email = forms.EmailField(max_length=150)
    organisation = forms.CharField(max_length=120)
    language = forms.ChoiceField(choices=[("fr", "Français"), ("ar", "العربية")])
    timezone = forms.ChoiceField(choices=[(s, s) for s in sorted(available_timezones())])
    region = forms.ChoiceField()
    photo = forms.FileField(required=False, widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}))

    def clean_photo(self):
        photo = self.cleaned_data["photo"]
        if not photo:
            return None
        try:
            if photo.size > 5 * 1024 * 1024:
                raise ValueError
            with Image.open(photo, formats=["JPEG", "PNG", "WEBP"]) as image:
                if image.width * image.height > 20000000:
                    raise ValueError
                image.thumbnail((600, 600))
                thumb = ImageOps.fit(ImageOps.exif_transpose(image).convert("RGB"), (240, 240))
                out = BytesIO()
                thumb.save(out, "JPEG", quality=85)
                return base64.b64encode(out.getvalue()).decode()
        except (ValueError, OSError, Image.DecompressionBombError):
            raise forms.ValidationError(self.photo_error)


def settings_context(request, demo):
    tab = request.GET.get("tab", "profile")
    if tab not in ("notifications", "subscription", "security"):
        tab = "profile"
    owner, user = request.workspace, request.user
    lang = request.language
    post = request.POST if request.method == "POST" else None
    url = request.get_full_path()
    if tab == "subscription":
        return {"tab": tab}
    if tab == "security":
        if demo:
            return {"tab": tab}
        form = PasswordChangeForm(user, post)
        if form.is_valid():
            update_session_auth_hash(request, form.save())
            messages.success(request, tr(lang, "alerts.saved"))
            return redirect(url)
        return {"tab": tab, "form": form}
    if tab == "notifications":
        initial = request.session.get("demo_channels", {"channels": ["email"], "language": lang}) if demo else {
            "channels": owner.channels, "language": owner.language}
        form = ChannelForm(post, PLANS["pro"] if demo else request.plan, lang, initial)
        if form.is_valid():
            if demo:
                request.session["demo_channels"] = form.cleaned_data
            else:
                owner.channels = form.cleaned_data["channels"]
                owner.language = form.cleaned_data["language"]
                owner.save(update_fields=["channels", "language"])
            messages.success(request, tr(lang, "alerts.saved"))
            return redirect(url)
        return {"tab": tab, "form": form}

    if demo:
        initial = {"first_name": "Amine", "last_name": "Alaoui", "email": "amine@atlasmarine.ma",
                   "organisation": "Atlas Marine", "region": "dash.souss", **request.session.get("demo_profile", {})}
    else:
        first, _, last = user.first_name.partition(" ") if not user.last_name else (user.first_name, "", user.last_name)
        initial = {"first_name": first, "last_name": last, "email": user.email,
                   "organisation": owner.organisation, "region": "dash.morocco", **owner.profile}
    form = ProfileForm(post, request.FILES or None, initial={"timezone": "Africa/Casablanca", **initial, "language": lang})
    form.photo_error = tr(lang, "prefs.photo_error")
    form.fields["region"].choices = [(key, tr(lang, key)) for key in ("dash.souss", "dash.morocco")]
    if not demo:
        form.fields["email"].disabled = True
        form.fields["email"].required = False
    if form.is_valid():
        data = form.cleaned_data
        profile = {"timezone": data["timezone"], "region": data["region"],
                   "avatar": data.pop("photo") or initial.get("avatar", "")}
        if demo:
            request.session["demo_profile"] = {**data, **profile}
        else:
            with transaction.atomic():
                user.first_name, user.last_name = data["first_name"], data["last_name"]
                user.save(update_fields=["first_name", "last_name"])
                owner.profile, owner.organisation, owner.language = profile, data["organisation"], data["language"]
                owner.save(update_fields=["profile", "organisation", "language"])
        request.session["lang"] = data["language"]
        messages.success(request, tr(data["language"], "alerts.saved"))
        return redirect(url)
    return {"tab": tab, "form": form}
