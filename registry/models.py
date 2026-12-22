"""Registre des coopératives : la fiche de chaque coopérative et le circuit de ses mises à jour, son profil de
maturité et ce que le diagnostic a relevé.

L'administrateur de la coopérative (point focal) propose les changements de sa fiche ; la coordination confirme, et
corrige elle-même une erreur. Le profil de maturité et le diagnostic sont tenus par la coordination. Les agents du
partenaire, les agences, le MINADER et les membres de la coopérative les lisent seulement.
"""
from __future__ import annotations

import secrets
from pathlib import PurePosixPath

from django.conf import settings
from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy

from core import dates


ORGANIZATION_TYPES = [("cooperative", gettext_lazy("Coopérative")),
                      ("gic", gettext_lazy("GIC (groupe d'initiative commune)")),
                      ("pme", gettext_lazy("PME")), ("association", gettext_lazy("Association")),
                      ("autre", gettext_lazy("Autre"))]
PRODUCTION_PLANS = [("document", gettext_lazy("Oui, document disponible")),
                    ("oui", gettext_lazy("Oui, sans document écrit")),
                    ("non", gettext_lazy("Non"))]


class CooperativeSheet(models.Model):
    """Ce que l'administrateur tient à jour, en plus de ce que garde `Cooperative` (région, département, commune,
    filière, membres et femmes)."""

    cooperative = models.OneToOneField(
        "plans.Cooperative", verbose_name=gettext_lazy("coopérative"), on_delete=models.CASCADE, related_name="sheet"
    )
    # Vide tant que la coopérative ne l'a pas donné : « non renseigné », pas 0 (l'import ne le fournit pas).
    young_members = models.PositiveIntegerField(gettext_lazy("dont jeunes (moins de 35 ans)"), null=True, blank=True)
    area_ha = models.DecimalField(gettext_lazy("superficie cultivée (ha)"), max_digits=8, decimal_places=1, null=True, blank=True)
    storage_t = models.DecimalField(gettext_lazy("capacité de stockage (t)"), max_digits=8, decimal_places=1, null=True, blank=True)
    registration = models.CharField(gettext_lazy("numéro d'enregistrement"), max_length=40, blank=True)
    last_assembly = models.DateField(gettext_lazy("dernière assemblée générale"), null=True, blank=True)
    locality = models.CharField(gettext_lazy("localité ou village"), max_length=80, blank=True)
    organization_type = models.CharField("type d'organisation", max_length=12, choices=ORGANIZATION_TYPES, blank=True)
    bank_account = models.BooleanField(gettext_lazy("compte bancaire"), null=True, blank=True)
    production_plan = models.CharField(gettext_lazy("plan de production"), max_length=10, choices=PRODUCTION_PLANS, blank=True)
    basic_processing = models.BooleanField(gettext_lazy("transformation de base"), null=True, blank=True)
    confirmed_at = models.DateTimeField(gettext_lazy("confirmée le"), null=True, blank=True)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("confirmée par"), on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = "fiche de coopérative"
        verbose_name_plural = "fiches des coopératives"

    def __str__(self) -> str:
        return f"Fiche de {self.cooperative}"


class SheetUpdate(models.Model):
    PENDING, CONFIRMED, RETURNED = "a_confirmer", "confirmee", "renvoyee"
    STATUSES = [(PENDING, "à confirmer par la coordination"), (CONFIRMED, "confirmée"), (RETURNED, "renvoyée à la coopérative")]

    cooperative = models.ForeignKey(
        "plans.Cooperative", verbose_name=gettext_lazy("coopérative"), on_delete=models.CASCADE, related_name="sheet_updates"
    )
    changes = models.JSONField(gettext_lazy("changements"), default=dict)  # {"members": [ancienne valeur, nouvelle valeur], ...}
    note = models.CharField(gettext_lazy("mot de la coopérative"), max_length=300, blank=True)
    status = models.CharField(gettext_lazy("état"), max_length=12, choices=STATUSES, default=PENDING)
    proposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("proposée par"), on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+",
    )
    proposed_at = models.DateTimeField(gettext_lazy("proposée le"))
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("décidée par"), on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+",
    )
    decided_at = models.DateTimeField(gettext_lazy("décidée le"), null=True, blank=True)
    remark = models.CharField(gettext_lazy("remarque de la coordination"), max_length=300, blank=True)

    class Meta:
        ordering = ["-proposed_at", "-id"]
        verbose_name = "mise à jour de fiche"
        verbose_name_plural = "mises à jour des fiches"
        constraints = [
            # Une seule mise à jour attend le PAM à la fois : il confirme ce que la coopérative voit.
            models.UniqueConstraint(
                fields=["cooperative"], condition=models.Q(status="a_confirmer"),
                name="une_mise_a_jour_en_attente_par_cooperative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.cooperative} : {self.get_status_display()}"


def document_path(instance: "CooperativeDocument", filename: str) -> str:
    """documents/<CODE>/<date>-<titre>-<jeton>.<ext> : un nom lisible au téléchargement, impossible à deviner."""
    extension = PurePosixPath(filename).suffix.lower().lstrip(".")
    stem = slugify(instance.title)[:50].strip("-") or "document"
    day = instance.document_date.isoformat() if instance.document_date else "sans-date"
    return f"documents/{instance.cooperative.code}/{day}-{stem}-{secrets.token_hex(4)}.{extension}"


class CooperativeDocument(models.Model):
    """Un document de la coopérative (statuts, procès-verbal, rapport…), déposé par son administrateur
    ou le super administrateur, consultable par ses membres, le PAM et l'agent de son partenaire."""

    STATUTES, RULES, ASSEMBLY, REPORT, CONTRACT, OTHER = "statuts", "reglement", "pv", "rapport", "contrat", "autre"
    CATEGORIES = [
        (STATUTES, gettext_lazy("Statuts")),
        (RULES, gettext_lazy("Règlement intérieur")),
        (ASSEMBLY, gettext_lazy("Procès-verbal")),
        (REPORT, gettext_lazy("Rapport")),
        (CONTRACT, gettext_lazy("Contrat ou convention")),
        (OTHER, gettext_lazy("Autre document")),
    ]

    cooperative = models.ForeignKey(
        "plans.Cooperative", verbose_name=gettext_lazy("coopérative"), on_delete=models.CASCADE, related_name="documents"
    )
    title = models.CharField(gettext_lazy("titre"), max_length=120)
    category = models.CharField(gettext_lazy("type de document"), max_length=10, choices=CATEGORIES)
    document_date = models.DateField(gettext_lazy("date du document"))
    file = models.FileField(gettext_lazy("fichier"), upload_to=document_path, max_length=200)
    size = models.PositiveIntegerField("taille (octets)", default=0)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("déposé par"), on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+",
    )
    uploaded_at = models.DateTimeField(gettext_lazy("déposé le"), default=dates.now)

    class Meta:
        verbose_name = "document de coopérative"
        verbose_name_plural = "documents de coopérative"
        ordering = ["-document_date", "-id"]

    def __str__(self) -> str:
        return f"{self.cooperative.code} : {self.title}"

    @property
    def extension(self) -> str:
        return PurePosixPath(self.file.name).suffix.lower().lstrip(".")



class MaturityAssessment(models.Model):
    """Le profil de maturité de la coopérative à une date : d'abord la situation de référence (le diagnostic), puis
    chaque évaluation de suivi. La référence reste : on voit toujours d'où la coopérative est partie."""

    cooperative = models.ForeignKey(
        "plans.Cooperative", verbose_name=gettext_lazy("coopérative"), on_delete=models.CASCADE, related_name="maturity"
    )
    assessed_on = models.DateField(gettext_lazy("date de l'évaluation"))
    source = models.CharField(gettext_lazy("source"), max_length=160)
    is_reference = models.BooleanField(gettext_lazy("situation de référence"), default=False)
    index = models.DecimalField(gettext_lazy("indice global (IMPC), sur 100"), max_digits=4, decimal_places=1, null=True, blank=True)
    scores = models.JSONField(gettext_lazy("scores par domaine (%)"), default=dict)  # {"gouvernance": 93, ...} : voir registry/maturity.py
    rank = models.PositiveIntegerField(gettext_lazy("rang"), null=True, blank=True)
    ranked_among = models.PositiveIntegerField(gettext_lazy("organisations classées"), null=True, blank=True)
    regional_rank = models.PositiveIntegerField(gettext_lazy("rang dans la région"), null=True, blank=True)
    cluster = models.CharField(gettext_lazy("profil type"), max_length=120, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("enregistrée par"), on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+",
    )
    recorded_at = models.DateTimeField(gettext_lazy("enregistrée le"), default=dates.now)

    class Meta:
        verbose_name = "évaluation de la maturité"
        verbose_name_plural = "évaluations de la maturité"
        ordering = ["assessed_on", "id"]
        constraints = [models.UniqueConstraint(fields=["cooperative"], condition=models.Q(is_reference=True),
                                               name="une_situation_de_reference_par_cooperative")]

    def __str__(self) -> str:
        return f"{self.cooperative} : {self.source}"


class Diagnostic(models.Model):
    """Ce que le diagnostic a relevé pour la coopérative : contraintes, éléments complémentaires, besoins et
    programmation proposée, besoins de formation. Affiché tel quel ; la coordination le corrige en cas d'erreur.
    La coopérative s'en sert pour élaborer son plan d'engagement : c'est elle qui choisit ses engagements."""

    cooperative = models.OneToOneField(
        "plans.Cooperative", verbose_name=gettext_lazy("coopérative"), on_delete=models.CASCADE, related_name="diagnostic"
    )
    source = models.CharField(gettext_lazy("source"), max_length=160)
    constraints = models.JSONField(gettext_lazy("contraintes déclarées"), default=list)
    findings = models.JSONField(gettext_lazy("éléments diagnostiques complémentaires"), default=list)
    # [{"rank": "P1", "domain": "production", "support": …, "modality": …, "indicator": …}, …]
    priorities = models.JSONField(gettext_lazy("besoins spécifiques et programmation proposée"), default=list)
    training_needs = models.TextField(gettext_lazy("besoins de formation déclarés"), blank=True)
    updated_at = models.DateTimeField(gettext_lazy("mis à jour le"), default=dates.now)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("mis à jour par"), on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = "diagnostic de la coopérative"
        verbose_name_plural = "diagnostics des coopératives"

    def __str__(self) -> str:
        return f"Diagnostic de {self.cooperative}"
