"""REST API for the frontend. JSON only; authentication by token (Authorization: Token <key>)
or by the Django session. Every monitoring answer distinguishes candidate detected, no
candidate on valid observations, and No Data. Nothing here says a zone is toxic or safe.
"""
import csv
from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.db import IntegrityError, transaction
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from alerts.models import StatusNotification
from alerts.notify import send_test
from billing.services import PLANS
from portal.models import Payment, Workspace, Zone
from processing import layers as L
from processing.models import Aoi, BloomEvent, ProcessingRun, RasterAsset, SiteReport, ZoneAlert, ZoneStatus
from processing.storage import store
from processing.zones import zone_geojson
from . import serializers as S
from .errors import ApiError
from .permissions import HasActivePlan, history_days, plan_of, workspace_of

User = get_user_model()
DISCLAIMER = "Satellite indicator for monitoring. It does not measure toxins; only laboratory analysis is authoritative."
MAX_RANGE_DAYS = 366


class AuthThrottle(AnonRateThrottle):
    """Limits login/register attempts per IP (rate: REST_FRAMEWORK DEFAULT_THROTTLE_RATES['anon'])."""


# ---------------------------------------------------------------- helpers

def parse_day(value, name, default=None):
    if not value:
        if default is not None:
            return default
        raise ApiError("invalid_parameter", f"{name} is required (YYYY-MM-DD).")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ApiError("invalid_parameter", f"{name} must be YYYY-MM-DD.") from None


def parse_range(request, plan=None):
    today = timezone.localdate()
    end = parse_day(request.query_params.get("to"), "to", today)
    start = parse_day(request.query_params.get("from"), "from", end - timedelta(days=29))
    if end < start:
        raise ApiError("invalid_parameter", "to must not be before from.")
    if (end - start).days > MAX_RANGE_DAYS:
        raise ApiError("invalid_parameter", f"The range is limited to {MAX_RANGE_DAYS} days.")
    if plan is not None:
        oldest = today - timedelta(days=history_days(plan) - 1)
        if start < oldest:
            raise ApiError("history_limit", f"Your plan gives access to the last {history_days(plan)} days "
                                            f"(from {oldest}).", 403)
    return start, end


def parse_layer(request, default="chl"):
    key = request.query_params.get("layer", default)
    if key not in L.LAYERS:
        raise ApiError("invalid_parameter", f"layer must be one of {sorted(L.LAYERS)}.")
    return L.LAYERS[key]


def days_between(start, end):
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def my_zone(request, pk):
    return get_object_or_404(Zone, pk=pk, workspace=workspace_of(request))


def raster_url(request, raster):
    return request.build_absolute_uri(reverse("api-raster", args=[raster.id]))


def status_payload(row, layer):
    if row is None:
        return {"status": "NO_DATA", "raw_status": "NO_DATA", "reasons": ["no_processed_observation"],
                "coverage": None, "synthetic": False}
    return {
        "date": row.observation_date.isoformat(), "layer": row.layer, "status": row.status, "raw_status": row.raw_status,
        "reasons": row.reasons, "coverage": row.coverage, "valid_pixels": row.valid_pixels,
        "water_pixels": row.water_pixels, "baseline_fraction": row.baseline_fraction,
        "share_above_q90": row.share_above_q90, "share_above_q95": row.share_above_q95,
        "median_value": row.median_value, "units": layer.units,
        "median_anomaly": row.median_ratio, "anomaly_kind": layer.anomaly,
        "seasonal": {"q50": row.median_q50, "q90": row.median_q90, "q95": row.median_q95},
        "cluster_pixels": row.cluster_pixels, "near_candidate_bloom": row.near_bloom,
        "marine_heatwave": row.heatwave if layer.heatwave else None,
        "heatwave_threshold": row.heatwave_threshold if layer.heatwave else None,
        "baseline_version": row.baseline_version, "detector_version": row.detector_version, "synthetic": row.synthetic,
    }


def zone_rows(zone, layer_key, start=None, end=None):
    rows = ZoneStatus.objects.filter(zone=zone, zone_revision=zone.revision, layer=layer_key)
    if start:
        rows = rows.filter(observation_date__gte=start)
    if end:
        rows = rows.filter(observation_date__lte=end)
    return rows.order_by("observation_date")


def latest_status(zone, layer_key, day=None):
    rows = zone_rows(zone, layer_key, end=day)
    return rows.filter(observation_date=day).first() if day else rows.last()


def zone_summary(request, zone):
    out = S.ZoneSerializer(zone, context={"request": request}).data
    out["statuses"] = {}
    for key, layer in L.LAYERS.items():
        row = latest_status(zone, key)
        out["statuses"][key] = status_payload(row, layer) | {"label": layer.label}
    return out


# ---------------------------------------------------------------- public

@extend_schema(responses=OpenApiTypes.OBJECT, tags=["meta"])
@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    last = ProcessingRun.objects.filter(status="SUCCEEDED").order_by("-finished_at").first()
    return Response({"status": "ok", "time": timezone.now(),
                     "last_processing_run": last.finished_at if last else None})


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["meta"])
@api_view(["GET"])
@permission_classes([AllowAny])
def plans(request):
    return Response({"plans": [S.plan_payload(p) for p in PLANS.values()], "currency": "MAD", "period_days": 30,
                     "payment_mode": settings.PAYMENT_MODE})


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["meta"])
@api_view(["GET"])
@permission_classes([AllowAny])
def meta(request):
    """Enumerations the frontend needs: layers, statuses, zone kinds."""
    return Response({
        "layers": [{"key": l.key, "label": l.label, "units": l.units, "anomaly": l.anomaly,
                    "has_bloom_polygons": l.events, "has_heatwaves": l.heatwave,
                    "display_range": l.display_range, "colormap": l.colormap} for l in L.LAYERS.values()],
        "statuses": [{"key": "NORMAL", "fr": "Normal", "ar": "عادي", "severity": 0},
                     {"key": "VIGILANCE", "fr": "Vigilance", "ar": "يقظة", "severity": 1},
                     {"key": "PRELEVEMENT_PRIORITAIRE", "fr": "Prélèvement prioritaire", "ar": "أخذ عينات ذو أولوية", "severity": 2},
                     {"key": "NO_DATA", "fr": "Pas de donnée récente", "ar": "لا توجد بيانات حديثة", "severity": None}],
        "zone_kinds": list(L.ZONE_KINDS), "channels": ["email", "whatsapp"], "disclaimer": DISCLAIMER,
        "min_zone_area_km2": S.MIN_ZONE_KM2,
    })


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["meta"])
@api_view(["GET"])
@permission_classes([AllowAny])
def regions(request):
    return Response({"regions": [{"id": str(a.id), "slug": a.slug, "name": a.name, "version": a.version,
                                  "bbox": a.bbox, "geometry": a.geometry}
                                 for a in Aoi.objects.filter(active=True).order_by("name")]})


# ---------------------------------------------------------------- auth

def token_payload(user):
    token, _ = Token.objects.get_or_create(user=user)
    workspace = getattr(user, "workspace", None)
    return {"token": token.key, "account": S.AccountSerializer(workspace).data if workspace else None}


@extend_schema(request=S.RegisterSerializer, responses=OpenApiTypes.OBJECT, tags=["auth"])
@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthThrottle])
def register(request):
    data = S.RegisterSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    v = data.validated_data
    try:
        with transaction.atomic():
            user = User.objects.create_user(username=v["email"], email=v["email"], first_name=v["name"],
                                            password=v["password"])
            Workspace.objects.create(user=user, organisation=v["organisation"], language=v["language"], channels=["email"])
    except IntegrityError:
        raise ApiError("duplicate_email", "An account already exists for this email.", 409)
    return Response(token_payload(user), status=status.HTTP_201_CREATED)


@extend_schema(request=S.LoginSerializer, responses=OpenApiTypes.OBJECT, tags=["auth"])
@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthThrottle])
def login(request):
    data = S.LoginSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    user = authenticate(request, username=data.validated_data["email"].casefold(),
                        password=data.validated_data["password"])
    if user is None:
        raise ApiError("invalid_credentials", "Email or password is incorrect.", 401)
    return Response(token_payload(user))


@extend_schema(request=None, responses={204: None}, tags=["auth"])
@api_view(["POST"])
def logout(request):
    Token.objects.filter(user=request.user).delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------- account

@extend_schema(request=S.AccountSerializer, responses=S.AccountSerializer, tags=["account"])
@api_view(["GET", "PATCH"])
def account(request):
    workspace = workspace_of(request)
    if request.method == "PATCH":
        data = S.AccountSerializer(workspace, data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        data.save()
    return Response(S.AccountSerializer(workspace).data)


@extend_schema(request=S.SubscriptionSerializer, responses=OpenApiTypes.OBJECT, tags=["account"])
@api_view(["POST", "DELETE"])
def subscription(request):
    """Simulated payment (PAYMENT_MODE=simulated), same rules as the checkout page."""
    workspace = workspace_of(request)
    if request.method == "DELETE":
        workspace.cancelled = True
        workspace.save(update_fields=["cancelled"])
        return Response(S.AccountSerializer(workspace).data)
    data = S.SubscriptionSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    if settings.PAYMENT_MODE != "simulated":
        raise ApiError("payment_unavailable", "Online payment is not enabled.", 503)
    plan = PLANS[data.validated_data["plan"]]
    with transaction.atomic():
        owner = Workspace.objects.select_for_update().get(pk=workspace.pk)
        if (owner.zones.count() > plan.zones or owner.zones.filter(size__gt=plan.maximum).exists()
                or owner.recipients.count() > plan.recipients or (plan.key == "essentiel" and len(owner.channels) > 1)):
            raise ApiError("plan_conflict", "Your zones, recipients or channels exceed this plan. Reduce them first.", 409)
        owner.plan, owner.expires_on, owner.cancelled = plan.key, timezone.localdate() + timedelta(days=30), False
        owner.save(update_fields=["plan", "expires_on", "cancelled"])
        payment = Payment.objects.create(workspace=owner, plan=plan.key, amount=plan.price)
    return Response({"invoice": str(payment.invoice), "amount_mad": payment.amount,
                     "account": S.AccountSerializer(owner).data}, status=status.HTTP_201_CREATED)


@extend_schema(request=S.RecipientSerializer, responses=S.RecipientSerializer(many=True), tags=["account"])
@api_view(["GET", "POST"])
def recipients(request):
    workspace = workspace_of(request)
    if request.method == "POST":
        plan = plan_of(request)
        data = S.RecipientSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        email = data.validated_data["email"]
        with transaction.atomic():
            locked = Workspace.objects.select_for_update().get(pk=workspace.pk)
            if locked.recipients.count() >= plan.recipients:
                raise ApiError("recipient_limit", f"Your plan allows {plan.recipients} extra recipient(s).", 409)
            if email == locked.user.email or locked.recipients.filter(email=email).exists():
                raise ApiError("duplicate_recipient", "This email already receives alerts.", 409)
            locked.recipients.create(email=email)
    return Response(S.RecipientSerializer(workspace.recipients.order_by("email"), many=True).data)


@extend_schema(responses={204: None}, tags=["account"])
@api_view(["DELETE"])
def recipient_detail(request, pk):
    get_object_or_404(workspace_of(request).recipients, pk=pk).delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(request=None, responses=OpenApiTypes.OBJECT, tags=["account"])
@api_view(["POST"])
@permission_classes([HasActivePlan])
def test_alert(request):
    workspace = workspace_of(request)
    results = send_test(request, workspace)
    workspace.last_test = timezone.now()
    workspace.save(update_fields=["last_test"])
    return Response({"results": {k: v.split(".")[-1] for k, v in results.items()}})


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["account"])
@api_view(["GET"])
@permission_classes([HasActivePlan])
def notifications(request):
    rows = StatusNotification.objects.filter(zone__workspace=workspace_of(request)).select_related("zone")[:100]
    return Response({"notifications": [{
        "id": n.id, "zone_id": n.zone_id, "zone_name": n.zone.name, "layer": n.layer,
        "date": n.observation_date.isoformat(), "previous_status": n.previous_status or None, "status": n.status,
        "created_at": n.created_at, "sent_at": n.sent_at, "outcome": n.outcome, "synthetic": n.synthetic,
    } for n in rows]})


# ---------------------------------------------------------------- zones

@extend_schema(responses=OpenApiTypes.OBJECT, tags=["zones"])
@api_view(["GET"])
@permission_classes([HasActivePlan])
def dashboard(request):
    """Every zone with its latest status per layer, most severe first."""
    zones = [zone_summary(request, z) for z in workspace_of(request).zones.order_by("name")]
    order = {"PRELEVEMENT_PRIORITAIRE": 0, "VIGILANCE": 1, "NORMAL": 2, "NO_DATA": 3}
    zones.sort(key=lambda z: (order[z["statuses"]["chl"]["status"]], z["name"].casefold()))
    return Response({"zones": zones, "disclaimer": DISCLAIMER})


@extend_schema(request=S.ZoneSerializer, responses=S.ZoneSerializer, tags=["zones"])
@api_view(["GET", "POST"])
@permission_classes([HasActivePlan])
def zones(request):
    workspace, plan = workspace_of(request), plan_of(request)
    if request.method == "POST":
        with transaction.atomic():
            locked = Workspace.objects.select_for_update().get(pk=workspace.pk)
            data = S.ZoneSerializer(data=request.data, context={"workspace": locked, "plan": plan, "request": request})
            data.is_valid(raise_exception=True)
            zone = data.save()
        return Response(zone_summary(request, zone), status=status.HTTP_201_CREATED)
    return Response({"zones": [S.ZoneSerializer(z, context={"request": request}).data
                               for z in workspace.zones.order_by("name")],
                     "limit": plan.zones})


@extend_schema(request=S.ZoneSerializer, responses=S.ZoneSerializer, tags=["zones"])
@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([HasActivePlan])
def zone_detail(request, pk):
    zone = my_zone(request, pk)
    if request.method == "DELETE":
        zone.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
    if request.method == "PATCH":
        data = S.ZoneSerializer(zone, data=request.data, partial=True,
                                context={"workspace": workspace_of(request), "plan": plan_of(request), "request": request})
        data.is_valid(raise_exception=True)
        zone = data.save()
    return Response(zone_summary(request, zone))


@extend_schema(parameters=[OpenApiParameter("date", str), OpenApiParameter("layer", str, enum=list(L.LAYERS))],
               responses=OpenApiTypes.OBJECT, tags=["zones"])
@api_view(["GET"])
@permission_classes([HasActivePlan])
def zone_status(request, pk):
    zone, layer = my_zone(request, pk), parse_layer(request)
    day = parse_day(request.query_params.get("date"), "date", None) if request.query_params.get("date") else None
    row = latest_status(zone, layer.key, day)
    return Response({"zone_id": zone.id, "zone_revision": zone.revision, "requested_date": day,
                     "disclaimer": DISCLAIMER, **status_payload(row, layer)})


@extend_schema(parameters=[OpenApiParameter("from", str), OpenApiParameter("to", str),
                           OpenApiParameter("layer", str, enum=list(L.LAYERS))],
               responses=OpenApiTypes.OBJECT, tags=["zones"])
@api_view(["GET"])
@permission_classes([HasActivePlan])
def zone_history(request, pk):
    zone, layer = my_zone(request, pk), parse_layer(request)
    start, end = parse_range(request, plan_of(request))
    rows = {r.observation_date: r for r in zone_rows(zone, layer.key, start, end)}
    return Response({"zone_id": zone.id, "layer": layer.key, "units": layer.units, "from": start, "to": end,
                     "disclaimer": DISCLAIMER,
                     "days": [{"date": d.isoformat(), **({k: v for k, v in status_payload(rows[d], layer).items() if k != "date"}
                                                         if d in rows else status_payload(None, layer))}
                              for d in days_between(start, end)]})


@extend_schema(parameters=[OpenApiParameter("from", str), OpenApiParameter("to", str)],
               responses=OpenApiTypes.OBJECT, tags=["zones"])
@api_view(["GET"])
@permission_classes([HasActivePlan])
def zone_alerts(request, pk):
    zone = my_zone(request, pk)
    start, end = parse_range(request, plan_of(request))
    alerts = (ZoneAlert.objects.filter(zone=zone, zone_revision=zone.revision, observation_date__range=(start, end),
                                       run__is_current=True).select_related("event").order_by("observation_date"))
    sent = {(n.layer, n.observation_date, n.status): n.sent_at
            for n in StatusNotification.objects.filter(zone=zone, observation_date__range=(start, end))}
    changes = []
    for key in L.LAYERS:
        previous = None
        for row in zone_rows(zone, key, end=end):
            if row.status == "NO_DATA":
                continue
            if previous is not None and row.status != previous and row.observation_date >= start:
                changes.append({"date": row.observation_date.isoformat(), "layer": key, "previous_status": previous,
                                "status": row.status, "notified_at": sent.get((key, row.observation_date, row.status)),
                                "synthetic": row.synthetic})
            previous = row.status
    changes.sort(key=lambda c: (c["date"], c["layer"]))
    return Response({"zone_id": zone.id, "from": start, "to": end, "disclaimer": DISCLAIMER,
                     "proximity": [{"id": str(a.id), "type": a.alert_type, "date": a.observation_date.isoformat(),
                                    "layer": a.layer, "event_id": str(a.event_id) if a.event_id else None,
                                    "event": event_feature(a.event) if a.event else None, "distance_m": a.distance_m,
                                    "intersects_buffer": a.intersects_buffer, "buffer_m": a.buffer_m,
                                    "coverage": a.coverage, "detector_version": a.detector_version} for a in alerts],
                     "status_changes": changes})


@extend_schema(parameters=[OpenApiParameter("from", str), OpenApiParameter("to", str)],
               responses={(200, "text/csv"): OpenApiTypes.BINARY}, tags=["zones"])
@api_view(["GET"])
@permission_classes([HasActivePlan])
def zone_export(request, pk):
    zone, plan = my_zone(request, pk), plan_of(request)
    if not plan.export:
        raise ApiError("export_not_in_plan", "CSV export is included in the Institution plan.", 403)
    start, end = parse_range(request, plan)
    response = HttpResponse(content_type="text/csv; charset=utf-8",
                            headers={"Content-Disposition": f'attachment; filename="algasat-zone-{zone.id}.csv"'})
    writer = csv.writer(response)
    writer.writerow(["date", "layer", "status", "raw_status", "coverage", "median_value", "units", "median_anomaly",
                     "share_above_q90", "share_above_q95", "near_candidate_bloom", "marine_heatwave", "synthetic"])
    for row in ZoneStatus.objects.filter(zone=zone, zone_revision=zone.revision,
                                         observation_date__range=(start, end)).order_by("observation_date", "layer"):
        writer.writerow([row.observation_date, row.layer, row.status, row.raw_status, row.coverage, row.median_value,
                         L.LAYERS[row.layer].units, row.median_ratio, row.share_above_q90, row.share_above_q95,
                         row.near_bloom, row.heatwave, row.synthetic])
    return response


# ---------------------------------------------------------------- monitoring areas (regional tiles)

def current_runs(aoi, layer_key, start, end):
    return {r.observation_date: r for r in ProcessingRun.objects.filter(
        aoi=aoi, layer=layer_key, observation_date__range=(start, end), status="SUCCEEDED", is_current=True)}


def coverage_entry(day, run):
    if run is None:
        return {"date": day.isoformat(), "coverage_status": "unknown", "coverage_fraction": None,
                "reason": "no_processed_observation"}
    return {"date": day.isoformat(), "coverage_status": run.coverage_status, "coverage_fraction": run.valid_coverage,
            "candidate_pixels": run.candidate_pixels, "notes": run.notes, "synthetic": run.synthetic}


def event_feature(event):
    return {"type": "Feature", "id": str(event.id), "geometry": event.geometry, "properties": {
        "date": event.observation_date.isoformat(), "area_km2": round(event.area_km2, 3),
        "pixel_count": event.pixel_count, "max_chl_mg_m3": event.max_value, "mean_anomaly_ratio": event.mean_ratio,
        "detector_version": event.detector_version, "source_asset_ids": event.source_asset_ids,
        "synthetic": event.quality.get("synthetic", False)}}


@extend_schema(parameters=[OpenApiParameter("layer", str, enum=list(L.LAYERS)), OpenApiParameter("from", str),
                           OpenApiParameter("to", str)], responses=OpenApiTypes.OBJECT, tags=["monitoring"])
@api_view(["GET"])
@permission_classes([HasActivePlan])
def area_dates(request, aoi_id):
    """Dates that have a processed observation (for date pickers)."""
    aoi, layer = get_object_or_404(Aoi, pk=aoi_id), parse_layer(request)
    start, end = parse_range(request, plan_of(request))
    runs = current_runs(aoi, layer.key, start, end)
    return Response({"aoi_id": str(aoi.id), "layer": layer.key,
                     "dates": [coverage_entry(d, runs[d]) for d in sorted(runs)]})


@extend_schema(parameters=[OpenApiParameter("date", str), OpenApiParameter("layer", str, enum=list(L.LAYERS))],
               responses=OpenApiTypes.OBJECT, tags=["monitoring"])
@api_view(["GET"])
@permission_classes([HasActivePlan])
def area_layers(request, aoi_id):
    aoi, layer = get_object_or_404(Aoi, pk=aoi_id), parse_layer(request)
    day = parse_day(request.query_params.get("date"), "date")
    run = current_runs(aoi, layer.key, day, day).get(day)
    body = {"aoi_id": str(aoi.id), "aoi_version": aoi.version, "layer": layer.key, "source_date": day.isoformat(),
            "disclaimer": DISCLAIMER, **coverage_entry(day, run), "layers": []}
    if run:
        body.update(baseline_version=str(run.baseline_id) if run.baseline_id else None,
                    detector_version=run.detector_version, source_asset_ids=run.source_asset_ids)
        for raster in run.rasters.order_by("kind"):
            w, s_, e, n = (round(v, 6) for v in raster.bounds)
            south_west_north_east = [[s_, w], [n, e]]
            body["layers"].append({
                "id": str(raster.id), "kind": raster.kind, "url": raster_url(request, raster),
                "format": "PNG" if raster.content_type == "image/png" else "COG", "crs": raster.crs,
                "bounds": raster.bounds, "leaflet_bounds": south_west_north_east, "units": raster.units,
                "nodata": raster.nodata, "width": raster.width, "height": raster.height, "legend": raster.legend})
    return Response(body)


@extend_schema(parameters=[OpenApiParameter("from", str), OpenApiParameter("to", str)],
               responses=OpenApiTypes.OBJECT, tags=["monitoring"])
@api_view(["GET"])
@permission_classes([HasActivePlan])
def area_blooms(request, aoi_id):
    aoi = get_object_or_404(Aoi, pk=aoi_id)
    start, end = parse_range(request, plan_of(request))
    runs = current_runs(aoi, "chl", start, end)
    events = BloomEvent.objects.filter(run__in=runs.values()).order_by("observation_date", "label")
    return Response({"type": "FeatureCollection", "aoi_id": str(aoi.id), "disclaimer": DISCLAIMER,
                     "features": [event_feature(e) for e in events],
                     "coverage": [coverage_entry(d, runs.get(d)) for d in days_between(start, end)]})


@extend_schema(responses={(200, "image/tiff"): OpenApiTypes.BINARY, (200, "image/png"): OpenApiTypes.BINARY},
               tags=["monitoring"])
@api_view(["GET"])
@permission_classes([HasActivePlan])
def raster(request, raster_id):
    item = get_object_or_404(RasterAsset, pk=raster_id)
    name = item.object_key.rsplit("/", 1)[-1]
    response = FileResponse(store().open(item.object_key), content_type=item.content_type,
                            filename=f"{item.observation_date}-{item.run.layer}-{name}")
    response["Cache-Control"] = "private, max-age=86400"
    response["X-Content-SHA256"] = item.sha256
    return response


# ---------------------------------------------------------------- site reports

def report_payload(request, report):
    out = {"id": str(report.id), "name": report.name, "zone_id": report.zone_id, "geometry": report.geometry,
           "period_start": report.period_start, "period_end": report.period_end, "layers": report.layers,
           "status": report.status, "error": report.error or None, "created_at": report.created_at,
           "finished_at": report.finished_at, "summary": report.summary or None, "pdf_url": None, "csv_url": None}
    if report.status == "SUCCEEDED":
        out["pdf_url"] = request.build_absolute_uri(reverse("api-site-report-file", args=[report.id, "pdf"]))
        out["csv_url"] = request.build_absolute_uri(reverse("api-site-report-file", args=[report.id, "csv"]))
    return out


@extend_schema(request=S.SiteReportRequestSerializer, responses=OpenApiTypes.OBJECT, tags=["site reports"])
@api_view(["GET", "POST"])
@permission_classes([HasActivePlan])
def site_reports(request):
    workspace = workspace_of(request)
    if request.method == "GET":
        return Response({"reports": [report_payload(request, r) for r in workspace.site_reports.all()[:50]]})
    data = S.SiteReportRequestSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    v = data.validated_data
    zone = my_zone(request, v["zone_id"]) if v.get("zone_id") else None
    geometry = zone_geojson(zone) if zone else S.ZoneSerializer(context={}).validate_geometry(v["geometry"])
    report = SiteReport.objects.create(workspace=workspace, zone=zone, name=v.get("name") or (zone.name if zone else "Zone"),
                                       geometry=geometry, period_start=v["period_start"], period_end=v["period_end"],
                                       layers=v["layers"], language=workspace.language)
    return Response(report_payload(request, report), status=status.HTTP_202_ACCEPTED)


@extend_schema(responses=OpenApiTypes.OBJECT, tags=["site reports"])
@api_view(["GET"])
@permission_classes([HasActivePlan])
def site_report_detail(request, report_id):
    return Response(report_payload(request, get_object_or_404(SiteReport, pk=report_id, workspace=workspace_of(request))))


@extend_schema(responses={(200, "application/pdf"): OpenApiTypes.BINARY, (200, "text/csv"): OpenApiTypes.BINARY},
               tags=["site reports"])
@api_view(["GET"])
@permission_classes([HasActivePlan])
def site_report_file(request, report_id, fmt):
    if fmt not in ("pdf", "csv"):
        raise ApiError("not_found", "Use /pdf or /csv.", 404)
    report = get_object_or_404(SiteReport, pk=report_id, workspace=workspace_of(request), status="SUCCEEDED")
    key, content_type = (report.pdf_key, "application/pdf") if fmt == "pdf" else (report.csv_key, "text/csv")
    return FileResponse(store().open(key), content_type=content_type, as_attachment=True,
                        filename=f"algasat-report-{report.period_start}-{report.period_end}.{fmt}")
