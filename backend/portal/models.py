import secrets
import uuid

from django.conf import settings
from django.core.validators import FileExtensionValidator
from django.db import models


def link_code():
    return secrets.token_urlsafe(12)


class Workspace(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="workspace")
    organisation = models.CharField(max_length=120)
    plan = models.CharField(max_length=20, blank=True)
    expires_on = models.DateField(null=True, blank=True)
    cancelled = models.BooleanField(default=False)
    profile = models.JSONField(default=dict, blank=True)
    language = models.CharField(max_length=2, default="fr")
    channels = models.JSONField(default=list)
    telegram_code = models.CharField(max_length=32, default=link_code, unique=True)
    telegram_chat_id = models.CharField(max_length=32, blank=True)
    whatsapp_number = models.CharField(max_length=20, blank=True, help_text="E.164, e.g. +212600000000")
    setup_complete = models.BooleanField(default=False)
    last_test = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.organisation


class Zone(models.Model):
    alerts_enabled = models.BooleanField(default=True)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="zones")
    name = models.CharField(max_length=80)
    latitude = models.FloatField()
    longitude = models.FloatField()
    size = models.PositiveSmallIntegerField()
    KINDS = [("farm", "Farm"), ("desalination_intake", "Desalination intake"),
             ("coastal_site", "Coastal site"), ("project_site", "Project site")]
    kind = models.CharField(max_length=24, choices=KINDS, default="farm")
    geometry = models.JSONField(null=True, blank=True,
                                help_text="User-drawn GeoJSON Polygon (EPSG:4326). Empty = square from latitude, longitude, size")
    buffer_m = models.PositiveIntegerField(null=True, blank=True, help_text="Empty = default proximity buffer")
    baseline = models.CharField(max_length=16, default="pending", choices=[
        ("pending", "En préparation"), ("ready", "Prête"), ("insufficient", "Historique insuffisant"),
    ])
    geometry_changed = models.DateField(null=True, blank=True)
    geometry_edits = models.PositiveSmallIntegerField(default=0)
    revision = models.PositiveIntegerField(default=1, editable=False)

    def __str__(self):
        return self.name


class Observation(models.Model):
    alert_read = models.BooleanField(default=False)
    zone = models.ForeignKey(Zone, on_delete=models.CASCADE, related_name="observations")
    revision = models.PositiveIntegerField(default=1)
    date = models.DateField()
    chlorophyll = models.FloatField(null=True)
    quality = models.FloatField(null=True)
    median = models.FloatField(null=True)
    lower = models.FloatField(null=True)
    upper = models.FloatField(null=True)
    status = models.CharField(max_length=12, choices=[
        ("normal", "Normal"), ("watch", "Vigilance"), ("priority", "Prélèvement prioritaire"),
    ])
    bulletin_fr = models.TextField(blank=True)
    bulletin_ar = models.TextField(blank=True)

    class Meta:
        ordering = ["-date"]
        constraints = [models.UniqueConstraint(fields=["zone", "revision", "date"], name="unique_zone_revision_date")]


class Recipient(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="recipients")
    email = models.EmailField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["workspace", "email"], name="unique_recipient_email")]


class Payment(models.Model):
    invoice = models.UUIDField(default=uuid.uuid4, unique=True)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE)
    plan = models.CharField(max_length=20)
    amount = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class PipelineRun(models.Model):
    completed_at = models.DateTimeField()


class AlertLog(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE)
    channel = models.CharField(max_length=12)
    outcome = models.CharField(max_length=12)
    created_at = models.DateTimeField(auto_now_add=True)


class SiteReport(models.Model):
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="reports")
    site = models.CharField(max_length=120)
    period = models.CharField(max_length=40, blank=True, help_text="Ex. 2021 – 2025")
    thumbnail = models.FileField(upload_to="thumbnails/%Y/%m/", blank=True,
                                 validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp"])])
    date = models.DateField()
    pdf = models.FileField(upload_to="reports/%Y/%m/", blank=True, validators=[FileExtensionValidator(["pdf"])])

    class Meta:
        ordering = ["-date", "-pk"]

    def __str__(self):
        return f"{self.site} — {self.date}"


class PilotEnquiry(models.Model):
    name = models.CharField(max_length=120)
    email = models.EmailField()
    organisation = models.CharField(max_length=160, blank=True)
    message = models.TextField(max_length=3000)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.organisation or self.name} — {self.created_at:%Y-%m-%d}"
