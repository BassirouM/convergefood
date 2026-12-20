"""`python manage.py ouvrir_production` : sur une base neuve, les listes de référence et le premier super
administrateur, qui choisit son mot de passe avec un code de premier accès."""
import os
import re
import secrets
import tempfile
from io import StringIO
from pathlib import Path
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings

from core import audit, codes, references
from core import permissions as perms
from core.models import AuditEntry, UserProfile
from core.testing import close_response
from core.tests.test_permissions import MATRIX

ADDRESS = "coordination@exemple.org"
SHOWN_CODE = re.compile(r"\b(\d{3}) (\d{3})\b")


def open_production(*args, **options) -> str:
    out = StringIO()
    call_command("ouvrir_production", *args, stdout=out, **options)
    return out.getvalue()


def shown_code(output: str) -> str:
    return "".join(SHOWN_CODE.search(output).groups())


@override_settings(DEMO_MODE=False, KOBO_MODE="mock")
class OpenProductionTests(TestCase):
    def administrator(self):
        return get_user_model().objects.select_related("profile").get(username=ADDRESS)

    def test_a_new_base_gets_its_first_super_administrator(self):
        open_production(identifiant="Coordination@Exemple.org")

        account = self.administrator()
        self.assertTrue(account.is_superuser and account.is_staff and account.is_active)
        self.assertEqual(account.email, ADDRESS)
        self.assertEqual(perms.role(account), perms.ADMIN)
        self.assertEqual(account.profile.display_name, "Coordination du programme")
        self.assertFalse(account.has_usable_password())

    def test_the_name_shown_to_other_accounts_can_be_chosen(self):
        open_production(identifiant=ADDRESS, nom="Suivi et évaluation")

        self.assertEqual(self.administrator().profile.display_name, "Suivi et évaluation")

    def test_the_reference_lists_are_loaded(self):
        open_production(identifiant=ADDRESS)

        lists = references.references()
        self.assertTrue(lists)
        for reference in lists:
            with self.subTest(reference.label):
                self.assertGreater(reference.count(), 0)

    def test_the_code_shown_opens_the_first_session(self):
        code = shown_code(open_production(identifiant=ADDRESS))
        password = secrets.token_urlsafe(12)

        response = self.client.post("/code/", {"username": "Coordination@Exemple.org", "code": code,
                                               "password1": password, "password2": password})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.session.get("_auth_user_id"), str(self.administrator().pk))
        self.assertTrue(self.administrator().check_password(password))

    def test_the_code_can_go_to_a_file_instead_of_the_screen(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "premier-acces.txt"

            output = open_production(identifiant=ADDRESS, fichier_code=target)

            self.assertIsNone(SHOWN_CODE.search(output))
            self.assertIn(str(target), output)
            self.assertTrue(codes.check(self.administrator(), shown_code(target.read_text(encoding="utf-8"))))

    @skipUnless(os.name == "posix", "droits Unix seulement")
    def test_the_code_file_is_readable_by_its_owner_only(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "premier-acces.txt"
            target.write_text("ancien contenu", encoding="utf-8")
            target.chmod(0o644)

            open_production(identifiant=ADDRESS, fichier_code=target)

            self.assertEqual(target.stat().st_mode & 0o777, 0o600)

    def test_the_opening_is_written_in_the_journal(self):
        open_production(identifiant=ADDRESS)

        entry = AuditEntry.objects.get(action=AuditEntry.PRODUCTION_OPENED)
        self.assertEqual((entry.target, entry.actor), (self.administrator(), None))
        self.assertEqual(audit.sentence(entry), "Production ouverte depuis la console du serveur : "
                                                f"{ADDRESS} est le premier super administrateur")

    def test_the_same_address_gets_a_new_code_and_the_old_one_stops_working(self):
        first = shown_code(open_production(identifiant=ADDRESS))
        second = shown_code(open_production(identifiant=ADDRESS))

        account = self.administrator()
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertTrue(codes.check(account, second))
        if first != second:
            self.assertFalse(codes.check(account, first))
        entry = AuditEntry.objects.get(action=AuditEntry.CONSOLE_CODE)
        self.assertEqual(audit.sentence(entry), f"Un code a été créé pour {ADDRESS} depuis la console du serveur")

    def test_a_second_super_administrator_is_refused(self):
        open_production(identifiant=ADDRESS)

        with self.assertRaisesMessage(CommandError, "Un super administrateur existe déjà"):
            open_production(identifiant="autre@exemple.org")
        self.assertEqual(get_user_model().objects.filter(is_superuser=True).count(), 1)

    def test_an_address_that_already_has_an_ordinary_account_is_refused(self):
        get_user_model().objects.create_user(ADDRESS)

        with self.assertRaisesMessage(CommandError, "a déjà un compte"):
            open_production(identifiant=ADDRESS)
        self.assertFalse(self.administrator().is_superuser)

    def test_what_is_not_a_full_address_is_refused(self):
        for typed in ("699112233", "coordination", "coordination@", ""):
            with self.subTest(typed):
                with self.assertRaisesMessage(CommandError, "adresse de courriel complète"):
                    open_production(identifiant=typed)
        self.assertFalse(get_user_model().objects.exists())

    def test_a_base_with_the_demonstration_accounts_is_refused(self):
        get_user_model().objects.create_user("coop.esp")

        with self.assertRaisesMessage(CommandError, "comptes de démonstration"):
            open_production(identifiant=ADDRESS)
        self.assertFalse(get_user_model().objects.filter(username=ADDRESS).exists())

    @override_settings(DEMO_MODE=True)
    def test_the_demonstration_mode_is_refused(self):
        with self.assertRaisesMessage(CommandError, "DEMO_MODE=0"):
            open_production(identifiant=ADDRESS)
        self.assertFalse(get_user_model().objects.exists())


@override_settings(DEMO_MODE=False, KOBO_MODE="mock")
class EmptyProductionPagesTests(TestCase):
    """Juste après l'ouverture : aucune coopérative, aucun plan, aucune visite. Chaque page ouverte au super
    administrateur s'affiche, ou dit « introuvable » quand elle vise une coopérative qui n'existe pas encore. Aucune
    ne tombe en panne."""

    DEMONSTRATION_ONLY = ("/demo/reinitialiser/",)
    PLAN_PAGES = ("/tableau-de-bord/", "/plans/", "/retards/")
    NO_PLAN_YET = "Aucun plan d'engagement chargé pour l'instant."

    def test_what_belongs_to_the_demonstration_is_refused_in_production(self):
        open_production(identifiant=ADDRESS)
        self.client.force_login(get_user_model().objects.get(username=ADDRESS))

        for url in self.DEMONSTRATION_ONLY:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertEqual(self.client.post(url).status_code, 403)

    def test_every_page_of_the_super_administrator_opens_on_the_new_base(self):
        open_production(identifiant=ADDRESS)
        self.client.force_login(get_user_model().objects.get(username=ADDRESS))
        pages = [url for url, codes_by_profile in MATRIX.items()
                 if codes_by_profile[0] == 200 and url not in self.DEMONSTRATION_ONLY]
        self.assertGreater(len(pages), 40)

        for url in pages:
            with self.subTest(url=url):
                response = self.client.get(url)
                close_response(response)
                self.assertIn(response.status_code, (200, 302, 404))

    def test_the_pages_that_list_things_say_that_nothing_is_there_yet(self):
        open_production(identifiant=ADDRESS)
        self.client.force_login(get_user_model().objects.get(username=ADDRESS))

        for url in ("/", "/tableau-de-bord/", "/plans/", "/retards/", "/sauvegarde/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_the_dashboard_the_plans_and_the_delays_say_that_no_plan_is_loaded_yet(self):
        open_production(identifiant=ADDRESS)
        self.client.force_login(get_user_model().objects.get(username=ADDRESS))

        for url in self.PLAN_PAGES:
            with self.subTest(url=url):
                response = self.client.get(url)

                self.assertContains(response, self.NO_PLAN_YET)
                self.assertContains(response, 'href="/import/"')
                self.assertNotContains(response, "Aucun résultat avec ces filtres.")
                self.assertNotContains(response, "Réinitialiser les filtres")

    def test_an_account_that_cannot_import_gets_the_message_without_the_import_link(self):
        open_production(identifiant=ADDRESS)
        reader = get_user_model().objects.create_user("lecture@exemple.org")
        UserProfile.objects.create(user=reader, role=perms.LECTEUR, display_name="Institution en lecture")
        self.client.force_login(reader)

        response = self.client.get("/tableau-de-bord/")

        self.assertContains(response, self.NO_PLAN_YET)
        self.assertNotContains(response, 'href="/import/"')

    def test_the_home_page_says_once_that_no_cooperative_is_loaded(self):
        open_production(identifiant=ADDRESS)
        self.client.force_login(get_user_model().objects.get(username=ADDRESS))

        response = self.client.get("/")

        self.assertContains(response, "Aucune coopérative chargée pour l'instant.")
        self.assertContains(response, 'href="/import/"')
        self.assertNotContains(response, "Extrême-Nord et Adamaoua et Est")
