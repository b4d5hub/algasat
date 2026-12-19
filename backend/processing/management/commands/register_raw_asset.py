from datetime import date, datetime

from django.core.management.base import BaseCommand, CommandError

from processing.registration import register
from processing.services import get_aoi


class Command(BaseCommand):
    help = "Upload local NetCDF files and register them as READY raw assets (manual ingestion / demos)."

    def add_arguments(self, parser):
        parser.add_argument("paths", nargs="+")
        parser.add_argument("--aoi", required=True, help="AOI slug or id")
        parser.add_argument("--dataset-id", required=True)
        parser.add_argument("--dataset-version", required=True)
        parser.add_argument("--date", type=date.fromisoformat, help="Observation date; default: read from file time")
        parser.add_argument("--fetched-at", type=datetime.fromisoformat)
        parser.add_argument("--synthetic", action="store_true", help="Mark as demo fixture (not satellite data)")

    def handle(self, *args, paths, aoi, dataset_id, dataset_version, date=None, fetched_at=None, synthetic=False, **options):
        import xarray as xr
        try:
            area = get_aoi(aoi)
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        for path in paths:
            day = date
            if day is None:
                with xr.open_dataset(path) as ds:
                    day = datetime.fromisoformat(str(ds["time"].values[0])[:19]).date()
            asset, created = register(path, area, dataset_id, dataset_version, day, fetched_at, synthetic=synthetic)
            self.stdout.write(f"{'created' if created else 'exists '} {asset.asset_id} {day} {path}")
