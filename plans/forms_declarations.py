"""Formulaire « Déclarer l'avancement », rempli par l'administrateur de la coopérative sur son téléphone."""
from __future__ import annotations

from django import forms
from django.conf import settings
from django.utils.html import format_html
from django.utils.translation import gettext, gettext_lazy

from kobo.parsing import SubmissionError, parse_decimal
from plans import declarations
from plans.display import amount
from plans.services import statuses_for

STATE_CHOICES = [("en_cours", gettext_lazy("En cours")), ("realise", gettext_lazy("Réalisé"))]


class DeclarationForm(forms.Form):
    state = forms.ChoiceField(
        label=gettext_lazy("Où en est l'engagement\u00a0?"), choices=STATE_CHOICES, widget=forms.RadioSelect,
        error_messages={"required": gettext_lazy("Choisissez l'état de l'engagement."),
                        "invalid_choice": declarations.STATE_CHOICE_ERROR},
    )
    value = forms.CharField(label=gettext_lazy("Valeur atteinte"), required=False, max_length=20,
                            widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"}))
    comment = forms.CharField(
        label=gettext_lazy("Ce qui a été fait"), required=False, max_length=declarations.COMMENT_MAX,
        widget=forms.Textarea(attrs={"rows": 3}),
        help_text=gettext_lazy("Où, quand, avec quelle preuve. L'agent du partenaire lit ce mot avant de vérifier."),
        error_messages={"max_length": gettext_lazy("%(limit_value)s caractères au plus.")},
    )
    photo = forms.FileField(
        label=gettext_lazy("Photo de preuve"), required=False,
        widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp", "data-photo-max": "1280"}),
        help_text=gettext_lazy("Un bon de livraison, une parcelle, un registre. Elle est réduite avant d'être gardée."),
    )

    def __init__(self, *args, commitment, **kwargs):
        super().__init__(*args, **kwargs)
        self.commitment = commitment
        if commitment.target is None:
            del self.fields["value"]
            return
        unit = (commitment.unit or "").strip()
        value = self.fields["value"]
        value.label = (gettext("Valeur atteinte (%(unit)s)") % {"unit": unit} if unit
                       else gettext("Valeur atteinte"))
        checked = statuses_for([commitment])[commitment.pk].value
        value.help_text = format_html(gettext("Cible\u00a0: {target}, dernière valeur vérifiée\u00a0: {checked}."),
                                      target=amount(commitment, commitment.target), checked=amount(commitment, checked or 0))

    def clean_value(self):
        try:
            value = parse_decimal(self.cleaned_data.get("value"))
        except SubmissionError as error:
            raise forms.ValidationError(gettext("Valeur illisible\u00a0: écrivez un nombre, par exemple 6,5.")) from error
        if value is not None and value < 0:
            raise forms.ValidationError(gettext("La valeur ne peut pas être négative."))
        return value

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and photo.size > settings.MAX_IMAGE_UPLOAD_BYTES:
            raise forms.ValidationError(gettext("Photo trop lourde\u00a0: 5 Mo au plus."))
        return photo

    def values(self) -> dict:
        """Les réponses, prêtes pour `declarations.declare`."""
        data = self.cleaned_data
        return {"state": data["state"], "value": data.get("value"), "comment": data.get("comment", ""),
                "photo": data.get("photo")}
