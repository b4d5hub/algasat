"""User zones (portal.Zone) as polygons, and the regional tile (AOI) that covers them."""
from django.conf import settings
from shapely.geometry import box, mapping, shape

from .models import Aoi


def square(lat, lon, size_km):
    """Square of `size_km` side centred on a point (same rule as the existing zone form)."""
    from monitor.services.zones import square as legacy_square
    (south, west), (north, east) = legacy_square(lat, lon, size_km)
    return box(west, south, east, north)


def zone_polygon(zone):
    if zone.geometry:
        return shape(zone.geometry)
    return square(zone.latitude, zone.longitude, zone.size)


def zone_geojson(zone):
    return mapping(zone_polygon(zone))


def zone_buffer_m(zone):
    return zone.buffer_m or settings.PROCESSING["zone_buffer_m"]


def aoi_for(polygon, aois=None):
    """Active AOI that contains the polygon (largest overlap); None when outside every tile."""
    best, best_share = None, 0.0
    for aoi in aois if aois is not None else Aoi.objects.filter(active=True):
        tile = shape(aoi.geometry)
        if not tile.intersects(polygon):
            continue
        share = tile.intersection(polygon).area / polygon.area if polygon.area else 0
        if share > best_share:
            best, best_share = aoi, share
    return best if best_share >= 0.999 else None


def zone_aoi(zone, aois=None):
    return aoi_for(zone_polygon(zone), aois)
