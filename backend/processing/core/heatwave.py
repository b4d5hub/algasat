"""B2.4 Marine heatwaves, Hobday et al. (2016).

Climatology: for each day of year d, the 90th percentile of all values within an
11-day window centred on d (all years pooled), then smoothed with a 31-day circular
moving average. A heatwave is at least 5 consecutive days above that threshold;
two events separated by 2 days or fewer are joined.
"""
from datetime import date, timedelta

import numpy as np

WINDOW_HALF = 5        # 11-day window
SMOOTH_DAYS = 31
MIN_DURATION = 5
MAX_GAP = 2
PERCENTILE = 0.90


def doy(day):
    """Day of year on a 366-day calendar (Feb 29 = 60, non-leap days after Feb shifted by one)."""
    n = day.timetuple().tm_yday
    is_leap = day.year % 4 == 0 and (day.year % 100 != 0 or day.year % 400 == 0)
    return n + 1 if (not is_leap and n >= 60) else n


def _smooth(values):
    """31-day circular moving average along axis 0, ignoring NaN."""
    k = SMOOTH_DAYS // 2
    padded = np.concatenate([values[-k:], values, values[:k]], axis=0)
    valid = np.isfinite(padded)
    filled = np.where(valid, padded, 0.0)
    csum = np.cumsum(np.concatenate([np.zeros((1,) + values.shape[1:]), filled]), axis=0)
    ccount = np.cumsum(np.concatenate([np.zeros((1,) + values.shape[1:]), valid]), axis=0)
    total = csum[SMOOTH_DAYS:] - csum[:-SMOOTH_DAYS]
    count = ccount[SMOOTH_DAYS:] - ccount[:-SMOOTH_DAYS]
    with np.errstate(invalid="ignore", divide="ignore"):
        return (total / count).astype(np.float32)[: values.shape[0]]


def climatology_p90(days, stack, method="linear"):
    """days: list of dates; stack: (time, ...) float array. Returns (366, ...) smoothed P90."""
    doys = np.array([doy(d) for d in days])
    out = np.full((366,) + stack.shape[1:], np.nan, np.float32)
    for d in range(1, 367):
        distance = np.abs(doys - d)
        distance = np.minimum(distance, 366 - distance)
        pool = stack[distance <= WINDOW_HALF]
        if pool.shape[0] and np.isfinite(pool).any():
            with np.errstate(all="ignore"):
                import warnings
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", RuntimeWarning)
                    out[d - 1] = np.nanquantile(pool, PERCENTILE, axis=0, method=method)
    return _smooth(out)


def events(series, thresholds):
    """series, thresholds: dict date -> value (missing days allowed).

    Returns a list of (start, end) date pairs for heatwave events.
    """
    above = sorted(d for d, v in series.items()
                   if v is not None and thresholds.get(d) is not None and np.isfinite(v) and v > thresholds[d])
    runs = []
    for day in above:
        if runs and day - runs[-1][1] == timedelta(days=1):
            runs[-1][1] = day
        else:
            runs.append([day, day])
    runs = [r for r in runs if (r[1] - r[0]).days + 1 >= MIN_DURATION]
    joined = []
    for start, end in runs:
        if joined and (start - joined[-1][1]).days - 1 <= MAX_GAP:
            joined[-1][1] = end
        else:
            joined.append([start, end])
    return [(s, e) for s, e in joined]


def in_heatwave(day, series, thresholds):
    return any(s <= day <= e for s, e in events(series, thresholds))


def heatwave_days(found):
    return sum((e - s).days + 1 for s, e in found)


def longest(found):
    return max(((e - s).days + 1 for s, e in found), default=0)


__all__ = ["doy", "climatology_p90", "events", "in_heatwave", "heatwave_days", "longest", "date"]
