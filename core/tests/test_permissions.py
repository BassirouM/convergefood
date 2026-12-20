"""La matrice des droits, page par page et profil par profil.

Chaque ligne : une adresse et le code attendu pour chaque profil. 200 : la page s'ouvre ; 302 : renvoi
(accueil propre au profil, ou connexion de l'administration Django) ; 403 : page interdite au profil ;
404 : objet hors du périmètre du compte. Un module ajouté complète ce tableau avec ses pages.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils.crypto import get_random_string

from core.demo import run_demo_setup
from core.testing import close_response
from plans.models import Cooperative

PROFILES = ("admin", "suivi.maroua", "lecteur", "agence.fao", "admin.fao", "agent.b", "coop.esp", "membre.esp")

# Les agents de terrain consultent seulement. Seul l'administrateur de la coopérative met à jour son plan et sa fiche ;
# le PAM confirme. Les administrateurs d'agence gèrent les contenus, publiés après validation de la coordination.
#                                       admin suivi lect. agence ag.adm agent coop membre
MATRIX = {
    "/":                                (200, 200, 200, 200, 200, 200, 302, 302),
    "/modules/":                        (200, 200, 200, 200, 200, 200, 403, 403),
    "/partager/":                       (200, 200, 403, 403, 403, 403, 403, 403),
    "/sauvegarde/":                     (200, 403, 403, 403, 403, 403, 403, 403),
    "/tableau-de-bord/":                (200, 200, 200, 200, 200, 200, 200, 200),
    "/convergence/":                    (200, 200, 200, 200, 200, 200, 403, 403),
    "/convergence/note/":               (200, 200, 200, 200, 200, 200, 403, 403),
    "/retards/":                        (200, 200, 200, 200, 200, 200, 403, 403),
    "/retards/?format=xlsx":            (200, 200, 200, 200, 200, 200, 403, 403),
    "/plans/":                          (200, 200, 200, 200, 200, 200, 403, 403),
    "/plans/ESP/":                      (200, 200, 200, 200, 200, 200, 200, 200),
    "/plans/ESP/visites/":              (200, 200, 200, 200, 200, 200, 200, 200),
    "/engagements/ESP-07/":             (200, 200, 200, 200, 200, 200, 200, 200),
    "/plans/LUM/":                      (200, 200, 200, 200, 200, 200, 404, 404),
    "/import/":                         (200, 200, 403, 403, 403, 403, 403, 403),
    "/synchronisation/":                (200, 200, 403, 403, 403, 403, 403, 403),
    "/kobo/simulation/":                (200, 200, 403, 403, 403, 403, 403, 403),
    "/kobo/validation/":                (200, 200, 403, 403, 403, 403, 403, 403),
    "/demo/courriels/":                 (200, 200, 200, 200, 200, 403, 403, 403),
    "/demo/reinitialiser/":             (200, 200, 403, 403, 403, 403, 403, 403),
    "/acces/":                          (200, 403, 403, 403, 403, 403, 200, 403),
    "/mises-a-jour/":                   (200, 200, 403, 403, 403, 200, 403, 403),
    "/cooperatives/ESP/":               (200, 200, 403, 403, 403, 200, 403, 403),
    "/ma-cooperative/":                 (302, 302, 302, 302, 302, 302, 200, 200),
    "/ma-cooperative/plan/":            (302, 302, 302, 302, 302, 302, 200, 200),
    "/ma-cooperative/documents/":       (302, 302, 302, 302, 302, 302, 200, 200),
    # Espoir a déjà une mise à jour qui attend le PAM : son administrateur est renvoyé vers sa fiche (302).
    "/ma-cooperative/fiche/":           (403, 403, 403, 403, 403, 403, 302, 403),
    "/admin/":                          (200, 302, 302, 302, 302, 302, 302, 302),
    # Stocks : tout le monde voit ; saisie par l'administrateur de la coopérative et par la coordination.
    "/stocks/":                         (200, 200, 200, 200, 200, 200, 302, 302),
    "/stocks/ESP/":                     (200, 200, 200, 200, 200, 200, 302, 302),
    "/stocks/LUM/":                     (200, 200, 200, 200, 200, 200, 404, 404),
    "/ma-cooperative/stock/":           (302, 302, 302, 302, 302, 302, 200, 200),
    "/stocks/ESP/entree/ajouter/":      (200, 200, 403, 403, 403, 403, 200, 403),
    "/stocks/ESP/riz_blanc/fiche/":     (200, 200, 200, 200, 200, 200, 200, 200),
    "/stocks/LUM/sorgho/fiche/":        (200, 200, 200, 200, 200, 200, 404, 404),
    # Prix : tout le monde voit ; relevé et import par la coordination.
    "/prix/":                           (200, 200, 200, 200, 200, 200, 302, 302),
    "/prix/oignon/":                    (200, 200, 200, 200, 200, 200, 200, 200),
    "/prix/saisir/":                    (200, 200, 403, 403, 403, 403, 403, 403),
    "/prix/importer/":                  (200, 200, 403, 403, 403, 403, 403, 403),
    "/ma-cooperative/prix/":            (302, 302, 302, 302, 302, 302, 200, 200),
    "/alertes/":                        (200, 200, 200, 200, 200, 200, 302, 302),
    "/alertes/?niveau=haute":           (200, 200, 200, 200, 200, 200, 302, 302),
    "/ma-cooperative/alertes/":         (302, 302, 302, 302, 302, 302, 200, 200),
    # Nutrition et conseils : séances ajoutées par la coordination ; une coopérative retrouve tout dans son onglet.
    "/sbcc/":                           (200, 200, 200, 200, 200, 200, 302, 302),
    "/sbcc/?format=xlsx":               (200, 200, 200, 200, 200, 200, 302, 302),
    "/sbcc/messages/":                  (200, 200, 200, 200, 200, 200, 200, 200),
    "/sbcc/conseils/?filiere=oignon":   (200, 200, 200, 200, 200, 200, 302, 302),
    "/sbcc/ajouter/":                   (200, 200, 403, 403, 403, 403, 403, 403),
    "/sbcc/contenus/":                  (200, 200, 403, 403, 200, 403, 403, 403),
    "/sbcc/messages/ajouter/":          (200, 200, 403, 403, 200, 403, 403, 403),
    "/sbcc/conseils/ajouter/":          (200, 200, 403, 403, 200, 403, 403, 403),
    "/sbcc/messages/NUT-01/modifier/":  (200, 200, 403, 403, 403, 403, 403, 403),
    "/sbcc/ESP/":                       (200, 200, 200, 200, 200, 200, 302, 302),
    "/sbcc/LUM/":                       (200, 200, 200, 200, 200, 200, 404, 404),
    "/ma-cooperative/conseils/":        (302, 302, 302, 302, 302, 302, 200, 200),
}

PUBLIC_PAGES = ("/connexion/", "/demander-un-acces/", "/manifest.webmanifest", "/sw.js", "/hors-ligne/", "/a-propos/")


def user(username):
    return get_user_model().objects.get(username=username)


@override_settings(DEMO_MODE=True, DEMO_QUICK_LOGIN=True, PUBLIC_MODE=False)
class RightsMatrixTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_every_profile_on_every_page(self):
        for profile in PROFILES:
            self.client.force_login(user(profile))
            for url, codes in MATRIX.items():
                expected = codes[PROFILES.index(profile)]
                with self.subTest(profile=profile, url=url):
                    response = self.client.get(url)
                    close_response(response)
                    self.assertEqual(response.status_code, expected)

    def test_agent_of_the_other_partner_gets_404_on_out_of_scope_objects(self):
        self.client.force_login(user("agent.a"))  # Espoir est suivie par le partenaire B
        self.assertEqual(self.client.get("/cooperatives/ESP/").status_code, 404)
        self.assertEqual(self.client.get("/plans/ESP/").status_code, 200)  # le plan reste lisible par tous les agents

    def test_pending_member_only_sees_the_waiting_page(self):
        self.client.force_login(user("demande.esp"))
        for url in ("/", "/tableau-de-bord/", "/plans/ESP/", "/ma-cooperative/"):
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(url), "/acces-en-attente/", fetch_redirect_response=False)

    def test_anonymous_visitor_is_sent_to_the_login_page(self):
        for url in MATRIX:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn("/connexion/" if not url.startswith("/admin/") else "/admin/login/", response["Location"])
        for url in PUBLIC_PAGES:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_forbidden_page_is_in_french_with_a_way_back(self):
        self.client.force_login(user("lecteur"))
        response = self.client.get("/import/")
        self.assertContains(response, "Cette page n'est pas ouverte à votre profil", status_code=403)
        self.assertContains(response, 'href="/"', status_code=403)
        response = self.client.get("/plans/XYZ/")
        self.assertContains(response, "Page introuvable", status_code=404)


@override_settings(DEMO_MODE=True, PUBLIC_MODE=False)
class QuickLoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    @override_settings(DEMO_QUICK_LOGIN=True)
    def test_quick_login_is_offered_when_both_settings_are_on(self):
        response = self.client.get("/connexion/")
        self.assertContains(response, "Comptes de démonstration")
        self.assertContains(response, 'action="/demo/connexion-rapide/suivi.maroua/"')
        response = self.client.post("/demo/connexion-rapide/suivi.maroua/")
        self.assertRedirects(response, "/", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/tableau-de-bord/").status_code, 200)
        self.assertEqual(self.client.get("/demo/connexion-rapide/admin/").status_code, 405)

    @override_settings(DEMO_QUICK_LOGIN=False)
    def test_quick_login_disappears_when_its_setting_is_off(self):
        self.assertNotContains(self.client.get("/connexion/"), "Comptes de démonstration")
        self.assertEqual(self.client.post("/demo/connexion-rapide/suivi.maroua/").status_code, 404)
        self.assertEqual(self.client.get("/demo/comptes/").status_code, 404)

    @override_settings(DEMO_QUICK_LOGIN=True)
    def test_quick_login_disappears_outside_demo_mode(self):
        with self.settings(DEMO_MODE=False):
            self.assertNotContains(self.client.get("/connexion/"), "Comptes de démonstration")
            self.assertEqual(self.client.post("/demo/connexion-rapide/suivi.maroua/").status_code, 404)

    @override_settings(DEMO_QUICK_LOGIN=True, PUBLIC_URL="https://demo.exemple.org")
    def test_quick_login_is_closed_on_a_hosted_address(self):
        self.assertNotContains(self.client.get("/connexion/"), "Comptes de démonstration")
        for username in ("suivi.maroua", "coop.esp", "admin"):
            with self.subTest(username=username):
                self.assertEqual(self.client.post(f"/demo/connexion-rapide/{username}/").status_code, 404)
        self.assertEqual(self.client.get("/demo/comptes/").status_code, 404)

    @override_settings(DEMO_QUICK_LOGIN=True)
    def test_quick_login_never_opens_an_account_outside_the_demo(self):
        get_user_model().objects.create_user("vrai.compte", password=get_random_string(20))
        self.assertEqual(self.client.post("/demo/connexion-rapide/vrai.compte/").status_code, 404)


@override_settings(DEMO_MODE=True, DEMO_QUICK_LOGIN=True, PUBLIC_MODE=False)
class DemoResetTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        run_demo_setup(reset=True)

    def test_reset_asks_for_confirmation_then_reloads_the_demo(self):
        original = Cooperative.objects.get(code="LUM").members
        Cooperative.objects.filter(code="LUM").update(members=original + 40)
        self.client.force_login(user("suivi.maroua"))
        self.assertContains(self.client.get("/demo/reinitialiser/"), "Réinitialiser les données")
        response = self.client.post("/demo/reinitialiser/")
        self.assertRedirects(response, "/", fetch_redirect_response=False)
        self.assertEqual(Cooperative.objects.get(code="LUM").members, original)
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)  # toujours connecté, avec le compte recréé
        self.assertContains(response, "Données réinitialisées")

    def test_reset_is_closed_to_other_profiles_and_outside_demo_mode(self):
        self.client.force_login(user("lecteur"))
        self.assertEqual(self.client.post("/demo/reinitialiser/").status_code, 403)
        self.client.force_login(user("admin"))
        with self.settings(DEMO_MODE=False):
            self.assertEqual(self.client.post("/demo/reinitialiser/").status_code, 403)
