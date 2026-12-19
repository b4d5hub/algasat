from datetime import date

from django.core.management.base import BaseCommand, CommandError

from processing import layers as L
from processing.services import build_baseline, build_climatology, get_aoi


class Command(BaseCommand):
    help = "Build monthly baselines (Q50/Q90/Q95) and, for SST, the heatwave climatology, from data before --cutoff."

    def add_arguments(self, parser):
        parser.add_argument("--aoi", required=True, help="AOI slug or id")
        parser.add_argument("--layer", default="chl", choices=list(L.LAYERS))
        parser.add_argument("--month", default="all", help="1-12 or 'all'")
        parser.add_argument("--cutoff", required=True, type=date.fromisoformat, help="Use data strictly before this date")

    def handle(self, *args, aoi, layer, month, cutoff, **options):
        try:
            area = get_aoi(aoi)
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        item = L.layer(layer)
        for m in (range(1, 13) if month == "all" else [int(month)]):
            version = build_baseline(area, item, m, cutoff)
            if version is None:
                self.stdout.write(f"{layer} month {m:02d}: no historical data")
            else:
                s = version.sample_counts
                self.stdout.write(f"{layer} month {m:02d}: {version.id} days={s['observation_days']} "
                                  f"accepted_pixels={s['accepted_pixels']}/{s['water_pixels']}")
        if item.heatwave:
            clim = build_climatology(area, item, cutoff)
            self.stdout.write(f"{layer} heatwave climatology: {clim.id if clim else 'no data'}")
