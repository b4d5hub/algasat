from django.db.models import Prefetch
from django.utils import timezone

from .ingest import THRESHOLDS, usable
from .baseline import seasonal_ratio

STATUSES = ("priority", "watch", "nodata", "insufficient", "pending", "normal")


def reading(zone):
    rows = getattr(zone, "usable_observations", None)
    last = next(iter(rows), None) if rows is not None else usable().filter(zone=zone).first()
    age = (timezone.localdate() - last.date).days if last else None
    status = zone.baseline if zone.baseline != "ready" else (last.status if last and age <= THRESHOLDS["max_age_days"] else "nodata")
    ratio = seasonal_ratio(last) if status in ["normal", "watch", "priority"] else None
    return {"zone": zone, "last": last, "age": age, "status": status, "ratio": ratio}


def summaries(workspace):
    zones = workspace.zones.prefetch_related(Prefetch("observations", queryset=usable()[:1], to_attr="usable_observations"))
    return sorted((reading(zone) for zone in zones), key=lambda item: (STATUSES.index(item["status"]), item["zone"].name.casefold()))
