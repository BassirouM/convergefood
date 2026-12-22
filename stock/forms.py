from __future__ import annotations

from django import forms
from django.utils.translation import gettext, gettext_lazy

from core import dates
from core.templatetags.fr import date_fr
from stock.models import OUT, REASONS, StockItem, StockThreshold
from stock.services import exit_error


def items_for(cooperative):
    """Articles proposés : ceux que la coopérative suit (seuil ou mouvement), sinon tous."""
    followed = StockItem.objects.filter(thresholds__cooperative=cooperative) | StockItem.objects.filter(
        movements__cooperative=cooperative)
    followed = followed.distinct()
    return followed if followed.exists() else StockItem.objects.all()


class MovementForm(forms.Form):
    item = forms.ModelChoiceField(label=gettext_lazy("Article"), queryset=StockItem.objects.none(), empty_label=gettext_lazy("Choisir l'article"))
    day = forms.DateField(label=gettext_lazy("Date"), widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    reason = forms.ChoiceField(label=gettext_lazy("Motif"))
    quantity = forms.DecimalField(label=gettext_lazy("Quantité"), min_value=0.01, max_digits=12, decimal_places=2,
                                  widget=forms.NumberInput(attrs={"inputmode": "decimal", "step": "any"}))
    document = forms.CharField(label=gettext_lazy("Pièce justificative"), required=False, max_length=120,
                               help_text=gettext_lazy("Numéro du bon, de la facture ou de la page du cahier de magasin."))

    def __init__(self, *args, cooperative, kind: str, **kwargs):
        super().__init__(*args, **kwargs)
        self.cooperative, self.kind = cooperative, kind
        self.fields["item"].queryset = items_for(cooperative)
        self.fields["reason"].choices = [("", gettext("Choisir le motif"))] + [(reason, reason) for reason in REASONS[kind]]
        self.fields["day"].initial = dates.today()
        self.fields["day"].help_text = gettext("Au plus tard le %(date)s.") % {"date": date_fr(dates.today())}

    def clean_day(self):
        day = self.cleaned_data["day"]
        if day > dates.today():
            raise forms.ValidationError(gettext("La date ne peut pas être après le %(date)s.") % {"date": date_fr(dates.today())})
        return day

    def clean(self):
        data = super().clean()
        if self.kind == OUT and all(data.get(key) for key in ("item", "day", "quantity")):
            error = exit_error(self.cooperative, data["item"], data["day"], data["quantity"])
            if error:
                self.add_error("quantity", error)
        return data


class PeriodForm(forms.Form):
    du = forms.DateField(label=gettext_lazy("Du"), required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    au = forms.DateField(label=gettext_lazy("Au"), required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))

    def clean(self):
        data = super().clean()
        if data.get("du") and data.get("au") and data["du"] > data["au"]:
            raise forms.ValidationError(gettext("La date de début doit précéder la date de fin."))
        return data
