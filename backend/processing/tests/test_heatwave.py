from datetime import date, timedelta
from unittest import TestCase

import numpy as np

from processing.core import heatwave as mhw


class HeatwaveTests(TestCase):
    def series(self, hot_days, start=date(2026, 7, 1), n=30):
        days = [start + timedelta(days=i) for i in range(n)]
        return ({d: (25.0 if i in hot_days else 20.0) for i, d in enumerate(days)}, {d: 22.0 for d in days})

    def test_five_days_minimum(self):
        self.assertEqual(mhw.events(*self.series(range(3, 7))), [])            # 4 days
        found = mhw.events(*self.series(range(3, 8)))                           # 5 days
        self.assertEqual(found, [(date(2026, 7, 4), date(2026, 7, 8))])
        self.assertEqual((mhw.heatwave_days(found), mhw.longest(found)), (5, 5))

    def test_gaps_of_two_days_are_joined(self):
        found = mhw.events(*self.series(list(range(0, 5)) + list(range(7, 12))))
        self.assertEqual(found, [(date(2026, 7, 1), date(2026, 7, 12))])
        found = mhw.events(*self.series(list(range(0, 5)) + list(range(8, 13))))   # 3-day gap
        self.assertEqual(len(found), 2)

    def test_missing_values_break_nothing(self):
        values, thresholds = self.series(range(3, 8))
        values[date(2026, 7, 20)] = None
        self.assertEqual(len(mhw.events(values, thresholds)), 1)

    def test_day_of_year_on_366_calendar(self):
        self.assertEqual(mhw.doy(date(2024, 2, 29)), 60)
        self.assertEqual(mhw.doy(date(2025, 3, 1)), mhw.doy(date(2024, 3, 1)))

    def test_climatology_window_and_smoothing(self):
        days = [date(y, 1, 1) + timedelta(days=i) for y in range(2015, 2025) for i in range(365)]
        stack = np.array([[20.0 + 5 * np.sin(2 * np.pi * mhw.doy(d) / 366)] for d in days], np.float32)
        clim = mhw.climatology_p90(days, stack)
        self.assertEqual(clim.shape, (366, 1))
        self.assertTrue(np.all(np.isfinite(clim)))
        self.assertAlmostEqual(float(clim[91, 0]), 25.0, delta=0.3)   # near the sine peak
