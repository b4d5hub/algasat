"""Unit tests for the science core (handoff 3.1, 3.2, 3.4 and section 4 acceptance criteria)."""
import tempfile
from datetime import date
from pathlib import Path
from unittest import TestCase

import numpy as np
import rasterio
from shapely.geometry import MultiPolygon, box

from processing.core import baseline as bl
from processing.core import geo
from processing.core.decode import DecodeError, Grid, load_chlorophyll
from processing.core.rasters import write_cog
from processing.tests.fixtures import write_chl

SETTINGS = {"chl_variable": "CHL", "uncertainty_variable": "CHL_uncertainty", "max_uncertainty": None,
            "flag_variable": None, "flags_to_mask": [], "median_quantile": 0.5, "candidate_quantile": 0.95,
            "quantile_method": "linear", "baseline_min_days": 30, "baseline_min_years": 3}


class ClassificationTests(TestCase):
    """Below / equal / above threshold, no baseline, invalid daily value, zero denominator."""

    def setUp(self):
        n = 7
        self.base = bl.Baseline(
            q50=np.array([[1, 1, 1, 1, 1, 1, 0]], np.float32),
            q95=np.array([[2, 2, 2, np.nan, 2, 2, 2]], np.float32),
            count=np.full((1, n), 40, np.int32), years=np.full((1, n), 4, np.int16),
            accepted=np.array([[True, True, True, False, True, True, True]]))
        self.chl = np.array([[1.5, 2.0, 2.5, 5.0, np.nan, -1.0, 5.0]], np.float32)

    def test_cases(self):
        classes, ratio = bl.classify(self.chl, self.base)
        self.assertEqual(classes.tolist(), [[0, 0, 1, 255, 255, 255, 255]])
        np.testing.assert_allclose(ratio[0, :3], [1.5, 2.0, 2.5])
        self.assertTrue(np.isnan(ratio[0, 3:]).all())

    def test_empty_baseline_is_all_no_data(self):
        classes, _ = bl.classify(self.chl, bl.empty_baseline(self.chl.shape))
        self.assertTrue((classes == bl.NO_DATA).all())


class BaselineTests(TestCase):
    def _obs(self, values_by_day):
        return [(day, np.array([[v]], np.float32)) for day, v in values_by_day]

    def test_quantiles_and_acceptance(self):
        days = [date(2019 + i // 10, 6, 1 + i % 10) for i in range(30)]  # 30 days, 3 years
        obs = self._obs(zip(days, range(1, 31)))
        result = bl.compute_baseline(obs, SETTINGS)
        self.assertTrue(result.accepted[0, 0])
        self.assertEqual(int(result.count[0, 0]), 30)
        self.assertEqual(int(result.years[0, 0]), 3)
        self.assertAlmostEqual(float(result.q50[0, 0]), 15.5, places=4)
        self.assertAlmostEqual(float(result.q95[0, 0]), 1 + 0.95 * 29, places=3)  # linear method, pinned

    def test_rejects_too_few_days_or_years(self):
        few_days = self._obs((date(2019 + i // 10, 6, 1 + i % 10), 1.0) for i in range(29))
        two_years = self._obs((date(2019 + i // 20, 6, 1 + i % 20), 1.0) for i in range(40))
        for obs in (few_days, two_years):
            result = bl.compute_baseline(obs, SETTINGS)
            self.assertFalse(result.accepted[0, 0])
            self.assertTrue(np.isnan(result.q95[0, 0]))

    def test_invalid_history_values_are_ignored(self):
        days = [date(2019 + i // 12, 6, 1 + i % 12) for i in range(36)]
        values = [np.nan if i % 6 == 0 else (-1.0 if i % 6 == 1 else 2.0) for i in range(36)]
        result = bl.compute_baseline(self._obs(zip(days, values)), SETTINGS)
        self.assertEqual(int(result.count[0, 0]), 24)
        self.assertFalse(result.accepted[0, 0])

    def test_history_is_strictly_before_target_and_same_month(self):
        obs = self._obs([(date(2024, 6, 1), 1), (date(2025, 6, 15), 1), (date(2025, 7, 1), 1), (date(2024, 6, 30), 1)])
        kept = bl.select_history(obs, 6, date(2025, 6, 15))
        self.assertEqual([d for d, _ in kept], [date(2024, 6, 1), date(2024, 6, 30)])


class DecodeTests(TestCase):
    def test_packed_values_fill_and_orientation(self):
        values = np.full((4, 3), 1.25, np.float32)
        values[0, 0] = 9.5      # north-west corner
        values[1, 1] = np.nan   # cloud / missing (written as _FillValue)
        values[2, 2] = 0.0      # non-positive -> rejected
        with tempfile.TemporaryDirectory() as tmp:
            for ascending in (True, False):
                path = write_chl(Path(tmp) / f"a{ascending}.nc", date(2026, 6, 1), values, ascending=ascending)
                chl = load_chlorophyll(path, SETTINGS)
                self.assertGreater(chl.grid.lat[0], chl.grid.lat[-1])  # north-up
                self.assertAlmostEqual(float(chl.values[0, 0]), 9.5, places=3)
                self.assertAlmostEqual(float(chl.values[3, 2]), 1.25, places=3)
                self.assertTrue(np.isnan(chl.values[1, 1]) and np.isnan(chl.values[2, 2]))
                self.assertEqual(chl.masked["nonpositive"], 1)
                self.assertEqual(chl.units, "milligram m-3")

    def test_uncertainty_mask_when_configured(self):
        values = np.ones((2, 2), np.float32)
        unc = np.array([[10, 500], [20, 30]], np.float32)
        with tempfile.TemporaryDirectory() as tmp:
            path = write_chl(Path(tmp) / "u.nc", date(2026, 6, 1), values, extra={"CHL_uncertainty": unc})
            chl = load_chlorophyll(path, SETTINGS | {"max_uncertainty": 100})
            self.assertTrue(np.isnan(chl.values[0, 1]))
            self.assertEqual(int(np.isfinite(chl.values).sum()), 3)

    def test_missing_variable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_chl(Path(tmp) / "x.nc", date(2026, 6, 1), np.ones((2, 2), np.float32))
            with self.assertRaises(DecodeError):
                load_chlorophyll(path, SETTINGS | {"chl_variable": "CHL_MISSING"})


def equator_grid(n=10, res=0.01):
    return Grid(lat=-(np.arange(n) * res) + (n - 1) * res / 2, lon=np.arange(n) * res)


class GeometryTests(TestCase):
    def test_connectivity_minimum_size_and_area(self):
        g = equator_grid()
        classes = np.zeros(g.shape, np.uint8)
        classes[1, 1] = classes[2, 2] = 1       # diagonal pair -> one region (8-neighbour)
        classes[6, 6] = classes[6, 7] = 1       # horizontal pair -> one region
        classes[9, 0] = 1                       # isolated pixel -> dropped (min 2)
        chl = np.where(classes == 1, 5.0, 1.0).astype(np.float32)
        ratio = chl.copy()
        regions = geo.candidate_regions(classes, chl, ratio, g.transform, 2)
        self.assertEqual(len(regions), 2)
        self.assertEqual(sorted(r.pixel_count for r in regions), [2, 2])
        for r in regions:
            self.assertIsInstance(r.geometry, MultiPolygon)
            self.assertTrue(r.geometry.is_valid)
            # 2 pixels of 0.01 deg near the equator: about 2 x 1.113 km x 1.106 km
            self.assertAlmostEqual(r.area_km2, 2 * 1.1132 * 1.1057, delta=0.03)

    def test_distance_and_buffer_in_metres(self):
        event = MultiPolygon([box(0.10, -0.005, 0.11, 0.005)])
        distance, hit = geo.distance_and_intersection(event, 0.0, 0.0, 10_000)
        self.assertAlmostEqual(distance, 0.10 * 111_320, delta=0.005 * 11_132)
        self.assertFalse(hit)
        self.assertTrue(geo.distance_and_intersection(event, 0.0, 0.0, 12_000)[1])

    def test_buffer_mask_and_coverage(self):
        g = equator_grid(n=21)
        mask = geo.buffer_mask(g, float(g.lon[10]), float(g.lat[10]), 2_500)
        self.assertTrue(mask[10, 10] and mask[10, 12] and not mask[10, 13])
        water = np.ones(g.shape, bool)
        all_missing = np.full(g.shape, bl.NO_DATA, np.uint8)
        self.assertEqual(geo.coverage(all_missing, water, mask)["status"], "unknown")
        no_water = geo.coverage(all_missing, np.zeros(g.shape, bool), mask)
        self.assertIsNone(no_water["fraction"])
        half = np.full(g.shape, bl.NO_DATA, np.uint8)
        half[:, :11] = 0
        cov = geo.coverage(half, water, mask)
        self.assertEqual(cov["status"], "observed")
        self.assertTrue(0.4 < cov["fraction"] < 0.7)


class CogTests(TestCase):
    def test_cog_keeps_georeference_units_and_nodata(self):
        g = Grid(lat=30.5 - 0.01 * np.arange(5), lon=-9.8 + 0.01 * np.arange(6))
        classes = np.zeros(g.shape, np.uint8)
        classes[0, 0] = 255
        classes[4, 5] = 1
        chl = np.full(g.shape, 1.5, np.float32)
        chl[2, 2] = np.nan
        with tempfile.TemporaryDirectory() as tmp:
            write_cog(Path(tmp) / "a.tif", classes, g, 255, "class", "anomaly", {"observation_date": "2026-06-01"})
            write_cog(Path(tmp) / "c.tif", chl, g, np.nan, "mg m-3", "chl", {"observation_date": "2026-06-01"})
            with rasterio.open(Path(tmp) / "a.tif") as src:
                self.assertEqual(src.crs.to_epsg(), 4326)
                self.assertEqual(src.nodata, 255)
                self.assertEqual(src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT"), "COG")
                self.assertEqual(src.tags()["observation_date"], "2026-06-01")
                row, col = src.index(float(g.lon[5]), float(g.lat[4]))
                self.assertEqual((row, col), (4, 5))
                self.assertEqual(int(src.read(1)[row, col]), 1)
            with rasterio.open(Path(tmp) / "c.tif") as src:
                self.assertTrue(np.isnan(src.nodata))
                self.assertEqual(src.units, ("mg m-3",))
                self.assertTrue(np.isnan(src.read(1)[2, 2]))


class StorageKeyTests(TestCase):
    def test_raw_key_is_safe_on_windows(self):
        from processing.storage import raw_key
        key = raw_key("UNRESOLVED:SST_ATL", "v1", date(2026, 12, 1), "aoi", ["analysed_sst"], "abc")
        self.assertNotIn(":", key)
        self.assertTrue(key.startswith("raw/copernicus/UNRESOLVED_SST_ATL/v1/2026-12-01/aoi/"))
        self.assertIn("/cmems_obs-oc_atl_bgc-plankton_nrt_l3-olci-1km_P1D/",
                      raw_key("cmems_obs-oc_atl_bgc-plankton_nrt_l3-olci-1km_P1D", "202411", date(2026, 12, 1), "a", ["CHL"], "x"))
