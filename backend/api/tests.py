"""API tests: the contract the frontend relies on."""
from datetime import timedelta

import rasterio
from django.core import mail
from django.test import Client, TestCase, override_settings
from rest_framework.test import APIClient

from alerts import dispatch
from alerts.channels import whatsapp
from alerts.models import StatusNotification
from processing import reports
from processing.tests.test_pipeline import DAY, NRT, StoreMixin, square_around


class ApiTests(StoreMixin, TestCase):
    def setUp(self):
        self.make_world()
        self.client = APIClient()
        token = self.client.post("/api/auth/login", {"email": "farmer@x.ma", "password": "x-Pass-12345"},
                                 format="json").json()["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")

    def processed(self):
        self.add_history()
        self.add(NRT, DAY - timedelta(days=1), self.calm())
        v = self.calm()
        v[3:6, 2:5] = 12.0
        self.add(NRT, DAY, v)
        self.run_all()

    def test_register_login_and_plan_gate(self):
        anon = APIClient()
        self.assertEqual(anon.get("/api/dashboard").json()["error"], "authentication_required")
        r = anon.post("/api/auth/register", {"email": "New@x.ma", "password": "short", "name": "N", "organisation": "O"},
                      format="json")
        self.assertEqual((r.status_code, r.json()["error"]), (400, "validation_error"))
        r = anon.post("/api/auth/register", {"email": "New@x.ma", "password": "Long-enough-99", "name": "N",
                                             "organisation": "O"}, format="json")
        self.assertEqual(r.status_code, 201)
        anon.credentials(HTTP_AUTHORIZATION=f"Token {r.json()['token']}")
        self.assertEqual(anon.get("/api/zones").status_code, 402)
        self.assertEqual(anon.post("/api/account/subscription", {"plan": "essentiel"}, format="json").status_code, 201)
        self.assertEqual(anon.get("/api/zones").json()["limit"], 1)
        self.assertEqual(APIClient().post("/api/auth/login", {"email": "new@x.ma", "password": "bad"},
                                          format="json").status_code, 401)

    def test_zone_crud_validation_and_isolation(self):
        ok = {"name": "Lot B", "kind": "coastal_site", "geometry": square_around(10, 10, 2)}
        r = self.client.post("/api/zones", ok, format="json")
        self.assertEqual(r.status_code, 201, r.json())
        zone = r.json()
        self.assertEqual((zone["kind"], zone["statuses"]["chl"]["status"]), ("coastal_site", "NO_DATA"))
        outside = {"name": "x", "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [0.1, 0], [0.1, 0.1], [0, 0]]]}}
        self.assertIn("geometry", self.client.post("/api/zones", outside, format="json").json()["fields"])
        bowtie = {"name": "x", "geometry": {"type": "Polygon", "coordinates": [[[-9.79, 30.31], [-9.70, 30.40],
                                                                                [-9.70, 30.31], [-9.79, 30.40], [-9.79, 30.31]]]}}
        self.assertEqual(self.client.post("/api/zones", bowtie, format="json").status_code, 400)
        r = self.client.patch(f"/api/zones/{zone['id']}", {"geometry": square_around(12, 12, 2)}, format="json")
        self.assertEqual(r.json()["revision"], 2)
        other = APIClient()
        token = other.post("/api/auth/register", {"email": "o@x.ma", "password": "Long-enough-99", "name": "O",
                                                  "organisation": "O"}, format="json").json()["token"]
        other.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        other.post("/api/account/subscription", {"plan": "pro"}, format="json")
        self.assertEqual(other.get(f"/api/zones/{zone['id']}").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/zones/{zone['id']}").status_code, 204)

    def test_monitoring_endpoints(self):
        self.processed()
        s = self.client.get(f"/api/zones/{self.zone.id}/status?layer=chl").json()
        self.assertEqual((s["status"], s["date"]), ("PRELEVEMENT_PRIORITAIRE", DAY.isoformat()))
        self.assertIn("toxins", s["disclaimer"])
        h = self.client.get(f"/api/zones/{self.zone.id}/history?layer=chl&from={DAY - timedelta(days=2)}&to={DAY}").json()
        self.assertEqual([d["status"] for d in h["days"]], ["NO_DATA", "NORMAL", "PRELEVEMENT_PRIORITAIRE"])
        a = self.client.get(f"/api/zones/{self.zone.id}/alerts?from={DAY - timedelta(days=2)}&to={DAY}").json()
        self.assertEqual(a["status_changes"][0]["status"], "PRELEVEMENT_PRIORITAIRE")
        dash = self.client.get("/api/dashboard").json()["zones"]
        self.assertEqual(dash[0]["name"], "Lot A")      # most severe first
        layers = self.client.get(f"/api/monitoring/areas/{self.aoi.id}/layers?date={DAY}&layer=chl").json()
        self.assertEqual(layers["coverage_status"], "observed")
        cog = next(l for l in layers["layers"] if l["kind"] == "anomaly_cog")
        path = self.tmp / "dl.tif"
        path.write_bytes(b"".join(self.client.get(cog["url"]).streaming_content))
        with rasterio.open(path) as src:
            self.assertEqual((src.crs.to_epsg(), src.nodata), (4326, 255))
        png = next(l for l in layers["layers"] if l["kind"] == "value_png")
        self.assertEqual(png["leaflet_bounds"][0][0], png["bounds"][1])
        blooms = self.client.get(f"/api/monitoring/areas/{self.aoi.id}/blooms?from={DAY}&to={DAY}").json()
        self.assertEqual((blooms["type"], len(blooms["features"])), ("FeatureCollection", 1))
        browser = Client()
        browser.force_login(self.workspace.user)
        page = browser.get(f"/zones/{self.zone.pk}/")
        links = page.context["layers"]
        self.assertEqual(browser.get(links["chl"]["url"]).json()["layers"], layers["layers"])
        self.assertEqual(browser.get(links["events"]["url"]).json()["features"], blooms["features"])
        self.assertTrue(b"".join(browser.get(png["url"]).streaming_content).startswith(b"\x89PNG"))
        self.assertEqual(self.client.get(f"/api/zones/{self.zone.id}/history?from={DAY - timedelta(days=100)}&to={DAY}").json()["error"],
                         "history_limit")
        self.assertEqual(self.client.get(f"/api/zones/{self.zone.id}/export.csv").status_code, 403)
        self.workspace.plan = "institution"
        self.workspace.save()
        csv_text = self.client.get(f"/api/zones/{self.zone.id}/export.csv?from={DAY}&to={DAY}").content.decode()
        self.assertIn("PRELEVEMENT_PRIORITAIRE", csv_text)

    def test_site_report_job(self):
        self.processed()
        browser = Client()
        browser.force_login(self.workspace.user)
        response = browser.post("/reports/new/", {"zone": self.zone.pk, "start": "2022-01-01",
                                                  "end": DAY.isoformat(), "layers": ["chl"]})
        self.assertRedirects(response, "/reports/")
        quote = self.workspace.site_reports.get()
        self.assertEqual(quote.status, "QUOTE")
        self.assertContains(browser.get("/reports/"), "Devis demandé")
        self.assertEqual(reports.run_pending(), [])
        self.assertEqual(browser.get(f"/reports/{quote.pk}/download/").status_code, 404)
        from django.contrib import admin
        from processing.models import SiteReport
        model_admin = admin.site._registry[SiteReport]
        model_admin.approve_quotes(response.wsgi_request, self.workspace.site_reports.all())
        r = self.client.post("/api/site-reports", {"zone_id": self.zone.id, "period_start": "2022-01-01",
                                                   "period_end": DAY.isoformat(), "layers": ["chl"]}, format="json")
        self.assertEqual((r.status_code, r.json()["status"]), (202, "PENDING"))
        reports.run_pending()
        report = self.client.get(f"/api/site-reports/{r.json()['id']}").json()
        self.assertEqual(report["status"], "SUCCEEDED", report["error"])
        self.assertGreater(report["summary"]["chl"]["valid_days"], 30)
        pdf = self.client.get(report["pdf_url"])
        self.assertTrue(b"".join(pdf.streaming_content).startswith(b"%PDF"))
        for pk in [quote.pk, report["id"]]:
            self.assertContains(browser.get("/reports/"), f"/reports/{pk}/preview/")
            self.assertContains(browser.get("/dashboard/"), f"/reports/{pk}/download/")
            self.assertTrue(b"".join(browser.get(f"/reports/{pk}/download/").streaming_content).startswith(b"%PDF"))
            self.assertTrue(b"".join(browser.get(f"/reports/{pk}/csv/").streaming_content))
        from django.contrib.auth import get_user_model
        browser.force_login(get_user_model().objects.create_user(username="stranger"))
        for action in ("download", "preview", "csv"):
            self.assertEqual(browser.get(f"/reports/{quote.pk}/{action}/").status_code, 404)

    @override_settings(EMAIL_HOST="smtp.test", DEFAULT_FROM_EMAIL="alerts@algasat.ma",
                       EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_alert_dispatch_email_and_synthetic_guard(self):
        self.processed()
        self.workspace.recipients.create(email="team@x.ma")
        self.assertEqual(dispatch.send_pending(), 1)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("Prélèvement prioritaire", mail.outbox[0].subject)
        self.assertIn("ne mesure pas les toxines", mail.outbox[0].body)
        note = StatusNotification.objects.get()
        self.assertEqual(note.outcome, {"email": "sent"})
        StatusNotification.objects.create(zone=self.zone, layer="sst", observation_date=DAY, status="VIGILANCE",
                                          synthetic=True)
        dispatch.send_pending()
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(StatusNotification.objects.get(layer="sst").outcome, {"skipped": "synthetic"})

    @override_settings(WHATSAPP_TEMPLATE="algasat_status")
    def test_whatsapp_payload(self):
        body = whatsapp.payload("+212 600112233", "text", "ar", ["Lot A", "يقظة", "2026-12-17", "الكلوروفيل"])
        self.assertEqual((body["to"], body["type"], body["template"]["language"]["code"]), ("212600112233", "template", "ar"))
        with override_settings(WHATSAPP_TEMPLATE=""):
            self.assertEqual(whatsapp.payload("+212600112233", "hello", "fr")["text"]["body"], "hello")

    def test_meta_regions_and_schema(self):
        anon = APIClient()
        self.assertEqual(len(anon.get("/api/meta").json()["layers"]), 3)
        self.assertEqual(anon.get("/api/regions").json()["regions"][0]["slug"], "test-bay")
        self.assertEqual(anon.get("/api/schema/").status_code, 200)
