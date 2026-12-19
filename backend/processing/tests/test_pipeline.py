"""Worker, zone status and alert-outbox tests on synthetic fixtures (handoff B3 acceptance criteria)."""
import shutil
import tempfile
from datetime import date, datetime, timedelta, timezone as dt_tz
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase as PlainTestCase

import numpy as np
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from alerts.models import StatusNotification
from portal.models import Observation, Workspace
from processing import layers as L
from processing import status
from processing.models import BloomEvent, ProcessingRun, RasterAsset, ZoneAlert, ZoneStatus
from processing.registration import register
from processing.services import aoi_from_geojson, process_pending
from processing.storage import store
from processing.tests.fixtures import LAT0, LON0, N, RES, history_values, write_chl

MY, NRT = L.CHL_MY, L.CHL_NRT
DAY = timezone.localdate() - timedelta(days=1)


def lonlat(row, col):
    return LON0 + RES * col, LAT0 + RES * (N - 1 - row)


def square_around(row, col, half):
    lon, lat = lonlat(row, col)
    d = RES * half
    return {"type": "Polygon", "coordinates": [[[lon - d, lat - d], [lon + d, lat - d], [lon + d, lat + d],
                                                 [lon - d, lat + d], [lon - d, lat - d]]]}


class StoreMixin:
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tmp = Path(tempfile.mkdtemp())
        cls.override = override_settings(STORAGE={"backend": "local", "bucket": "algasat-data",
                                                  "local_root": str(cls.tmp / "store")})
        cls.override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.override.disable()
        shutil.rmtree(cls.tmp, ignore_errors=True)
        super().tearDownClass()

    def make_world(self):
        w, s = LON0 - RES / 2, LAT0 - RES / 2
        e, n = LON0 + RES * (N - 0.5), LAT0 + RES * (N - 0.5)
        self.aoi = aoi_from_geojson("Test bay", {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]})
        user = get_user_model().objects.create_user(username="farmer@x.ma", email="farmer@x.ma", password="x-Pass-12345")
        self.workspace = Workspace.objects.create(user=user, organisation="Farm co", plan="pro", channels=["email"],
                                                  expires_on=timezone.localdate() + timedelta(days=30))
        # Zone of 3x3 pixels centred 3 pixels west of the bloom.
        self.zone = self.workspace.zones.create(name="Lot A", kind="farm", geometry=square_around(4, 3, 1.5),
                                                latitude=0, longitude=0, size=3, buffer_m=3000)
        self.far = self.workspace.zones.create(name="Far", kind="farm", geometry=square_around(17, 17, 1.5),
                                               latitude=0, longitude=0, size=3, buffer_m=1000)
        self.user = user

    def add(self, dataset, day, values, fetched=None):
        path = self.tmp / f"{dataset[-12:]}-{day}-{np.random.randint(1e9)}.nc"
        write_chl(path, day, values)
        return register(path, self.aoi, dataset, "202411", day, fetched or datetime.now(dt_tz.utc))[0]

    def add_history(self, years=(2022, 2023, 2024), days=10):
        for month in sorted({DAY.month, (DAY - timedelta(days=1)).month}):
            for y in years:
                for d in range(days):
                    self.add(MY, date(y, month, 1 + d), history_values(y * 100 + d))

    @staticmethod
    def calm():
        return np.full((N, N), 0.9, np.float32)

    def bloom(self):
        v = self.calm()
        v[3:6, 6:9] = 12.0          # 3x3 bloom east of zone "Lot A"
        v[15, 15] = 12.0            # isolated pixel: below minimum cluster size
        v[10:14, 0:4] = np.nan      # cloud
        return v

    def run_all(self):
        runs = process_pending()
        status.refresh(lookback_days=4000)
        return runs


class PipelineTests(StoreMixin, TestCase):
    def setUp(self):
        self.make_world()

    def test_detection_status_proximity_and_idempotent_rerun(self):
        self.add_history()
        self.add(NRT, DAY, self.bloom())
        run = self.run_all()[0]
        self.assertEqual(run.status, "SUCCEEDED", run.error)
        self.assertEqual((run.layer, run.coverage_status), ("chl", "observed"))
        self.assertAlmostEqual(run.valid_coverage, (N * N - 16) / (N * N), places=6)
        event = BloomEvent.objects.get(run=run)
        self.assertEqual(event.pixel_count, 9)
        self.assertEqual(set(RasterAsset.objects.filter(run=run).values_list("kind", flat=True)),
                         {"value_cog", "anomaly_cog", "anomaly_ratio_cog", "value_png", "anomaly_png"})
        for key in run.output_keys.values():
            self.assertTrue(store().exists(key))
        alert = ZoneAlert.objects.get(zone=self.zone, alert_type="candidate_bloom_proximity")
        self.assertTrue(alert.intersects_buffer and 0 < alert.distance_m < 3000)
        self.assertFalse(ZoneAlert.objects.filter(zone=self.far).exists())
        row = ZoneStatus.objects.get(zone=self.zone, layer="chl")
        self.assertEqual(row.status, "VIGILANCE")          # calm inside, bloom nearby
        self.assertIn("candidate_bloom_nearby", row.reasons)
        self.assertEqual(ZoneStatus.objects.get(zone=self.far, layer="chl").status, "NORMAL")
        self.assertEqual(Observation.objects.get(zone=self.zone).status, "watch")   # existing pages fed
        counts = (ProcessingRun.objects.count(), BloomEvent.objects.count(), ZoneAlert.objects.count(),
                  ZoneStatus.objects.count())
        self.assertEqual(self.run_all(), [])
        self.assertEqual(counts, (ProcessingRun.objects.count(), BloomEvent.objects.count(), ZoneAlert.objects.count(),
                                  ZoneStatus.objects.count()))

    def test_bloom_inside_zone_is_priority_and_notified_once(self):
        self.add_history()
        v = self.calm()
        v[3:6, 2:5] = 12.0          # bloom on the zone itself
        self.add(NRT, DAY - timedelta(days=1), self.calm())
        self.add(NRT, DAY, v)
        self.run_all()
        rows = list(ZoneStatus.objects.filter(zone=self.zone, layer="chl").order_by("observation_date"))
        self.assertEqual([r.status for r in rows], ["NORMAL", "PRELEVEMENT_PRIORITAIRE"])
        note = StatusNotification.objects.get(zone=self.zone)
        self.assertEqual((note.previous_status, note.status), ("NORMAL", "PRELEVEMENT_PRIORITAIRE"))
        self.run_all()
        self.assertEqual(StatusNotification.objects.filter(zone=self.zone).count(), 1)

    def test_new_revision_creates_new_output_and_updates_status(self):
        self.add_history()
        self.add(NRT, DAY, self.bloom())
        first = self.run_all()[0]
        self.add(NRT, DAY, self.calm(), fetched=datetime.now(dt_tz.utc) + timedelta(hours=1))
        second = self.run_all()[0]
        first.refresh_from_db()
        self.assertFalse(first.is_current)
        self.assertTrue(second.is_current)
        row = ZoneStatus.objects.get(zone=self.zone, layer="chl")
        self.assertEqual((row.run_id, row.status), (second.id, "NORMAL"))
        self.assertEqual(BloomEvent.objects.filter(run=first).count(), 1)   # history kept

    def test_all_missing_input_is_no_data_not_normal(self):
        self.add_history()
        self.add(NRT, DAY, np.full((N, N), np.nan, np.float32))
        run = self.run_all()[0]
        self.assertEqual((run.coverage_status, run.valid_coverage), ("unknown", 0.0))
        row = ZoneStatus.objects.get(zone=self.zone, layer="chl")
        self.assertEqual((row.status, row.reasons), ("NO_DATA", ["low_coverage"]))
        self.assertTrue(ZoneAlert.objects.filter(zone=self.zone, alert_type="unknown_coverage").exists())
        self.assertFalse(ZoneAlert.objects.filter(alert_type="candidate_bloom_proximity").exists())
        self.assertFalse(Observation.objects.filter(zone=self.zone).exists())

    def test_missing_or_insufficient_baseline_is_no_data(self):
        self.add_history(years=(2023, 2024), days=20)      # only two years
        self.add(NRT, DAY, self.bloom())
        run = self.run_all()[0]
        self.assertIn("baseline_insufficient", run.notes)
        self.assertEqual(run.events.count(), 0)
        row = ZoneStatus.objects.get(zone=self.zone, layer="chl")
        self.assertEqual((row.status, row.reasons), ("NO_DATA", ["baseline_insufficient"]))

    def test_checksum_mismatch_fails_the_run(self):
        self.add_history()
        asset = self.add(NRT, DAY, self.bloom())
        asset.sha256 = "0" * 64
        asset.save()
        self.assertEqual(process_pending()[0].status, "FAILED")

    def test_zone_edit_recomputes_under_new_revision(self):
        self.add_history()
        self.add(NRT, DAY, self.bloom())
        self.run_all()
        self.zone.geometry = square_around(4, 7, 1.5)    # move onto the bloom
        self.zone.revision += 1
        self.zone.save()
        status.refresh(lookback_days=4000)
        row = ZoneStatus.objects.get(zone=self.zone, zone_revision=2, layer="chl")
        self.assertEqual(row.status, "PRELEVEMENT_PRIORITAIRE")


def stats(**kw):
    base = {"water_pixels": 20, "valid_pixels": 20, "coverage": 1.0, "baseline_fraction": 1.0, "share_above_q90": 0.0,
            "share_above_q95": 0.0, "cluster_pixels": 0, "median_ratio": 1.0, "near_bloom": False, "anomaly": "ratio"}
    return base | kw


class StatusRuleTests(PlainTestCase):
    """Status fixtures: each status, coverage cut-off, No Data, smoothing, change / no change."""

    t = L.LAYERS["chl"].thresholds

    def rule(self, previous=(), **kw):
        return status.raw_status(stats(**kw), [SimpleNamespace(median_ratio=r) for r in previous], self.t)[0]

    def test_each_status(self):
        self.assertEqual(self.rule(), "NORMAL")
        self.assertEqual(self.rule(share_above_q90=0.10), "VIGILANCE")
        self.assertEqual(self.rule(near_bloom=True), "VIGILANCE")
        self.assertEqual(self.rule(share_above_q95=0.10, cluster_pixels=2, share_above_q90=0.2), "PRELEVEMENT_PRIORITAIRE")
        self.assertEqual(self.rule(share_above_q95=0.10, cluster_pixels=1, share_above_q90=0.2), "VIGILANCE")

    def test_coverage_cutoff_and_no_data(self):
        self.assertEqual(self.rule(coverage=0.29), "NO_DATA")
        self.assertEqual(self.rule(coverage=0.30), "NORMAL")
        self.assertEqual(self.rule(coverage=None), "NO_DATA")
        self.assertEqual(self.rule(baseline_fraction=0.4), "NO_DATA")
        self.assertEqual(self.rule(water_pixels=0), "NO_DATA")

    def test_rising_anomaly(self):
        self.assertEqual(self.rule(previous=(1.0, 1.1), median_ratio=1.25), "VIGILANCE")
        self.assertEqual(self.rule(previous=(1.0, 1.1), median_ratio=1.15), "NORMAL")   # below 1.2
        self.assertEqual(self.rule(previous=(1.3, 1.1), median_ratio=1.25), "NORMAL")   # not increasing

    def test_smoothing_keeps_highest_of_last_three_valid_days(self):
        d0 = date(2026, 6, 1)
        rows = [SimpleNamespace(observation_date=d0 + timedelta(days=i), raw_status=s) for i, s in enumerate(
            ["PRELEVEMENT_PRIORITAIRE", "NO_DATA", "NORMAL", "NORMAL", "NORMAL"])]
        self.assertEqual([status.smooth(rows, i, self.t) for i in range(5)],
                         ["PRELEVEMENT_PRIORITAIRE", "NO_DATA", "PRELEVEMENT_PRIORITAIRE", "PRELEVEMENT_PRIORITAIRE", "NORMAL"])
