"""Formulaire « Ajouter une séance » : les mêmes questions que le formulaire Kobo « Séance SBCC »."""
from __future__ import annotations

from django import forms
from django.conf import settings

from core import dates, review
from core import permissions as perms
from core.templatetags.fr import date_fr
from core.text_db import french_order
from sbcc.models import ACCEPTED_IMAGE_FORMATS, FACILITATORS, KINDS, THEMES, SbccMessage
from sbcc.services import MAX_PEOPLE, participants_error

THEME_ORDER = list(THEMES)


def _people(label: str, help_text: str = "") -> forms.IntegerField:
    return forms.IntegerField(label=label, min_value=0, max_value=MAX_PEOPLE, help_text=help_text,
                              widget=forms.NumberInput(attrs={"inputmode": "numeric"}))


def message_choices() -> list[tuple[str, str]]:
    """Les messages publiés, à cocher dans le formulaire d'une séance."""
    ordered = sorted(review.published(SbccMessage.objects.all()),
                     key=lambda item: (THEME_ORDER.index(item.theme), item.position))
    return [(item.code, f"{item.title} ({THEMES[item.theme].lower()})") for item in ordered]


class SessionForm(forms.Form):
    cooperative = forms.ChoiceField(label="Coopérative")
    day = forms.DateField(label="Date de la séance",
                          widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    theme = forms.ChoiceField(label="Thème", choices=[("", "Choisir le thème")] + list(THEMES.items()))
    kind = forms.ChoiceField(label="Type de séance", choices=[("", "Choisir le type")] + list(KINDS.items()))
    messages = forms.MultipleChoiceField(label="Messages utilisés", widget=forms.CheckboxSelectMultiple,
                                         error_messages={"required": "Cochez au moins un message utilisé."})
    facilitator = forms.ChoiceField(label="Animée par",
                                    choices=[("", "Choisir qui a animé")] + list(FACILITATORS.items()))
    women = _people("Participantes (femmes)")
    men = _people("Participants (hommes)")
    youth = _people("Dont jeunes de 15 à 35 ans", "Jeunes femmes et jeunes hommes, déjà comptés dans les deux nombres ci-dessus.")
    place = forms.CharField(label="Lieu", max_length=120, required=False,
                            help_text="Par exemple\u00a0: siège de la coopérative, Yagoua.")
    notes = forms.CharField(label="Notes", max_length=500, required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        cooperatives = [cooperative for cooperative in perms.managed_cooperatives(user).order_by(*french_order("name"))
                        if perms.can_add_sbcc(user, cooperative)]
        self.fields["cooperative"].choices = [("", "Choisir la coopérative")] + [
            (cooperative.code, f"{cooperative.name} ({cooperative.commune})") for cooperative in cooperatives]
        self.fields["messages"].choices = message_choices()
        self.fields["day"].initial = dates.today()
        self.fields["day"].help_text = f"Au plus tard le {date_fr(dates.today())}."

    def clean_day(self):
        day = self.cleaned_data["day"]
        if day > dates.today():
            raise forms.ValidationError(f"La date ne peut pas être après le {date_fr(dates.today())}.")
        return day

    def clean(self):
        data = super().clean()
        counts = [data.get(key) for key in ("women", "men", "youth")]
        if all(count is not None for count in counts):
            error = participants_error(*counts)
            if error:
                self.add_error("youth" if counts[0] + counts[1] else "women", error[0].upper() + error[1:] + ".")
        return data


class MessageImageForm(forms.Form):
    """Image d'un message validée par l'équipe nutrition (photo, affiche), en JPG, PNG ou WEBP, 5 Mo au plus."""

    image = forms.ImageField(error_messages={
        "required": "choisissez une image.", "invalid_image": "ce fichier n'est pas une image lisible.",
        "invalid": "ce fichier n'est pas une image lisible.",
    })

    def clean_image(self):
        image = self.cleaned_data["image"]
        if image.size > settings.MAX_IMAGE_UPLOAD_BYTES:
            raise forms.ValidationError("5 Mo au plus.")
        if getattr(getattr(image, "image", None), "format", None) not in ACCEPTED_IMAGE_FORMATS:
            raise forms.ValidationError("choisissez une image JPG, PNG ou WEBP.")
        return image

