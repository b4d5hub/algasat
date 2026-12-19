"""Catalogue, processing outputs, zone statuses and site reports (handoff A3, B3).

Ownership: ingestion writes IngestionRun and RawAsset; processing writes the rest.
User zones live in portal.Zone (typed polygons). AOIs are regional tiles.
Geometries are GeoJSON in EPSG:4326; on PostgreSQL migration 0002 adds generated
PostGIS columns with GIST indexes.
"""
import uuid

from django.db import models
from django.db.models import Q

LAYER_CHOICES = [("chl", "Chlorophyll"), ("sst", "Sea temperature"), ("spm", "Suspended matter")]
STATUS_CHOICES = [("NO_DATA", "No data"), ("NORMAL", "Normal"), ("VIGILANCE", "Vigilance"),
                  ("PRELEVEMENT_PRIORITAIRE", "Prélèvement prioritaire")]


class Aoi(models.Model):
    """Versioned regional tile (EPSG:4326). Not a user zone."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(max_length=60)
    name = models.CharField(max_length=120)
    version = models.PositiveIntegerField(default=1)
    geometry = models.JSONField(help_text="GeoJSON MultiPolygon, EPSG:4326")
    bbox = models.JSONField(help_text="[west, south, east, north]")
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "aoi"
        constraints = [models.UniqueConstraint(fields=["slug", "version"], name="unique_aoi_slug_version")]

    def __str__(self):
        return f"{self.name} v{self.version}"


class IngestionRun(models.Model):
    STATUSES = [("RUNNING", "Running"), ("SUCCEEDED", "Succeeded"), ("FAILED", "Failed"), ("UNAVAILABLE", "Unavailable")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    aoi = models.ForeignKey(Aoi, on_delete=models.PROTECT, related_name="ingestion_runs")
    dataset_id = models.CharField(max_length=160)
    observation_date = models.DateField()
    status = models.CharField(max_length=12, choices=STATUSES)
    attempts = models.PositiveSmallIntegerField(default=0)
    bytes = models.BigIntegerField(null=True, blank=True)
    asset = models.ForeignKey("RawAsset", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    error = models.TextField(blank=True)
    started_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ingestion_run"
        indexes = [models.Index(fields=["dataset_id", "aoi", "observation_date"])]


class IngestionLock(models.Model):
    """Prevents parallel duplicate downloads of one logical request."""

    key = models.CharField(max_length=64, primary_key=True)
    acquired_at = models.DateTimeField()

    class Meta:
        db_table = "ingestion_lock"


class RawAsset(models.Model):
    asset_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ingestion_run = models.ForeignKey(IngestionRun, null=True, blank=True, on_delete=models.SET_NULL, related_name="assets")
    aoi = models.ForeignKey(Aoi, on_delete=models.PROTECT, related_name="raw_assets")
    dataset_id = models.CharField(max_length=160)
    dataset_version = models.CharField(max_length=60)
    provider_metadata = models.JSONField(default=dict, blank=True)
    observation_date = models.DateField()
    original_time = models.CharField(max_length=80, blank=True)
    fetched_at = models.DateTimeField()
    variables = models.JSONField()
    units = models.JSONField(default=dict)
    attributes = models.JSONField(default=dict, blank=True)
    variable_set_hash = models.CharField(max_length=64)
    bbox = models.JSONField()
    grid = models.JSONField(default=dict)
    coverage = models.FloatField(null=True, blank=True)
    bucket = models.CharField(max_length=63, default="algasat-data")
    object_key = models.CharField(max_length=512)
    sha256 = models.CharField(max_length=64)
    format = models.CharField(max_length=16, default="NetCDF")
    status = models.CharField(max_length=12, default="READY", choices=[("READY", "Ready")])
    synthetic = models.BooleanField(default=False, help_text="Demo fixture, not satellite data")

    class Meta:
        db_table = "raw_asset"
        indexes = [models.Index(fields=["dataset_id", "aoi", "observation_date", "status"])]
        constraints = [models.UniqueConstraint(
            fields=["dataset_id", "dataset_version", "observation_date", "aoi", "variable_set_hash", "sha256"],
            name="unique_raw_asset_revision")]


class BaselineVersion(models.Model):
    KINDS = [("monthly", "Monthly quantiles"), ("doy_p90", "Day-of-year 90th percentile (heatwaves)")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    aoi = models.ForeignKey(Aoi, on_delete=models.PROTECT, related_name="baselines")
    layer = models.CharField(max_length=3, choices=LAYER_CHOICES)
    kind = models.CharField(max_length=8, choices=KINDS, default="monthly")
    month = models.PositiveSmallIntegerField(null=True, blank=True)
    cutoff_date = models.DateField(help_text="Only observations strictly before this date were used")
    period_start = models.DateField(null=True, blank=True)
    period_end = models.DateField(null=True, blank=True)
    dataset_ids = models.JSONField()
    source_asset_ids = models.JSONField()
    settings = models.JSONField()
    sample_counts = models.JSONField()
    grid = models.JSONField(default=dict)
    bucket = models.CharField(max_length=63)
    object_key = models.CharField(max_length=512)
    version_key = models.CharField(max_length=64, unique=True)
    synthetic = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "baseline_version"
        indexes = [models.Index(fields=["aoi", "layer", "kind", "month", "cutoff_date"])]


class ProcessingRun(models.Model):
    STATUSES = [("RUNNING", "Running"), ("SUCCEEDED", "Succeeded"), ("FAILED", "Failed")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run_key = models.CharField(max_length=64, unique=True)
    aoi = models.ForeignKey(Aoi, on_delete=models.PROTECT, related_name="processing_runs")
    layer = models.CharField(max_length=3, choices=LAYER_CHOICES)
    observation_date = models.DateField()
    status = models.CharField(max_length=12, choices=STATUSES)
    attempts = models.PositiveSmallIntegerField(default=1)
    started_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True, blank=True)
    source_asset_ids = models.JSONField()
    baseline = models.ForeignKey(BaselineVersion, null=True, blank=True, on_delete=models.PROTECT, related_name="runs")
    detector_version = models.CharField(max_length=40)
    settings = models.JSONField()
    output_keys = models.JSONField(default=dict)
    error = models.TextField(blank=True)
    water_pixels = models.PositiveIntegerField(null=True, blank=True)
    valid_pixels = models.PositiveIntegerField(null=True, blank=True)
    candidate_pixels = models.PositiveIntegerField(null=True, blank=True)
    valid_coverage = models.FloatField(null=True, blank=True)
    coverage_status = models.CharField(max_length=10, blank=True)
    notes = models.JSONField(default=list, blank=True)
    synthetic = models.BooleanField(default=False)
    is_current = models.BooleanField(default=False)

    class Meta:
        db_table = "processing_run"
        indexes = [models.Index(fields=["aoi", "layer", "observation_date", "is_current"])]


class RasterAsset(models.Model):
    KINDS = [("value_cog", "Layer value"), ("anomaly_cog", "Anomaly class"), ("anomaly_ratio_cog", "Anomaly ratio"),
             ("anomaly_delta_cog", "Anomaly difference"), ("value_png", "Value preview"),
             ("anomaly_png", "Anomaly preview")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = models.ForeignKey(ProcessingRun, on_delete=models.CASCADE, related_name="rasters")
    kind = models.CharField(max_length=24, choices=KINDS)
    observation_date = models.DateField()
    bucket = models.CharField(max_length=63)
    object_key = models.CharField(max_length=512)
    sha256 = models.CharField(max_length=64)
    content_type = models.CharField(max_length=40, default="image/tiff")
    crs = models.CharField(max_length=32)
    transform = models.JSONField()
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    bounds = models.JSONField()
    nodata = models.CharField(max_length=16)
    units = models.CharField(max_length=32, blank=True)
    legend = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "raster_asset"
        constraints = [models.UniqueConstraint(fields=["run", "kind"], name="unique_raster_per_run_kind")]


class BloomEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = models.ForeignKey(ProcessingRun, on_delete=models.CASCADE, related_name="events")
    aoi = models.ForeignKey(Aoi, on_delete=models.PROTECT, related_name="events")
    label = models.PositiveIntegerField()
    observation_date = models.DateField()
    geometry = models.JSONField()
    area_km2 = models.FloatField()
    pixel_count = models.PositiveIntegerField()
    source_resolution = models.JSONField()
    max_value = models.FloatField()
    mean_ratio = models.FloatField()
    detector_version = models.CharField(max_length=40)
    quality = models.JSONField(default=dict)
    source_asset_ids = models.JSONField()

    class Meta:
        db_table = "bloom_event"
        constraints = [models.UniqueConstraint(fields=["run", "label"], name="unique_event_label_per_run")]
        indexes = [models.Index(fields=["aoi", "observation_date"])]


class ZoneAlert(models.Model):
    """Candidate-bloom proximity (or unknown coverage) record; an input to the zone status."""

    TYPES = [("candidate_bloom_proximity", "Candidate bloom near zone"), ("unknown_coverage", "No valid observation")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    zone = models.ForeignKey("portal.Zone", on_delete=models.CASCADE, related_name="processing_alerts")
    zone_revision = models.PositiveIntegerField()
    event = models.ForeignKey(BloomEvent, null=True, blank=True, on_delete=models.CASCADE, related_name="alerts")
    run = models.ForeignKey(ProcessingRun, on_delete=models.CASCADE, related_name="alerts")
    layer = models.CharField(max_length=3, choices=LAYER_CHOICES)
    observation_date = models.DateField()
    alert_type = models.CharField(max_length=32, choices=TYPES)
    distance_m = models.FloatField(null=True, blank=True)
    intersects_buffer = models.BooleanField(default=False)
    buffer_m = models.PositiveIntegerField()
    coverage = models.FloatField(null=True, blank=True)
    detector_version = models.CharField(max_length=40)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "zone_alert"
        constraints = [
            models.UniqueConstraint(fields=["zone", "zone_revision", "event", "observation_date", "detector_version"],
                                    condition=Q(event__isnull=False), name="unique_zone_event_alert"),
            models.UniqueConstraint(fields=["zone", "zone_revision", "run", "alert_type"],
                                    condition=Q(event__isnull=True), name="unique_zone_run_coverage_alert"),
        ]


class ZoneStatus(models.Model):
    """One status per zone, zone revision, date and layer (B2.3)."""

    id = models.BigAutoField(primary_key=True)
    zone = models.ForeignKey("portal.Zone", on_delete=models.CASCADE, related_name="statuses")
    zone_revision = models.PositiveIntegerField()
    observation_date = models.DateField()
    layer = models.CharField(max_length=3, choices=LAYER_CHOICES)
    run = models.ForeignKey(ProcessingRun, null=True, blank=True, on_delete=models.CASCADE, related_name="zone_statuses")
    status = models.CharField(max_length=24, choices=STATUS_CHOICES, help_text="After 3-valid-day smoothing")
    raw_status = models.CharField(max_length=24, choices=STATUS_CHOICES, help_text="That day alone")
    reasons = models.JSONField(default=list)
    coverage = models.FloatField(null=True, blank=True)
    water_pixels = models.PositiveIntegerField(default=0)
    valid_pixels = models.PositiveIntegerField(default=0)
    baseline_fraction = models.FloatField(default=0.0, help_text="Share of zone water pixels with an accepted baseline")
    share_above_q90 = models.FloatField(null=True, blank=True)
    share_above_q95 = models.FloatField(null=True, blank=True)
    median_ratio = models.FloatField(null=True, blank=True, help_text="CHL/SPM: value/Q50; SST: value-Q50 (degC)")
    median_value = models.FloatField(null=True, blank=True)
    median_q50 = models.FloatField(null=True, blank=True)
    median_q90 = models.FloatField(null=True, blank=True)
    median_q95 = models.FloatField(null=True, blank=True)
    cluster_pixels = models.PositiveIntegerField(default=0)
    near_bloom = models.BooleanField(default=False)
    heatwave = models.BooleanField(default=False)
    heatwave_threshold = models.FloatField(null=True, blank=True)
    baseline_version = models.CharField(max_length=40, blank=True)
    detector_version = models.CharField(max_length=40)
    synthetic = models.BooleanField(default=False)
    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "zone_status"
        ordering = ["zone_id", "layer", "observation_date"]
        constraints = [models.UniqueConstraint(fields=["zone", "zone_revision", "observation_date", "layer"],
                                               name="unique_zone_status")]
        indexes = [models.Index(fields=["zone", "layer", "observation_date"])]


class SiteReport(models.Model):
    STATUSES = [("QUOTE", "Quote requested"), ("PENDING", "Pending"), ("RUNNING", "Running"),
                ("SUCCEEDED", "Succeeded"), ("FAILED", "Failed")]
    enquiry = models.OneToOneField("portal.PilotEnquiry", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="report")
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey("portal.Workspace", on_delete=models.CASCADE, related_name="site_reports")
    zone = models.ForeignKey("portal.Zone", null=True, blank=True, on_delete=models.SET_NULL, related_name="site_reports")
    name = models.CharField(max_length=120)
    geometry = models.JSONField()
    period_start = models.DateField()
    period_end = models.DateField()
    layers = models.JSONField()
    language = models.CharField(max_length=2, default="fr")
    status = models.CharField(max_length=10, choices=STATUSES, default="PENDING")
    error = models.TextField(blank=True)
    summary = models.JSONField(default=dict, blank=True)
    csv_key = models.CharField(max_length=512, blank=True)
    pdf_key = models.CharField(max_length=512, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "site_report"
        ordering = ["-created_at"]
