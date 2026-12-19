from django.contrib import admin

from .models import PilotEnquiry, AlertLog, Observation, Payment, PipelineRun, Recipient, SiteReport, Workspace, Zone

admin.site.site_header = "AlgaSat"
admin.site.register([Workspace, Zone, Observation, Recipient, Payment, PipelineRun, AlertLog])


@admin.register(SiteReport)
class SiteReportAdmin(admin.ModelAdmin):
    list_display = ("site", "workspace", "date")
    search_fields = ("site", "workspace__organisation")


@admin.register(PilotEnquiry)
class PilotEnquiryAdmin(admin.ModelAdmin):
    list_display = ("name", "organisation", "email", "created_at")
    search_fields = ("name", "organisation", "email")
    readonly_fields = ("created_at",)
