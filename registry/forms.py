from __future__ import annotations

from django import forms

from core import dates
from registry import documents
from registry.models import CooperativeDocument

DIGITS = {"max_digits": 8, "decimal_places": 1, "min_value": 0, "localize": True, "required": False,
          "widget": forms.TextInput(attrs={"inputmode": "decimal"})}  # « 6,5 » : virgule française, clavier de chiffres
WHOLE = {"min_value": 0, "max_value": 100000, "widget": forms.NumberInput(attrs={"inputmode": "numeric"})}


class SheetForm(forms.Form):
    members = forms.IntegerField(label="Membres", **WHOLE)
    women_members = forms.IntegerField(label="dont femmes", **WHOLE)
    young_members = forms.IntegerField(label="dont jeunes (moins de 35 ans)", **WHOLE)
    area_ha = forms.DecimalField(label="Superficie cultivée (ha)", **DIGITS)
    storage_t = forms.DecimalField(label="Capacité de stockage (t)", **DIGITS)
    registration = forms.CharField(label="Numéro d'enregistrement", max_length=40, required=False)
    last_assembly = forms.DateField(
        label="Dernière assemblée générale", required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    note = forms.CharField(
        label="Mot pour l'agent (facultatif)", max_length=300, required=False,
        widget=forms.Textarea(attrs={"rows": 2}), help_text="Par exemple : « Trois adhésions votées à l'assemblée du 12 avril. »",
    )

    def clean_last_assembly(self):
        value = self.cleaned_data.get("last_assembly")
        if value and value > dates.today():
            raise forms.ValidationError("La date ne peut pas être dans le futur.")
        return value

    def clean(self):
        data = super().clean()
        members = data.get("members")
        if members is not None:
            for key, label in (("women_members", "femmes"), ("young_members", "jeunes")):
                if data.get(key) is not None and data[key] > members:
                    self.add_error(key, f"Le nombre de {label} ne peut pas dépasser le nombre de membres ({members}).")
        return data


class DocumentForm(forms.Form):
    title = forms.CharField(label="Titre", min_length=3, max_length=120,
                            help_text="Par exemple : Procès-verbal de l'assemblée générale du 12 avril 2027.")
    category = forms.ChoiceField(label="Type de document", choices=CooperativeDocument.CATEGORIES)
    document_date = forms.DateField(label="Date du document", help_text="La date écrite sur le document.",
                                    widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    file = forms.FileField(label="Fichier", help_text="PDF, photo (JPG, PNG), Word ou Excel ; 10&nbsp;Mo au plus.",
                           widget=forms.FileInput(attrs={"accept": documents.ACCEPT, "data-photo-max": "2000"}))

    def clean_document_date(self):
        value = self.cleaned_data["document_date"]
        if value > dates.today():
            raise forms.ValidationError("La date ne peut pas être dans le futur.")
        return value

    def clean_file(self):
        upload = self.cleaned_data["file"]
        try:
            documents.check_upload(upload)
        except documents.DocumentError as error:
            raise forms.ValidationError(str(error)) from error
        return upload

