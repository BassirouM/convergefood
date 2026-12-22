"""Formulaires du module Prix : choix de la semaine et du marché, relevé de prix, import d'un fichier."""
from __future__ import annotations

from django import forms
from django.utils.translation import gettext, gettext_lazy

from core import dates
from core.templatetags.fr import date_fr, nombre
from plans.models import Market
from prices.kobo import MAX_PRICE, price_field
from prices.services import WEEK, WEEKS_SHOWN, monday


def week_choices() -> list[tuple[str, str]]:
    """Les douze dernières semaines (lundis), la semaine en cours d'abord."""
    current = monday(dates.today())
    return [((current - WEEK * number).isoformat(),
             gettext("Semaine du %(week)s") % {"week": date_fr(current - WEEK * number)})
            for number in range(WEEKS_SHOWN)]


def market_choices() -> list[tuple[str, str]]:
    return [(market.code, market.name) for market in Market.objects.all()]


class SurveyChoiceForm(forms.Form):
    semaine = forms.ChoiceField(label=gettext_lazy("Semaine"), choices=week_choices)
    marche = forms.ChoiceField(label=gettext_lazy("Marché"), choices=market_choices)


class SurveyForm(forms.Form):
    semaine = forms.ChoiceField(choices=week_choices, widget=forms.HiddenInput)
    marche = forms.ChoiceField(choices=market_choices, widget=forms.HiddenInput)
    source = forms.CharField(label=gettext_lazy("Source"), max_length=120, required=False,
                             help_text=gettext_lazy("Par exemple : relevé du lundi matin au marché central."))

    def __init__(self, *args, products, previous: dict, **kwargs):
        super().__init__(*args, **kwargs)
        self.products = list(products)
        for product in self.products:
            before = previous.get(product.code)
            hint = (gettext("Semaine précédente\u00a0: %(price)s %(unit)s.") % {"price": nombre(before), "unit": product.unit}
                    if before else gettext("Pas de prix la semaine précédente."))
            self.fields[price_field(product.code)] = forms.IntegerField(
                label=f"{product.label} ({product.unit})", required=False, min_value=1, max_value=MAX_PRICE,
                help_text=hint, widget=forms.NumberInput(attrs={"inputmode": "numeric", "step": "1", "min": "1"}),
                error_messages={"min_value": gettext("Le prix doit être plus grand que 0."),
                                "invalid": gettext("Saisissez un nombre entier de FCFA, sans espace ni virgule.")})
        self.order_fields(["semaine", "marche", *(price_field(product.code) for product in self.products), "source"])

    def prices(self) -> dict[str, int]:
        return {product.code: self.cleaned_data[price_field(product.code)] for product in self.products
                if self.cleaned_data.get(price_field(product.code))}

    def clean(self):
        data = super().clean()
        if not self.errors and not self.prices():
            raise forms.ValidationError(gettext("Saisissez au moins un prix."))
        return data


class ImportForm(forms.Form):
    fichier = forms.FileField(
        label=gettext_lazy("Fichier CSV"),
        help_text=gettext_lazy("Colonnes semaine, code_marche, code_produit, prix_fcfa (les autres sont facultatives), "
                  "séparées par « ; », comme dans le modèle."),
    )
