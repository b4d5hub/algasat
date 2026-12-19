from django.contrib.staticfiles import finders
from django.test import SimpleTestCase, TestCase


class LandingTests(TestCase):
    def test_map_and_plan_links(self):
        page = self.client.get("/")
        self.assertContains(page, "Quelle zone vous intéresse ?")
        self.assertContains(page, 'id="live-map"', count=1)
        self.assertContains(page, 'data-tool="fullscreen"', count=1)
        self.assertContains(page, 'name="service"', count=2)
        self.assertContains(page, 'id="id_size"', count=1)
        for removed in ('data-tool="draw"', 'data-tool="move"', 'data-tool="clear"',
                        'data-layer=', 'class="map-note"', 'class="sample-link"', 'Sans paiement'):
            self.assertNotContains(page, removed)
        self.assertContains(page, 'class="shore-links"', count=1)
        self.assertNotContains(page, 'id="pricing"')
        self.assertNotContains(page, 'href="#pricing"')
        self.assertNotContains(page, '/contact/?offer=')
        self.assertContains(page, 'href="/pricing/"', count=3)

    def test_localized_sectors(self):
        for lang, title in [("ar", "مزارع الأحياء المائية"), ("fr", "Fermes aquacoles")]:
            self.client.post("/language/", {"language": lang})
            page = self.client.get("/")
            self.assertContains(page, title)
            self.assertContains(page, 'class="sector s', count=7)
            self.assertContains(page, 'id="prepare-zone"', count=1)


    def test_contact_prefills_zone_and_service(self):
        for service, label in [("report", "Connaître une zone"), ("monitor", "Surveiller une zone")]:
            page = self.client.get("/contact/", {"service": service, "lat": 30, "lon": -9, "size": 9.5})
            message = page.context["form"].initial["message"]
            self.assertTrue(message.startswith(label))
            self.assertIn("30.000000, -9.000000", message)
            self.assertIn("9.5 × 9.5 km", message)


class LandingAssetTests(SimpleTestCase):
    def test_preview_assets(self):
        for name in ["coastal/coastal-hero.png", "coastal/report.png", "coastal/sectors.png", "seaweed.svg",
                     "product/zones-preview.png", "product/tools-preview.png",
                     "product/dashboard-ar.png", "product/history-ar.png", "product/alerts-ar.png"]:
            self.assertTrue(finders.find("img/" + name), name)
