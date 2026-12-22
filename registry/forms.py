from __future__ import annotations

from django import forms
from django.utils.translation import gettext, gettext_lazy

from core import dates
from core.programme import PROJECT_REGIONS, REGION_NAMES
from plans.constants import SECTORS
from registry import documents, maturity
from registry.models import ORGANIZATION_TYPES, PRODUCTION_PLANS, CooperativeDocument

DIGITS = {"max_digits": 8, "decimal_places": 1, "min_value": 0, "localize": True, "required": False,
          "widget": forms.TextInput(attrs={"inputmode": "decimal"})}  # « 6,5 » : virgule française, clavier de chiffres
WHOLE = {"min_value": 0, "max_value": 100000, "widget": forms.NumberInput(attrs={"inputmode": "numeric"})}
NOT_GIVEN = ("", gettext_lazy("non renseigné"))
YES_NO = [NOT_GIVEN, ("oui", gettext_lazy("Oui")), ("non", gettext_lazy("Non"))]
DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


def _yes_no(value: str):
    return {"oui": True, "non": False}.get(value)


class SheetForm(forms.Form):
    region = forms.ChoiceField(label=gettext_lazy("Région"),
                               choices=[(name, REGION_NAMES[name]) for name in PROJECT_REGIONS])
    department = forms.CharField(label=gettext_lazy("Département"), max_length=60, required=False)
    commune = forms.CharField(label=gettext_lazy("Arrondissement (commune)"), max_length=60, required=False)
    locality = forms.CharField(label=gettext_lazy("Localité ou village"), max_length=80, required=False)
    sector = forms.ChoiceField(label=gettext_lazy("Filière cible"), choices=[(key, label[:1].upper() + label[1:])
                                                               for key, label in SECTORS.items()])
    organization_type = forms.ChoiceField(label=gettext_lazy("Type d'organisation"), choices=[NOT_GIVEN, *ORGANIZATION_TYPES],
                                          required=False)
    registration = forms.CharField(label=gettext_lazy("Numéro d'enregistrement"), max_length=40, required=False)
    members = forms.IntegerField(label=gettext_lazy("Membres"), **WHOLE)
    women_members = forms.IntegerField(label=gettext_lazy("dont femmes"), **WHOLE)
    young_members = forms.IntegerField(label=gettext_lazy("dont jeunes (moins de 35 ans)"), **WHOLE)
    bank_account = forms.ChoiceField(label=gettext_lazy("Compte bancaire"), choices=YES_NO, required=False)
    production_plan = forms.ChoiceField(label=gettext_lazy("Plan de production"), choices=[NOT_GIVEN, *PRODUCTION_PLANS],
                                        required=False)
    basic_processing = forms.ChoiceField(label=gettext_lazy("Transformation de base"), choices=YES_NO, required=False)
    area_ha = forms.DecimalField(label=gettext_lazy("Superficie cultivée (ha)"), **DIGITS)
    storage_t = forms.DecimalField(label=gettext_lazy("Capacité de stockage (t)"), **DIGITS)
    last_assembly = forms.DateField(
        label=gettext_lazy("Dernière assemblée générale"), required=False,
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    note = forms.CharField(
        label=gettext_lazy("Mot pour l'agent (facultatif)"), max_length=300, required=False,
        widget=forms.Textarea(attrs={"rows": 2}), help_text=gettext_lazy("Par exemple : « Trois adhésions votées à l'assemblée du 12 avril. »"),
    )

    def clean_last_assembly(self):
        value = self.cleaned_data.get("last_assembly")
        if value and value > dates.today():
            raise forms.ValidationError(gettext("La date ne peut pas être dans le futur."))
        return value

    def clean_bank_account(self):
        return _yes_no(self.cleaned_data.get("bank_account"))

    def clean_basic_processing(self):
        return _yes_no(self.cleaned_data.get("basic_processing"))

    def clean(self):
        data = super().clean()
        members = data.get("members")
        if members is not None:
            too_many = {
                "women_members": gettext("Le nombre de femmes ne peut pas dépasser le nombre de membres (%(members)s)."),
                "young_members": gettext("Le nombre de jeunes ne peut pas dépasser le nombre de membres (%(members)s)."),
            }
            for key, message in too_many.items():
                if data.get(key) is not None and data[key] > members:
                    self.add_error(key, message % {"members": members})
        return data


class CorrectionForm(SheetForm):
    """La fiche corrigée par la coordination : le changement compte tout de suite."""

    note = forms.CharField(
        label=gettext_lazy("Ce qui est corrigé (facultatif)"), max_length=300, required=False,
        widget=forms.Textarea(attrs={"rows": 2}), help_text=gettext_lazy("Par exemple : « Nombre de membres mal recopié. »"),
    )


SCORE = {"min_value": 0, "max_value": 100, "widget": forms.NumberInput(attrs={"inputmode": "numeric"})}


class AssessmentForm(forms.Form):
    """Une évaluation du profil de maturité : dix domaines notés de 0 à 100."""

    assessed_on = forms.DateField(label=gettext_lazy("Date de l'évaluation"), widget=DATE)
    source = forms.CharField(label=gettext_lazy("Source"), max_length=160, initial="Évaluation de suivi",
                             help_text=gettext_lazy("Par exemple : Évaluation de suivi, ou Mission conjointe des agences."))
    index = forms.DecimalField(label=gettext_lazy("Indice global (IMPC), sur 100 (facultatif)"), max_digits=4, decimal_places=1,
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

    constraints = forms.CharField(label=gettext_lazy("Contraintes déclarées"), required=False, help_text=gettext_lazy("Une contrainte par ligne."),
                                  widget=forms.Textarea(attrs={"rows": 4}))
    findings = forms.CharField(label=gettext_lazy("Éléments diagnostiques complémentaires"), required=False,
                               help_text=gettext_lazy("Un élément par ligne."), widget=forms.Textarea(attrs={"rows": 4}))
    training_needs = forms.CharField(label=gettext_lazy("Besoins de formation déclarés"), required=False,
                                     widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, known_domains=(), **kwargs):
        super().__init__(*args, **kwargs)
        domains = [NOT_GIVEN, *maturity.DOMAINS, *((key, key) for key in known_domains
                                                   if key and key not in maturity.DOMAIN_LABELS)]
        for row in range(1, PRIORITY_ROWS + 1):
            self.fields[f"p{row}_domain"] = forms.ChoiceField(label=gettext("Priorité P%(row)s : domaine") % {"row": row}, choices=domains,
                                                              required=False)
            self.fields[f"p{row}_support"] = forms.CharField(label=gettext("Thématique d'appui"), required=False, max_length=400,
                                                             widget=forms.Textarea(attrs={"rows": 2}))
            self.fields[f"p{row}_modality"] = forms.CharField(label=gettext("Modalité recommandée"), required=False,
                                                              max_length=160)
            self.fields[f"p{row}_indicator"] = forms.CharField(label=gettext("Indicateur de suivi proposé"), required=False,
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
    title = forms.CharField(label=gettext_lazy("Titre"), min_length=3, max_length=120,
                            help_text=gettext_lazy("Par exemple : Procès-verbal de l'assemblée générale du 12 avril 2027."))
    category = forms.ChoiceField(label=gettext_lazy("Type de document"), choices=CooperativeDocument.CATEGORIES)
    document_date = forms.DateField(label=gettext_lazy("Date du document"), help_text=gettext_lazy("La date écrite sur le document."),
                                    widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    file = forms.FileField(label=gettext_lazy("Fichier"), help_text=gettext_lazy("PDF, photo (JPG, PNG), Word ou Excel ; 10&nbsp;Mo au plus."),
                           widget=forms.FileInput(attrs={"accept": documents.ACCEPT, "data-photo-max": "2000"}))

    def clean_document_date(self):
        value = self.cleaned_data["document_date"]
        if value > dates.today():
            raise forms.ValidationError(gettext("La date ne peut pas être dans le futur."))
        return value

    def clean_file(self):
        upload = self.cleaned_data["file"]
        try:
            documents.check_upload(upload)
        except documents.DocumentError as error:
            raise forms.ValidationError(str(error)) from error
        return upload

