from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import TestCase, override_settings
from django.utils import timezone

from alerts.notify import send_test
from monitor.services import score, zones
from portal.models import Workspace


class ApplicationTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(username="pilot")
        self.workspace = Workspace.objects.create(user=user, organisation="Pilot")
        self.client.force_login(user)

    def test_shared_assets_and_region(self):
        self.assertTrue(finders.find("css/base.css"))
        self.assertTrue(zones.land()["features"])
        self.assertTrue(zones.covered(30, -10))
        self.client.logout()
        self.assertContains(self.client.get("/"), 'lang="fr"')
        self.client.post("/language/", {"language": "ar"})
        self.assertContains(self.client.get("/"), 'dir="rtl"')

    @override_settings(PAYMENT_MODE="simulated")
    def test_subscription_and_observations(self):
        self.assertRedirects(self.client.get("/dashboard/"), "/pricing/")
        self.client.post("/checkout/pro/", follow=True)
        self.assertEqual(self.workspace.payment_set.count(), 1)
        zone = self.workspace.zones.create(name="A", latitude=30, longitude=-10, size=10, baseline="ready")
        today = timezone.localdate()
        zone.observations.create(date=today, quality=.1, chlorophyll=10, status="priority")
        zone.observations.create(date=today - timedelta(days=1), quality=.9, chlorophyll=3,
                                 median=2, status="watch", bulletin_ar="Test bulletin")
        self.assertEqual(score.reading(zone)["ratio"], 1.5)
        self.assertContains(self.client.get("/dashboard/"), "A")
        self.assertContains(self.client.get(f"/zones/{zone.pk}/"), "Test bulletin")
        self.assertIsNone(self.client.get(f"/zones/{zone.pk}/series.json").json()["values"][-1]["value"])
        zone.revision += 1
        zone.save()
        self.assertEqual(score.reading(zone)["status"], "nodata")

    @override_settings(EMAIL_HOST="", TELEGRAM_TOKEN="")
    def test_unconfigured_channels(self):
        self.workspace.channels = ["email", "telegram"]
        self.assertEqual(send_test(None, self.workspace),
                         {"email": "alerts.unavailable", "telegram": "alerts.unavailable"})
