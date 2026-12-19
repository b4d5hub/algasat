from django.contrib import admin

from . import models


@admin.register(models.Aoi)
class AoiAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "version", "active", "created_at")


@admin.register(models.IngestionRun)
class IngestionRunAdmin(admin.ModelAdmin):
    list_display = ("observation_date", "dataset_id", "aoi", "status", "attempts", "bytes", "finished_at")
    list_filter = ("status", "dataset_id")


@admin.register(models.RawAsset)
class RawAssetAdmin(admin.ModelAdmin):
    list_display = ("observation_date", "dataset_id", "aoi", "fetched_at", "status", "synthetic")
    list_filter = ("dataset_id", "status", "synthetic")


@admin.register(models.BaselineVersion)
class BaselineAdmin(admin.ModelAdmin):
    list_display = ("aoi", "layer", "kind", "month", "cutoff_date", "created_at", "synthetic")
    list_filter = ("layer", "kind")


@admin.register(models.ProcessingRun)
class ProcessingRunAdmin(admin.ModelAdmin):
    list_display = ("observation_date", "layer", "aoi", "status", "coverage_status", "valid_coverage",
                    "candidate_pixels", "is_current", "synthetic")
    list_filter = ("layer", "status", "is_current", "synthetic")


@admin.register(models.BloomEvent)
class BloomEventAdmin(admin.ModelAdmin):
    list_display = ("observation_date", "aoi", "area_km2", "pixel_count")


@admin.register(models.ZoneStatus)
class ZoneStatusAdmin(admin.ModelAdmin):
    list_display = ("observation_date", "zone", "layer", "status", "raw_status", "coverage", "synthetic")
    list_filter = ("layer", "status")


@admin.register(models.ZoneAlert)
class ZoneAlertAdmin(admin.ModelAdmin):
    list_display = ("observation_date", "zone", "alert_type", "distance_m")


@admin.register(models.SiteReport)
class SiteReportAdmin(admin.ModelAdmin):
    list_display = ("created_at", "name", "workspace", "status", "period_start", "period_end")
    list_filter = ("status",)
    actions = ("approve_quotes",)

    @admin.action(description="Queue reports for accepted quotes", permissions=["change"])
    def approve_quotes(self, request, queryset):
        count = queryset.filter(status="QUOTE").update(status="PENDING")
        self.message_user(request, f"{count} report(s) queued.")
