import time
from datetime import date, datetime, timedelta, timezone as dt_tz

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from processing import layers as L
from processing.ingestion import CopernicusFetcher, MissingCredentials, backfill, daily
from processing.services import get_aoi


class Command(BaseCommand):
    help = ("Download Copernicus tiles. Daily mode: rolling lookback for every daily dataset and active AOI. "
            "Backfill mode: --dataset X --aoi slug --start --end (resumable).")

    def add_arguments(self, parser):
        parser.add_argument("--dataset", help="Handoff letter (A..I) or dataset id, for backfill")
        parser.add_argument("--aoi", help="AOI slug or id, for backfill")
        parser.add_argument("--start", type=date.fromisoformat)
        parser.add_argument("--end", type=date.fromisoformat)
        parser.add_argument("--lookback", type=int, default=None)
        parser.add_argument("--loop", action="store_true", help="Run the daily job every day at --at (UTC)")
        parser.add_argument("--at", default="06:30", help="HH:MM UTC for --loop")

    def handle(self, *args, dataset=None, aoi=None, start=None, end=None, lookback=None, loop=False, at="06:30", **o):
        try:
            fetcher = CopernicusFetcher()
        except MissingCredentials as exc:
            raise CommandError(str(exc)) from exc
        if dataset:
            if not (aoi and start and end):
                raise CommandError("backfill needs --dataset, --aoi, --start and --end")
            runs = backfill(fetcher, L.dataset(dataset), get_aoi(aoi), start, end)
            self.report(runs)
            return
        lookback = lookback or settings.PROCESSING["ingestion_lookback_days"]
        skipped = [d.dataset_id for d in L.DATASETS if d.role == "daily" and not d.resolved]
        if skipped:
            self.stdout.write(f"skipping unresolved datasets (run resolve_datasets): {skipped}")
        while True:
            self.report(daily(fetcher, lookback_days=lookback))
            if not loop:
                return
            hour, minute = map(int, at.split(":"))
            now = datetime.now(dt_tz.utc)
            target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if target <= now:
                target += timedelta(days=1)
            time.sleep((target - now).total_seconds())

    def report(self, runs):
        for run in runs:
            self.stdout.write(f"{run.observation_date} {run.dataset_id} {run.status} attempts={run.attempts} "
                              f"bytes={run.bytes} {run.error[:120]}")
        self.stdout.write(f"{len(runs)} ingestion attempt(s)")
