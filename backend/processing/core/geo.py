"""3.4 Candidate regions, polygons, areas, farm distances, buffers and coverage.

- 8-neighbour connected components (scipy.ndimage.label), minimum cluster size.
- Polygonised with rasterio.features.shapes over the valid candidate mask.
- Areas are geodesic (pyproj.Geod on WGS84).
- Farm distances and buffers use an azimuthal equidistant projection centred on the
  farm, where distance from the centre is the true geodesic distance (metres).
"""
from dataclasses import dataclass

import numpy as np
from pyproj import CRS, Geod, Transformer
from rasterio import features
from scipy import ndimage
from shapely import make_valid
from shapely.geometry import MultiPolygon, Point, mapping, shape
from shapely.ops import transform as shp_transform
from shapely.ops import unary_union

from .baseline import CANDIDATE, NO_DATA

GEOD = Geod(ellps="WGS84")
EIGHT = np.ones((3, 3), dtype=int)


@dataclass
class Region:
    label: int
    geometry: MultiPolygon
    pixel_count: int
    area_km2: float
    max_chl: float
    mean_ratio: float


def as_multipolygon(geom):
    geom = make_valid(geom)
    if geom.geom_type == "Polygon":
        return MultiPolygon([geom])
    if geom.geom_type == "MultiPolygon":
        return geom
    parts = [g for g in getattr(geom, "geoms", []) if g.geom_type in ("Polygon", "MultiPolygon")]
    polys = []
    for part in parts:
        polys.extend(part.geoms if part.geom_type == "MultiPolygon" else [part])
    return MultiPolygon(polys)


def geodesic_area_km2(geom):
    area, _ = GEOD.geometry_area_perimeter(geom)
    return abs(area) / 1e6


def candidate_regions(classes, chl, ratio, transform, min_pixels):
    """Label candidate pixels (8-connectivity) and return regions with >= min_pixels."""
    candidate = classes == CANDIDATE
    labels, count = ndimage.label(candidate, structure=EIGHT)
    if count == 0:
        return []
    sizes = np.bincount(labels.ravel())
    keep = np.zeros(count + 1, dtype=bool)
    keep[1:] = sizes[1:] >= min_pixels
    labels = np.where(keep[labels], labels, 0).astype(np.int32)
    pieces = {}
    for geom, value in features.shapes(labels, mask=labels > 0, connectivity=4, transform=transform):
        pieces.setdefault(int(value), []).append(shape(geom))
    regions = []
    for new_label, old in enumerate(sorted(pieces), start=1):
        geometry = as_multipolygon(unary_union(pieces[old]))
        cells = labels == old
        regions.append(Region(
            label=new_label, geometry=geometry, pixel_count=int(cells.sum()),
            area_km2=geodesic_area_km2(geometry), max_chl=float(np.nanmax(chl[cells])),
            mean_ratio=float(np.nanmean(ratio[cells])),
        ))
    return regions


def _local(lon, lat):
    crs = CRS.from_proj4(f"+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m")
    forward = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform
    return forward


def farm_shape(farm_geometry, lon, lat):
    return shape(farm_geometry) if farm_geometry else Point(lon, lat)


def distance_and_intersection(event_geom, farm_lon, farm_lat, buffer_m, farm_geometry=None):
    """Return (distance_m from farm footprint to event, event intersects farm buffer)."""
    forward = _local(farm_lon, farm_lat)
    event_m = shp_transform(forward, event_geom)
    farm_m = shp_transform(forward, farm_shape(farm_geometry, farm_lon, farm_lat))
    distance = float(event_m.distance(farm_m))
    return distance, bool(event_m.intersects(farm_m.buffer(buffer_m, quad_segs=32)))


def pixel_centres(grid):
    lon, lat = np.meshgrid(grid.lon, grid.lat)
    return lon, lat


def buffer_mask(grid, farm_lon, farm_lat, buffer_m, farm_geometry=None):
    """Pixels whose centre lies within buffer_m of the farm footprint (geodesic, local projection)."""
    dlat = buffer_m / 111_000 + 2 * grid.res[1]
    dlon = buffer_m / (111_000 * max(np.cos(np.radians(farm_lat)), 0.05)) + 2 * grid.res[0]
    rows = np.where((grid.lat >= farm_lat - dlat) & (grid.lat <= farm_lat + dlat))[0]
    cols = np.where((grid.lon >= farm_lon - dlon) & (grid.lon <= farm_lon + dlon))[0]
    mask = np.zeros(grid.shape, dtype=bool)
    if rows.size == 0 or cols.size == 0:
        return mask
    lon, lat = np.meshgrid(grid.lon[cols], grid.lat[rows])
    forward = _local(farm_lon, farm_lat)
    x, y = forward(lon, lat)
    footprint = shp_transform(forward, farm_shape(farm_geometry, farm_lon, farm_lat)).buffer(buffer_m, quad_segs=32)
    import shapely
    inside = shapely.contains_xy(footprint, x, y)
    mask[np.ix_(rows, cols)] = inside
    return mask


def aoi_mask(grid, geometry):
    """Pixels whose centre falls inside the AOI polygon."""
    return features.geometry_mask([geometry], out_shape=grid.shape, transform=grid.transform, invert=True)


def coverage(classes, water, area_mask):
    """Valid-observation fraction among water pixels in the area. None = unknown (no water pixels)."""
    eligible = water & area_mask
    total = int(eligible.sum())
    valid = int((eligible & (classes != NO_DATA)).sum())
    fraction = valid / total if total else None
    status = "observed" if valid > 0 else "unknown"
    return {"water_pixels": total, "valid_pixels": valid, "fraction": fraction, "status": status}


def to_geojson(geom):
    return mapping(geom)


def zone_mask(grid, polygon_geojson):
    """Pixels whose centre lies inside the zone; if none (zone smaller than a pixel),
    the pixels the zone touches."""
    inside = features.geometry_mask([polygon_geojson], out_shape=grid.shape, transform=grid.transform, invert=True)
    if inside.any():
        return inside
    return features.geometry_mask([polygon_geojson], out_shape=grid.shape, transform=grid.transform,
                                  invert=True, all_touched=True)


def window_slices(grid, bounds, margin_pixels=2):
    """Row/column slices of `grid` covering bounds [w, s, e, n] plus a margin (speeds up zone masks)."""
    w, s, e, n = bounds
    dx, dy = grid.res
    rows = np.where((grid.lat >= s - margin_pixels * dy) & (grid.lat <= n + margin_pixels * dy))[0]
    cols = np.where((grid.lon >= w - margin_pixels * dx) & (grid.lon <= e + margin_pixels * dx))[0]
    if rows.size == 0 or cols.size == 0:
        return None
    return slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1)
