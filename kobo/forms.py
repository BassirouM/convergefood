"""Formulaire « Suivi d'un engagement » tel que l'agent le remplit dans Kobo (version simulée)."""
from __future__ import annotations

from django import forms
from django.conf import settings
from django.utils.translation import gettext, gettext_lazy

from core import dates
from core import permissions as perms
from core.templatetags.fr import date_fr, quantity_with_unit
from core.text_db import french_order
from kobo.parsing import SubmissionError, parse_decimal
from plans.constants import STATES
from plans.models import Commitment, Cooperative


class SimulationForm(forms.Form):
    cooperative = forms.ModelChoiceField(
        Cooperative.objects.none(), to_field_name="code", label=gettext_lazy("Coopérative"),
        error_messages={"required": gettext_lazy("Choisissez la coopérative."), "invalid_choice": gettext_lazy("Coopérative hors de votre périmètre.")},
    )
    engagement = forms.ModelChoiceField(
        Commitment.objects.none(), to_field_name="code", label=gettext_lazy("Engagement"),
        error_messages={"required": "Choisissez l'engagement.", "invalid_choice": gettext_lazy("Engagement inconnu ou hors de votre périmètre.")},
    )
    date_visite = forms.DateField(
        label=gettext_lazy("Date de la visite"),
        error_messages={"required": gettext_lazy("Indiquez la date de la visite."), "invalid": gettext_lazy("Date illisible.")},
    )
    etat = forms.ChoiceField(
        label=gettext_lazy("État"), choices=list(STATES.items()), widget=forms.RadioSelect,
        error_messages={"required": gettext_lazy("Choisissez l'état de l'engagement.")},
    )
    valeur_atteinte = forms.CharField(label=gettext_lazy("Valeur atteinte"), required=False, max_length=20)
    commentaire = forms.CharField(label=gettext_lazy("Commentaire"), required=False, max_length=1000, widget=forms.Textarea)
    photo = forms.ImageField(
        label=gettext_lazy("Photo de preuve"), required=False,
        error_messages={"invalid_image": gettext_lazy("Ce fichier n'est pas une image lisible.")},
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        cooperatives = perms.managed_cooperatives(user).order_by(*french_order("name"))
        self.fields["cooperative"].queryset = cooperatives
        self.fields["engagement"].queryset = (
            Commitment.objects.filter(plan__cooperative__in=cooperatives).select_related("plan__cooperative").order_by("code")
        )
        self.fields["date_visite"].initial = dates.today()

    def clean_date_visite(self):
        visit = self.cleaned_data["date_visite"]
        if visit > dates.today():
            raise forms.ValidationError(f"La date de la visite ne peut pas dépasser le {date_fr(dates.today())}.")
        return visit

    def clean_valeur_atteinte(self):
        try:
            value = parse_decimal(self.cleaned_data.get("valeur_atteinte"))
        except SubmissionError as error:
            raise forms.ValidationError(gettext("Valeur illisible : écrivez un nombre, par exemple 6,5.")) from error
        if value is not None and value < 0:
            raise forms.ValidationError(gettext("La valeur ne peut pas être négative."))
        return value

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and photo.size > settings.MAX_IMAGE_UPLOAD_BYTES:
            raise forms.ValidationError(gettext("Photo trop lourde : 5 Mo au plus."))
        return photo

    def clean(self):
        data = super().clean()
        cooperative, commitment = data.get("cooperative"), data.get("engagement")
        if cooperative and commitment and commitment.plan.cooperative_id != cooperative.pk:
            self.add_error("engagement", gettext("Cet engagement n'appartient pas à la coopérative choisie."))
        return data

    def options(self) -> dict:
        """Listes du formulaire, avec ce qu'il faut au petit script local (coopérative, cible)."""
        coops = [{"code": coop.code, "label": f"{coop.name} ({coop.commune})"} for coop in self.fields["cooperative"].queryset]
        items = []
        for item in self.fields["engagement"].queryset:
            target = quantity_with_unit(item.target, item.unit) if item.target is not None else ""
            items.append({"code": item.code, "label": item.text, "coop": item.plan.cooperative.code, "target": target})
        selected = str(self["engagement"].value() or "")
        selected_target = next((item["target"] for item in items if item["code"] == selected), "")
        return {
            "coop_options": coops,
            "engagement_options": items,
            "selected_coop": str(self["cooperative"].value() or ""),
            "selected_engagement": selected,
            "selected_target": selected_target,
            "states": list(STATES.items()),
            "selected_state": str(self["etat"].value() or ""),
        }
