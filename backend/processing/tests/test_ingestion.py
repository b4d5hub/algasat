"""Ingestion worker tests with a fake Copernicus fetcher (handoff A4.3 acceptance criteria)."""
from datetime import date
from pathlib import Path

import numpy as np
from django.test import TestCase
from django.utils import timezone

from processing import ingestion
from processing import layers as L
from processing.models import IngestionLock, IngestionRun, RawAsset
from processing.storage import fetch_verified, store
from processing.tests.fixtures import N, write_chl
from processing.tests.test_pipeline import StoreMixin

DATASET = L.dataset("A")


class FakeFetcher:
    """Writes a fixture file; can raise a sequence of errors first."""

    def __init__(self, errors=(), values=None, file_day=None, variable="CHL"):
        self.errors = list(errors)
        self.values = values if values is not None else np.ones((N, N), np.float32)
        self.file_day = file_day
        self.calls = 0
        self.variable = variable

    def version(self, dataset_id):
        return "202411", {"product_id": "TEST"}

    def subset(self, dataset_id, version, variables, bbox, day, out_path):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        out_path.write_bytes(b"partial")      # a partial download that must never be published
        write_chl(out_path, self.file_day or day, self.values)
        if self.variable != "CHL":
            import xarray as xr
            ds = xr.open_dataset(out_path).load().rename({"CHL": self.variable})
            out_path.unlink()
            ds.to_netcdf(out_path)
        return {"status": "000"}


class IngestionTests(StoreMixin, TestCase):
    def setUp(self):
        self.make_world()
        self.day = date(2026, 12, 15)
        self.sleeps = []

    def ingest(self, fetcher, **kw):
        return ingestion.ingest_one(fetcher, DATASET, self.aoi, self.day, sleep=self.sleeps.append, **kw)

    def test_success_registers_ready_asset_with_metadata_and_checksum(self):
        run = self.ingest(FakeFetcher())
        self.assertEqual(run.status, "SUCCEEDED", run.error)
        asset = RawAsset.objects.get()
        self.assertEqual((asset.status, asset.dataset_version, asset.variables), ("READY", "202411", ["CHL"]))
        self.assertIn(f"raw/copernicus/{DATASET.dataset_id}/202411/2026-12-15/{self.aoi.id}/", asset.object_key)
        fetch_verified(store(), asset.object_key, asset.sha256, self.tmp / "check.nc")   # handoff demo
        self.assertFalse(IngestionLock.objects.exists())

    def test_repeat_does_not_duplicate(self):
        self.ingest(FakeFetcher())
        self.ingest(FakeFetcher())
        self.assertEqual(RawAsset.objects.count(), 1)
        self.assertEqual(IngestionRun.objects.filter(status="SUCCEEDED").count(), 2)

    def test_transient_errors_retry_with_backoff(self):
        run = self.ingest(FakeFetcher(errors=[ingestion.Transient("503"), ingestion.Transient("timeout")]))
        self.assertEqual((run.status, run.attempts), ("SUCCEEDED", 3))
        self.assertEqual(self.sleeps, [2.0, 4.0])

    def test_persistent_failure_is_failed_and_nothing_published(self):
        run = self.ingest(FakeFetcher(errors=[ingestion.Transient("x")] * 4))
        self.assertEqual(run.status, "FAILED")
        self.assertFalse(RawAsset.objects.exists())
        self.assertFalse(any(str(self.aoi.id) in str(p) for p in (self.tmp / "store").rglob("*.nc")))

    def test_unavailable_date(self):
        run = self.ingest(FakeFetcher(errors=[ingestion.Unavailable("not yet published")]))
        self.assertEqual(run.status, "UNAVAILABLE")
        run = self.ingest(FakeFetcher(file_day=date(2026, 12, 14)))     # provider returned another date
        self.assertEqual(run.status, "UNAVAILABLE")
        self.assertFalse(RawAsset.objects.exists())

    def test_invalid_file_is_never_ready(self):
        run = self.ingest(FakeFetcher(variable="OTHER"))
        self.assertEqual(run.status, "FAILED")
        self.assertIn("missing variables", run.error)
        self.assertFalse(RawAsset.objects.exists())

    def test_all_missing_file_stays_ready(self):
        run = self.ingest(FakeFetcher(values=np.full((N, N), np.nan, np.float32)))
        self.assertEqual(run.status, "SUCCEEDED")
        self.assertEqual(RawAsset.objects.get().coverage, 0.0)

    def test_lock_prevents_parallel_duplicate(self):
        IngestionLock.objects.create(key=ingestion._lock_key(DATASET.dataset_id, self.aoi, self.day),
                                     acquired_at=timezone.now())
        self.assertIsNone(self.ingest(FakeFetcher()))

    def test_daily_lookback_and_resumable_backfill(self):
        runs = ingestion.daily(FakeFetcher(), today=date(2026, 12, 18), lookback_days=7, aois=[self.aoi],
                               datasets=[DATASET], sleep=self.sleeps.append)
        self.assertEqual(sorted({r.observation_date.day for r in runs}), list(range(11, 18)))
        fetcher = FakeFetcher()
        ingestion.backfill(fetcher, DATASET, self.aoi, date(2026, 12, 9), date(2026, 12, 17), sleep=self.sleeps.append)
        self.assertEqual(fetcher.calls, 2)        # only 9 and 10 were missing

    def test_unresolved_dataset_is_refused(self):
        unresolved = L.Dataset("G", L.UNRESOLVED + "SST", ("analysed_sst",), "daily", "sst")
        with self.assertRaises(ValueError):
            ingestion.ingest_one(FakeFetcher(), unresolved, self.aoi, self.day)


class CredentialTests(TestCase):
    def test_no_credentials_fails_fast_instead_of_prompting(self):
        import os
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as empty, mock.patch.dict(os.environ, {
                "COPERNICUSMARINE_CREDENTIALS_DIRECTORY": empty, "COPERNICUSMARINE_SERVICE_USERNAME": "",
                "COPERNICUSMARINE_SERVICE_PASSWORD": ""}):
            with self.assertRaises(ingestion.MissingCredentials):
                ingestion.copernicus_credentials()
            with mock.patch.dict(os.environ, {"COPERNICUSMARINE_SERVICE_USERNAME": "u",
                                              "COPERNICUSMARINE_SERVICE_PASSWORD": "p"}):
                self.assertEqual(ingestion.copernicus_credentials(), ("u", "p"))
            Path(empty, ".copernicusmarine-credentials").write_text("x")
            self.assertEqual(ingestion.copernicus_credentials(), (None, None))
