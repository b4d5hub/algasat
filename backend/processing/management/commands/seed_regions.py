import json

from django.conf import settings
from django.core.management.base import BaseCommand

from processing.models import Aoi
from processing.services import aoi_from_geojson


class Command(BaseCommand):
    help = "Create or update the regional tiles (AOIs) from data/aoi_tiles.json. Idempotent."

    def handle(self, *args, **options):
        tiles = json.loads((settings.ROOT / "data" / "aoi_tiles.json").read_text(encoding="utf-8"))["tiles"]
        for tile in tiles:
            w, s, e, n = tile["bbox"]
            geometry = {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]}
            current = Aoi.objects.filter(slug=tile["slug"]).order_by("-version").first()
            if current is None:
                current = aoi_from_geojson(tile["name"], geometry, slug=tile["slug"])
                self.stdout.write(f"created {tile['slug']} {current.id}")
            elif current.bbox != [float(x) for x in tile["bbox"]]:
                Aoi.objects.filter(slug=tile["slug"]).update(active=False)
                current = aoi_from_geojson(tile["name"], geometry, slug=tile["slug"], version=current.version + 1)
                self.stdout.write(f"new version {tile['slug']} v{current.version}")
            Aoi.objects.filter(pk=current.pk).update(active=tile.get("active", True), name=tile["name"])
            self.stdout.write(f"{tile['slug']}: {current.id} active={tile.get('active', True)}")
