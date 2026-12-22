from __future__ import annotations

from urllib.parse import urlsplit

from django import forms
from django.utils.translation import gettext, gettext_lazy

from core import dates
from resources import files
from resources.models import CATEGORIES


class ResourceForm(forms.Form):
    title = forms.CharField(label=gettext_lazy("Titre"), min_length=3, max_length=160,
                            help_text=gettext_lazy("Par exemple\u00a0: Fiche d'information du projet, mars 2027."))
    category = forms.ChoiceField(label=gettext_lazy("Type"), choices=CATEGORIES)
    summary = forms.CharField(label=gettext_lazy("En quelques mots (facultatif)"), required=False, max_length=300,
                              widget=forms.Textarea(attrs={"rows": 2}),
                              help_text=gettext_lazy("Ce que le lecteur y trouve, en une ou deux phrases."))
    document_date = forms.DateField(label=gettext_lazy("Date du document"),
                                    help_text=gettext_lazy("La date écrite sur le document, ou celle de la publication."),
                                    widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    file = forms.FileField(label=gettext_lazy("Fichier"), required=False,
                           help_text=gettext_lazy("PDF, Word, Excel, PowerPoint, JPG ou PNG\u00a0; 20\u00a0Mo au plus."),
                           widget=forms.FileInput(attrs={"accept": files.ACCEPT}))
    link = forms.URLField(label=gettext_lazy("Ou un lien"), required=False, max_length=500,
                          help_text=gettext_lazy("Pour un article publié en ligne\u00a0: son adresse, qui commence par https://"))

    def clean_document_date(self):
        value = self.cleaned_data["document_date"]
        if value > dates.today():
            raise forms.ValidationError(gettext("La date ne peut pas être dans le futur."))
        return value

    def clean_file(self):
        upload = self.cleaned_data.get("file")
        if upload:
            try:
                files.check_upload(upload)
            except files.DocumentError as error:
                raise forms.ValidationError(str(error)) from error
        return upload

    def clean_link(self):
        link = (self.cleaned_data.get("link") or "").strip()
        if link and urlsplit(link).scheme not in ("http", "https"):
            raise forms.ValidationError(gettext("Le lien doit commencer par https:// ou http://"))
        return link

    def clean(self):
        data = super().clean()
        if not self.errors and not data.get("file") and not data.get("link"):
            raise forms.ValidationError(gettext("Ajoutez un fichier ou un lien."))
        return data
