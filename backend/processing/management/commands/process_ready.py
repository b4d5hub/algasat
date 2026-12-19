import time
from datetime import date

from django.core.management.base import BaseCommand

from processing.services import process_pending


class Command(BaseCommand):
    help = "Process READY raw assets (all layers), then refresh zone statuses, send alerts and run site reports."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true", help="Keep polling")
        parser.add_argument("--interval", type=int, default=900, help="Seconds between polls with --loop")
        parser.add_argument("--since", type=date.fromisoformat, help="Only dates on or after YYYY-MM-DD")
        parser.add_argument("--no-auto-baseline", action="store_true")
        parser.add_argument("--skip-alerts", action="store_true")

    def handle(self, *args, loop=False, interval=900, since=None, no_auto_baseline=False, skip_alerts=False, **options):
        from alerts.dispatch import send_pending
        from processing import reports, status
        while True:
            runs = process_pending(since, auto_baseline=not no_auto_baseline)
            for run in runs:
                self.stdout.write(f"{run.observation_date} {run.layer} {run.status} coverage={run.coverage_status} "
                                  f"valid={run.valid_coverage} candidates={run.candidate_pixels} {run.error}")
            written = status.refresh()
            sent = 0 if skip_alerts else send_pending()
            done = reports.run_pending()
            self.stdout.write(f"runs={len(runs)} zone_layers_updated={written} notifications_handled={sent} "
                              f"reports={len(done)}")
            if not loop:
                return
            time.sleep(interval)
