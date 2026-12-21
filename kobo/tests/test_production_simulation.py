"""Le formulaire Kobo simulé sert aux essais et aux formations, sur le site de test. Sur le site de production, il
n'existe pas : aucune saisie inventée ne se mêle aux vraies données, même avant que le vrai Kobo soit relié."""
from django.test import TestCase, override_settings

from core import permissions as perms
from kobo.tests.test_kobo import make_user

FORM_LINK = 'href="/kobo/simulation/"'


@override_settings(KOBO_MODE="mock")
class SimulatedFormTests(TestCase):
    def setUp(self):
        self.client.force_login(make_user("admin.essai", perms.ADMIN))

    @override_settings(DEMO_MODE=True)
    def test_the_test_site_keeps_the_simulated_form_for_trainings(self):
        self.assertEqual(self.client.get("/kobo/simulation/").status_code, 200)
        self.assertContains(self.client.get("/"), FORM_LINK)

    @override_settings(DEMO_MODE=False)
    def test_the_production_site_has_no_simulated_form(self):
        self.assertEqual(self.client.get("/kobo/simulation/").status_code, 404)
        self.assertEqual(self.client.post("/kobo/simulation/", {}).status_code, 404)
        self.assertEqual(self.client.get("/kobo/simulation/envoyee/1/").status_code, 404)
        self.assertNotContains(self.client.get("/"), FORM_LINK)
