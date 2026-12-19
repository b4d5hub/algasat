"""Outbox of zone status changes. Processing writes rows; the alerts module sends them."""
from django.db import models


class StatusNotification(models.Model):
    zone = models.ForeignKey("portal.Zone", on_delete=models.CASCADE, related_name="notifications")
    layer = models.CharField(max_length=3)
    observation_date = models.DateField()
    previous_status = models.CharField(max_length=24, blank=True)
    status = models.CharField(max_length=24)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    outcome = models.JSONField(default=dict, blank=True, help_text="channel -> sent / failed / unavailable")
    synthetic = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["zone", "layer", "observation_date", "status"],
                                               name="unique_status_notification")]
