import csv
from datetime import timedelta
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from billing.services import PLANS, active_plan
from monitor.services import zones, score
from monitor.services.bulletin import preferred_language
from monitor.services.ingest import THRESHOLDS
from alerts.channels.email import OPT_OUT_SALT
from alerts.notify import send_test
from accounts.forms import ChannelForm, LoginForm, RecipientForm, SignupForm
from monitor.forms import ZoneForm
from .models import Payment, PipelineRun, Recipient, Workspace, Zone
from .ui import tr

User = get_user_model()


def message(request, kind, key):
    getattr(messages, kind)(request, tr(request.language, key))


def next_url(request, value, default):
    if value and value.startswith("/") and url_has_allowed_host_and_scheme(
        value, {request.get_host()}, require_https=request.is_secure(),
    ):
        return value
    return reverse(default)


def subscribed(view):
    @login_required
    @never_cache
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.plan:
            message(request, "info", "error.required")
            return redirect("pricing")
        return view(request, *args, **kwargs)
    return wrapped


@never_cache
def home(request):
    if request.user.is_authenticated:
        return redirect("dashboard" if request.plan else "pricing")
    from .demo import SAMPLE
    return render(request, "home.html", {
        "plans": PLANS.values(), "sample": SAMPLE,
        "map_data": {"bounds": zones.region()["bounds"], "satellite": settings.SATELLITE_TILE_URL, "street": settings.STREET_TILE_URL},
    })


@never_cache
def pricing(request):
    return render(request, "pricing.html", {"plans": PLANS.values()})


@require_POST
def language(request):
    value = request.POST.get("language")
    if value in ("fr", "ar"):
        request.session["lang"] = value
    return redirect(next_url(request, request.POST.get("next"), "home"))


@never_cache
def signup(request):
    return auth_page(request, True)


@never_cache
def login_view(request):
    return auth_page(request, False)


def auth_page(request, creating):
    if request.user.is_authenticated:
        return redirect("dashboard" if request.plan else "pricing")
    destination = request.GET.get("next", "")
    form = (SignupForm if creating else LoginForm)(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        if creating:
            try:
                with transaction.atomic():
                    user = User.objects.create_user(username=data["email"], email=data["email"],
                                                    first_name=data["name"], password=data["password"])
                    Workspace.objects.create(user=user, organisation=data["organisation"], language=request.language, channels=["email"])
            except IntegrityError:
                form.add_error("email", tr(request.language, "auth.duplicate"))
            else:
                login(request, user)
                return redirect(next_url(request, destination, "pricing"))
        else:
            user = authenticate(request, username=data["email"], password=data["password"])
            if user:
                login(request, user)
                plan = active_plan(getattr(user, "workspace", None))
                return redirect(next_url(request, destination, "dashboard" if plan else "pricing"))
            form.add_error(None, tr(request.language, "auth.invalid"))
    return render(request, "auth.html", {"form": form, "creating": creating, "destination": destination})


@require_POST
def logout_view(request):
    logout(request)
    return redirect("home")


@login_required
@never_cache
def checkout(request, key):
    plan = PLANS.get(key)
    if plan is None:
        raise Http404
    if request.workspace is None or request.plan == plan:
        return redirect("account")
    conflict = False
    if request.method == "POST" and settings.PAYMENT_MODE == "simulated":
        with transaction.atomic():
            owner = Workspace.objects.select_for_update().get(pk=request.workspace.pk)
            if active_plan(owner) == plan:
                return redirect("account")
            conflict = (owner.zones.count() > plan.zones or owner.zones.filter(size__gt=plan.maximum).exists()
                        or owner.recipients.count() > plan.recipients or (plan.key == "essentiel" and len(owner.channels) > 1))
            if not conflict:
                owner.plan = key
                owner.expires_on = timezone.localdate() + timedelta(days=30)
                owner.cancelled = False
                owner.save(update_fields=["plan", "expires_on", "cancelled"])
                payment = Payment.objects.create(workspace=owner, plan=key, amount=plan.price)
                return redirect("receipt", invoice=payment.invoice)
    return render(request, "checkout.html", {"plan": plan, "conflict": conflict})


@subscribed
def receipt(request, invoice):
    payment = get_object_or_404(Payment, invoice=invoice, workspace=request.workspace)
    return render(request, "receipt.html", {"payment": payment, "plan": PLANS[payment.plan]})


def map_data(request, items=(), editor=False):
    locations = []
    for item in items:
        zone = item["zone"]
        locations.append({"lat": zone.latitude, "lon": zone.longitude, "size": zone.size, "name": zone.name,
                          "status": item["status"], "label": tr(request.language, "status." + item["status"]),
                          "url": reverse("zone", args=[zone.pk])})
    return {"bounds": zones.region()["bounds"], "locations": locations, "editor": editor}


@subscribed
def dashboard(request):
    items = score.summaries(request.workspace)
    return render(request, "dashboard.html", {"items": items, "map_data": map_data(request, items)})


@subscribed
def add_zone(request):
    return zone_form(request)


@subscribed
def edit_zone(request, pk):
    return zone_form(request, get_object_or_404(Zone, pk=pk, workspace=request.workspace))


def zone_form(request, item=None, onboarding=False):
    config = zones.region()
    initial = {"size": config["default"]} if item is None else {
        "name": item.name, "latitude": item.latitude, "longitude": item.longitude, "size": item.size,
    }
    full = item is None and request.workspace.zones.count() >= request.plan.zones
    form = ZoneForm(request.POST if request.method == "POST" else None, request.plan, request.language, initial)
    suggestion = None
    if request.method == "POST" and not full:
        if form.is_valid():
            with transaction.atomic():
                owner = Workspace.objects.select_for_update().get(pk=request.workspace.pk)
                plan = active_plan(owner)
                if not plan:
                    return redirect("pricing")
                values = form.cleaned_data
                if values["size"] > plan.maximum or (item is None and owner.zones.count() >= plan.zones):
                    return redirect("dashboard")
                if item is None:
                    item = owner.zones.create(**values)
                else:
                    item = get_object_or_404(owner.zones.select_for_update(), pk=item.pk)
                    changed = any(getattr(item, key) != values[key] for key in ("latitude", "longitude", "size"))
                    today = timezone.localdate()
                    used = item.geometry_edits if item.geometry_changed == today else 0
                    if changed and used >= config["edit_limit"]:
                        form.add_error(None, tr(request.language, "zone.edits"))
                        return render_zone_form(request, form, item, onboarding, full, suggestion)
                    for key, value in values.items():
                        setattr(item, key, value)
                    if changed:
                        item.geometry = None  # back to the square drawn by this form
                        item.baseline = "pending"
                        item.revision += 1
                        item.geometry_changed, item.geometry_edits = today, used + 1
                    item.save()
            message(request, "success", "zone.saved")
            return redirect(reverse("setup") + "?step=channels") if onboarding else redirect("zone", pk=item.pk)
        if form.issue == "land":
            data = form.cleaned_data
            suggestion = zones.offshore(data["latitude"], data["longitude"], data["size"])
    return render_zone_form(request, form, item, onboarding, full, suggestion)


def render_zone_form(request, form, item, onboarding, full, suggestion):
    return render(request, "zone_form.html", {
        "form": form, "item": item, "onboarding": onboarding, "step": 1, "full": full,
        "minimum": zones.region()["minimum"], "suggestion": suggestion, "map_data": map_data(request, editor=True),
    })


@subscribed
@require_POST
def delete_zone(request, pk):
    get_object_or_404(Zone, pk=pk, workspace=request.workspace).delete()
    message(request, "success", "zone.deleted")
    return redirect("dashboard")


@subscribed
def zone_detail(request, pk):
    item = get_object_or_404(Zone, pk=pk, workspace=request.workspace)
    data = score.reading(item)
    data["bulletin_language"] = preferred_language(data["last"], request.language)
    data["has_series"] = request.plan.history and item.baseline == "ready" and bool(data["last"])
    return render(request, "zone.html", data)


def history(zone):
    today = timezone.localdate()
    return zone.observations.filter(revision=zone.revision, date__range=(today - timedelta(days=59), today)).order_by("date")


@subscribed
def series(request, pk):
    item = get_object_or_404(Zone, pk=pk, workspace=request.workspace)
    if not request.plan.history or item.baseline != "ready":
        return JsonResponse({}, status=403)
    observations = {row.date: row for row in history(item)}
    end = timezone.localdate()
    days = [end - timedelta(days=offset) for offset in range(59, -1, -1)]
    data = []
    for day in days:
        row = observations.get(day)
        data.append({
            "date": day, "value": row.chlorophyll if row and row.quality is not None and row.quality >= THRESHOLDS["minimum_quality"] else None,
            "low": row.lower if row else None, "high": row.upper if row else None,
        })
    return JsonResponse({"values": data})


@subscribed
def export(request, pk):
    item = get_object_or_404(Zone, pk=pk, workspace=request.workspace)
    if not request.plan.export or item.baseline != "ready":
        return render(request, "error.html", {"error": "error.403"}, status=403)
    response = HttpResponse(content_type="text/csv; charset=utf-8",
                            headers={"Content-Disposition": f'attachment; filename="algasat-zone-{pk}.csv"'})
    writer = csv.writer(response)
    writer.writerow(["date", "chlorophyll", "quality", "median", "status"])
    writer.writerows(history(item).values_list("date", "chlorophyll", "quality", "median", "status"))
    return response


@login_required
@never_cache
def account(request):
    if not request.plan:
        return render(request, "account.html")
    data = preferences(request)
    if not isinstance(data, dict):
        return data
    return render(request, "account.html", {**data, "items": score.summaries(request.workspace),
                                          "results": request.session.pop("alert_results", {})})


def preferences(request, onboarding=False):
    owner = request.workspace
    action = request.POST.get("action") if request.method == "POST" else None
    target = reverse("setup") + "?step=channels" if onboarding else reverse("account")
    initial = {"channels": owner.channels, "language": owner.language}
    channels = ChannelForm(request.POST if action == "channels" else None, request.plan, request.language, initial)
    recipient = RecipientForm(request.POST if action == "recipient" else None)
    if action == "channels" and channels.is_valid():
        with transaction.atomic():
            locked = Workspace.objects.select_for_update().get(pk=owner.pk)
            current_plan = active_plan(locked)
            if not current_plan:
                return redirect("pricing")
            if current_plan != request.plan:
                return redirect(target)
            locked.channels, locked.language = channels.cleaned_data["channels"], channels.cleaned_data["language"]
            locked.save(update_fields=["channels", "language"])
        message(request, "success", "alerts.saved")
        return redirect(reverse("setup") + "?step=test" if onboarding else target + "#channels")
    if action == "recipient" and recipient.is_valid():
        email = recipient.cleaned_data["email"]
        with transaction.atomic():
            locked = Workspace.objects.select_for_update().get(pk=owner.pk)
            plan = active_plan(locked)
            error = None
            if not plan or locked.recipients.count() >= plan.recipients:
                error = "alerts.cap"
            elif email == locked.user.email or locked.recipients.filter(email=email).exists():
                error = "alerts.duplicate"
            if error:
                recipient.add_error("email", tr(request.language, error))
            else:
                locked.recipients.create(email=email)
                return redirect(target + "#recipients")
    if action == "remove":
        identifier = request.POST.get("recipient", "")
        if identifier.isascii() and identifier.isdecimal() and len(identifier) < 19:
            owner.recipients.filter(pk=int(identifier)).delete()
        return redirect(target + "#recipients")
    return {"channel_form": channels, "recipient_form": recipient,
            "recipients": owner.recipients.order_by("email")}


@subscribed
def setup(request):
    step = request.GET.get("step", "")
    if not request.workspace.zones.exists():
        return zone_form(request, onboarding=True)
    if step == "test":
        if request.method == "POST":
            request.workspace.setup_complete = True
            request.workspace.save(update_fields=["setup_complete"])
            return redirect("dashboard")
        return render(request, "setup.html", {"step": 3, "results": request.session.pop("alert_results", {})})
    data = preferences(request, onboarding=True)
    if not isinstance(data, dict):
        return data
    return render(request, "setup.html", {**data, "step": 2})


@subscribed
@require_POST
def cancel(request):
    Workspace.objects.filter(pk=request.workspace.pk).update(cancelled=True)
    message(request, "success", "billing.cancelled")
    return redirect("account")


@subscribed
@require_POST
def alert_test(request):
    target = reverse("setup") + "?step=test" if request.POST.get("context") == "setup" else reverse("account") + "#test"
    with transaction.atomic():
        owner = Workspace.objects.select_for_update().get(pk=request.workspace.pk)
        if not active_plan(owner):
            return redirect("pricing")
        now = timezone.now()
        if owner.last_test and now - owner.last_test < timedelta(minutes=1):
            message(request, "info", "alerts.wait")
            return redirect(target)
        owner.last_test = now
        owner.save(update_fields=["last_test"])
    request.session["alert_results"] = send_test(request, owner)
    return redirect(target)


@never_cache
def unsubscribe(request, token):
    try:
        ident = signing.loads(token, salt=OPT_OUT_SALT, max_age=90 * 86400)
    except signing.BadSignature:
        raise Http404
    if request.method == "POST":
        Recipient.objects.filter(pk=ident).delete()
    return render(request, "unsubscribe.html", {"done": request.method == "POST"})


@staff_member_required(login_url="login")
@never_cache
def health(request):
    return render(request, "health.html", {"last": PipelineRun.objects.order_by("-completed_at").first()})


def not_found(request, exception):
    return render(request, "error.html", {"error": "error.404"}, status=404)


def server_error(request):
    return render(request, "error.html", {"error": "error.500"}, status=500)


@never_cache
def contact(request):
    from .forms import PilotEnquiryForm
    from .models import PilotEnquiry
    initial = {"organisation": "Institution"} if request.GET.get("offer") == "institution" else {}
    try:
        lat, lon, size = (float(request.GET[k]) for k in ("lat", "lon", "size"))
        if -85 <= lat <= 85 and -180 <= lon <= 180 and 8 <= size <= 15:
            initial["message"] = f"Zone : {lat:.6f}, {lon:.6f}\n{size:g} × {size:g} km ({size * size:g} km²)\n\n"
    except (KeyError, ValueError):
        pass
    form = PilotEnquiryForm(request.POST if request.method == "POST" else None, initial=initial)
    if request.method == "POST" and form.is_valid():
        PilotEnquiry.objects.create(**form.cleaned_data)
        request.session["pilot_enquiry_sent"] = True
        return redirect("contact")
    return render(request, "contact.html", {"form": form, "sent": request.session.pop("pilot_enquiry_sent", False)})


def pilot_info(request, page):
    return render(request, "pilot_info.html", {"info_page": page})
