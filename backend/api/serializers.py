from django.conf import settings
from django.contrib.auth import get_user_model, password_validation
from pyproj import Geod
from rest_framework import serializers
from shapely.geometry import mapping, shape
from shapely.validation import explain_validity

from billing.services import PLANS, active_plan
from monitor.services.zones import on_land
from portal.models import Recipient, Workspace, Zone
from processing import layers as L
from processing.zones import aoi_for, zone_buffer_m, zone_geojson

User = get_user_model()
GEOD = Geod(ellps="WGS84")
MIN_ZONE_KM2 = 4.0      # below this a 1 km grid has too few pixels for a status
MAX_VERTICES = 500


def plan_payload(plan):
    if plan is None:
        return None
    return {"key": plan.key, "name": plan.name, "price_mad": plan.price, "zones": plan.zones,
            "max_zone_size_km": plan.maximum, "max_zone_area_km2": plan.maximum ** 2,
            "extra_recipients": plan.recipients, "history_days": settings.PLAN_HISTORY_DAYS.get(plan.key, 7),
            "export": plan.export, "channels": 1 if plan.key == "essentiel" else 2}


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(max_length=256, write_only=True, trim_whitespace=False)
    name = serializers.CharField(max_length=120)
    organisation = serializers.CharField(max_length=120)
    language = serializers.ChoiceField(choices=["fr", "ar"], default="fr")

    def validate_email(self, value):
        value = value.casefold()
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("An account already exists for this email.", code="duplicate")
        return value

    def validate(self, data):
        candidate = User(username=data["email"], email=data["email"], first_name=data["name"])
        try:
            password_validation.validate_password(data["password"], candidate)
        except Exception as error:  # django ValidationError
            raise serializers.ValidationError({"password": list(getattr(error, "messages", [str(error)]))})
        return data


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False, write_only=True)


class AccountSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)
    name = serializers.CharField(source="user.get_full_name", read_only=True)
    channels = serializers.ListField(child=serializers.ChoiceField(choices=["email", "whatsapp", "telegram"]), allow_empty=False)
    whatsapp_number = serializers.RegexField(r"^\+[1-9]\d{7,14}$", allow_blank=True, required=False)
    plan = serializers.SerializerMethodField()
    plan_expires_on = serializers.DateField(source="expires_on", read_only=True)

    class Meta:
        model = Workspace
        fields = ["email", "name", "organisation", "language", "channels", "whatsapp_number", "plan",
                  "plan_expires_on", "cancelled"]
        read_only_fields = ["cancelled"]

    def get_plan(self, obj):
        return plan_payload(active_plan(obj))

    def validate(self, data):
        plan = active_plan(self.instance)
        channels = data.get("channels", self.instance.channels)
        number = data.get("whatsapp_number", self.instance.whatsapp_number)
        if "channels" in data:
            if plan is None:
                raise serializers.ValidationError({"channels": ["An active plan is required to set alert channels."]})
            if plan.key == "essentiel" and len(set(channels)) != 1:
                raise serializers.ValidationError({"channels": ["The Essentiel plan has exactly one channel."]})
        if "whatsapp" in channels and not number:
            raise serializers.ValidationError({"whatsapp_number": ["Required when WhatsApp is a channel."]})
        if "channels" in data:
            data["channels"] = sorted(set(channels))
        return data


class RecipientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Recipient
        fields = ["id", "email"]

    def validate_email(self, value):
        return value.casefold()


class SubscriptionSerializer(serializers.Serializer):
    plan = serializers.ChoiceField(choices=list(PLANS))


def on_land_share(geom, steps=6):
    """Share of a grid of sample points inside the polygon that fall on land (frontend land.json)."""
    from shapely.geometry import Point
    w, s, e, n = geom.bounds
    points = [Point(w + (e - w) * (i + .5) / steps, s + (n - s) * (j + .5) / steps)
              for i in range(steps) for j in range(steps)]
    points = [p for p in points if geom.contains(p)] or [geom.representative_point()]
    return sum(on_land(p.y, p.x) for p in points) / len(points)


def geodesic_area_km2(geom):
    return abs(GEOD.geometry_area_perimeter(geom)[0]) / 1e6


class ZoneSerializer(serializers.ModelSerializer):
    geometry = serializers.JSONField(help_text="GeoJSON Polygon, EPSG:4326 [lon, lat]")
    area_km2 = serializers.SerializerMethodField()
    region = serializers.SerializerMethodField()
    buffer_m = serializers.IntegerField(min_value=500, max_value=50000, required=False, allow_null=True)
    effective_buffer_m = serializers.SerializerMethodField()

    class Meta:
        model = Zone
        fields = ["id", "name", "kind", "geometry", "area_km2", "buffer_m", "effective_buffer_m", "region",
                  "revision", "latitude", "longitude"]
        read_only_fields = ["id", "revision", "latitude", "longitude"]

    def to_representation(self, obj):
        data = super().to_representation(obj)
        data["geometry"] = zone_geojson(obj)
        return data

    def get_area_km2(self, obj):
        from processing.zones import zone_polygon
        return round(geodesic_area_km2(zone_polygon(obj)), 3)

    def get_effective_buffer_m(self, obj):
        return zone_buffer_m(obj)

    def get_region(self, obj):
        from processing.zones import zone_aoi
        aoi = zone_aoi(obj)
        return {"id": str(aoi.id), "slug": aoi.slug, "name": aoi.name} if aoi else None

    def validate_geometry(self, value):
        if not isinstance(value, dict) or value.get("type") != "Polygon":
            raise serializers.ValidationError("Send a GeoJSON Polygon.", code="not_polygon")
        try:
            geom = shape(value)
        except Exception:  # noqa: BLE001
            raise serializers.ValidationError("Invalid GeoJSON coordinates.", code="invalid")
        if len(geom.exterior.coords) > MAX_VERTICES:
            raise serializers.ValidationError(f"At most {MAX_VERTICES} vertices.", code="too_many_vertices")
        w, s, e, n = geom.bounds
        if not (-180 <= w <= 180 and -180 <= e <= 180 and -90 <= s <= 90 and -90 <= n <= 90):
            raise serializers.ValidationError("Coordinates must be [longitude, latitude] in degrees.", code="invalid")
        if not geom.is_valid:
            raise serializers.ValidationError(f"Invalid polygon: {explain_validity(geom)}", code="invalid_polygon")
        if aoi_for(geom) is None:
            raise serializers.ValidationError("The zone must lie entirely inside a supported region.",
                                              code="outside_supported_region")
        if on_land_share(geom) >= 0.5:
            raise serializers.ValidationError("The zone is mostly on land; draw it on the sea.", code="on_land")
        return mapping(geom)

    def validate(self, data):
        workspace = self.context["workspace"]
        plan = self.context["plan"]
        if "geometry" in data:
            area = geodesic_area_km2(shape(data["geometry"]))
            if area < MIN_ZONE_KM2:
                raise serializers.ValidationError({"geometry": [f"Zone area must be at least {MIN_ZONE_KM2} km²."]})
            if area > plan.maximum ** 2:
                raise serializers.ValidationError({"geometry": [f"Your plan allows zones up to {plan.maximum ** 2} km²."]})
        if self.instance is None and workspace.zones.count() >= plan.zones:
            raise serializers.ValidationError({"non_field_errors": [f"Your plan allows {plan.zones} zone(s)."]},
                                              code="zone_limit")
        return data

    def _apply_geometry(self, zone, geometry):
        geom = shape(geometry)
        c = geom.centroid
        zone.geometry = geometry
        zone.latitude, zone.longitude = round(c.y, 6), round(c.x, 6)
        side = geodesic_area_km2(geom) ** 0.5
        zone.size = max(1, min(int(round(side)), 32000))

    def create(self, data):
        zone = Zone(workspace=self.context["workspace"], name=data["name"], kind=data.get("kind", "farm"),
                    buffer_m=data.get("buffer_m"))
        self._apply_geometry(zone, data["geometry"])
        zone.save()
        return zone

    def update(self, zone, data):
        for key in ("name", "kind", "buffer_m"):
            if key in data:
                setattr(zone, key, data[key])
        if "geometry" in data and data["geometry"] != zone_geojson(zone):
            self._apply_geometry(zone, data["geometry"])
            zone.revision += 1
            zone.baseline = "pending"
        elif "buffer_m" in data:
            zone.revision += 1   # proximity depends on the buffer: recompute statuses
        zone.save()
        return zone


class SiteReportRequestSerializer(serializers.Serializer):
    zone_id = serializers.IntegerField(required=False)
    geometry = serializers.JSONField(required=False, help_text="GeoJSON Polygon when no zone_id")
    name = serializers.CharField(max_length=120, required=False)
    period_start = serializers.DateField()
    period_end = serializers.DateField()
    layers = serializers.ListField(child=serializers.ChoiceField(choices=list(L.LAYERS)), default=list(L.LAYERS))

    def validate(self, data):
        if not data.get("zone_id") and not data.get("geometry"):
            raise serializers.ValidationError({"geometry": ["Give zone_id or geometry."]})
        if data["period_end"] < data["period_start"]:
            raise serializers.ValidationError({"period_end": ["Must not be before period_start."]})
        if (data["period_end"] - data["period_start"]).days > 366 * 15:
            raise serializers.ValidationError({"period_end": ["At most 15 years."]})
        return data
