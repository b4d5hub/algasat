import json
import math
from functools import cache

from django.conf import settings


@cache
def region():
    return json.loads((settings.ROOT / "data" / "region.json").read_text(encoding="utf-8"))


@cache
def land():
    return json.loads((settings.FRONTEND / "assets" / "geo" / "land.json").read_text(encoding="utf-8"))


def square(lat, lon, size):
    dy = size / 222.64
    dx = dy / math.cos(math.radians(lat))
    return [[lat - dy, lon - dx], [lat + dy, lon + dx]]


def covered(lat, lon):
    (south, west), (north, east) = region()["bounds"]
    return south <= lat <= north and west <= lon <= east


def in_ring(lon, lat, ring):
    inside = False
    px, py = ring[-1]
    for x, y in ring:
        if (y > lat) != (py > lat) and lon < (px - x) * (lat - y) / (py - y) + x:
            inside = not inside
        px, py = x, y
    return inside


def on_land(lat, lon):
    for feature in land()["features"]:
        west, south, east, north = feature["properties"]["bounds"]
        if not (west <= lon <= east and south <= lat <= north):
            continue
        exterior, *holes = feature["geometry"]["coordinates"]
        if in_ring(lon, lat, exterior) and not any(in_ring(lon, lat, hole) for hole in holes):
            return True
    return False


def placement(lat, lon, size):
    if not covered(lat, lon):
        return "outside"
    (south, west), (north, east) = square(lat, lon, size)
    if not (covered(south, west) and covered(north, east)):
        return "outside"
    if on_land(lat, lon):
        return "land"
    points = [(south + (north - south) * (x + .5) / 5, west + (east - west) * (y + .5) / 5)
              for x in range(5) for y in range(5)]
    return "land" if sum(on_land(*point) for point in points) >= 13 else None


def offshore(lat, lon, size):
    for distance in range(2, 42, 2):
        for degrees in range(0, 360, 45):
            theta = math.radians(degrees)
            point = (round(lat + distance * math.sin(theta) / 111.32, 6),
                     round(lon + distance * math.cos(theta) / (111.32 * math.cos(math.radians(lat))), 6))
            if placement(*point, size) is None:
                return point
    return None
