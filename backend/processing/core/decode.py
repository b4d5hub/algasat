"""B2.1 Decode and mask a Copernicus NetCDF layer (CHL, SPM, SST).

Pure functions (no Django). xarray applies CF decoding: _FillValue, scale_factor and
add_offset become NaN / physical units. Land, cloud and missing cells are NaN in L3
products; we additionally reject non-finite and non-positive CHL and apply optional
quality masks (uncertainty threshold, CF flag variable) when configured.
"""
from dataclasses import dataclass, field

import numpy as np
import xarray as xr

LAT_NAMES = ("latitude", "lat")
LON_NAMES = ("longitude", "lon")


class DecodeError(ValueError):
    pass


@dataclass
class Grid:
    """Regular lat/lon grid, stored north-up (latitudes descending)."""

    lat: np.ndarray
    lon: np.ndarray

    @property
    def shape(self):
        return (self.lat.size, self.lon.size)

    @property
    def res(self):
        return (float(abs(self.lon[1] - self.lon[0])) if self.lon.size > 1 else 0.0,
                float(abs(self.lat[1] - self.lat[0])) if self.lat.size > 1 else 0.0)

    @property
    def transform(self):
        from rasterio.transform import from_origin
        dx, dy = self.res
        return from_origin(float(self.lon[0]) - dx / 2, float(self.lat[0]) + dy / 2, dx, dy)

    @property
    def bounds(self):
        dx, dy = self.res
        return [round(float(self.lon[0] - dx / 2), 8), round(float(self.lat[-1] - dy / 2), 8),
                round(float(self.lon[-1] + dx / 2), 8), round(float(self.lat[0] + dy / 2), 8)]

    def matches(self, other, tolerance_fraction=0.01):
        if self.shape != other.shape:
            return False
        dx, dy = self.res
        return (np.allclose(self.lon, other.lon, atol=dx * tolerance_fraction)
                and np.allclose(self.lat, other.lat, atol=dy * tolerance_fraction))

    def describe(self):
        return {"crs": "EPSG:4326", "shape": list(self.shape), "res": list(self.res), "bounds": self.bounds,
                "transform": list(self.transform)[:6]}


@dataclass
class Field:
    values: np.ndarray            # float32, NaN = No Data, north-up
    grid: Grid
    units: str
    original_time: str
    attributes: dict = field(default_factory=dict)
    masked: dict = field(default_factory=dict)  # reason -> pixel count


def _coord(ds, names):
    for name in names:
        if name in ds.coords or name in ds.variables:
            return name
    raise DecodeError(f"missing coordinate, expected one of {names}")


def _check_regular(values, name):
    if values.size < 2:
        return
    steps = np.diff(values)
    if not np.allclose(steps, steps[0], rtol=1e-3, atol=1e-9):
        raise DecodeError(f"{name} spacing is not regular")


def _jsonable(attrs):
    out = {}
    for key, value in attrs.items():
        if isinstance(value, np.ndarray):
            value = value.tolist()
        elif isinstance(value, np.generic):
            value = value.item()
        out[str(key)] = value if isinstance(value, (str, int, float, bool, list, type(None))) else str(value)
    return out


def _flag_mask(var, meanings_to_mask):
    """Boolean mask of pixels raising any of the named CF flags (flag_masks or flag_values)."""
    meanings = str(var.attrs.get("flag_meanings", "")).split()
    raw = var.values
    masks = var.attrs.get("flag_masks")
    out = np.zeros(raw.shape, dtype=bool)
    for wanted in meanings_to_mask:
        if wanted not in meanings:
            raise DecodeError(f"flag '{wanted}' not in flag_meanings of {var.name}")
        index = meanings.index(wanted)
        if masks is not None:
            bit = int(np.atleast_1d(masks)[index])
            out |= (np.nan_to_num(raw).astype(np.int64) & bit) != 0
        else:
            out |= raw == np.atleast_1d(var.attrs["flag_values"])[index]
    return out


KELVIN_UNITS = {"k", "kelvin", "kelvins"}


def load_chlorophyll(path, settings):
    return load_variable(path, settings["chl_variable"], settings, positive=True)


def load_variable(path, name, settings, positive=True, kelvin_to_celsius=False):
    """Open a NetCDF file and return one masked variable on a north-up grid.

    positive: reject values <= 0 (CHL, SPM). kelvin_to_celsius: convert when units are K (SST).
    """
    try:
        ds = xr.open_dataset(path, mask_and_scale=True, decode_times=True)
    except Exception as exc:  # noqa: BLE001 - any read failure is a decode failure
        raise DecodeError(f"cannot open NetCDF: {exc}") from exc
    with ds:
        if name not in ds.variables:
            raise DecodeError(f"variable {name} not found; has {sorted(ds.data_vars)}")
        lat_name, lon_name = _coord(ds, LAT_NAMES), _coord(ds, LON_NAMES)
        chl = ds[name]
        original_time = ""
        if "time" in chl.dims:
            if chl.sizes["time"] != 1:
                raise DecodeError(f"expected one time step, got {chl.sizes['time']}")
            original_time = str(ds["time"].values[0])
            chl = chl.isel(time=0)
        extra = [d for d in chl.dims if d not in (lat_name, lon_name)]
        if extra:
            raise DecodeError(f"unexpected dimensions {extra}")
        chl = chl.transpose(lat_name, lon_name)
        lat, lon = ds[lat_name].values.astype(float), ds[lon_name].values.astype(float)
        _check_regular(lat, "latitude")
        _check_regular(lon, "longitude")
        values = chl.values.astype(np.float32)
        masked = {"missing_or_invalid": int((~np.isfinite(values)).sum())}

        units = str(chl.attrs.get("units", ""))
        if kelvin_to_celsius and units.strip().lower() in KELVIN_UNITS:
            values = values - np.float32(273.15)
            units = "degC"
        if positive:
            nonpositive = np.isfinite(values) & (values <= 0)
            masked["nonpositive"] = int(nonpositive.sum())
            values[nonpositive] = np.nan

        unc_name, limit = settings.get("uncertainty_variable"), settings.get("max_uncertainty")
        if limit is not None and unc_name in ds.variables:
            unc = ds[unc_name].isel(time=0) if "time" in ds[unc_name].dims else ds[unc_name]
            bad = np.isfinite(values) & ~(unc.transpose(lat_name, lon_name).values <= limit)
            masked["uncertainty"] = int(bad.sum())
            values[bad] = np.nan

        flag_name = settings.get("flag_variable")
        if flag_name:
            if flag_name not in ds.variables:
                raise DecodeError(f"flag variable {flag_name} not found")
            flags = ds[flag_name].isel(time=0) if "time" in ds[flag_name].dims else ds[flag_name]
            bad = np.isfinite(values) & _flag_mask(flags.transpose(lat_name, lon_name), settings.get("flags_to_mask", []))
            masked["flags"] = int(bad.sum())
            values[bad] = np.nan

        if lat.size > 1 and lat[1] > lat[0]:  # store north-up
            lat, values = lat[::-1], values[::-1, :]
        if lon.size > 1 and lon[1] < lon[0]:
            lon, values = lon[::-1], values[:, ::-1]
        return Field(
            values=np.ascontiguousarray(values, dtype=np.float32), grid=Grid(lat=lat, lon=lon),
            units=units, original_time=original_time,
            attributes={"global": _jsonable(ds.attrs), "variable": _jsonable(chl.attrs)}, masked=masked,
        )


def align(values, source, target, method="linear"):
    """Put `values` (on `source`) onto `target`. Identity when grids match.

    Continuous values use documented linear interpolation; masks/counts use "nearest".
    Cells outside the source extent become NaN.
    """
    if source.matches(target):
        return values
    import xarray as xr
    da = xr.DataArray(values, dims=("lat", "lon"), coords={"lat": source.lat, "lon": source.lon})
    out = da.interp(lat=target.lat, lon=target.lon, method=method)
    return out.values.astype(values.dtype if method == "nearest" else np.float32)
