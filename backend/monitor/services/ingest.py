"""Select current, usable observations after import."""
import json

from django.conf import settings
from django.db.models import F
from django.utils import timezone

from portal.models import Observation

THRESHOLDS = json.loads((settings.ROOT / "data" / "thresholds.json").read_text(encoding="utf8"))


def usable():
    return Observation.objects.filter(
        revision=F("zone__revision"), quality__gte=THRESHOLDS["minimum_quality"],
        chlorophyll__isnull=False, date__lte=timezone.localdate(),
    )
