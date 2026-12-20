"""Registre des coopératives : la fiche de chaque coopérative et le circuit de ses mises à jour.

L'administrateur de la coopérative (point focal) propose ; le PAM confirme. Les agents du partenaire et les membres
de la coopérative la lisent seulement.
"""
from __future__ import annotations

import secrets
from pathlib import PurePosixPath

from django.conf import settings
from django.db import models
from django.utils.text import slugify

from core import dates


class CooperativeSheet(models.Model):
    """Ce que l'administrateur tient à jour, en plus des membres et des femmes (gardés dans `Cooperative`)."""

    cooperative = models.OneToOneField(
        "plans.Cooperative", verbose_name="coopérative", on_delete=models.CASCADE, related_name="sheet"
    )
    # Vide tant que la coopérative ne l'a pas donné : « non renseigné », pas 0 (l'import ne le fournit pas).
    young_members = models.PositiveIntegerField("dont jeunes (moins de 35 ans)", null=True, blank=True)
    area_ha = models.DecimalField("superficie cultivée (ha)", max_digits=8, decimal_places=1, null=True, blank=True)
    storage_t = models.DecimalField("capacité de stockage (t)", max_digits=8, decimal_places=1, null=True, blank=True)
    registration = models.CharField("numéro d'enregistrement", max_length=40, blank=True)
    last_assembly = models.DateField("dernière assemblée générale", null=True, blank=True)
    confirmed_at = models.DateTimeField("confirmée le", null=True, blank=True)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="confirmée par", on_delete=models.SET_NULL, null=True, blank=True,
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
        "plans.Cooperative", verbose_name="coopérative", on_delete=models.CASCADE, related_name="sheet_updates"
    )
    changes = models.JSONField("changements", default=dict)  # {"members": [ancienne valeur, nouvelle valeur], ...}
    note = models.CharField("mot de la coopérative", max_length=300, blank=True)
    status = models.CharField("état", max_length=12, choices=STATUSES, default=PENDING)
    proposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="proposée par", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+",
    )
    proposed_at = models.DateTimeField("proposée le")
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="décidée par", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+",
    )
    decided_at = models.DateTimeField("décidée le", null=True, blank=True)
    remark = models.CharField("remarque de la coordination", max_length=300, blank=True)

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
        (STATUTES, "Statuts"),
        (RULES, "Règlement intérieur"),
        (ASSEMBLY, "Procès-verbal"),
        (REPORT, "Rapport"),
        (CONTRACT, "Contrat ou convention"),
        (OTHER, "Autre document"),
    ]

    cooperative = models.ForeignKey(
        "plans.Cooperative", verbose_name="coopérative", on_delete=models.CASCADE, related_name="documents"
    )
    title = models.CharField("titre", max_length=120)
    category = models.CharField("type de document", max_length=10, choices=CATEGORIES)
    document_date = models.DateField("date du document")
    file = models.FileField("fichier", upload_to=document_path, max_length=200)
    size = models.PositiveIntegerField("taille (octets)", default=0)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="déposé par", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+",
    )
    uploaded_at = models.DateTimeField("déposé le", default=dates.now)

    class Meta:
        verbose_name = "document de coopérative"
        verbose_name_plural = "documents de coopérative"
        ordering = ["-document_date", "-id"]

    def __str__(self) -> str:
        return f"{self.cooperative.code} : {self.title}"

    @property
    def extension(self) -> str:
        return PurePosixPath(self.file.name).suffix.lower().lstrip(".")

