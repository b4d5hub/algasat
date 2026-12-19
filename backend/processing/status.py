"""B2.3 / B2.6 zone statuses, proximity records and heatwave flags.

Two phases per zone and layer:
1. statistics (from the run's rasters and baseline; only for new or changed runs);
2. rules + smoothing (cheap, recomputed over the whole window from stored statistics).

Prototype rule (thresholds in processing.layers, to be agreed and backtested):
    coverage < 0.30 or baseline insufficient            -> NO_DATA
    share(> Q95) >= 10% and candidate cluster >= 2 px     -> PRELEVEMENT_PRIORITAIRE
    share(> Q90) >= 10% or anomaly rising 3 valid days
        or a candidate-bloom polygon touches the buffer   -> VIGILANCE
    otherwise                                             -> NORMAL
Smoothing: the highest status of the last 3 valid days (a cloudy day shows NO_DATA but
does not reset the zone to NORMAL). Processing never sends messages: a change is written
to the alerts outbox (alerts.StatusNotification).
"""
import logging
import tempfile
from datetime import timedelta
from pathlib import Path

import numpy as np
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from scipy import ndimage
from shapely.geometry import shape

from portal.models import Observation, Zone
from . import layers as L
from .core import baseline as bl
from .core import geo
from .core import heatwave as mhw
from .core.decode import Grid
from .models import Aoi, BloomEvent, ProcessingRun, ZoneAlert, ZoneStatus
from .services import find_baseline, load_baseline, load_climatology
from .storage import store
from .zones import zone_aoi, zone_buffer_m, zone_polygon

log = logging.getLogger("algasat.status")


# ---------------------------------------------------------------- raster cache per run

class RunArrays:
    """Arrays of one processing run, loaded once and shared by all zones of its AOI."""

    def __init__(self, run, tmp):
        import rasterio
        layer = L.layer(run.layer)
        st = store()
        loaded = {}
        anomaly_kind = "anomaly_ratio_cog" if layer.anomaly == "ratio" else "anomaly_delta_cog"
        for raster in run.rasters.filter(kind__in=["value_cog", "anomaly_cog", anomaly_kind]):
            path = Path(tmp) / f"{run.id}-{raster.kind}.tif"
            st.get_file(raster.object_key, path)
            with rasterio.open(path) as src:
                loaded[raster.kind] = src.read(1)
                transform, (height, width) = src.transform, src.shape
        dx, dy = transform.a, -transform.e
        self.grid = Grid(lat=transform.f - dy * (np.arange(height) + 0.5), lon=transform.c + dx * (np.arange(width) + 0.5))
        self.values = loaded["value_cog"].astype(np.float32)
        self.classes = loaded["anomaly_cog"]
        self.anomaly = loaded[anomaly_kind].astype(np.float32)
        self.base = load_baseline(run.baseline, tmp, self.grid)[0] if run.baseline else bl.empty_baseline(self.grid.shape)
        labels, _ = ndimage.label(self.classes == bl.CANDIDATE, structure=geo.EIGHT)
        sizes = np.bincount(labels.ravel())
        sizes[0] = 0
        self.cluster_size = sizes[labels]            # size of the candidate cluster each pixel belongs to
        self.area = geo.aoi_mask(self.grid, run.aoi.geometry)
        self.p90_doy = None
        if layer.heatwave:
            clim = find_baseline(run.aoi, layer.key, run.observation_date, "doy_p90")
            if clim:
                self.p90_doy = load_climatology(clim, run.observation_date, tmp, self.grid)
        self.events = list(BloomEvent.objects.filter(run=run)) if layer.events else []


def zone_statistics(arrays, polygon):
    """Per-zone statistics for one run (all inputs on the run grid)."""
    g = arrays.grid
    window = geo.window_slices(g, polygon.bounds)
    empty = {"water_pixels": 0, "valid_pixels": 0, "coverage": None, "baseline_fraction": 0.0}
    if window is None:
        return empty
    rows, cols = window
    sub = Grid(lat=g.lat[rows], lon=g.lon[cols])
    from shapely.geometry import mapping
    mask = geo.zone_mask(sub, mapping(polygon)) & arrays.area[rows, cols]
    water = mask & (arrays.base.count[rows, cols] > 0)
    n_water = int(water.sum())
    if n_water == 0:
        return empty
    classes = arrays.classes[rows, cols]
    valid = water & (classes != bl.NO_DATA)
    n_valid = int(valid.sum())
    out = {"water_pixels": n_water, "valid_pixels": n_valid, "coverage": n_valid / n_water,
           "baseline_fraction": float((water & arrays.base.accepted[rows, cols]).sum() / n_water)}
    if n_valid == 0:
        return out
    values = arrays.values[rows, cols][valid]
    q90 = arrays.base.q90[rows, cols][valid]
    out.update({
        "share_above_q95": float((classes[valid] == bl.CANDIDATE).sum() / n_valid),
        "share_above_q90": float((values > q90).sum() / n_valid),
        "median_ratio": float(np.nanmedian(arrays.anomaly[rows, cols][valid])),
        "median_value": float(np.nanmedian(values)),
        "median_q50": float(np.nanmedian(arrays.base.q50[rows, cols][valid])),
        "median_q90": float(np.nanmedian(q90)),
        "median_q95": float(np.nanmedian(arrays.base.q95[rows, cols][valid])),
        "cluster_pixels": int(arrays.cluster_size[rows, cols][valid & (classes == bl.CANDIDATE)].max(initial=0)),
    })
    if arrays.p90_doy is not None:
        threshold = arrays.p90_doy[rows, cols][valid]
        if np.isfinite(threshold).any():
            out["heatwave_threshold"] = float(np.nanmedian(threshold))
    return out


# ---------------------------------------------------------------- rules

def raw_status(stats, previous, thresholds):
    """Status of one day from its statistics and earlier valid rows (newest last)."""
    t = thresholds
    if stats.get("outside"):
        return "NO_DATA", ["outside_supported_region"]
    if not stats.get("water_pixels"):
        return "NO_DATA", ["no_water_pixels"]
    if stats.get("baseline_fraction", 0) < t["min_baseline_fraction"]:
        return "NO_DATA", ["baseline_insufficient"]
    if stats.get("coverage") is None or stats["coverage"] < t["min_coverage"]:
        return "NO_DATA", ["low_coverage"]
    reasons = []
    if stats["share_above_q95"] >= t["priority_share_q95"] and stats["cluster_pixels"] >= t["priority_cluster_pixels"]:
        return "PRELEVEMENT_PRIORITAIRE", ["share_above_q95", "candidate_cluster"]
    if stats["share_above_q90"] >= t["vigilance_share_q90"]:
        reasons.append("share_above_q90")
    if rising(stats, previous, t):
        reasons.append("anomaly_rising")
    if stats.get("near_bloom"):
        reasons.append("candidate_bloom_nearby")
    return ("VIGILANCE", reasons) if reasons else ("NORMAL", [])


def rising(stats, previous, t):
    """Median anomaly strictly increasing over `rising_days` valid days, ending clearly above normal."""
    days = t["rising_days"]
    series = [p.median_ratio for p in previous[-(days - 1):]] + [stats.get("median_ratio")]
    if len(series) < days or any(v is None for v in series):
        return False
    increasing = all(a < b for a, b in zip(series, series[1:]))
    floor = t["rising_min_delta"] if stats.get("anomaly") == "delta" else t["rising_min_ratio"]
    return increasing and series[-1] >= floor


def smooth(rows, index, thresholds):
    """Highest raw status among the last N valid days ending at rows[index]."""
    row = rows[index]
    if row.raw_status == "NO_DATA":
        return "NO_DATA"
    oldest = row.observation_date - timedelta(days=thresholds["smoothing_max_age_days"])
    window = [r for r in rows[: index + 1] if r.raw_status != "NO_DATA" and r.observation_date >= oldest]
    window = window[-thresholds["smoothing_valid_days"]:]
    return max((r.raw_status for r in window), key=lambda s: L.SEVERITY[s])


# ---------------------------------------------------------------- job

def current_runs(aoi, layer_key, since):
    return list(ProcessingRun.objects.filter(aoi=aoi, layer=layer_key, status="SUCCEEDED", is_current=True,
                                             observation_date__gte=since).select_related("baseline", "aoi")
                .order_by("observation_date"))


def proximity(zone, polygon, arrays, run, stats):
    """B2.6: candidate-bloom proximity records for this zone and run."""
    buffer_m = zone_buffer_m(zone)
    centre = polygon.centroid
    near = False
    min_pixels = L.layer(run.layer).thresholds["proximity_min_pixels"]
    for event in arrays.events:
        distance, hit = geo.distance_and_intersection(shape(event.geometry), centre.x, centre.y, buffer_m,
                                                      polygon.__geo_interface__)
        if hit:
            near = near or event.pixel_count >= min_pixels
            ZoneAlert.objects.get_or_create(
                zone=zone, zone_revision=zone.revision, event=event, observation_date=run.observation_date,
                detector_version=run.detector_version,
                defaults={"run": run, "layer": run.layer, "alert_type": "candidate_bloom_proximity",
                          "distance_m": distance, "intersects_buffer": True, "buffer_m": buffer_m,
                          "coverage": stats.get("coverage")})
    if L.layer(run.layer).events and stats.get("water_pixels") and not stats.get("valid_pixels"):
        ZoneAlert.objects.get_or_create(
            zone=zone, zone_revision=zone.revision, run=run, alert_type="unknown_coverage",
            defaults={"layer": run.layer, "observation_date": run.observation_date, "buffer_m": buffer_m,
                      "coverage": stats.get("coverage"), "detector_version": run.detector_version})
    return near


def refresh(zones=None, lookback_days=None, today=None):
    """Compute missing or outdated statuses for every zone and layer. Returns rows written."""
    c = settings.PROCESSING
    today = today or timezone.localdate()
    lookback = lookback_days or c["status_lookback_days"]
    aois = list(Aoi.objects.filter(active=True))
    zones = list(zones) if zones is not None else list(Zone.objects.select_related("workspace"))
    written = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        cache = {}
        for zone in zones:
            polygon = zone_polygon(zone)
            aoi = zone_aoi(zone, aois)
            for layer in L.LAYERS.values():
                if aoi is None:
                    continue
                runs = current_runs(aoi, layer.key, today - timedelta(days=lookback))
                if not runs:
                    continue
                written += _refresh_zone_layer(zone, polygon, layer, runs, cache, tmp)
            if len(cache) > 64:
                cache.clear()
    return written


def _refresh_zone_layer(zone, polygon, layer, runs, cache, tmp):
    existing = {r.observation_date: r for r in ZoneStatus.objects.filter(
        zone=zone, zone_revision=zone.revision, layer=layer.key)}
    changed = False
    for run in runs:
        row = existing.get(run.observation_date)
        if row is not None and row.run_id == run.id:
            continue
        if run.id not in cache:
            cache[run.id] = RunArrays(run, tmp)
        arrays = cache[run.id]
        stats = zone_statistics(arrays, polygon)
        stats["near_bloom"] = proximity(zone, polygon, arrays, run, stats)
        fields = {k: stats.get(k) for k in ("coverage", "share_above_q90", "share_above_q95", "median_ratio",
                                            "median_value", "median_q50", "median_q90", "median_q95",
                                            "heatwave_threshold")}
        fields.update(water_pixels=stats.get("water_pixels", 0), valid_pixels=stats.get("valid_pixels", 0),
                      cluster_pixels=stats.get("cluster_pixels", 0), near_bloom=stats["near_bloom"], run=run,
                      baseline_version=str(run.baseline_id or ""), detector_version=run.detector_version,
                      synthetic=run.synthetic, status="NO_DATA", raw_status="NO_DATA", reasons=[],
                      baseline_fraction=stats.get("baseline_fraction", 0.0))
        row, _ = ZoneStatus.objects.update_or_create(zone=zone, zone_revision=zone.revision,
                                                     observation_date=run.observation_date, layer=layer.key,
                                                     defaults=fields)
        existing[run.observation_date] = row
        changed = True
    if changed:
        apply_rules(zone, layer, sorted(existing.values(), key=lambda r: r.observation_date))
    return int(changed)


def apply_rules(zone, layer, rows):
    """Recompute raw statuses, smoothing, heatwaves, the page bridge and notifications."""
    t = layer.thresholds
    valid_before = []
    series, thresholds = {}, {}
    for row in rows:
        stats = {"water_pixels": row.water_pixels, "valid_pixels": row.valid_pixels, "coverage": row.coverage,
                 "baseline_fraction": row.baseline_fraction, "share_above_q90": row.share_above_q90,
                 "share_above_q95": row.share_above_q95, "cluster_pixels": row.cluster_pixels,
                 "median_ratio": row.median_ratio, "near_bloom": row.near_bloom, "anomaly": layer.anomaly}
        status, reasons = raw_status(stats, valid_before, t)
        row.raw_status = status
        row.reasons = reasons
        if status != "NO_DATA":
            valid_before.append(row)
        if layer.heatwave and row.median_value is not None:
            series[row.observation_date] = row.median_value
            thresholds[row.observation_date] = row.heatwave_threshold
    found = mhw.events(series, thresholds) if layer.heatwave else []
    for i, row in enumerate(rows):
        row.status = smooth(rows, i, t)
        row.heatwave = any(s <= row.observation_date <= e for s, e in found)
    with transaction.atomic():
        ZoneStatus.objects.bulk_update(rows, ["raw_status", "status", "reasons", "heatwave"])
        if layer.key == "chl":
            bridge_observations(zone, rows)
        notify_changes(zone, layer, rows)


STATUS_TO_PAGE = {"NORMAL": "normal", "VIGILANCE": "watch", "PRELEVEMENT_PRIORITAIRE": "priority"}


def bridge_observations(zone, rows):
    """Feed the existing server-rendered pages (portal.Observation / Zone.baseline) from CHL statuses."""
    from alerts.messages import bulletin
    sufficient = any(r.baseline_fraction >= L.LAYERS["chl"].thresholds["min_baseline_fraction"] for r in rows)
    Zone.objects.filter(pk=zone.pk).update(baseline="ready" if sufficient else "insufficient")
    for row in rows:
        if row.status == "NO_DATA":
            Observation.objects.filter(zone=zone, revision=zone.revision, date=row.observation_date).delete()
            continue
        Observation.objects.update_or_create(
            zone=zone, revision=zone.revision, date=row.observation_date,
            defaults={"chlorophyll": row.median_value, "quality": row.coverage, "median": row.median_q50,
                      "lower": row.median_q50, "upper": row.median_q95, "status": STATUS_TO_PAGE[row.status],
                      "bulletin_fr": bulletin(zone, "chl", row.status, "fr"),
                      "bulletin_ar": bulletin(zone, "chl", row.status, "ar")})


def notify_changes(zone, layer, rows):
    """Outbox entry when the latest status differs from the previous valid one (recent dates only)."""
    from alerts.models import StatusNotification
    if not rows:
        return
    latest = rows[-1]
    recent = timezone.localdate() - timedelta(days=settings.PROCESSING["notify_recent_days"])
    if latest.status == "NO_DATA" or latest.observation_date < recent:
        return
    previous = next((r.status for r in reversed(rows[:-1]) if r.status != "NO_DATA"), None)
    if latest.status == previous or (previous is None and latest.status == "NORMAL"):
        return
    StatusNotification.objects.get_or_create(
        zone=zone, layer=layer.key, observation_date=latest.observation_date, status=latest.status,
        defaults={"previous_status": previous or "", "synthetic": latest.synthetic})
