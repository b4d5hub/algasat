from datetime import date

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = ("Create SYNTHETIC demo data (not satellite data) for frontend development: 7 recent days of CHL, SST and "
            "SPM on the Souss-Massa tile, their history, a demo account with two zones, then run the pipeline.")

    def add_arguments(self, parser):
        parser.add_argument("--email", default="demo@algasat.local")
        parser.add_argument("--password", help="Default: a random password, printed once")
        parser.add_argument("--today", type=date.fromisoformat)
        parser.add_argument("--no-process", action="store_true")

    def handle(self, *args, email, password=None, today=None, no_process=False, **options):
        from django.core.management import call_command
        from processing import demo
        call_command("seed_regions", stdout=self.stdout)
        demo.seed(today=today, email=email, password=password, stdout=self.stdout.write)
        if not no_process:
            call_command("process_ready", "--skip-alerts", stdout=self.stdout)
