"""PostGIS geometry columns generated from the stored GeoJSON (PostgreSQL only).

The model keeps GeoJSON in JSONField so development on SQLite works unchanged. On
PostgreSQL these generated columns give spatial SQL (ST_Intersects, ST_DWithin...)
and GIST indexes without a second write path in the application.
"""
from django.db import migrations

FORWARD = [
    "CREATE EXTENSION IF NOT EXISTS postgis",
    """ALTER TABLE aoi ADD COLUMN geom geometry(MultiPolygon, 4326)
       GENERATED ALWAYS AS (ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(geometry::text), 4326))) STORED""",
    "CREATE INDEX aoi_geom_gist ON aoi USING GIST (geom)",
    """ALTER TABLE bloom_event ADD COLUMN geom geometry(MultiPolygon, 4326)
       GENERATED ALWAYS AS (ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(geometry::text), 4326))) STORED""",
    "CREATE INDEX bloom_event_geom_gist ON bloom_event USING GIST (geom)",
]
BACKWARD = [
    "ALTER TABLE bloom_event DROP COLUMN IF EXISTS geom",
    "ALTER TABLE aoi DROP COLUMN IF EXISTS geom",
]


def run(statements):
    def apply(apps, schema_editor):
        if schema_editor.connection.vendor != "postgresql":
            return
        for sql in statements:
            schema_editor.execute(sql)
    return apply


class Migration(migrations.Migration):
    dependencies = [("processing", "0001_initial")]
    operations = [migrations.RunPython(run(FORWARD), run(BACKWARD))]
