"""Per-zone alerts derived from current-revision usable observations."""
from datetime import timedelta

from django.core.paginator import Paginator
from django.http import Http404
from django.utils import timezone

from monitor.services.ingest import usable
from .bulletins import demo_rows, normalize

LABELS = {"priority": "dash.priority", "watch": "status.watch", "normal": "feed.resolved"}


def demo_events(request, items):
    # Historical incidents in the illustrative workspace have explicit closure states.
    closed = {(1, "2026-12-17"), (3, "2026-12-15"), (2, "2026-12-13")}
    for row in demo_rows(items, request.language):
        if not row.zone.alerts_enabled:
            continue
        if (row.zone.pk, row.date.isoformat()) in closed:
            row.status = "normal"
        elif row.date != items[0]["last"].date or row.status not in ("priority", "watch"):
            continue
        row.has_bulletin = True
        yield row


def workspace_events(request, items):
    active = {item["zone"].pk: item for item in items if item["zone"].alerts_enabled}
    if not request.plan.history:
        for item in active.values():
            if item["status"] in ("priority", "watch"):
                yield item["last"]
        return

    observations = usable().filter(
        zone__workspace=request.workspace, zone_id__in=active, zone__baseline="ready",
        date__gte=timezone.localdate() - timedelta(days=59),
    ).select_related("zone").order_by("zone_id", "date")
    # Each consecutive run of elevated readings is one event. A gap is not a resolution.
    ongoing = {}
    for row in observations:
        if row.status in ("priority", "watch"):
            ongoing[row.zone_id] = row
        elif row.status == "normal" and row.zone_id in ongoing:
            event = ongoing.pop(row.zone_id)
            event.status = "normal"
            yield event
    for pk, row in ongoing.items():
        if active[pk]["status"] in ("priority", "watch"):
            yield row


def alert_context(request, items, demo):
    query = request.GET
    oldest = query.get("order") == "asc"
    rows = list(demo_events(request, items) if demo else workspace_events(request, items))
    counts = dict.fromkeys(LABELS, 0)
    for row in rows:
        row.key = f"{row.zone.pk}-{row.date.isoformat()}"
        row.label = LABELS[row.status]
        counts[row.status] += 1
        if demo:
            row.alert_read = request.session.get("read_" + row.key, False)
        else:
            row.has_bulletin = bool(row.bulletin_fr or row.bulletin_ar)
        if row.status == "normal":
            row.title, row.message, row.detail = "feed.back", "feed.resolved", "feed.cleared"
        elif row.upper is not None and row.chlorophyll > row.upper:
            row.title, row.message, row.detail = "feed.title", "feed.threshold", "feed.above"
        else:
            row.title, row.message, row.detail = "feed.monitor", row.label, "feed.check"
        row.action = "advice." + row.status

    if request.method == "POST":
        row = next((r for r in rows if r.key == request.POST.get("read")), None)
        if not row:
            raise Http404
        if demo:
            request.session["read_" + row.key] = True
        else:
            row.alert_read = True
            row.save(update_fields=["alert_read"])
        return {}

    search = normalize(query.get("q", ""))
    status = query.get("status", "")
    matches = [r for r in rows if (not status or status == r.status) and search in normalize(r.zone.name)]
    matches.sort(key=lambda r: (r.date.toordinal() * (1 if oldest else -1), r.zone.pk))
    page = Paginator(matches, 4).get_page(query.get("page"))
    selected = next((row for row in page if row.key == query.get("item")), page[0] if page else None)
    return {"counts": counts, "oldest": oldest, "page": page, "selected": selected,
            "labels": LABELS, "status": status}
