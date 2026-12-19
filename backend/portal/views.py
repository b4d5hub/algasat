import csv
from datetime import date, timedelta
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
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
from .models import Payment, PipelineRun, Recipient, SiteReport, Workspace, Zone
from .ui import tr
from .report_library import customer_reports, request_quote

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
    return render(request, "home.html", {
        "sectors": [f"sector.{i}" for i in range(1, 8)],
        "sizes": [f"{n / 2:g}" for n in range(16, 31)],
        "map_data": {"satellite": settings.SATELLITE_TILE_URL},
    })


@never_cache
def pricing(request):
    if request.user.is_authenticated:
        workspace = request.workspace
        items = score.summaries(workspace) if request.plan and workspace else []
        return render_dashboard(request, items, request.user.get_full_name() or request.user.get_username(),
                                getattr(workspace, "organisation", ""), pricing=True)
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
    return render_dashboard(request, score.summaries(request.workspace),
                            request.user.get_full_name() or request.user.username,
                            request.workspace.organisation, checkout=plan, conflict=conflict)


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
def dashboard(request, manage=False, timeline=False, archive=False, alerts=False):
    if timeline and not request.plan.history:
        return redirect("pricing")
    items = score.summaries(request.workspace)
    name = request.user.get_full_name() or request.user.get_username()
    return render_dashboard(request, items, name, request.workspace.organisation,
                            manage=manage, timeline=timeline, archive=archive, alerts=alerts)


@subscribed
@require_POST
def zone_alerts(request, pk):
    zone = get_object_or_404(Zone, pk=pk, workspace=request.workspace)
    value = request.POST.get("enabled")
    if value not in ("true", "false"):
        return JsonResponse({"error": "enabled"}, status=400)
    zone.alerts_enabled = value == "true"
    zone.save(update_fields=["alerts_enabled"])
    if request.POST.get("detail"):
        return redirect("zone", pk=pk)
    return JsonResponse({"enabled": zone.alerts_enabled})


@require_POST
def demo_alerts(request, pk):
    from .demo import dashboard_items
    if pk not in {item["zone"].pk for item in dashboard_items()}:
        raise Http404
    enabled = request.POST.get("enabled") == "true"
    request.session[f"demo_alerts_{pk}"] = enabled
    if request.POST.get("detail"):
        return redirect("zone_demo", pk=pk)
    return JsonResponse({"enabled": enabled})


@never_cache
def dashboard_demo(request, library=False, manage=False, timeline=False, archive=False, alerts=False):
    from .demo import dashboard_items
    items = dashboard_items(request.session)
    return render_dashboard(request, items, "Amine Alaoui", "Atlas Marine", demo=True,
                            library=library, manage=manage, timeline=timeline, archive=archive, alerts=alerts)


@login_required
@never_cache
def reports(request):
    items = score.summaries(request.workspace) if request.plan else []
    name = request.user.get_full_name() or request.user.get_username()
    organisation = request.workspace.organisation if request.workspace else ""
    return render_dashboard(request, items, name, organisation, library=True)


@login_required
@never_cache
def report_status(request):
    if not request.workspace:
        return JsonResponse({})
    active = request.workspace.site_reports.filter(status__in=("QUOTE", "PENDING", "RUNNING"))
    return JsonResponse({str(pk): status for pk, status in active.values_list("pk", "status")})


@login_required
@never_cache
def report_thumbnail(request, pk):
    report = get_object_or_404(SiteReport, pk=pk, workspace__user=request.user)
    if not report.thumbnail:
        raise Http404
    try:
        return FileResponse(report.thumbnail.open("rb"))
    except FileNotFoundError:
        raise Http404


@login_required
@never_cache
def download_report(request, pk, preview=False):
    report = get_object_or_404(SiteReport, pk=pk, workspace__user=request.user)
    if not report.pdf:
        raise Http404
    try:
        source = report.pdf.open("rb")
    except FileNotFoundError:
        raise Http404
    return FileResponse(source, as_attachment=not preview, filename=f"AlgaSat-{pk}.pdf", content_type="application/pdf")


@subscribed
def settings_page(request):
    return render_settings(request, demo=False)


@never_cache
def settings_demo(request):
    return render_settings(request, demo=True)


def render_settings(request, demo):
    from .demo import dashboard_items
    from .profile import settings_context
    prefs = settings_context(request, demo)
    if not isinstance(prefs, dict):
        return prefs
    items = dashboard_items(request.session) if demo else score.summaries(request.workspace)
    name = "Amine Alaoui" if demo else request.user.get_full_name() or request.user.username
    return render_dashboard(request, items, name, "Atlas Marine" if demo else request.workspace.organisation,
                            demo=demo, prefs=prefs)


@login_required
@never_cache
def report_order(request):
    return order_page(request, score.summaries(request.workspace) if request.plan else [], False)


@never_cache
def report_order_demo(request):
    from .demo import dashboard_items
    items = dashboard_items(request.session)
    return order_page(request, items, True)


@login_required
@never_cache
def generated_report(request, pk, preview=False, csv_file=False):
    from processing.models import SiteReport as ReportJob
    from processing.storage import store
    job = get_object_or_404(ReportJob, pk=pk, workspace__user=request.user, status="SUCCEEDED")
    key = job.csv_key if csv_file else job.pdf_key
    storage = store()
    if not key or not storage.exists(key):
        raise Http404
    extension = "csv" if csv_file else "pdf"
    return FileResponse(storage.open(key), as_attachment=not preview,
                        content_type="text/csv" if csv_file else "application/pdf",
                        filename=f"AlgaSat-{job.pk}.{extension}")


def order_page(request, items, demo):
    from .forms import ReportQuoteForm
    form = ReportQuoteForm(request, [item["zone"] for item in items])
    name = "Amine Alaoui" if demo else request.user.get_full_name() or request.user.username
    organisation = "Atlas Marine" if demo else getattr(request.workspace, "organisation", "")
    if form.is_valid():
        if not demo:
            request_quote(request.user, name, organisation, form)
        message(request, "success", "order.simulated" if demo else "order.sent")
        return redirect("reports_demo" if demo else "reports")
    return render_dashboard(request, items, name, organisation, demo=demo, library=True, order=form)


def render_dashboard(request, items, name, organisation, demo=False, library=False, manage=False,
                     timeline=False, archive=False, alerts=False, prefs=None, order=None, editor=None, detail=None,
                     checkout=None, conflict=False, pricing=False):
    from .demo import DEMO_REPORTS
    reports = []
    if not any((manage, timeline, archive, alerts, prefs, order, checkout, pricing)):
        reports = DEMO_REPORTS if demo else customer_reports(request.workspace, None if library else 3)
    extra = {}
    if library and not order:
        reports = sorted(reports, key=lambda r: r.date, reverse=True)
        available = sum(bool(r.pdf) for r in reports)
        failed = sum(bool(getattr(r, "failed", False)) for r in reports)
        extra = {"available": available, "pending": len(reports) - available - failed, "failed": failed,
                 "periods": sorted({r.period for r in reports if r.period}, reverse=True)}
    plan = PLANS["pro"] if demo else request.plan
    data = map_data(request, items)
    data["satellite"] = settings.SATELLITE_TILE_URL
    for item, location in zip(items, data["locations"]):
        zone = item["zone"]
        if demo:
            location["url"] = "#history"
            location["values"] = item["values"]
        elif plan.history and zone.baseline == "ready" and item["last"]:
            location["series"] = reverse("series", args=[zone.pk])
    for index, item in enumerate(items):
        item["index"] = index
    signals = [item for item in items if item["status"] in ("priority", "watch")]
    flagged = [item for item in signals if item["zone"].alerts_enabled]
    template = "zones.html" if manage else "reports.html" if library else "dashboard.html"
    if detail:
        template = "zone.html"
        extra = detail
    if editor:
        template = "zone_add.html"
        extra = {"adding": True, "minimum": zones.region()["minimum"], **editor}
    if order:
        template = "report_order.html"
        extra = {"form": order}
    if checkout:
        template = "checkout.html"
        extra = {"plan": checkout, "conflict": conflict}
    if pricing:
        template = "pricing.html"
        extra = {"plans": PLANS.values(), "layout": "dashboard.html"}
    if alerts:
        from .alert_feed import alert_context
        template = "alerts.html"
        extra = alert_context(request, items, demo)
        if request.method == "POST":
            return redirect(request.get_full_path())
    elif archive:
        from .bulletins import archive_context, bulletin_pdf
        template = "bulletins.html"
        extra = archive_context(request, items, demo)
        if "pdf" in request.GET:
            return bulletin_pdf(request.language, extra["selected"], demo)
    if alerts or archive:
        if extra["selected"] and not demo:
            site = extra["selected"].zone
            extra["note_geo"] = {"lat": site.latitude, "lon": site.longitude, "size": site.size,
                                 "tiles": settings.SATELLITE_TILE_URL}
    if timeline:
        template = "history.html"
        if items:
            extra = history_context(request, items, demo)
    profile = request.session.get("demo_profile", {}) if demo else getattr(request.workspace, "profile", {})
    if demo and profile:
        name = f"{profile['first_name']} {profile['last_name']}"
        organisation = profile["organisation"]
    return render(request, "settings.html" if prefs else template, {
        "prefs": prefs, "avatar": profile.get("avatar"),
        "settings_url": reverse("settings_demo" if demo else "settings"),
        "alerts": alerts, "alerts_url": reverse("alerts_demo" if demo else "alerts"),
        "archive": archive, "bulletins_url": reverse("bulletins_demo" if demo else "bulletins"),
        "timeline": timeline, "history_url": reverse("history_demo" if demo else "history"),
        "manage": manage, "zones_url": reverse("zones_demo" if demo else "zones"),
        "add_zone_url": reverse("zone_add_demo" if demo else "zone_add"),
        "statuses": [(key, "dash.priority" if key == "priority" else "status." + key)
                     for key in score.STATUSES if any(item["status"] == key for item in items)],
        **extra, "library": library,
        "dashboard_url": reverse("dashboard_demo" if demo else "dashboard"),
        "reports_url": reverse("reports_demo" if demo else "reports"),
        "order_url": reverse("report_order_demo" if demo else "report_order"),
        "items": items, "map_data": data, "active_plan": plan, "demo": demo,
        "client_name": name, "organisation": organisation, "reports": reports,
        "alert_count": sum(item["status"] == "priority" for item in flagged),
        "initials": "".join(word[0] for word in name.split()[:2]).upper(),
        "flagged": flagged, "alert_entries": signals if manage else flagged,
        "latest": max((item["last"].date for item in items if item["last"]), default=None),
        "region_key": profile.get("region") or ("dash.souss" if items and all(
            29 <= loc["lat"] <= 31.35 and -10.8 <= loc["lon"] <= -9 for loc in data["locations"]
        ) else "dash.morocco"),
    })


@subscribed
def add_zone(request):
    return zone_form(request)


@never_cache
def add_zone_demo(request):
    return zone_form(request, demo=True)


@subscribed
def edit_zone(request, pk):
    return zone_form(request, get_object_or_404(Zone, pk=pk, workspace=request.workspace))


@never_cache
def edit_zone_demo(request, pk):
    from .demo import dashboard_items
    for row in dashboard_items(request.session):
        if row["zone"].pk == pk:
            return zone_form(request, item=row["zone"], demo=True)
    raise Http404


def zone_form(request, item=None, onboarding=False, demo=False):
    config = zones.region()
    initial = {"size": config["default"]} if item is None else {
        "name": item.name, "latitude": f"{item.latitude:.6f}", "longitude": f"{item.longitude:.6f}", "size": item.size,
    }
    plan = PLANS["pro"] if demo else request.plan
    adding = item is None and not onboarding
    if adding:
        initial.update(size=min(15, plan.maximum), latitude="30.200000", longitude="-9.740000")
        if demo:
            initial["name"] = "Tifnit"
    full = not demo and item is None and request.workspace.zones.count() >= plan.zones
    form = ZoneForm(request.POST if request.method == "POST" else None, plan, request.language, initial,
                    select_size=adding or onboarding)
    alerts_enabled = request.POST.get("alerts_enabled", "on" if not item or item.alerts_enabled else "off") == "on"
    suggestion = None
    if request.method == "POST" and not full:
        if form.is_valid():
            if demo:
                if item:
                    request.session[f"demo_zone_{item.pk}"] = form.cleaned_data
                    request.session[f"demo_alerts_{item.pk}"] = alerts_enabled
                    message(request, "success", "zone.saved")
                    return redirect("zone_demo", pk=item.pk)
                message(request, "success", "add.simulated")
                return redirect("zones_demo")
            with transaction.atomic():
                owner = Workspace.objects.select_for_update().get(pk=request.workspace.pk)
                plan = active_plan(owner)
                if not plan:
                    return redirect("pricing")
                values = form.cleaned_data
                if values["size"] > plan.maximum or (item is None and owner.zones.count() >= plan.zones):
                    return redirect("dashboard")
                if item is None:
                    item = owner.zones.create(**values, alerts_enabled=alerts_enabled)
                else:
                    item = get_object_or_404(owner.zones.select_for_update(), pk=item.pk)
                    for key in ("latitude", "longitude"):
                        if round(getattr(item, key), 6) == values[key]:
                            values[key] = getattr(item, key)
                    changed = any(getattr(item, key) != values[key] for key in ("latitude", "longitude", "size"))
                    today = timezone.localdate()
                    used = item.geometry_edits if item.geometry_changed == today else 0
                    if changed and used >= config["edit_limit"]:
                        form.add_error(None, tr(request.language, "zone.edits"))
                        return render_editor(request, form, item, full, suggestion, alerts_enabled, demo)
                    item.alerts_enabled = alerts_enabled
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
    if not onboarding:
        return render_editor(request, form, item, full, suggestion, alerts_enabled, demo)
    return render_zone_form(request, form, item, onboarding, full, suggestion)


def render_editor(request, form, item, full, suggestion, alerts_enabled, demo):
    from .demo import dashboard_items
    items = dashboard_items(request.session) if demo else score.summaries(request.workspace)
    name = "Amine Alaoui" if demo else request.user.get_full_name() or request.user.username
    organisation = "Atlas Marine" if demo else request.workspace.organisation
    editor = {"form": form, "full": full, "suggestion": suggestion, "alerts_enabled": alerts_enabled,
              "editing": item, "place": "Tifnit, Souss-Massa" if demo else ""}
    if item:
        editor["return_url"] = reverse("zone_demo" if demo else "zone", args=[item.pk])
        editor["place"] = item.name
        if 29 <= item.latitude <= 31.35 and -10.8 <= item.longitude <= -9:
            editor["place"] += ", " + tr(request.language, "dash.souss").split(",")[0].split("،")[0]
    return render_dashboard(request, items, name, organisation, demo=demo, manage=True, editor=editor)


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
    return show_zone(request, pk, score.summaries(request.workspace), False)


@never_cache
def zone_detail_demo(request, pk):
    from .demo import dashboard_items
    return show_zone(request, pk, dashboard_items(request.session), True)


def zone_layers(zone, plan, lang):
    """Expose the latest processed run per layer for the current zone revision."""
    today = timezone.localdate()
    start = today - timedelta(days=settings.PLAN_HISTORY_DAYS.get(plan.key, 7) - 1)
    layers = {}
    for key in ("chl", "sst", "spm"):
        row = zone.statuses.filter(zone_revision=zone.revision, layer=key, run__is_current=True,
                                   run__status="SUCCEEDED", observation_date__range=(start, today)
                                   ).select_related("run").order_by("-observation_date").first()
        if not row:
            continue
        day = row.observation_date.isoformat()
        args = [row.run.aoi_id]
        layers[key] = {"label": tr(lang, "order." + key), "date": day,
                       "url": reverse("api-area-layers", args=args) + f"?date={day}&layer={key}",
                       "value": row.median_value if row.status != "NO_DATA" else None,
                       "synthetic": row.synthetic}
        if key == "chl" and row.run.events.exists():
            layers["events"] = {"label": tr(lang, "detail.events"), "date": day, "synthetic": row.synthetic,
                                "url": reverse("api-area-blooms", args=args) + f"?from={day}&to={day}"}
    return layers


def show_zone(request, pk, items, demo):
    selected = next((item for item in items if item["zone"].pk == pk), None)
    if not selected:
        raise Http404
    zone, last = selected["zone"], selected["last"]
    name = "Amine Alaoui" if demo else request.user.get_full_name() or request.user.username
    organisation = "Atlas Marine" if demo else request.workspace.organisation
    chart = selected.get("values", [])
    if not demo and request.plan.history and zone.baseline == "ready" and last:
        chart = zone_points(zone)
    detail = {
        "layers": {} if demo else zone_layers(zone, request.plan, request.language),
        **selected, "chart": chart, "periods": (7, 30, 60), "area": zone.size ** 2,
        "status_key": "dash.priority" if selected["status"] == "priority" else "status." + selected["status"],
        "advice_key": "advice." + selected["status"],
        "local_region": "dash.souss" if 29 <= zone.latitude <= 31.35 and -10.8 <= zone.longitude <= -9 else "dash.morocco",
        "bulletin_language": request.language if demo else preferred_language(last, request.language),
        "has_bulletin": demo or (last and zone.baseline == "ready" and (last.bulletin_fr or last.bulletin_ar)
                                 and (not request.plan.history or selected["age"] < 60)),
        "location": {"lat": zone.latitude, "lon": zone.longitude, "size": zone.size,
                     "geometry": getattr(zone, "geometry", None)},
    }
    return render_dashboard(request, items, name, organisation, demo=demo, manage=True, detail=detail)


def history(zone):
    today = timezone.localdate()
    return zone.observations.filter(revision=zone.revision, date__range=(today - timedelta(days=59), today)).order_by("date")


def history_context(request, items, demo):
    query = request.GET
    selected = next((item for item in items if str(item["zone"].pk) == query.get("zone")), items[0])
    zone = selected["zone"]
    today = selected["last"].date if demo else timezone.localdate()
    earliest = today - timedelta(days=59)
    presets = (7, 30, 60)
    try:
        start, end = (date.fromisoformat(query.get(key, "")) for key in ("start", "end"))
        if not earliest <= start <= end <= today:
            raise ValueError
    except ValueError:
        days = next((n for n in presets if str(n) == query.get("days")), 30)
        start, end = today - timedelta(days=days - 1), today

    if demo:
        points = [dict(p, bulletin=tr(request.language, "advice." + p["status"]))
                  for p in selected["values"] if start <= p["date"] <= end]
    else:
        points = []
        observations = history(zone) if zone.baseline == "ready" else []
        for row in observations:
            if not start <= row.date <= end or row.quality is None or row.quality < THRESHOLDS["minimum_quality"]:
                continue
            language = preferred_language(row, request.language)
            points.append({"date": row.date, "value": row.chlorophyll, "low": row.lower, "high": row.upper,
                           "status": row.status, "bulletin": getattr(row, f"bulletin_{language}", "")})
    by_date = {p["date"]: p for p in points}
    chart = []
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        row = by_date.get(day, {})
        chart.append({"date": day, **{key: row.get(key) for key in ("value", "low", "high")}})
    entries = [p for p in reversed(points) if p["value"] is not None]
    labels = {"priority": "dash.priority", "watch": "status.watch", "normal": "status.normal"}
    for row in entries:
        row["label"] = labels[row["status"]]
    status = query.get("status") if query.get("status") in labels else ""
    filtered = [row for row in entries if not status or row["status"] == status]
    return {
        "selected": zone, "earliest": earliest, "today": today, "start": start, "end": end,
        "presets": presets, "days": len(chart) if end == today else None, "chart": chart,
        "reading": entries[0] if entries else None, "history_labels": labels, "status": status,
        "page": Paginator(filtered, 4).get_page(query.get("page")),
    }


@subscribed
def series(request, pk):
    item = get_object_or_404(Zone, pk=pk, workspace=request.workspace)
    if not request.plan.history or item.baseline != "ready":
        return JsonResponse({}, status=403)
    return JsonResponse({"values": zone_points(item)})


def zone_points(item):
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
    return data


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
    initial = {"channels": owner.channels, "language": owner.language, "whatsapp_number": owner.whatsapp_number}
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
            channels.save(locked)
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
    service = request.GET.get("service")
    if service == "deployment":
        labels = {"method": "Monitoring method", "goal": "Monitoring goal", "area": "Farm area", "frequency": "Survey frequency", "infrastructure": "Existing infrastructure", "location": "Farm location"}
        details = [f"{label}: {request.GET[key][:300]}" for key, label in labels.items() if request.GET.get(key)]
        if details:
            initial["message"] = "Deployment inquiry\n" + "\n".join(details) + "\n\n"
    if service == "report":
        initial["message"] = tr(request.language, "price.request") + " — " + tr(request.language, "co.site") + "\n\n"
    try:
        lat, lon, size = (float(request.GET[k]) for k in ("lat", "lon", "size"))
        maximum = request.plan.maximum if service == "report" and request.plan else 15
        if -85 <= lat <= 85 and -180 <= lon <= 180 and 8 <= size <= maximum:
            prefix = tr(request.language, f"co.{service}") + "\n" if service in ("report", "monitor") else ""
            zone = tr(request.language, "co.zone")
            initial["message"] = prefix + f"{zone} : {lat:.6f}, {lon:.6f}\n{size:g} × {size:g} km ({size * size:g} km²)\n\n"
    except (KeyError, ValueError):
        pass
    form = PilotEnquiryForm(request.POST if request.method == "POST" else None, initial=initial)
    if request.method == "POST" and form.is_valid():
        PilotEnquiry.objects.create(**form.cleaned_data)
        request.session["pilot_enquiry_sent"] = True
        return redirect("contact")
    return render(request, "contact.html", {"form": form, "sent": request.session.pop("pilot_enquiry_sent", False)})


def deployment(request):
    return render(request, "deployment.html")


def pilot_info(request, page):
    return render(request, "pilot_info.html", {"info_page": page})
