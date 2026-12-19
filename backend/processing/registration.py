"""Register a downloaded NetCDF as a READY raw_asset, following the shared contract.

The ingestion developer owns retrieval; this helper is the reference implementation of
the contract (upload first, then commit the READY row) and is used for local demos and
tests. It deduplicates identical logical key + checksum.
"""
from datetime import datetime, timezone as dt_timezone

import numpy as np
import xarray as xr
from django.conf import settings
from django.db import transaction

from .core.decode import _jsonable
from .models import RawAsset
from .storage import raw_key, sha256_file, store, variable_set_hash


def primary_variable(variables):
    """The layer variable present in the file (CHL, SPM, SST...), else the first data variable."""
    from .layers import LAYERS
    for item in LAYERS.values():
        if item.variable in variables:
            return item.variable
    return variables[0] if variables else None


def describe_netcdf(path):
    with xr.open_dataset(path, mask_and_scale=True, decode_times=False) as ds:
        variables = sorted(str(v) for v in ds.data_vars)
        units = {v: str(ds[v].attrs.get("units", "")) for v in variables}
        lat = next(n for n in ("latitude", "lat") if n in ds.variables)
        lon = next(n for n in ("longitude", "lon") if n in ds.variables)
        grid = {"crs": "EPSG:4326", "shape": [int(ds.sizes[lat]), int(ds.sizes[lon])],
                "lat": [float(ds[lat].min()), float(ds[lat].max())], "lon": [float(ds[lon].min()), float(ds[lon].max())]}
        time_attrs = _jsonable(ds["time"].attrs) if "time" in ds.variables else {}
        original_time = f"{ds['time'].values[0]} {time_attrs.get('units', '')}".strip() if "time" in ds.variables else ""
        main = primary_variable(variables)
        coverage = float(np.isfinite(ds[main].values).mean()) if main else None
        attributes = {"global": _jsonable(ds.attrs), "variables": {v: _jsonable(ds[v].attrs) for v in variables}}
    return {"variables": variables, "units": units, "grid": grid, "original_time": original_time,
            "coverage": coverage, "attributes": attributes}


def register(path, aoi, dataset_id, dataset_version, observation_date, fetched_at=None, ingestion_run=None,
             provider_metadata=None, synthetic=False):
    info = describe_netcdf(path)
    sha = sha256_file(path)
    vhash = variable_set_hash(info["variables"])
    existing = RawAsset.objects.filter(dataset_id=dataset_id, dataset_version=dataset_version,
                                       observation_date=observation_date, aoi=aoi,
                                       variable_set_hash=vhash, sha256=sha).first()
    if existing:
        return existing, False
    key = raw_key(dataset_id, dataset_version, observation_date, aoi.id, info["variables"], sha)
    store().put_file(key, path, "application/x-netcdf")  # upload BEFORE the READY row is committed
    with transaction.atomic():
        asset = RawAsset.objects.create(
            ingestion_run=ingestion_run, aoi=aoi, dataset_id=dataset_id, dataset_version=dataset_version,
            provider_metadata=provider_metadata or {}, observation_date=observation_date,
            original_time=info["original_time"], fetched_at=fetched_at or datetime.now(dt_timezone.utc),
            variables=info["variables"], units=info["units"], attributes=info["attributes"],
            variable_set_hash=vhash, bbox=aoi.bbox, grid=info["grid"], coverage=info["coverage"],
            bucket=settings.STORAGE["bucket"], object_key=key, sha256=sha, status="READY", synthetic=synthetic,
        )
    return asset, True
