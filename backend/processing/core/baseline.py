"""3.2 Seasonal chlorophyll baseline and daily anomaly classification.

Baseline, per pixel i and calendar month m, from valid historical CHL observations
strictly before a cutoff date:
    Q50, Q95  (numpy.nanquantile, pinned method), valid-day count, distinct years.
A pixel is accepted when it has >= min_days valid days spanning >= min_years years.

Daily classification (uint8):
    1   candidate      CHL > Q95
    0   no candidate   CHL <= Q95
    255 No Data        invalid CHL, baseline not accepted, or Q50 <= 0
"""
from dataclasses import dataclass
from datetime import date

import numpy as np

NO_DATA = 255
CANDIDATE = 1
NO_CANDIDATE = 0


@dataclass
class Baseline:
    q50: np.ndarray        # float32, NaN where not accepted
    q95: np.ndarray        # float32, NaN where not accepted
    count: np.ndarray      # int32 valid days per pixel (before acceptance)
    years: np.ndarray      # int16 distinct years with >= 1 valid day
    accepted: np.ndarray   # bool
    q90: np.ndarray = None  # float32, NaN where not accepted

    def summary(self):
        observed = self.count > 0
        return {
            "pixels": int(self.count.size), "water_pixels": int(observed.sum()),
            "accepted_pixels": int(self.accepted.sum()),
            "valid_days_min": int(self.count[observed].min()) if observed.any() else 0,
            "valid_days_median": float(np.median(self.count[observed])) if observed.any() else 0.0,
            "valid_days_max": int(self.count.max()) if self.count.size else 0,
        }


def select_history(observations, month, cutoff):
    """Keep (date, array) pairs from the given calendar month strictly before `cutoff`."""
    return [(day, values) for day, values in observations if day.month == month and day < cutoff]


def compute_baseline(observations, settings, chunk_rows=128):
    """observations: list of (datetime.date, float32 2-D array) on one common grid.

    Memory stays bounded by processing row chunks.
    """
    if not observations:
        raise ValueError("no historical observations")
    days = [day for day, _ in observations]
    shape = observations[0][1].shape
    if any(values.shape != shape for _, values in observations):
        raise ValueError("historical arrays are not on one grid")
    q_med, q_hi = settings["median_quantile"], settings["candidate_quantile"]
    q_watch = settings.get("vigilance_quantile", 0.90)
    method = settings["quantile_method"]
    years = np.array([day.year for day in days])
    unique_years = np.unique(years)

    q50 = np.full(shape, np.nan, np.float32)
    q95 = np.full(shape, np.nan, np.float32)
    q90 = np.full(shape, np.nan, np.float32)
    count = np.zeros(shape, np.int32)
    n_years = np.zeros(shape, np.int16)
    for start in range(0, shape[0], chunk_rows):
        rows = slice(start, min(start + chunk_rows, shape[0]))
        stack = np.stack([values[rows] for _, values in observations]).astype(np.float32)
        stack[~np.isfinite(stack)] = np.nan
        if settings.get("positive", True):
            stack[stack <= 0] = np.nan
        valid = np.isfinite(stack)
        count[rows] = valid.sum(axis=0)
        for year in unique_years:
            n_years[rows] += valid[years == year].any(axis=0)
        has_data = count[rows] > 0
        if has_data.any():
            sub = stack[:, has_data]
            q = np.nanquantile(sub, [q_med, q_watch, q_hi], axis=0, method=method)
            q50[rows][has_data] = q[0]
            q90[rows][has_data] = q[1]
            q95[rows][has_data] = q[2]
    accepted = (count >= settings["baseline_min_days"]) & (n_years >= settings["baseline_min_years"])
    for q in (q50, q90, q95):
        q[~accepted] = np.nan
    return Baseline(q50=q50, q95=q95, q90=q90, count=count, years=n_years, accepted=accepted)


def classify(chl, baseline, positive=True, anomaly="ratio"):
    """Return (classification uint8, anomaly float32 with NaN = No Data).

    anomaly="ratio": value / Q50 (Q50 must be > 0). anomaly="delta": value - Q50 (SST).
    """
    usable = np.isfinite(chl) & baseline.accepted & np.isfinite(baseline.q50) & np.isfinite(baseline.q95)
    if positive:
        usable &= chl > 0
    if anomaly == "ratio":
        usable &= baseline.q50 > 0
    classes = np.full(chl.shape, NO_DATA, np.uint8)
    with np.errstate(invalid="ignore", divide="ignore"):
        classes[usable] = np.where(chl[usable] > baseline.q95[usable], CANDIDATE, NO_CANDIDATE)
        ratio = np.full(chl.shape, np.nan, np.float32)
        if anomaly == "ratio":
            ratio[usable] = chl[usable] / baseline.q50[usable]
        else:
            ratio[usable] = chl[usable] - baseline.q50[usable]
    return classes, ratio


def empty_baseline(shape):
    """Baseline with nothing accepted: every pixel classifies as No Data."""
    return Baseline(q50=np.full(shape, np.nan, np.float32), q95=np.full(shape, np.nan, np.float32),
                    q90=np.full(shape, np.nan, np.float32),
                    count=np.zeros(shape, np.int32), years=np.zeros(shape, np.int16),
                    accepted=np.zeros(shape, bool))


def period(days):
    return (min(days), max(days)) if days else (None, None)


def to_date(value):
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
