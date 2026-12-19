"""SYNTHETIC demo data for frontend development. Not satellite data.

Generates NetCDF files that imitate the Copernicus layout (packed integers, fill values,
SST in kelvin, land and clouds as missing) for the Souss-Massa tile: a seasonal history for
the months of the demo days and the last 7 days, with a chlorophyll anomaly growing
offshore Agadir and a warm SST episode, then runs the normal pipeline. Every asset, run
and status is flagged synthetic=True, and the alerts module never sends synthetic alerts.
"""
import json
import secrets
import tempfile
from datetime import date, datetime, timedelta, timezone as dt_tz
from pathlib import Path

import numpy as np
import xarray as xr
from django.conf import settings
from django.contrib.auth import get_user_model
from rasterio import features
from rasterio.transform import from_origin
from scipy import ndimage

from billing.services import PLANS
from portal.models import Workspace
from . import layers as L
from .registration import register
from .services import get_aoi

RES = 0.01
VERSION = "synthetic-demo"
BLOOM_CENTRE = (-9.74, 30.43)       # offshore Agadir
PLUME_CENTRE = (-9.66, 30.36)       # Souss river mouth
FARM = [[-9.80, 30.40], [-9.74, 30.40], [-9.74, 30.45], [-9.80, 30.45], [-9.80, 30.40]]
INTAKE = [[-9.78, 30.06], [-9.72, 30.06], [-9.72, 30.11], [-9.78, 30.11], [-9.78, 30.06]]


def grid(aoi):
    w, s, e, n = aoi.bbox
    lon = np.round(np.arange(w + RES / 2, e, RES), 5)
    lat = np.round(np.arange(n - RES / 2, s, -RES), 5)    # north-up
    return lat, lon


def land_mask(lat, lon):
    data = json.loads((settings.FRONTEND / "assets" / "geo" / "land.json").read_text(encoding="utf-8"))
    transform = from_origin(lon[0] - RES / 2, lat[0] + RES / 2, RES, RES)
    shapes = [f["geometry"] for f in data["features"]]
    return features.geometry_mask(shapes, out_shape=(lat.size, lon.size), transform=transform, invert=True)


def smooth_noise(rng, shape, sigma):
    field = ndimage.gaussian_filter(rng.standard_normal(shape), sigma)
    return field / (field.std() or 1)


def bump(lat, lon, centre, radius_km):
    lon2, lat2 = np.meshgrid(lon, lat)
    dx = (lon2 - centre[0]) * 111.32 * np.cos(np.radians(centre[1]))
    dy = (lat2 - centre[1]) * 111.32
    return np.exp(-(dx ** 2 + dy ** 2) / (2 * radius_km ** 2))


class Scene:
    def __init__(self, aoi, seed=7):
        self.lat, self.lon = grid(aoi)
        self.land = land_mask(self.lat, self.lon)
        water = ~self.land
        distance_km = ndimage.distance_transform_edt(water) * RES * 111.32 * 0.86
        self.coastal = np.exp(-distance_km / 25.0)
        rng = np.random.default_rng(seed)
        self.pattern = smooth_noise(rng, self.land.shape, 6)

    def day_fields(self, day, rng, bloom=0.0, warm=0.0, plume=0.0, weather_amp=0.25):
        shape = self.land.shape
        season = np.cos(2 * np.pi * (day.timetuple().tm_yday - 100) / 365.25)
        weather = smooth_noise(rng, shape, 4)
        chl = np.exp(np.log(0.4) + 1.6 * self.coastal + 0.25 * self.pattern + weather_amp * weather + 0.2 * season)
        chl *= 1 + bloom * bump(self.lat, self.lon, BLOOM_CENTRE, 6.0)
        sst = 273.15 + 18.5 - 2.5 * self.coastal + 2.0 * np.sin(2 * np.pi * (day.timetuple().tm_yday - 120) / 365.25) \
            + 1.6 * weather_amp * weather + 0.3 * self.pattern + warm * bump(self.lat, self.lon, BLOOM_CENTRE, 35.0)
        spm = np.exp(np.log(0.6) + 1.8 * self.coastal + 1.2 * weather_amp * weather) * (1 + plume * bump(self.lat, self.lon, PLUME_CENTRE, 5.0))
        clouds = smooth_noise(rng, shape, 10) > rng.uniform(0.9, 1.6)   # roughly 5-18 % of the tile
        out = {}
        for key, values in (("chl", chl), ("sst", sst), ("spm", spm)):
            values = values.astype(np.float32)
            values[self.land] = np.nan
            if key != "sst":   # L4 SST is gap-free; ocean-colour products have clouds
                values[clouds] = np.nan
            out[key] = values
        return out

    def write(self, path, key, day, values):
        layer = L.LAYERS[key]
        spec = {"chl": ("CHL", "milligram m-3", 0.001), "spm": ("SPM", "g m-3", 0.001), "sst": (layer.variable, "kelvin", 0.01)}
        name, units, scale = spec[key]
        offset = 273.15 if key == "sst" else 0.0
        data = values[::-1][None]   # files store ascending latitudes, like many provider files
        ds = xr.Dataset({name: (("time", "latitude", "longitude"), data,
                                {"units": units, "long_name": f"SYNTHETIC {layer.label}"})},
                        coords={"time": [np.datetime64(datetime(day.year, day.month, day.day))],
                                "latitude": self.lat[::-1], "longitude": self.lon},
                        attrs={"title": "AlgaSat SYNTHETIC demo fixture - not satellite data", "synthetic": "true"})
        ds.to_netcdf(path, encoding={name: {"dtype": "int16", "scale_factor": scale, "add_offset": offset,
                                            "_FillValue": -32768}})


def history_days(demo_days, years=4, per_month=10):
    months = sorted({(d.month) for d in demo_days})
    out = []
    for year in range(demo_days[-1].year - years, demo_days[-1].year):
        for month in months:
            for i in range(per_month):
                out.append(date(year, month, 1 + i * 27 // per_month))
    return out


def seed(today=None, aoi_slug="souss-massa", email="demo@algasat.local", password=None, stdout=print):
    today = today or datetime.now(dt_tz.utc).date()
    aoi = get_aoi(aoi_slug)
    scene = Scene(aoi)
    demo_days = [today - timedelta(days=i) for i in range(7, 0, -1)]
    blooms = [0, 0, 0.35, 0.8, 1.6, 2.6, 3.5]
    warms = [0, 0.3, 1.6, 1.8, 1.9, 2.0, 2.1]
    plumes = [0, 0, 0, 0, 2.5, 0.5, 0]
    created = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        jobs = [(d, L.LAYERS[k].history[0], k, {}) for d in history_days(demo_days) for k in L.LAYERS]
        jobs += [(d, L.LAYERS[k].primary, k, {"bloom": b, "warm": w, "plume": p, "weather_amp": 0.1})
                 for d, b, w, p in zip(demo_days, blooms, warms, plumes) for k in L.LAYERS]
        cache = {}
        for day, dataset_id, key, effects in jobs:
            if (day, tuple(effects.items())) not in cache:
                cache.clear()
                cache[(day, tuple(effects.items()))] = scene.day_fields(day, np.random.default_rng(day.toordinal()), **effects)
            values = cache[(day, tuple(effects.items()))][key]
            path = Path(tmp) / f"{key}-{day}.nc"
            scene.write(path, key, day, values)
            _, new = register(path, aoi, dataset_id, VERSION, day, synthetic=True,
                              provider_metadata={"synthetic": True, "generator": "processing.demo"})
            created += new
    stdout(f"synthetic assets registered: {created}")

    User = get_user_model()
    user = User.objects.filter(username=email).first()
    if user is None:
        password = password or secrets.token_urlsafe(10)
        user = User.objects.create_user(username=email, email=email, first_name="Démo", password=password)
        stdout(f"demo account: {email} / {password}")
    elif password:
        user.set_password(password)
        user.save()
        stdout(f"demo account password reset: {email} / {password}")
    workspace, _ = Workspace.objects.get_or_create(user=user, defaults={"organisation": "AlgaSat démo", "channels": ["email"]})
    workspace.plan, workspace.expires_on, workspace.cancelled = "institution", today + timedelta(days=365), False
    workspace.setup_complete = True
    workspace.save()
    for name, kind, ring in (("Parc conchylicole Agadir (démo)", "farm", FARM),
                             ("Prise d'eau dessalement (démo)", "desalination_intake", INTAKE)):
        if not workspace.zones.filter(name=name).exists():
            xs, ys = zip(*ring)
            workspace.zones.create(name=name, kind=kind, geometry={"type": "Polygon", "coordinates": [ring]},
                                   latitude=round(sum(ys[:-1]) / 4, 6), longitude=round(sum(xs[:-1]) / 4, 6), size=6)
    assert PLANS["institution"].zones >= workspace.zones.count()
    return workspace
