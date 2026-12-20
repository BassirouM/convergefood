"""Un site de production ne porte que de vraies informations : les messages de nutrition et les conseils par filière
y viennent des agences, et la coordination les valide. Les textes d'exemple restent sur le site de test."""
import importlib
import io
from datetime import date

from django.apps import apps as django_apps
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings

from core import references, review
from plans.models import Cooperative, Market, Partner
from prices.models import PriceProduct
from sbcc import kobo as sbcc_kobo
from sbcc import reference
from sbcc.models import FACILITATORS, KINDS, CropAdvice, SbccMessage, SbccSession
from stock.models import StockItem

EXAMPLES = (12, 29)  # messages de nutrition, conseils par filière


def load() -> str:
    out = io.StringIO()
    call_command("charger_referentiels", stdout=out)
    return out.getvalue()


def counts() -> tuple[int, int]:
    return SbccMessage.objects.count(), CropAdvice.objects.count()


def super_administrator():
    return get_user_model().objects.create_superuser("admin.neuf", "admin@example.org", None)


class ExamplesStayOnTheTestSiteTests(TestCase):
    def test_the_test_site_loads_the_example_messages_and_advice(self):
        load()
        self.assertEqual(counts(), EXAMPLES)

    @override_settings(DEMO_MODE=False)
    def test_production_loads_its_working_lists_and_no_example_text(self):
        output = load()
        self.assertEqual(counts(), (0, 0))
        self.assertEqual((StockItem.objects.count(), PriceProduct.objects.count(), Market.objects.count()), (10, 8, 6))
        self.assertNotIn("messages de nutrition", output)
        self.assertNotIn("conseils par filière", output)

    @override_settings(DEMO_MODE=False)
    def test_production_does_not_remind_the_super_administrator_to_load_examples(self):
        load()
        self.assertEqual(sorted(item.label for item in references.references()),
                         ["articles de stock", "marchés", "produits des relevés de prix"])
        self.client.force_login(super_administrator())
        self.assertNotContains(self.client.get("/"), "Listes de référence à charger")


class RemoveUntouchedExamplesTests(TestCase):
    """Le premier site de production a été installé avant cette règle : sa mise à jour retire les exemples restés
    tels quels, et garde tout ce que quelqu'un a corrigé, validé, illustré ou utilisé."""

    def setUp(self):
        reference.load_messages()
        reference.load_advice()
        self.message = SbccMessage.objects.order_by("code").first()
        self.advice = CropAdvice.objects.order_by("code").first()

    def remove(self) -> tuple[int, int]:
        return reference.remove_untouched_examples(SbccMessage, CropAdvice)

    def kept(self) -> tuple[bool, bool]:
        return (SbccMessage.objects.filter(pk=self.message.pk).exists(),
                CropAdvice.objects.filter(pk=self.advice.pk).exists())

    def test_examples_left_as_loaded_are_removed(self):
        self.assertEqual(self.remove(), EXAMPLES)
        self.assertEqual(counts(), (0, 0))

    def test_a_second_run_removes_nothing(self):
        self.remove()
        self.assertEqual(self.remove(), (0, 0))

    def test_a_text_the_coordination_corrected_is_kept(self):
        SbccMessage.objects.filter(pk=self.message.pk).update(text="Texte corrigé par l'équipe nutrition.")
        CropAdvice.objects.filter(pk=self.advice.pk).update(title="Titre corrigé par les services techniques")
        self.assertEqual(self.remove(), (11, 28))
        self.assertEqual(self.kept(), (True, True))

    def test_a_text_the_coordination_validated_is_kept(self):
        admin = super_administrator()
        SbccMessage.objects.filter(pk=self.message.pk).update(reviewed_by=admin)
        CropAdvice.objects.filter(pk=self.advice.pk).update(reviewed_by=admin)
        self.assertEqual(self.remove(), (11, 28))
        self.assertEqual(self.kept(), (True, True))

    def test_a_text_with_an_audio_or_a_photo_is_kept(self):
        SbccMessage.objects.filter(pk=self.message.pk).update(audio="sbcc/audio/essai.mp3")
        CropAdvice.objects.filter(pk=self.advice.pk).update(image="sbcc/conseils/essai.jpg")
        self.assertEqual(self.remove(), (11, 28))
        self.assertEqual(self.kept(), (True, True))

    def test_a_message_used_by_a_session_is_kept(self):
        partner = Partner.objects.create(code="A", name="Partenaire A")
        cooperative = Cooperative.objects.create(code="NEU", name="Nouvelle", sector="riz", partner=partner)
        session = SbccSession.objects.create(day=date(2027, 4, 1), cooperative=cooperative, theme=self.message.theme,
                                             kind=next(iter(KINDS)), facilitator=next(iter(FACILITATORS)),
                                             women=3, men=2)
        session.messages.add(self.message)
        self.assertEqual(self.remove(), (11, 29))
        self.assertEqual(list(session.messages.all()), [self.message])

    def test_a_content_of_an_agency_is_never_removed(self):
        proposal = SbccMessage.objects.create(code="FAO-1", theme=self.message.theme, title="Diversifier les repas",
                                              text="Un repas varié chaque jour.", organization="FAO",
                                              review_status=review.PENDING)
        self.remove()
        self.assertEqual(list(SbccMessage.objects.all()), [proposal])


class UpdateOfASiteTests(TestCase):
    def setUp(self):
        reference.load_messages()
        reference.load_advice()

    def update(self) -> None:
        importlib.import_module("sbcc.migrations.0006_exemples_hors_production").remove_examples(django_apps, None)

    def test_the_update_of_the_test_site_keeps_its_examples(self):
        self.update()
        self.assertEqual(counts(), EXAMPLES)

    @override_settings(DEMO_MODE=False)
    def test_the_update_of_a_production_site_removes_them(self):
        self.update()
        self.assertEqual(counts(), (0, 0))


class WithoutAPublishedMessageTests(TestCase):
    """Production neuve : aucun message tant que la coordination n'en a pas publié."""

    def test_the_kobo_session_form_leaves_the_messages_question_out(self):
        questions, choices = sbcc_kobo.xlsform()
        self.assertNotIn("messages", [question.name for question in questions])
        self.assertNotIn("messages", {choice.list_name for choice in choices})

    def test_the_kobo_session_form_lists_the_published_messages(self):
        reference.load_messages()
        questions, choices = sbcc_kobo.xlsform()
        self.assertIn("messages", [question.name for question in questions])
        self.assertEqual(len([choice for choice in choices if choice.list_name == "messages"]), EXAMPLES[0])

    def test_the_session_page_says_a_first_message_must_be_published(self):
        self.client.force_login(super_administrator())
        response = self.client.get("/sbcc/ajouter/")
        self.assertContains(response, "Aucun message de nutrition n'est encore publié")
        self.assertContains(response, 'href="/sbcc/messages/ajouter/"')
        self.assertNotContains(response, 'name="women"')
