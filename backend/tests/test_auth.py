from django.contrib.auth import get_user_model
from django.test import TestCase


class AccessTests(TestCase):
    def test_public_header_has_one_login_button(self):
        for path in ("/", "/pricing/", "/login/", "/signup/"):
            header = self.client.get(path).content.decode().split("</header>", 1)[0]
            self.assertEqual(header.count('href="/login/"'), 1)
            self.assertIn('class="btn" href="/login/"', header)
            self.assertNotIn("Demander un accès pilote", header)

    def test_signup_and_login_keep_selected_offer(self):
        data = {
            "name": "Test User", "organisation": "Test Marine",
            "email": "test@example.com", "password": "Demo-test-83924!",
        }
        target = "/checkout/pro/"
        for path, other in [("/signup/", "/login/"), ("/login/", "/signup/")]:
            url = f"{path}?next={target}"
            page = self.client.get(url)
            self.assertContains(page, f'href="{other}?next={target}"')
            self.assertContains(page, '<header class="top">')
            self.assertContains(page, '<footer class="end">')
            self.assertContains(page, "data-password")
            self.assertRedirects(self.client.post(url, data), target, fetch_redirect_response=False)
            self.assertIn("_auth_user_id", self.client.session)
            self.client.logout()
        self.assertEqual(get_user_model().objects.get().workspace.organisation, data["organisation"])

    def test_invalid_login_and_registration(self):
        invalid = {"email": "invalid", "password": "bad"}
        for path in ("/signup/", "/login/"):
            page = self.client.post(path, invalid)
            self.assertContains(page, 'id="id_email_error"')
            self.assertNotContains(page, 'value="bad"')
        page = self.client.post("/login/", {"email": "invalid@example.com", "password": "bad"})
        self.assertContains(page, "Vérifiez votre adresse e-mail")

    def test_arabic_forms(self):
        self.client.post("/language/", {"language": "ar"})
        for path in ("/signup/", "/login/"):
            page = self.client.get(path)
            self.assertContains(page, 'dir="rtl"')
            self.assertContains(page, "إظهار كلمة المرور")
            self.assertContains(page, "التسجيل")
