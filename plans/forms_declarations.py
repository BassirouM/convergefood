"""Formulaire « Déclarer l'avancement », rempli par l'administrateur de la coopérative sur son téléphone."""
from __future__ import annotations

from django import forms
from django.conf import settings
from django.utils.html import format_html

from kobo.formats import NBSP
from kobo.parsing import SubmissionError, parse_decimal
from plans import declarations
from plans.display import amount
from plans.services import statuses_for

STATE_CHOICES = [("en_cours", "En cours"), ("realise", "Réalisé")]


class DeclarationForm(forms.Form):
    state = forms.ChoiceField(
        label=f"Où en est l'engagement{NBSP}?", choices=STATE_CHOICES, widget=forms.RadioSelect,
        error_messages={"required": "Choisissez l'état de l'engagement.",
                        "invalid_choice": declarations.STATE_CHOICE_ERROR},
    )
    value = forms.CharField(label="Valeur atteinte", required=False, max_length=20,
                            widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"}))
    comment = forms.CharField(
        label="Ce qui a été fait", required=False, max_length=declarations.COMMENT_MAX,
        widget=forms.Textarea(attrs={"rows": 3}),
        help_text="Où, quand, avec quelle preuve. L'agent du partenaire lit ce mot avant de vérifier.",
        error_messages={"max_length": f"{declarations.COMMENT_MAX} caractères au plus."},
    )
    photo = forms.FileField(
        label="Photo de preuve", required=False,
        widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp", "data-photo-max": "1280"}),
        help_text="Un bon de livraison, une parcelle, un registre. Elle est réduite avant d'être gardée.",
    )

    def __init__(self, *args, commitment, **kwargs):
        super().__init__(*args, **kwargs)
        self.commitment = commitment
        if commitment.target is None:
            del self.fields["value"]
            return
        unit = (commitment.unit or "").strip()
        value = self.fields["value"]
        value.label = f"Valeur atteinte ({unit})" if unit else "Valeur atteinte"
        checked = statuses_for([commitment])[commitment.pk].value
        value.help_text = format_html("Cible{}: {}, dernière valeur vérifiée{}: {}.", NBSP, amount(commitment, commitment.target),
                                      NBSP, amount(commitment, checked or 0))

    def clean_value(self):
        try:
            value = parse_decimal(self.cleaned_data.get("value"))
        except SubmissionError as error:
            raise forms.ValidationError(f"Valeur illisible{NBSP}: écrivez un nombre, par exemple 6,5.") from error
        if value is not None and value < 0:
            raise forms.ValidationError("La valeur ne peut pas être négative.")
        return value

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and photo.size > settings.MAX_IMAGE_UPLOAD_BYTES:
            raise forms.ValidationError(f"Photo trop lourde{NBSP}: 5 Mo au plus.")
        return photo

    def values(self) -> dict:
        """Les réponses, prêtes pour `declarations.declare`."""
        data = self.cleaned_data
        return {"state": data["state"], "value": data.get("value"), "comment": data.get("comment", ""),
                "photo": data.get("photo")}
