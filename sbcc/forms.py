"""Formulaire « Ajouter une séance » : les mêmes questions que le formulaire Kobo « Séance SBCC »."""
from __future__ import annotations

from django import forms
from django.conf import settings
from django.utils.translation import gettext, gettext_lazy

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
    cooperative = forms.ChoiceField(label=gettext_lazy("Coopérative"))
    day = forms.DateField(label=gettext_lazy("Date de la séance"),
                          widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    theme = forms.ChoiceField(label=gettext_lazy("Thème"), choices=[("", gettext_lazy("Choisir le thème"))] + list(THEMES.items()))
    kind = forms.ChoiceField(label=gettext_lazy("Type de séance"), choices=[("", gettext_lazy("Choisir le type"))] + list(KINDS.items()))
    messages = forms.MultipleChoiceField(label=gettext_lazy("Messages utilisés"), widget=forms.CheckboxSelectMultiple,
                                         error_messages={"required": gettext_lazy("Cochez au moins un message utilisé.")})
    facilitator = forms.ChoiceField(label=gettext_lazy("Animée par"),
                                    choices=[("", gettext_lazy("Choisir qui a animé"))] + list(FACILITATORS.items()))
    women = _people(gettext_lazy("Participantes (femmes)"))
    men = _people(gettext_lazy("Participants (hommes)"))
    youth = _people(gettext_lazy("Dont jeunes de 15 à 35 ans"),
                    gettext_lazy("Jeunes femmes et jeunes hommes, déjà comptés dans les deux nombres ci-dessus."))
    place = forms.CharField(label=gettext_lazy("Lieu"), max_length=120, required=False,
                            help_text=gettext_lazy("Par exemple\u00a0: siège de la coopérative, Yagoua."))
    notes = forms.CharField(label=gettext_lazy("Notes"), max_length=500, required=False, widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        cooperatives = [cooperative for cooperative in perms.managed_cooperatives(user).order_by(*french_order("name"))
                        if perms.can_add_sbcc(user, cooperative)]
        self.fields["cooperative"].choices = [("", gettext("Choisir la coopérative"))] + [
            (cooperative.code, f"{cooperative.name} ({cooperative.commune})") for cooperative in cooperatives]
        self.fields["messages"].choices = message_choices()
        self.fields["day"].initial = dates.today()
        self.fields["day"].help_text = gettext("Au plus tard le %(date)s.") % {"date": date_fr(dates.today())}

    def clean_day(self):
        day = self.cleaned_data["day"]
        if day > dates.today():
            raise forms.ValidationError(gettext("La date ne peut pas être après le %(date)s.") % {
                "date": date_fr(dates.today())})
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
        "required": gettext_lazy("choisissez une image."), "invalid_image": gettext_lazy("ce fichier n'est pas une image lisible."),
        "invalid": gettext_lazy("ce fichier n'est pas une image lisible."),
    })

    def clean_image(self):
        image = self.cleaned_data["image"]
        if image.size > settings.MAX_IMAGE_UPLOAD_BYTES:
            raise forms.ValidationError(gettext("5 Mo au plus."))
        if getattr(getattr(image, "image", None), "format", None) not in ACCEPTED_IMAGE_FORMATS:
            raise forms.ValidationError(gettext("choisissez une image JPG, PNG ou WEBP."))
        return image

