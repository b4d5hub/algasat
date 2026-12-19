"""Part A: download regional tiles from Copernicus Marine and publish READY raw assets.

- one request per (dataset, AOI tile, UTC date); never one per user zone;
- validated before upload; upload before the READY row (processing.registration);
- transient errors retried with exponential backoff; a date the catalogue does not
  expose yet is recorded UNAVAILABLE (never fabricated); partial files never published;
- a lock prevents parallel duplicate downloads; credentials are never logged.
Credentials: COPERNICUSMARINE_SERVICE_USERNAME / COPERNICUSMARINE_SERVICE_PASSWORD.
"""
import hashlib
import logging
import tempfile
import time
from datetime import timedelta
from pathlib import Path

import numpy as np
import xarray as xr
from django.db import IntegrityError, transaction
from django.utils import timezone

from . import layers as L
from .models import Aoi, IngestionLock, IngestionRun, RawAsset
from .registration import register

log = logging.getLogger("algasat.ingestion")
LOCK_STALE = timedelta(hours=1)


class Unavailable(Exception):
    """The provider does not (yet) expose this date."""


class Transient(Exception):
    """Network or service error worth retrying."""


class InvalidFile(Exception):
    """Downloaded file failed structural validation."""


class MissingCredentials(RuntimeError):
    pass


def copernicus_credentials():
    """(username, password) from the environment, or (None, None) when a saved login file exists.

    Raises MissingCredentials otherwise, so a worker never waits for typed credentials.
    """
    import os
    user, password = os.getenv("COPERNICUSMARINE_SERVICE_USERNAME"), os.getenv("COPERNICUSMARINE_SERVICE_PASSWORD")
    if user and password:
        return user, password
    from copernicusmarine.core_functions import credentials_utils as cu
    folder = Path(os.getenv("COPERNICUSMARINE_CREDENTIALS_DIRECTORY") or cu.DEFAULT_CLIENT_BASE_DIRECTORY)
    if (folder / cu.DEFAULT_CLIENT_CREDENTIALS_FILENAME).exists():
        return None, None
    raise MissingCredentials(
        "No Copernicus Marine credentials. Run `copernicusmarine login` once on this machine, or set "
        "COPERNICUSMARINE_SERVICE_USERNAME and COPERNICUSMARINE_SERVICE_PASSWORD (Docker: in .env).")


class CopernicusFetcher:
    """Thin wrapper around the Copernicus Marine Toolbox Python API."""

    def __init__(self):
        import copernicusmarine
        self.cm = copernicusmarine
        self.username, self.password = copernicus_credentials()
        self._versions = {}

    def version(self, dataset_id):
        if dataset_id not in self._versions:
            try:
                catalogue = self.cm.describe(dataset_id=dataset_id, disable_progress_bar=True)
            except Exception as exc:  # noqa: BLE001
                raise Transient(f"describe failed: {type(exc).__name__}") from exc
            product = catalogue.products[0]
            dataset = next(d for d in product.datasets if d.dataset_id == dataset_id)
            label = dataset.versions[-1].label
            self._versions[dataset_id] = (label, {"product_id": product.product_id, "title": product.title,
                                                  "dataset_name": dataset.dataset_name})
        return self._versions[dataset_id]

    def subset(self, dataset_id, version, variables, bbox, day, out_path):
        cm = self.cm
        try:
            response = cm.subset(
                username=self.username, password=self.password, dataset_id=dataset_id, dataset_version=version, variables=list(variables),
                minimum_longitude=bbox[0], minimum_latitude=bbox[1], maximum_longitude=bbox[2], maximum_latitude=bbox[3],
                start_datetime=f"{day:%Y-%m-%d}T00:00:00", end_datetime=f"{day:%Y-%m-%d}T23:59:59",
                output_filename=out_path.name, output_directory=str(out_path.parent), overwrite=True,
                disable_progress_bar=True)
        except cm.CoordinatesOutOfDatasetBounds as exc:
            raise Unavailable(str(exc)[:300]) from exc
        except (cm.InvalidUsernameOrPassword, cm.CredentialsCannotBeNone, cm.DatasetNotFound,
                cm.DatasetVersionNotFound, cm.VariableDoesNotExistInTheDataset, cm.WrongFieldsError):
            raise
        except (cm.CouldNotConnectToAuthenticationSystem, cm.ServiceNotAvailable, cm.DatasetUpdating,
                OSError, ConnectionError, TimeoutError) as exc:
            raise Transient(f"{type(exc).__name__}: {str(exc)[:200]}") from exc
        try:
            return response.model_dump(mode="json")
        except AttributeError:
            return {}


def validate(path, dataset, day):
    """Readable NetCDF, required variables, one time step on `day`, regular lat/lon, units."""
    try:
        ds = xr.open_dataset(path, mask_and_scale=True, decode_times=True)
    except Exception as exc:  # noqa: BLE001
        raise InvalidFile(f"unreadable NetCDF: {exc}") from exc
    with ds:
        missing = [v for v in dataset.variables if v not in ds.variables]
        if missing:
            raise InvalidFile(f"missing variables {missing}")
        if "time" not in ds.coords or ds.sizes.get("time", 0) == 0:
            raise Unavailable("file contains no time step")
        days = {str(t)[:10] for t in ds["time"].values}
        if day.isoformat() not in days:
            raise Unavailable(f"requested {day}, file has {sorted(days)}")
        if ds.sizes["time"] != 1:
            raise InvalidFile(f"expected one time step, got {ds.sizes['time']}")
        lat = next((n for n in ("latitude", "lat") if n in ds.coords), None)
        lon = next((n for n in ("longitude", "lon") if n in ds.coords), None)
        if not lat or not lon:
            raise InvalidFile("missing latitude/longitude")
        for name in (lat, lon):
            steps = np.diff(ds[name].values)
            if steps.size and not (np.all(steps > 0) or np.all(steps < 0)):
                raise InvalidFile(f"{name} is not monotonic")
        for v in dataset.variables:
            if not ds[v].attrs.get("units"):
                raise InvalidFile(f"{v} has no units attribute")


def _lock_key(dataset_id, aoi, day):
    return hashlib.sha256(f"{dataset_id}|{aoi.id}|{day}".encode()).hexdigest()


def _acquire(key):
    now = timezone.now()
    try:
        with transaction.atomic():
            IngestionLock.objects.create(key=key, acquired_at=now)
            return True
    except IntegrityError:
        return IngestionLock.objects.filter(key=key, acquired_at__lt=now - LOCK_STALE).update(acquired_at=now) == 1


def ingest_one(fetcher, dataset, aoi, day, max_attempts=4, backoff_s=2.0, sleep=time.sleep):
    """Download, validate, upload and register one daily tile. Returns the IngestionRun (or None if locked)."""
    if not dataset.resolved:
        raise ValueError(f"{dataset.dataset_id}: resolve the dataset ID first (manage.py resolve_datasets)")
    key = _lock_key(dataset.dataset_id, aoi, day)
    if not _acquire(key):
        log.info("skip %s %s %s: already running", dataset.dataset_id, aoi.slug, day)
        return None
    run = IngestionRun.objects.create(aoi=aoi, dataset_id=dataset.dataset_id, observation_date=day,
                                      status="RUNNING", started_at=timezone.now())
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            path = Path(tmp) / f"{dataset.key}_{aoi.slug}_{day:%Y%m%d}.nc"
            for attempt in range(1, max_attempts + 1):
                run.attempts = attempt
                try:
                    version, product_meta = fetcher.version(dataset.dataset_id)
                    response = fetcher.subset(dataset.dataset_id, version, dataset.variables + dataset.optional_variables,
                                              aoi.bbox, day, path)
                    break
                except Transient as exc:
                    if attempt == max_attempts:
                        raise
                    wait = backoff_s * 2 ** (attempt - 1)
                    log.warning("transient error for %s %s %s (attempt %d), retry in %.0fs: %s",
                                dataset.dataset_id, aoi.slug, day, attempt, wait, exc)
                    path.unlink(missing_ok=True)
                    sleep(wait)
            validate(path, dataset, day)
            size = path.stat().st_size
            asset, created = register(path, aoi, dataset.dataset_id, version, day, ingestion_run=run,
                                      provider_metadata=product_meta | {"subset_response": response})
        run.status, run.asset, run.bytes = "SUCCEEDED", asset, size
        log.info("%s asset %s (%d bytes) for %s %s %s", "new" if created else "unchanged", asset.asset_id, size,
                 dataset.dataset_id, aoi.slug, day)
    except Unavailable as exc:
        run.status, run.error = "UNAVAILABLE", str(exc)[:1000]
    except Exception as exc:  # noqa: BLE001 - recorded; partial files are discarded with the temp dir
        run.status, run.error = "FAILED", f"{type(exc).__name__}: {str(exc)[:900]}"
        log.warning("ingestion failed %s %s %s: %s", dataset.dataset_id, aoi.slug, day, run.error)
    finally:
        run.finished_at = timezone.now()
        run.save()
        IngestionLock.objects.filter(key=key).delete()
    return run


def daily(fetcher, today=None, lookback_days=7, aois=None, datasets=None, **kwargs):
    """Rolling lookback for late publication or revised data (identical files are deduplicated)."""
    today = today or timezone.now().date()
    aois = aois if aois is not None else list(Aoi.objects.filter(active=True))
    datasets = datasets or [d for d in L.DATASETS if d.role == "daily" and d.resolved]
    runs = []
    for offset in range(lookback_days, 0, -1):
        day = today - timedelta(days=offset)
        for dataset in datasets:
            for aoi in aois:
                run = ingest_one(fetcher, dataset, aoi, day, **kwargs)
                if run:
                    runs.append(run)
    return runs


def backfill(fetcher, dataset, aoi, start, end, **kwargs):
    """Resumable: dates that already have a READY asset are skipped; failures can be retried by rerunning."""
    runs, day = [], start
    done = set(RawAsset.objects.filter(dataset_id=dataset.dataset_id, aoi=aoi, status="READY",
                                       observation_date__range=(start, end)).values_list("observation_date", flat=True))
    while day <= end:
        if day not in done:
            run = ingest_one(fetcher, dataset, aoi, day, **kwargs)
            if run:
                runs.append(run)
        day += timedelta(days=1)
    return runs
