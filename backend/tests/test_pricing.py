from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model

from billing.services import PLANS


class PricingTests(TestCase):
    def test_public_navigation(self):
        for path in ("/", "/pricing/", "/login/", "/signup/"):
            page = self.client.get(path)
            self.assertContains(page, '<header class="top">')
            nav = page.content.decode().split('<nav class="main-nav"', 1)[1].split('</nav>', 1)[0]
            self.assertEqual(nav.count('<a '), 2)
            self.assertIn('href="/"', nav)
            self.assertIn('>Accueil</a>', nav)
            self.assertIn('href="/pricing/"', nav)
            self.assertIn('>Tarifs</a>', nav)
            self.assertContains(page, '<footer class="end">')

    @override_settings(PAYMENT_MODE="simulated")
    def test_offers_and_comparison(self):
        page = self.client.get("/pricing/")
        self.assertContains(page, "Abonnements de surveillance")
        self.assertContains(page, 'scope="row"', count=6)
        self.assertContains(page, "<details>", count=6)
        self.assertContains(page, 'href="/reports/new/"')
        self.assertContains(page, 'Sur devis')
        for plan in PLANS.values():
            self.assertContains(page, f"{plan.price:,}".replace(",", "\u202f"))
            self.assertContains(page, f"{plan.maximum} × {plan.maximum} km", count=1)
            if plan.key == "institution":
                self.assertContains(page, 'href="/contact/?offer=institution"', count=1)
            else:
                self.assertContains(page, f'href="/signup/?next=/checkout/{plan.key}/"')

    def test_report_quote(self):
        page = self.client.get("/contact/", {"service": "report"})
        self.assertIn("Rapport de site", page.context["form"].initial["message"])

    def test_signed_in_pricing_uses_dashboard_shell(self):
        user = get_user_model().objects.create_user(username="client@example.com", email="client@example.com")
        self.client.force_login(user)
        page = self.client.get("/pricing/")
        self.assertContains(page, '<aside class="rail"')
        self.assertContains(page, '<header class="dash-bar">')
        self.assertContains(page, "Abonnements de surveillance")
        self.assertContains(page, 'href="/checkout/pro/"')

    def test_report_order_requires_login_and_keeps_destination(self):
        response = self.client.get("/reports/new/")
        self.assertRedirects(response, "/login/?next=/reports/new/", fetch_redirect_response=False)
        login_page = self.client.get(response.url)
        self.assertContains(login_page, 'href="/signup/?next=/reports/new/"')

    @override_settings(PAYMENT_MODE="disabled")
    def test_arabic_unconfirmed_prices(self):
        self.client.post("/language/", {"language": "ar"})
        page = self.client.get("/pricing/")
        self.assertContains(page, 'dir="rtl"')
        self.assertContains(page, "اشتراكات المراقبة")
        self.assertContains(page, "السعر قيد التحديد", count=len(PLANS))
