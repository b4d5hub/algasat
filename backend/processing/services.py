"""Processing worker: READY raw assets -> baselines -> layer rasters -> bloom events (B2, B3).

- only committed READY raw_asset rows; latest revision by fetched_at;
- one run per unique key (AOI, layer, date, inputs, baseline, detector version, settings);
- rasters uploaded before result rows are committed; new revisions make new runs;
- No Data stays No Data. Zone statuses are computed afterwards by processing.status.
"""
import hashlib
import json
import logging
import tempfile
from datetime import timedelta
from pathlib import Path

import numpy as np
import xarray as xr
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from shapely.geometry import mapping, shape

from . import layers as L
from .core import baseline as bl
from .core import geo
from .core import heatwave as mhw
from .core.decode import DecodeError, Grid, align, load_variable
from .core.rasters import write_cog, write_preview_png
from .models import Aoi, BaselineVersion, BloomEvent, ProcessingRun, RasterAsset, RawAsset
from .storage import IntegrityError as ChecksumError, baseline_key, fetch_verified, processed_prefix, sha256_file, store

log = logging.getLogger("algasat.processing")
STALE_RUN = timedelta(hours=1)
ANOMALY_COLOURS = {0: "#2e9e6b", 1: "#d7301f"}  # no candidate / candidate; 255 transparent


def conf():
    return dict(settings.PROCESSING)


def digest(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def settings_hash(c, layer):
    keys = ["detector_version", "uncertainty_variable", "max_uncertainty", "flag_variable", "flags_to_mask",
            "candidate_quantile", "vigilance_quantile", "median_quantile", "quantile_method",
            "baseline_min_days", "baseline_min_years", "min_cluster_pixels"]
    return digest({k: c.get(k) for k in keys} | {"layer": layer.key, "variable": layer.variable,
                                                 "positive": layer.positive, "anomaly": layer.anomaly})


def decode(path, layer, c):
    return load_variable(path, layer.variable, c, positive=layer.positive, kelvin_to_celsius=layer.kelvin_to_celsius)


def baseline_settings(c, layer):
    return {k: c[k] for k in ("median_quantile", "vigilance_quantile", "candidate_quantile", "quantile_method",
                              "baseline_min_days", "baseline_min_years")} | {"positive": layer.positive}


# ---------------------------------------------------------------- asset selection

def latest_asset(dataset_id, aoi, day, variable):
    for asset in RawAsset.objects.filter(dataset_id=dataset_id, aoi=aoi, observation_date=day,
                                         status="READY").order_by("-fetched_at", "-asset_id"):
        if variable in asset.variables:
            return asset
    return None


def pending(since=None):
    """(aoi_id, layer_key, date) triples that have a READY primary asset."""
    out = set()
    for layer in L.LAYERS.values():
        rows = RawAsset.objects.filter(dataset_id=layer.primary, status="READY", aoi__active=True)
        if since:
            rows = rows.filter(observation_date__gte=since)
        out |= {(aoi_id, layer.key, day) for aoi_id, day in rows.values_list("aoi_id", "observation_date")}
    order = {key: i for i, key in enumerate(L.LAYERS)}
    return sorted(out, key=lambda r: (r[2], order[r[1]], str(r[0])))


def history_assets(aoi, layer, cutoff, month=None):
    """One asset per date (latest revision), preferring the first dataset in layer.history."""
    chosen = {}
    for rank, dataset_id in enumerate(layer.history):
        rows = RawAsset.objects.filter(dataset_id=dataset_id, aoi=aoi, status="READY", observation_date__lt=cutoff)
        if month:
            rows = rows.filter(observation_date__month=month)
        for asset in rows.order_by("observation_date", "-fetched_at"):
            if layer.variable not in asset.variables:
                continue
            current = chosen.get(asset.observation_date)
            if (current is None or rank < current[0]
                    or (rank == current[0] and asset.fetched_at > current[1].fetched_at)):
                chosen[asset.observation_date] = (rank, asset)
    return [asset for _, (_, asset) in sorted(chosen.items())]


def reference_grid(aoi, layer, tmp, c):
    """Grid of the latest primary asset of this AOI (the detection grid), if any."""
    asset = RawAsset.objects.filter(dataset_id=layer.primary, aoi=aoi, status="READY").order_by("-observation_date").first()
    if not asset:
        return None
    path = Path(tmp) / "reference.nc"
    try:
        fetch_verified(store(), asset.object_key, asset.sha256, path)
        return decode(path, layer, c).grid
    except (DecodeError, ChecksumError, OSError) as exc:
        log.warning("reference grid unavailable from %s: %s", asset.asset_id, exc)
        return None


def _load_history(assets, layer, c, tmp, grid=None):
    """Decode history assets onto one grid. Returns (observations, grid, skipped, regridded count)."""
    st, skipped, regridded = store(), [], 0
    observations = []
    for asset in assets:
        path = Path(tmp) / f"{asset.asset_id}.nc"
        try:
            fetch_verified(st, asset.object_key, asset.sha256, path)
            field = decode(path, layer, c)
        except (DecodeError, ChecksumError) as exc:
            skipped.append({"asset_id": str(asset.asset_id), "reason": str(exc)})
            continue
        finally:
            path.unlink(missing_ok=True)
        if grid is None:
            grid = field.grid
        values = field.values
        if not grid.matches(field.grid):
            values = align(values, field.grid, grid, "linear")
            regridded += 1
        observations.append((asset.observation_date, values))
    return observations, grid, skipped, regridded


# ---------------------------------------------------------------- baselines

def build_baseline(aoi, layer, month, cutoff, c=None):
    """Monthly Q50/Q90/Q95 and valid-day counts from data strictly before `cutoff`."""
    c = c or conf()
    assets = history_assets(aoi, layer, cutoff, month)
    if not assets:
        return None
    version_key = digest({"kind": "monthly", "aoi": str(aoi.id), "aoi_version": aoi.version, "layer": layer.key,
                          "month": month, "cutoff": cutoff, "assets": sorted(str(a.asset_id) for a in assets),
                          "settings": settings_hash(c, layer)})
    existing = BaselineVersion.objects.filter(version_key=version_key).first()
    if existing:
        return existing
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        grid = reference_grid(aoi, layer, tmp, c)
        observations, grid, skipped, regridded = _load_history(assets, layer, c, tmp, grid)
        if not observations:
            return None
        result = bl.compute_baseline(observations, baseline_settings(c, layer))
        start, end = bl.period([day for day, _ in observations])
        key = baseline_key(aoi.id, layer.key, version_key, f"month={month:02d}")
        out = Path(tmp) / "baseline.nc"
        dims = ("latitude", "longitude")
        xr.Dataset({"q50": (dims, result.q50), "q90": (dims, result.q90), "q95": (dims, result.q95),
                    "count": (dims, result.count), "years": (dims, result.years)},
                   coords={"latitude": grid.lat, "longitude": grid.lon},
                   attrs={"layer": layer.key, "month": month, "cutoff_date": str(cutoff), "units": layer.units,
                          "quantile_method": c["quantile_method"]}).to_netcdf(out)
        store().put_file(key, out, "application/x-netcdf")
    used = {str(a.asset_id) for a in assets} - {s["asset_id"] for s in skipped}
    return BaselineVersion.objects.create(
        aoi=aoi, layer=layer.key, kind="monthly", month=month, cutoff_date=cutoff, period_start=start,
        period_end=end, dataset_ids=sorted({a.dataset_id for a in assets}), source_asset_ids=sorted(used),
        settings=baseline_settings(c, layer) | {
            "dataset_versions": sorted({f"{a.dataset_id}@{a.dataset_version}" for a in assets}),
            "skipped": skipped, "regridded_linear": regridded},
        sample_counts=result.summary() | {"observation_days": len(observations)}, grid=grid.describe(),
        bucket=settings.STORAGE["bucket"], object_key=key, version_key=version_key,
        synthetic=any(a.synthetic for a in assets))


def build_climatology(aoi, layer, cutoff, c=None):
    """Day-of-year P90 (11-day window, 31-day smoothing) for marine heatwaves."""
    c = c or conf()
    assets = history_assets(aoi, layer, cutoff)
    if not assets:
        return None
    version_key = digest({"kind": "doy_p90", "aoi": str(aoi.id), "layer": layer.key, "cutoff": cutoff,
                          "assets": sorted(str(a.asset_id) for a in assets), "settings": settings_hash(c, layer)})
    existing = BaselineVersion.objects.filter(version_key=version_key).first()
    if existing:
        return existing
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        grid = reference_grid(aoi, layer, tmp, c)
        observations, grid, skipped, regridded = _load_history(assets, layer, c, tmp, grid)
        if not observations:
            return None
        days = [d for d, _ in observations]
        stack = np.lib.format.open_memmap(Path(tmp) / "stack.npy", mode="w+", dtype=np.float32,
                                          shape=(len(observations),) + grid.shape)
        for i, (_, values) in enumerate(observations):
            stack[i] = values
        del observations
        clim = np.full((366,) + grid.shape, np.nan, np.float32)
        try:
            for start in range(0, grid.shape[0], 32):
                rows = slice(start, min(start + 32, grid.shape[0]))
                clim[:, rows] = mhw.climatology_p90(days, np.array(stack[:, rows]), c["quantile_method"])
        finally:
            stack._mmap.close()   # Windows cannot delete a file that is still memory-mapped
            del stack
        key = baseline_key(aoi.id, layer.key, version_key, "doy_p90")
        out = Path(tmp) / "climatology.nc"
        xr.Dataset({"p90": (("doy", "latitude", "longitude"), clim)},
                   coords={"doy": np.arange(1, 367), "latitude": grid.lat, "longitude": grid.lon},
                   attrs={"layer": layer.key, "method": "Hobday et al. 2016: 11-day window, 31-day smoothing",
                          "cutoff_date": str(cutoff), "units": layer.units}).to_netcdf(out)
        store().put_file(key, out, "application/x-netcdf")
    years = sorted({d.year for d in days})
    return BaselineVersion.objects.create(
        aoi=aoi, layer=layer.key, kind="doy_p90", month=None, cutoff_date=cutoff, period_start=min(days),
        period_end=max(days), dataset_ids=sorted({a.dataset_id for a in assets}),
        source_asset_ids=sorted(str(a.asset_id) for a in assets),
        settings={"window_days": 11, "smoothing_days": 31, "percentile": 0.9, "skipped": skipped,
                  "regridded_linear": regridded},
        sample_counts={"observation_days": len(days), "years": len(years), "first_year": years[0],
                       "last_year": years[-1]},
        grid=grid.describe(), bucket=settings.STORAGE["bucket"], object_key=key, version_key=version_key,
        synthetic=any(a.synthetic for a in assets))


def find_baseline(aoi, layer_key, day, kind="monthly"):
    rows = BaselineVersion.objects.filter(aoi=aoi, layer=layer_key, kind=kind, cutoff_date__lte=day)
    if kind == "monthly":
        rows = rows.filter(month=day.month)
    return rows.order_by("-cutoff_date", "-created_at").first()


def load_baseline(version, tmp, target=None):
    """Baseline arrays, aligned to `target` grid when given."""
    path = Path(tmp) / f"baseline-{version.id}.nc"
    if not path.exists():
        store().get_file(version.object_key, path)
    with xr.open_dataset(path) as ds:
        grid = Grid(lat=ds["latitude"].values.astype(float), lon=ds["longitude"].values.astype(float))
        arrays = {k: ds[k].values for k in ("q50", "q90", "q95", "count", "years")}
    if target is not None and not grid.matches(target):
        arrays = {k: align(v.astype(np.float32), grid, target, "nearest" if k in ("count", "years") else "linear")
                  for k, v in arrays.items()}
        arrays["count"] = np.nan_to_num(arrays["count"]).astype(np.int32)
        arrays["years"] = np.nan_to_num(arrays["years"]).astype(np.int16)
        grid = target
    s = version.settings
    accepted = (arrays["count"] >= s["baseline_min_days"]) & (arrays["years"] >= s["baseline_min_years"])
    return bl.Baseline(q50=arrays["q50"].astype(np.float32), q90=arrays["q90"].astype(np.float32),
                       q95=arrays["q95"].astype(np.float32), count=arrays["count"].astype(np.int32),
                       years=arrays["years"].astype(np.int16), accepted=accepted), grid


def load_climatology(version, day, tmp, target):
    path = Path(tmp) / f"clim-{version.id}.nc"
    if not path.exists():
        store().get_file(version.object_key, path)
    with xr.open_dataset(path) as ds:
        grid = Grid(lat=ds["latitude"].values.astype(float), lon=ds["longitude"].values.astype(float))
        values = ds["p90"].sel(doy=mhw.doy(day)).values.astype(np.float32)
    return align(values, grid, target, "linear")


# ---------------------------------------------------------------- runs

def claim(run_key, fields, c):
    now = timezone.now()
    try:
        with transaction.atomic():
            return ProcessingRun.objects.create(run_key=run_key, status="RUNNING", started_at=now, **fields)
    except IntegrityError:
        pass
    run = ProcessingRun.objects.get(run_key=run_key)
    if run.status == "SUCCEEDED":
        return None
    retry = (run.status == "FAILED" and run.attempts < c["max_attempts"]) or \
            (run.status == "RUNNING" and run.started_at < now - STALE_RUN)
    if not retry:
        return None
    claimed = ProcessingRun.objects.filter(pk=run.pk, status=run.status, attempts=run.attempts).update(
        status="RUNNING", attempts=run.attempts + 1, started_at=now, error="")
    return ProcessingRun.objects.get(pk=run.pk) if claimed else None


def process(aoi, layer_key, day, c=None, auto_baseline=True):
    c = c or conf()
    layer = L.layer(layer_key)
    asset = latest_asset(layer.primary, aoi, day, layer.variable)
    if asset is None:
        return None
    baseline = find_baseline(aoi, layer.key, day)
    if baseline is None and auto_baseline:
        baseline = build_baseline(aoi, layer, day.month, day, c)
    inputs = [str(asset.asset_id)]
    run_key = digest({"aoi": str(aoi.id), "aoi_version": aoi.version, "layer": layer.key, "date": day,
                      "inputs": inputs, "baseline": str(baseline.id) if baseline else None,
                      "detector": c["detector_version"], "settings": settings_hash(c, layer)})
    run = claim(run_key, {"aoi": aoi, "layer": layer.key, "observation_date": day, "source_asset_ids": inputs,
                          "baseline": baseline, "detector_version": c["detector_version"], "settings": c,
                          "synthetic": asset.synthetic or bool(baseline and baseline.synthetic)}, c)
    if run is None:
        return None
    try:
        _execute(run, aoi, layer, day, asset, baseline, c)
    except Exception as exc:  # noqa: BLE001 - recorded on the run, retried up to max_attempts
        log.exception("processing run %s failed", run.id)
        ProcessingRun.objects.filter(pk=run.pk).update(status="FAILED", error=f"{type(exc).__name__}: {exc}",
                                                       finished_at=timezone.now())
        run.refresh_from_db()
    return run


def _execute(run, aoi, layer, day, asset, baseline, c):
    st = store()
    notes = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        raw = Path(tmp) / "input.nc"
        fetch_verified(st, asset.object_key, asset.sha256, raw)
        field = decode(raw, layer, c)
        grid = field.grid
        if baseline is None:
            base = bl.empty_baseline(grid.shape)
            notes.append("baseline_missing")
        else:
            base, _ = load_baseline(baseline, tmp, grid)
            if not base.accepted.any():
                notes.append("baseline_insufficient")
        area = geo.aoi_mask(grid, aoi.geometry)
        classes, anomaly = bl.classify(field.values, base, positive=layer.positive, anomaly=layer.anomaly)
        classes[~area] = bl.NO_DATA
        anomaly[~area] = np.nan
        water = base.count > 0
        cover = geo.coverage(classes, water, area)
        if cover["water_pixels"] == 0:
            notes.append("no_eligible_water_pixels")
        regions = geo.candidate_regions(classes, field.values, anomaly, grid.transform,
                                        c["min_cluster_pixels"]) if layer.events else []

        prefix = processed_prefix(c["detector_version"], aoi.id, day, run.id) + f"{layer.key}/"
        tags = {"observation_date": day.isoformat(), "layer": layer.key, "detector_version": c["detector_version"],
                "source_asset_ids": ",".join(run.source_asset_ids), "dataset_id": asset.dataset_id,
                "dataset_version": asset.dataset_version, "synthetic": str(run.synthetic).lower(),
                "baseline_version": str(baseline.id) if baseline else "none",
                "note": "Monitoring indicator only; not a toxicity or harvest-safety verdict."}
        anomaly_kind = "anomaly_ratio_cog" if layer.anomaly == "ratio" else "anomaly_delta_cog"
        anomaly_units = "ratio" if layer.anomaly == "ratio" else layer.units
        cogs = [("value_cog", "value.tif", field.values, np.nan, layer.units, f"{layer.label} ({layer.units})"),
                ("anomaly_cog", "anomaly.tif", classes, bl.NO_DATA, "class", "0 = no candidate, 1 = candidate, 255 = No Data"),
                (anomaly_kind, "anomaly_value.tif", anomaly, np.nan, anomaly_units,
                 "value / seasonal Q50" if layer.anomaly == "ratio" else "value - seasonal Q50")]
        rasters = []
        for kind, name, values, nodata, units, description in cogs:
            path = Path(tmp) / name
            meta = write_cog(path, values, grid, nodata, units, description, tags)
            st.put_file(prefix + name, path, "image/tiff")
            rasters.append((kind, prefix + name, sha256_file(path), meta | {"content_type": "image/tiff"}))
        log_scale = layer.anomaly == "ratio"
        previews = [("value_png", "value.png", lambda p: write_preview_png(p, field.values, layer.colormap,
                                                                          layer.display_range, log_scale),
                     {"colormap": layer.colormap, "min": layer.display_range[0], "max": layer.display_range[1],
                      "scale": "log10" if log_scale else "linear", "units": layer.units}),
                    ("anomaly_png", "anomaly.png", lambda p: write_preview_png(p, classes, None, None,
                                                                              categorical=ANOMALY_COLOURS),
                     {"classes": {"0": {"label": "no_candidate", "colour": ANOMALY_COLOURS[0]},
                                  "1": {"label": "candidate", "colour": ANOMALY_COLOURS[1]},
                                  "255": {"label": "no_data", "colour": "transparent"}}})]
        for kind, name, writer, legend in previews:
            path = Path(tmp) / name
            writer(path)
            st.put_file(prefix + name, path, "image/png")
            rasters.append((kind, prefix + name, sha256_file(path),
                            {"crs": "EPSG:4326", "transform": list(grid.transform)[:6], "width": grid.shape[1],
                             "height": grid.shape[0], "bounds": grid.bounds, "nodata": "transparent",
                             "units": layer.units, "content_type": "image/png", "legend": legend}))
        output_keys = {kind: key for kind, key, _, _ in rasters}
        if layer.events:
            geojson = {"type": "FeatureCollection", "features": [
                {"type": "Feature", "geometry": mapping(r.geometry),
                 "properties": {"label": r.label, "observation_date": day.isoformat(), "area_km2": r.area_km2,
                                "pixel_count": r.pixel_count, "detector_version": c["detector_version"]}}
                for r in regions]}
            path = Path(tmp) / "events.geojson"
            path.write_text(json.dumps(geojson))
            st.put_file(prefix + "events.geojson", path, "application/geo+json")
            output_keys["events_geojson"] = prefix + "events.geojson"

    with transaction.atomic():
        for kind, key, sha, meta in rasters:
            RasterAsset.objects.create(run=run, kind=kind, observation_date=day, bucket=settings.STORAGE["bucket"],
                                       object_key=key, sha256=sha, **meta)
        for r in regions:
            BloomEvent.objects.create(
                run=run, aoi=aoi, label=r.label, observation_date=day, geometry=mapping(r.geometry),
                area_km2=r.area_km2, pixel_count=r.pixel_count, source_resolution=list(grid.res),
                max_value=r.max_chl, mean_ratio=r.mean_ratio, detector_version=c["detector_version"],
                source_asset_ids=run.source_asset_ids,
                quality={"aoi_coverage": cover["fraction"], "coverage_status": cover["status"],
                         "baseline_version": str(baseline.id) if baseline else None, "synthetic": run.synthetic})
        ProcessingRun.objects.filter(aoi=aoi, layer=layer.key, observation_date=day,
                                     detector_version=c["detector_version"], is_current=True
                                     ).exclude(pk=run.pk).update(is_current=False)
        ProcessingRun.objects.filter(pk=run.pk).update(
            status="SUCCEEDED", finished_at=timezone.now(), output_keys=output_keys, notes=notes,
            water_pixels=cover["water_pixels"], valid_pixels=cover["valid_pixels"],
            candidate_pixels=int((classes == bl.CANDIDATE).sum()), valid_coverage=cover["fraction"],
            coverage_status=cover["status"], is_current=True, settings=c | {"masked": field.masked})
    run.refresh_from_db()


def process_pending(since=None, auto_baseline=True):
    c = conf()
    done = []
    aois = {}
    for aoi_id, layer_key, day in pending(since):
        aoi = aois.setdefault(aoi_id, Aoi.objects.get(pk=aoi_id))
        if L.layer(layer_key).heatwave and auto_baseline and not find_baseline(aoi, layer_key, day, "doy_p90"):
            build_climatology(aoi, L.layer(layer_key), day, c)
        try:
            run = process(aoi, layer_key, day, c, auto_baseline)
        except Exception:  # noqa: BLE001 - one bad item must not stop the worker loop
            log.exception("could not process %s %s %s", aoi.slug, layer_key, day)
            continue
        if run is not None:
            done.append(run)
    return done


def aoi_from_geojson(name, geometry, slug=None, version=1):
    from django.utils.text import slugify
    geom = geo.as_multipolygon(shape(geometry))
    return Aoi.objects.create(slug=slug or slugify(name), name=name, version=version, geometry=mapping(geom),
                              bbox=list(geom.bounds))


def get_aoi(ident):
    """AOI by slug (latest active version) or id."""
    aoi = Aoi.objects.filter(slug=ident).order_by("-active", "-version").first()
    if aoi is None:
        try:
            aoi = Aoi.objects.filter(pk=ident).first()
        except (ValueError, Exception):  # noqa: BLE001 - not a UUID
            aoi = None
    if aoi is None:
        raise ValueError(f"unknown AOI {ident!r}")
    return aoi
