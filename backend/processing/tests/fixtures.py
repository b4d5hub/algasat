"""Synthetic test fixtures. These are NOT satellite data: they only exercise the code paths
(CF packing, fill values, ascending latitudes, clouds) with known answers."""
from datetime import datetime

import numpy as np
import xarray as xr

LAT0, LON0, RES, N = 30.30, -9.80, 0.01, 20  # small grid off Agadir


def grid(n=N, ascending=True, m=None):
    lat = LAT0 + RES * np.arange(n)
    lon = LON0 + RES * np.arange(n if m is None else m)
    return (lat if ascending else lat[::-1]), lon


def write_chl(path, day, values, ascending=True, packed=True, extra=None):
    """values: 2-D array in north-up order (row 0 = northernmost). NaN = missing."""
    lat, lon = grid(values.shape[0], ascending, values.shape[1])
    data = values[::-1] if ascending else values
    da = xr.DataArray(data[None].astype(np.float32), dims=("time", "latitude", "longitude"),
                      attrs={"units": "milligram m-3", "standard_name": "mass_concentration_of_chlorophyll_a_in_sea_water"})
    ds = xr.Dataset({"CHL": da}, coords={"time": [np.datetime64(datetime(day.year, day.month, day.day))],
                                         "latitude": lat, "longitude": lon},
                    attrs={"title": "synthetic test fixture", "product_version": "test"})
    for name, arr in (extra or {}).items():
        ds[name] = (("time", "latitude", "longitude"), (arr[::-1] if ascending else arr)[None].astype(np.float32))
    encoding = {"CHL": {"dtype": "int16", "scale_factor": 0.001, "add_offset": 0.0, "_FillValue": -32768}} if packed else {}
    ds.to_netcdf(path, encoding=encoding)
    return path


def history_values(seed, n=N):
    rng = np.random.default_rng(seed)
    return rng.lognormal(mean=0.0, sigma=0.25, size=(n, n)).astype(np.float32)
