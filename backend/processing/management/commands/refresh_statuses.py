from django.core.management.base import BaseCommand

from portal.models import Zone
from processing import status


class Command(BaseCommand):
    help = "Compute missing or outdated zone statuses (all layers) from current processing runs."

    def add_arguments(self, parser):
        parser.add_argument("--zone", type=int)
        parser.add_argument("--lookback", type=int)

    def handle(self, *args, zone=None, lookback=None, **options):
        zones = Zone.objects.filter(pk=zone) if zone else None
        self.stdout.write(f"zone/layer pairs updated: {status.refresh(zones, lookback)}")
