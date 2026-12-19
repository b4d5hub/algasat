from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from portal.models import PilotEnquiry, Workspace


class DashboardTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.user = get_user_model().objects.create_user(username="owner", first_name="Test Owner")
        self.workspace = Workspace.objects.create(
            user=self.user, organisation="My company", plan="pro",
            expires_on=self.today + timedelta(days=2), setup_complete=True,
        )
        self.client.force_login(self.user)

    def test_zone_detail_and_alert_control(self):
        zone = self.workspace.zones.create(name="Tifnit", latitude=30.2, longitude=-9.74, size=15)
        url = f"/zones/{zone.pk}/"
        page = self.client.get(url)
        self.assertContains(page, 'href="/zones/" aria-current="page"')
        self.assertNotContains(page, 'id="detail-points"')
        self.assertNotContains(page, "None mg")
        zone.baseline = "ready"
        zone.save()
        zone.observations.create(date=self.today, chlorophyll=3.8, lower=1, upper=2,
                                 quality=.94, status="priority", bulletin_fr="Test")
        page = self.client.get(url)
        self.assertContains(page, f"item={zone.pk}-{self.today.isoformat()}")
        self.assertEqual(len(page.context["chart"]), 60)
        self.assertEqual(page.context["chart"][-1]["value"], 3.8)
        self.assertRedirects(self.client.post(url + "alerts/", {"enabled": "false", "detail": "1"}), url)
        zone.refresh_from_db()
        self.assertFalse(zone.alerts_enabled)
        self.assertEqual(self.client.get(f"/zones/{zone.pk + 1}/").status_code, 404)

    def test_zone_editor_preserves_baseline_until_geometry_changes(self):
        zone = self.workspace.zones.create(name="Tifnit", latitude=30.2000001, longitude=-9.74,
                                           size=15, baseline="ready", alerts_enabled=False)
        url = f"/zones/{zone.pk}/edit/"
        page = self.client.get(url)
        self.assertContains(page, 'href="/zones/" aria-current="page"')
        self.assertContains(page, 'value="30.200000"')
        self.assertFalse(page.context["alerts_enabled"])
        data = {"name": "Tifnit Sud", "latitude": "30.200000", "longitude": "-9.740000",
                "size": "15", "alerts_enabled": "on"}
        self.assertRedirects(self.client.post(url, data), f"/zones/{zone.pk}/")
        zone.refresh_from_db()
        self.assertEqual((zone.name, zone.alerts_enabled, zone.baseline, zone.revision),
                         ("Tifnit Sud", True, "ready", 1))
        self.assertEqual(zone.latitude, 30.2000001)
        data.update(size="12", alerts_enabled="off")
        self.assertRedirects(self.client.post(url, data), f"/zones/{zone.pk}/")
        zone.refresh_from_db()
        self.assertEqual((zone.size, zone.alerts_enabled, zone.baseline, zone.revision), (12, False, "pending", 2))
        zone.geometry_edits = 3
        zone.save()
        page = self.client.post(url, {**data, "size": "10"})
        self.assertTemplateUsed(page, "zone_add.html")
        self.assertTrue(page.context["form"].non_field_errors())
        zone.refresh_from_db()
        self.assertEqual(zone.size, 12)

    def test_add_zone_dashboard(self):
        page = self.client.get("/zones/new/")
        self.assertContains(page, 'href="/zones/" aria-current="page"')
        self.assertContains(page, 'id="zone-map"')
        self.assertContains(page, "Localiser la zone")
        self.assertContains(page, "Paramètres de la zone")
        self.assertContains(page, '<select name="size" id="id_size"')
        data = {"name": "Tifnit", "latitude": "30.200000", "longitude": "-9.740000",
                "size": 15, "alerts_enabled": "off"}
        for invalid in ({"latitude": 0}, {"size": 31}):
            page = self.client.post("/zones/new/", {**data, **invalid})
            self.assertTrue(page.context["form"].errors)
            self.assertFalse(page.context["alerts_enabled"])
        self.assertFalse(self.workspace.zones.exists())
        response = self.client.post("/zones/new/", data)
        zone = self.workspace.zones.get()
        self.assertRedirects(response, f"/zones/{zone.pk}/")
        self.assertFalse(zone.alerts_enabled)
        self.assertEqual(zone.size, 15)
        self.workspace.plan = "essentiel"
        self.workspace.save()
        self.assertNotContains(self.client.post("/zones/new/", data), 'id="zone-map"')
        self.assertEqual(self.workspace.zones.count(), 1)

    def test_channel_settings_reach_worker(self):
        from alerts.dispatch import send_pending
        from alerts.models import StatusNotification
        url = "/settings/?tab=notifications"
        data = {"channels": ["whatsapp"], "language": "fr"}
        self.assertContains(self.client.post(url, data), "Saisissez un numéro")
        data["whatsapp_number"] = "+212600000000"
        self.assertRedirects(self.client.post(url, data), url)
        self.assertEqual(self.client.get("/api/account").json()["whatsapp_number"], data["whatsapp_number"])
        zone = self.workspace.zones.create(name="Muted", latitude=30, longitude=-10, size=10, alerts_enabled=False)
        note = StatusNotification.objects.create(zone=zone, layer="chl", observation_date=self.today, status="VIGILANCE")
        send_pending()
        note.refresh_from_db()
        self.assertEqual(note.outcome, {"skipped": "alerts_disabled"})

    def test_report_quote(self):
        zone = self.workspace.zones.create(name="Tifnit", latitude=30.2, longitude=-9.74, size=15)
        url = "/reports/new/"
        self.assertContains(self.client.get(url), 'id="quote-map"')
        form = self.client.get(url, {"lat": 30.2, "lon": -9.74, "size": 9.5}).context["form"]
        self.assertEqual((form.initial["zone"], form.initial["size"]), ("new", 9.5))
        data = {"zone": zone.pk, "start": "2025-01-01", "end": "2025-12-31", "layers": ["chl", "sst"]}
        for invalid in ({"zone": zone.pk + 1}, {"layers": []}, {"end": "2024-12-31"}, {"zone": "new"}):
            self.assertTrue(self.client.post(url, {**data, **invalid}).context["form"].errors)
        self.assertFalse(PilotEnquiry.objects.exists())
        self.assertRedirects(self.client.post(url, data), "/reports/")
        quote = PilotEnquiry.objects.get()
        self.assertEqual(self.client.get("/reports/status/").json(), {str(quote.report.pk): "QUOTE"})
        quote.report.status = "FAILED"
        quote.report.save(update_fields=["status"])
        self.assertEqual(self.client.get("/reports/status/").json(), {})
        self.assertContains(self.client.get("/reports/"), "Échec de génération")
        self.assertIn("Tifnit", quote.message)
        self.assertIn("2025-12-31", quote.message)
        self.assertNotIn("Matières en suspension", quote.message)
        self.workspace.cancelled = True
        self.workspace.expires_on = self.today - timedelta(days=1)
        self.workspace.save()
        self.assertRedirects(self.client.post(url, {**data, "zone": "new", "latitude": 30.2,
                                                   "longitude": -9.85, "size": 15}), "/reports/")
        self.assertEqual(PilotEnquiry.objects.count(), 2)

    def test_profile_preferences(self):
        self.assertContains(self.client.get("/settings/"), 'href="/settings/" aria-current="page"')
        payload = {"first_name": "Mina", "last_name": "Ali", "organisation": "Marine",
                   "language": "ar", "timezone": "Africa/Casablanca", "region": "dash.souss",
                   "email": "other@example.org"}
        self.assertRedirects(self.client.post("/settings/", payload), "/settings/")
        self.workspace.refresh_from_db()
        self.user.refresh_from_db()
        self.assertEqual(self.user.get_full_name(), "Mina Ali")
        self.assertEqual(self.user.email, "")
        self.assertEqual(self.workspace.profile["region"], "dash.souss")
        self.assertEqual(self.workspace.language, "ar")
        self.assertContains(self.client.get("/dashboard/"), "Mina Ali")
        for tab in ("notifications", "subscription", "security"):
            page = self.client.get("/settings/", {"tab": tab})
            self.assertEqual(page.context["prefs"]["tab"], tab)

    def test_empty_and_onboarding(self):
        page = self.client.get("/dashboard/")
        self.assertContains(page, 'href="/setup/"')
        self.assertNotContains(page, "dashboard-data")
        self.assertNotContains(page, "Tifnit")
        self.workspace.zones.create(name="Pending", latitude=30, longitude=-10, size=10)
        page = self.client.get("/dashboard/")
        self.assertEqual(page.context["map_data"]["locations"][0]["status"], "pending")
        self.assertNotIn("series", page.context["map_data"]["locations"][0])

    def test_workspace_isolation_and_chart_access(self):
        other = get_user_model().objects.create_user(username="other")
        foreign = Workspace.objects.create(user=other, organisation="Other")
        private = foreign.zones.create(name="Other site", latitude=30, longitude=-10, size=8)
        zone = self.workspace.zones.create(name="My site", latitude=30, longitude=-10, size=8, baseline="ready")
        zone.observations.create(date=self.today, quality=.94, chlorophyll=3.8, status="priority")
        page = self.client.get("/dashboard/")
        self.assertContains(page, "My site")
        self.assertNotContains(page, "Other site")
        self.assertNotContains(page, "Données de démonstration")
        self.assertContains(page, "3,8 mg/m³")
        self.assertEqual(page.context["map_data"]["locations"][0]["series"], f"/zones/{zone.pk}/series.json")
        self.assertEqual(self.client.get(f"/zones/{private.pk}/series.json").status_code, 404)
        self.workspace.plan = "essentiel"
        self.workspace.save()
        self.client.post("/language/", {"language": "ar"})
        page = self.client.get("/dashboard/")
        self.assertContains(page, "لوحة التحكم")
        self.assertNotContains(page, 'id="history"')
        self.assertNotContains(page, "/zones/new/")
        self.assertNotIn("series", page.context["map_data"]["locations"][0])
        self.assertEqual(self.client.get(f"/zones/{zone.pk}/series.json").status_code, 403)

    def test_report_library_and_private_downloads(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.conf import settings

        storage = {"BACKEND": "django.core.files.storage.InMemoryStorage"}
        with self.settings(STORAGES={**settings.STORAGES, "default": storage}):
            pending = self.workspace.reports.create(site="Pending report", date=self.today)
            ready = self.workspace.reports.create(
                site="Available report", date=self.today, period="2021 – 2025",
                thumbnail=SimpleUploadedFile("site.png", b"example"),
                pdf=SimpleUploadedFile("example.pdf", b"%PDF-1.4"),
            )
            page = self.client.get("/dashboard/")
            self.assertContains(page, "Available report")
            self.assertContains(page, "En préparation")
            self.assertContains(page, "/reports/new/")
            self.assertNotContains(page, "Imsouane")
            url = f"/reports/{ready.pk}/download/"
            preview = f"/reports/{ready.pk}/preview/"
            thumbnail = f"/reports/{ready.pk}/thumbnail/"
            self.assertContains(page, 'href="/reports/"')
            library = self.client.get("/reports/")
            self.assertContains(library, "2021 – 2025")
            self.assertContains(library, preview)
            self.assertContains(library, thumbnail)
            self.assertNotContains(library, "Taghazout")
            self.assertNotContains(library, f"/reports/{pending.pk}/preview/")
            self.assertEqual(library.context["available"], 1)
            self.assertEqual(library.context["pending"], 1)
            response = self.client.get(preview)
            self.assertTrue(response["Content-Disposition"].startswith("inline"))
            self.assertEqual(b"".join(response.streaming_content), b"%PDF-1.4")
            self.assertEqual(b"".join(self.client.get(thumbnail).streaming_content), b"example")
            self.assertEqual(self.client.get(f"/reports/{pending.pk}/download/").status_code, 404)
            response = self.client.get(url)
            self.assertEqual(b"".join(response.streaming_content), b"%PDF-1.4")
            self.assertEqual(response["Content-Type"], "application/pdf")
            other = get_user_model().objects.create_user(username="unrelated")
            self.client.force_login(other)
            self.assertNotContains(self.client.get("/reports/"), "Available report")
            self.assertEqual(self.client.get(preview).status_code, 404)
            self.assertEqual(self.client.get(thumbnail).status_code, 404)
            self.assertEqual(self.client.get(url).status_code, 404)
            self.client.logout()
            self.assertEqual(self.client.get("/reports/").status_code, 302)
            self.assertEqual(self.client.get(url).status_code, 302)

    def test_zone_manager_controls_and_alert_scope(self):
        self.assertContains(self.client.get("/zones/"), "Ajoutez votre première zone")
        zone = self.workspace.zones.create(name="Tifnit", latitude=30, longitude=-10, size=8, baseline="ready")
        zone.observations.create(date=self.today, quality=.94, chlorophyll=3.8, status="priority")
        other = get_user_model().objects.create_user(username="another")
        private = Workspace.objects.create(user=other, organisation="Other").zones.create(
            name="Foreign", latitude=30, longitude=-10, size=8)
        page = self.client.get("/zones/")
        self.assertContains(page, 'href="/zones/" aria-current="page"')
        self.assertContains(page, 'role="switch"', count=1)
        self.assertContains(page, f'href="/zones/{zone.pk}/edit/"')
        self.assertNotContains(page, "Foreign")
        self.assertEqual(page.context["alert_count"], 1)
        url = f"/zones/{zone.pk}/alerts/"
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(url, {"enabled": "x"}).status_code, 400)
        self.assertEqual(self.client.post(f"/zones/{private.pk}/alerts/", {"enabled": "false"}).status_code, 404)
        self.assertEqual(self.client.post(url, {"enabled": "false"}).json(), {"enabled": False})
        self.assertContains(self.client.get("/zones/"), 'aria-checked="false"')
        self.assertEqual(self.client.get("/dashboard/").context["alert_count"], 0)
        self.assertEqual(self.client.post(url, {"enabled": "true"}).json(), {"enabled": True})
        self.assertEqual(self.client.get("/dashboard/").context["alert_count"], 1)

    def test_history_filters_and_access(self):
        self.assertContains(self.client.get("/history/"), "Ajoutez votre première zone")
        zone = self.workspace.zones.create(name="Bay", latitude=30, longitude=-10, size=8, baseline="ready")
        for offset in range(6):
            zone.observations.create(date=self.today - timedelta(days=offset), quality=.95, chlorophyll=1.8,
                                     lower=1, upper=2, status="watch" if offset == 0 else "normal",
                                     bulletin_fr=f"Observation {offset}")
        for offset, quality, revision in [(6, .01, 1), (7, .99, 2), (60, .99, 1)]:
            zone.observations.create(date=self.today - timedelta(days=offset), revision=revision,
                                     quality=quality, chlorophyll=4, status="priority", bulletin_fr="Excluded")
        page = self.client.get("/history/", {"zone": zone.pk, "days": 60})
        self.assertEqual(len(page.context["chart"]), 60)
        self.assertEqual(page.context["page"].paginator.count, 6)
        self.assertContains(page, "Observation 0")
        self.assertNotContains(page, "Excluded")
        self.assertContains(self.client.get("/history/?page=2"), "Observation 5")
        filtered = self.client.get("/history/?status=watch")
        self.assertEqual(len(filtered.context["page"]), 1)
        self.assertEqual(len(filtered.context["chart"]), 30)
        custom = self.client.get("/history/", {"start": self.today, "end": self.today})
        self.assertEqual(len(custom.context["chart"]), 1)
        other = get_user_model().objects.create_user(username="another")
        private = Workspace.objects.create(user=other, organisation="Other").zones.create(
            name="Foreign", latitude=30, longitude=-10, size=8, baseline="ready")
        self.assertNotContains(self.client.get("/history/", {"zone": private.pk}), "Foreign")
        self.workspace.plan = "essentiel"
        self.workspace.save()
        self.assertRedirects(self.client.get("/history/"), "/pricing/")

    def test_bulletin_archive_and_access(self):
        self.assertContains(self.client.get("/bulletins/"), "Aucun bulletin")
        zone = self.workspace.zones.create(name="Baie", latitude=30, longitude=-10, size=8, baseline="ready")
        previous = self.today - timedelta(days=1)
        for day in [self.today, previous, self.today - timedelta(days=60)]:
            zone.observations.create(date=day, quality=.94, chlorophyll=3.8, lower=1, upper=2,
                                     status="priority", bulletin_fr=f"Relevé {day}")
        zone.observations.create(date=self.today - timedelta(days=2), quality=.01, chlorophyll=1,
                                 status="normal", bulletin_fr="Excluded")
        other = get_user_model().objects.create_user(username="visitor")
        private = Workspace.objects.create(user=other, organisation="Other").zones.create(
            name="Foreign", latitude=30, longitude=-10, size=8, baseline="ready")
        private.observations.create(date=self.today, quality=.98, chlorophyll=2,
                                    status="normal", bulletin_fr="Private")
        page = self.client.get("/bulletins/")
        self.assertContains(page, 'href="/bulletins/" aria-current="page"')
        self.assertContains(page, f"Relevé {self.today}")
        self.assertEqual(page.context["page"].paginator.count, 2)
        self.assertNotContains(page, "Private")
        self.assertNotContains(page, "Excluded")
        self.assertEqual(page.context["note_geo"]["lat"], 30)
        self.assertContains(self.client.get("/bulletins/", {"q": "xyz"}), "Aucun bulletin")
        self.assertContains(self.client.get("/bulletins/", {"status": "normal"}), "Aucun bulletin")
        key = f"{zone.pk}-{previous}"
        page = self.client.get("/bulletins/", {"month": "", "item": key})
        self.assertContains(page, f"Relevé {previous}")
        pdf = self.client.get("/bulletins/", {"pdf": key})
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertEqual(self.client.get("/bulletins/", {"pdf": f"{private.pk}-{self.today}"}).status_code, 404)
        self.workspace.plan = "essentiel"
        self.workspace.save()
        page = self.client.get("/bulletins/")
        self.assertEqual(page.context["page"].paginator.count, 1)
        self.assertNotContains(page, 'class="view-history"')
        self.assertEqual(self.client.get("/bulletins/", {"pdf": key}).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get("/bulletins/").status_code, 302)

    def test_alert_feed_access_resolution_and_read_state(self):
        self.assertContains(self.client.get("/alerts/"), "Aucune alerte")
        zone = self.workspace.zones.create(name="Bay", latitude=30, longitude=-10, size=8, baseline="ready")
        for offset, status in [(4, "priority"), (3, "watch"), (2, "normal"), (0, "priority")]:
            latest = zone.observations.create(date=self.today - timedelta(days=offset), quality=.9,
                                              chlorophyll=3, status=status, upper=2, bulletin_fr="Bay reading")
        other = get_user_model().objects.create_user(username="other")
        private = Workspace.objects.create(user=other, organisation="Other").zones.create(
            name="Private", latitude=30, longitude=-10, size=8, baseline="ready")
        private.observations.create(date=self.today, quality=.9, chlorophyll=3, status="priority")
        page = self.client.get("/alerts/")
        self.assertContains(page, 'href="/alerts/" aria-current="page"')
        self.assertNotContains(page, "Private")
        self.assertEqual(page.context["counts"], {"priority": 1, "watch": 0, "normal": 1})
        self.assertContains(page, "Seuil saisonnier dépassé")
        self.assertEqual(self.client.post("/alerts/", {"read": f"{private.pk}-{self.today}"}).status_code, 404)
        self.client.post("/alerts/", {"read": page.context["selected"].key})
        latest.refresh_from_db()
        self.assertTrue(latest.alert_read)
        self.assertEqual(self.client.get("/alerts/").context["counts"]["priority"], 1)
        self.assertContains(self.client.get("/alerts/?status=normal"), "Retour à la normale")
        self.assertContains(self.client.get("/alerts/?q=unknown"), "Aucune alerte")
        self.workspace.plan = "essentiel"
        self.workspace.save()
        self.assertEqual(self.client.get("/alerts/").context["page"].paginator.count, 1)
        zone.alerts_enabled = False
        zone.save()
        self.assertContains(self.client.get("/alerts/"), "Aucune alerte")
        self.client.logout()
        self.assertEqual(self.client.get("/alerts/").status_code, 302)
