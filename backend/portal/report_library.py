"""One customer library for uploaded documents and processing jobs."""
from types import SimpleNamespace

from django.db import transaction
from django.utils import timezone

from processing.models import SiteReport as ReportJob
from processing.zones import square, zone_geojson
from shapely.geometry import mapping

from .models import PilotEnquiry, SiteReport, Workspace


@transaction.atomic
def request_quote(user, name, organisation, form):
    data = form.cleaned_data
    workspace, _ = Workspace.objects.get_or_create(
        user=user, defaults={"organisation": organisation or name[:120], "language": form.lang, "channels": ["email"]})
    zone = form.saved.get(data["zone"])
    geometry = zone_geojson(zone) if zone else mapping(square(data["latitude"], data["longitude"], data["size"]))
    enquiry = PilotEnquiry.objects.create(name=name[:120], email=user.email, organisation=organisation,
                                          message=form.description())
    return ReportJob.objects.create(
        workspace=workspace, enquiry=enquiry, status="QUOTE", zone=zone, geometry=geometry,
        name=zone.name if zone else f"{data['latitude']:.5f}, {data['longitude']:.5f}",
        period_start=data["start"], period_end=data["end"], layers=data["layers"], language=form.lang)


def customer_reports(workspace, limit=None):
    if not workspace:
        return []
    uploads = SiteReport.objects.filter(workspace=workspace)
    jobs = workspace.site_reports.defer("summary", "geometry", "error")
    entries = list(uploads[:limit])
    for job in jobs[:limit]:
        ready = job.status == "SUCCEEDED" and bool(job.pdf_key)
        label = {"QUOTE": "order.requested", "FAILED": "order.failed"}.get(job.status, "dash.progress")
        entries.append(SimpleNamespace(
            pk=job.pk, site=job.name, period=f"{job.period_start:%d/%m/%Y} – {job.period_end:%d/%m/%Y}",
            date=timezone.localdate(job.created_at), pdf=ready, csv=ready and bool(job.csv_key),
            label=label, failed=job.status == "FAILED", job_status=job.status))
    return sorted(entries, key=lambda entry: entry.date, reverse=True)[:limit]
