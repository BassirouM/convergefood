"""Formulaires des contenus de conseil : un message de sensibilisation ou un conseil agricole, avec sa photo, son
message audio et, pour un conseil, sa vidéo. Chaque fichier est vérifié à l'arrivée (voir `core/media_files.py`)."""
from __future__ import annotations

import secrets

from django import forms
from django.conf import settings
from django.core.files.base import ContentFile
from django.utils.translation import gettext, gettext_lazy

from core import images
from core.media_files import audio_extension, size_text, video_extension
from core.templatetags.fr import MONTHS, month_name
from plans.constants import SECTORS
from sbcc.models import FULL_SIDE, LANGUAGES, SMALL_SIDE, THEMES, CropAdvice, SbccMessage

MEDIA_FIELDS = ("image", "remove_image", "audio", "audio_language", "remove_audio", "video", "remove_video")
TEXT_MAX = 1500
PHOTO_TYPES = "image/jpeg,image/png,image/webp"
PHOTO_SIDE_ON_PHONE = 1600  # la photo est réduite sur le téléphone avant l'envoi (voir app.js)


def _choices(empty: str, values: dict) -> list[tuple[str, str]]:
    return [("", empty)] + list(values.items())


class ContentForm(forms.ModelForm):
    """Ce qu'un message et un conseil ont en commun : texte, photo, message audio et sa langue."""

    image = forms.FileField(label=gettext_lazy("Photo ou affiche"), required=False, widget=forms.FileInput(
        attrs={"accept": PHOTO_TYPES, "data-photo-max": str(PHOTO_SIDE_ON_PHONE)}))
    remove_image = forms.BooleanField(label=gettext_lazy("Retirer la photo"), required=False)
    audio = forms.FileField(label=gettext_lazy("Message audio"), required=False, widget=forms.FileInput(attrs={"accept": "audio/*"}))
    remove_audio = forms.BooleanField(label=gettext_lazy("Retirer le message audio"), required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._pictures: tuple[bytes, bytes] | None = None
        self._audio_extension = ""
        language = self.fields["audio_language"]
        language.choices = _choices(gettext("Choisir la langue"), LANGUAGES)
        language.label = gettext("Langue du message audio")
        language.required = False
        self.fields["image"].help_text = gettext("JPG, PNG ou WEBP. La photo est réduite pour les téléphones.")
        self.fields["audio"].help_text = gettext(
            "MP3, M4A, OGG ou WAV, %(size)s au plus. Une à deux minutes suffisent\u00a0: le fichier reste léger sur un réseau 3G."
        ) % {"size": size_text(settings.MAX_AUDIO_UPLOAD_BYTES)}

    @property
    def text_fields(self) -> list:
        return [field for field in self.visible_fields() if field.name not in MEDIA_FIELDS]

    def clean_image(self):
        upload = self.cleaned_data.get("image")
        if not upload:
            return None
        limit = settings.MAX_IMAGE_UPLOAD_BYTES
        if upload.size > limit:
            raise forms.ValidationError(gettext("%(limit)s au plus\u00a0: cette image fait %(size)s.") % {
                "limit": size_text(limit), "size": size_text(upload.size)})
        upload.seek(0)
        data = upload.read()
        full = images.reduce(data, FULL_SIDE, images.WEBP)
        small = images.reduce(data, SMALL_SIDE, images.WEBP)
        if full is None or small is None:
            raise forms.ValidationError(
                gettext("Ce fichier n'est pas une image lisible\u00a0: choisissez une photo JPG, PNG ou WEBP."))
        self._pictures = (full, small)
        return upload

    def clean_audio(self):
        upload = self.cleaned_data.get("audio")
        if upload:
            self._audio_extension = audio_extension(upload)
        return upload

    def clean(self):
        data = super().clean()
        keeps_audio = bool(self.instance.audio) and not data.get("remove_audio")
        has_audio = bool(data.get("audio")) or keeps_audio
        if not has_audio:
            data["audio_language"] = ""
        elif not data.get("audio_language") and "audio" not in self.errors:
            self.add_error("audio_language", gettext("Choisissez la langue du message audio."))
        return data

    def apply_files(self, content) -> list[str]:
        """Range les fichiers envoyés dans le contenu, sans l'enregistrer. Renvoie les anciens fichiers, à effacer
        une fois le contenu enregistré."""
        stem = f"{content.code.lower()}-{secrets.token_hex(4)}"
        data = self.cleaned_data
        replaced = []
        if self._pictures is not None or data.get("remove_image"):
            replaced += [stored.name for stored in (content.image, content.image_small) if stored]
            if self._pictures is not None:
                full, small = self._pictures
                content.image.save(f"{stem}.webp", ContentFile(full), save=False)
                content.image_small.save(f"{stem}-{SMALL_SIDE}.webp", ContentFile(small), save=False)
            else:
                content.image = content.image_small = ""
        replaced += self._replace(content, "audio", data.get("audio"), data.get("remove_audio"),
                                  f"{stem}{self._audio_extension}")
        return replaced

    @staticmethod
    def _replace(content, field: str, upload, remove: bool, name: str) -> list[str]:
        if not upload and not remove:
            return []
        stored = getattr(content, field)
        replaced = [stored.name] if stored else []
        if upload:
            upload.seek(0)
            stored.save(name, upload, save=False)
        else:
            setattr(content, field, "")
        return replaced


class MessageForm(ContentForm):
    class Meta:
        model = SbccMessage
        fields = ["theme", "title", "text", "audience", "audio_language"]
        labels = {"theme": gettext_lazy("Thème"), "title": gettext_lazy("Titre"), "text": gettext_lazy("Message"),
                  "audience": gettext_lazy("Public")}
        help_texts = {
            "title": gettext_lazy("Court et concret\u00a0: ce que la famille peut faire."),
            "audience": gettext_lazy("Par exemple\u00a0: mères d'enfants de moins de 2 ans."),
        }
        widgets = {"text": forms.Textarea(attrs={"rows": 5, "maxlength": TEXT_MAX})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["theme"].choices = _choices(gettext("Choisir le thème"), THEMES)


class AdviceForm(ContentForm):
    months = forms.MultipleChoiceField(
        label=gettext_lazy("Mois où le conseil s'applique"), required=False,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "checks-months"}),
        choices=[(str(number), name) for number, name in enumerate(MONTHS, start=1)],  # en anglais : voir __init__
        help_text=gettext_lazy("Aucun mois coché\u00a0: le conseil vaut toute l'année."))
    video = forms.FileField(label=gettext_lazy("Vidéo"), required=False,
                            widget=forms.FileInput(attrs={"accept": "video/mp4,video/webm"}))
    remove_video = forms.BooleanField(label=gettext_lazy("Retirer la vidéo"), required=False)

    class Meta:
        model = CropAdvice
        fields = ["sector", "months", "title", "text", "audio_language"]
        labels = {"sector": gettext_lazy("Filière"), "title": gettext_lazy("Titre"), "text": gettext_lazy("Conseil")}
        help_texts = {"title": gettext_lazy("Ce qu'il faut faire, en quelques mots\u00a0: «\u00a0Sécher le paddy avant de le stocker\u00a0».")}
        widgets = {"text": forms.Textarea(attrs={"rows": 5, "maxlength": TEXT_MAX})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._video_extension = ""
        self.fields["sector"].choices = _choices(gettext("Choisir la filière"), SECTORS)
        self.fields["months"].choices = [(str(number), month_name(number)) for number in range(1, 13)]
        self.fields["video"].help_text = gettext(
            "MP4, %(size)s au plus. Une à deux minutes\u00a0: chaque coopérative la télécharge seulement si elle appuie dessus."
        ) % {"size": size_text(settings.MAX_VIDEO_UPLOAD_BYTES)}
        if self.instance.pk and not self.is_bound:
            self.initial["months"] = [str(month) for month in self.instance.month_list]

    def clean_months(self) -> str:
        return ",".join(sorted(self.cleaned_data.get("months") or [], key=int))

    def clean_video(self):
        upload = self.cleaned_data.get("video")
        if upload:
            self._video_extension = video_extension(upload)
        return upload

    def apply_files(self, content) -> list[str]:
        replaced = super().apply_files(content)
        data = self.cleaned_data
        name = f"{content.code.lower()}-{secrets.token_hex(4)}{self._video_extension}"
        return replaced + self._replace(content, "video", data.get("video"), data.get("remove_video"), name)
