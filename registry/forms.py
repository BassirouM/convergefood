from __future__ import annotations

from django import forms

from core import dates
from core.programme import PROJECT_REGIONS
from plans.constants import SECTORS
from registry import documents, maturity
from registry.models import ORGANIZATION_TYPES, PRODUCTION_PLANS, CooperativeDocument

DIGITS = {"max_digits": 8, "decimal_places": 1, "min_value": 0, "localize": True, "required": False,
          "widget": forms.TextInput(attrs={"inputmode": "decimal"})}  # « 6,5 » : virgule française, clavier de chiffres
WHOLE = {"min_value": 0, "max_value": 100000, "widget": forms.NumberInput(attrs={"inputmode": "numeric"})}
NOT_GIVEN = ("", "non renseigné")
YES_NO = [NOT_GIVEN, ("oui", "Oui"), ("non", "Non")]
DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


def _yes_no(value: str):
    return {"oui": True, "non": False}.get(value)


class SheetForm(forms.Form):
    region = forms.ChoiceField(label="Région", choices=[(name, name) for name in PROJECT_REGIONS])
    department = forms.CharField(label="Département", max_length=60, required=False)
    commune = forms.CharField(label="Arrondissement (commune)", max_length=60, required=False)
    locality = forms.CharField(label="Localité ou village", max_length=80, required=False)
    sector = forms.ChoiceField(label="Filière cible", choices=[(key, label[:1].upper() + label[1:])
                                                               for key, label in SECTORS.items()])
    organization_type = forms.ChoiceField(label="Type d'organisation", choices=[NOT_GIVEN, *ORGANIZATION_TYPES],
                                          required=False)
    registration = forms.CharField(label="Numéro d'enregistrement", max_length=40, required=False)
    members = forms.IntegerField(label="Membres", **WHOLE)
    women_members = forms.IntegerField(label="dont femmes", **WHOLE)
    young_members = forms.IntegerField(label="dont jeunes (moins de 35 ans)", **WHOLE)
    bank_account = forms.ChoiceField(label="Compte bancaire", choices=YES_NO, required=False)
    production_plan = forms.ChoiceField(label="Plan de production", choices=[NOT_GIVEN, *PRODUCTION_PLANS],
                                        required=False)
    basic_processing = forms.ChoiceField(label="Transformation de base", choices=YES_NO, required=False)
    area_ha = forms.DecimalField(label="Superficie cultivée (ha)", **DIGITS)
    storage_t = forms.DecimalField(label="Capacité de stockage (t)", **DIGITS)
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

    def clean_bank_account(self):
        return _yes_no(self.cleaned_data.get("bank_account"))

    def clean_basic_processing(self):
        return _yes_no(self.cleaned_data.get("basic_processing"))

    def clean(self):
        data = super().clean()
        members = data.get("members")
        if members is not None:
            for key, label in (("women_members", "femmes"), ("young_members", "jeunes")):
                if data.get(key) is not None and data[key] > members:
                    self.add_error(key, f"Le nombre de {label} ne peut pas dépasser le nombre de membres ({members}).")
        return data


class CorrectionForm(SheetForm):
    """La fiche corrigée par la coordination : le changement compte tout de suite."""

    note = forms.CharField(
        label="Ce qui est corrigé (facultatif)", max_length=300, required=False,
        widget=forms.Textarea(attrs={"rows": 2}), help_text="Par exemple : « Nombre de membres mal recopié. »",
    )


SCORE = {"min_value": 0, "max_value": 100, "widget": forms.NumberInput(attrs={"inputmode": "numeric"})}


class AssessmentForm(forms.Form):
    """Une évaluation du profil de maturité : dix domaines notés de 0 à 100."""

    assessed_on = forms.DateField(label="Date de l'évaluation", widget=DATE)
    source = forms.CharField(label="Source", max_length=160, initial="Évaluation de suivi",
                             help_text="Par exemple : Évaluation de suivi, ou Mission conjointe des agences.")
    index = forms.DecimalField(label="Indice global (IMPC), sur 100 (facultatif)", max_digits=4, decimal_places=1,
                               min_value=0, max_value=100, localize=True, required=False,
                               widget=forms.TextInput(attrs={"inputmode": "decimal"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for key, label in maturity.DOMAINS:
            self.fields[key] = forms.IntegerField(label=f"{label} (sur 100)", **SCORE)

    def domain_fields(self):
        return [self[key] for key, _label in maturity.DOMAINS]


PRIORITY_ROWS = 3


class DiagnosticForm(forms.Form):
    """Le diagnostic corrigé par la coordination. Une ligne par contrainte et par élément."""

    constraints = forms.CharField(label="Contraintes déclarées", required=False, help_text="Une contrainte par ligne.",
                                  widget=forms.Textarea(attrs={"rows": 4}))
    findings = forms.CharField(label="Éléments diagnostiques complémentaires", required=False,
                               help_text="Un élément par ligne.", widget=forms.Textarea(attrs={"rows": 4}))
    training_needs = forms.CharField(label="Besoins de formation déclarés", required=False,
                                     widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, known_domains=(), **kwargs):
        super().__init__(*args, **kwargs)
        domains = [NOT_GIVEN, *maturity.DOMAINS, *((key, key) for key in known_domains
                                                   if key and key not in maturity.DOMAIN_LABELS)]
        for row in range(1, PRIORITY_ROWS + 1):
            self.fields[f"p{row}_domain"] = forms.ChoiceField(label=f"Priorité P{row} : domaine", choices=domains,
                                                              required=False)
            self.fields[f"p{row}_support"] = forms.CharField(label="Thématique d'appui", required=False, max_length=400,
                                                             widget=forms.Textarea(attrs={"rows": 2}))
            self.fields[f"p{row}_modality"] = forms.CharField(label="Modalité recommandée", required=False,
                                                              max_length=160)
            self.fields[f"p{row}_indicator"] = forms.CharField(label="Indicateur de suivi proposé", required=False,
                                                               max_length=300)

    def priority_rows(self):
        return [[self[f"p{row}_{part}"] for part in ("domain", "support", "modality", "indicator")]
                for row in range(1, PRIORITY_ROWS + 1)]

    @staticmethod
    def lines(text: str) -> list[str]:
        return [" ".join(line.split()) for line in (text or "").splitlines() if line.strip()]

    def priorities(self) -> list[dict]:
        data = self.cleaned_data
        found = []
        for row in range(1, PRIORITY_ROWS + 1):
            item = {part: " ".join((data.get(f"p{row}_{part}") or "").split())
                    for part in ("domain", "support", "modality", "indicator")}
            if any(item.values()):
                found.append({"rank": f"P{row}", **item})
        return found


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

