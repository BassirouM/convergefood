"""Stocks des magasins : articles, seuils d'alerte et mouvements (entrées, sorties).

Les mouvements viennent du formulaire Kobo « Mouvement de stock » : chacun garde son `_id` Kobo.
Le solde n'est jamais stocké : il se recalcule à partir des mouvements.
"""
from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy

from core.text_db import Plain
from plans.models import Cooperative

IN, OUT = "entree", "sortie"
KINDS = {IN: gettext_lazy("Entrée"), OUT: gettext_lazy("Sortie")}
IN_REASONS = ("Apport des membres", "Achat", "Usinage du paddy", "Production", "Ajustement d'inventaire")
OUT_REASONS = ("Vente", "Livraison aux cantines scolaires (PAM)", "Envoi à l'usinage", "Perte",
               "Utilisation au magasin", "Consommation (élevage)", "Ajustement d'inventaire")
REASONS = {IN: IN_REASONS, OUT: OUT_REASONS}


class StockItem(models.Model):
    code = models.CharField(gettext_lazy("code"), max_length=30, unique=True)
    label = models.CharField(gettext_lazy("libellé"), max_length=80)
    unit = models.CharField(gettext_lazy("unité"), max_length=30)
    position = models.PositiveSmallIntegerField("ordre d'affichage", default=0)

    class Meta:
        ordering = ["position", Plain("label"), "label"]
        verbose_name = "article"
        verbose_name_plural = "articles"

    def __str__(self) -> str:
        return self.label


class StockThreshold(models.Model):
    cooperative = models.ForeignKey(Cooperative, verbose_name=gettext_lazy("coopérative"), on_delete=models.CASCADE,
                                    related_name="stock_thresholds")
    item = models.ForeignKey(StockItem, verbose_name=gettext_lazy("article"), on_delete=models.CASCADE, related_name="thresholds")
    threshold = models.DecimalField("seuil d'alerte", max_digits=12, decimal_places=2)

    class Meta:
        ordering = [Plain("cooperative__name"), "cooperative__name", "item__position"]
        constraints = [models.UniqueConstraint(fields=["cooperative", "item"], name="stock_threshold_unique")]
        verbose_name = "seuil d'alerte"
        verbose_name_plural = "seuils d'alerte"

    def __str__(self) -> str:
        return f"{self.cooperative} : {self.item} (seuil {self.threshold})"


class StockMovement(models.Model):
    kobo_id = models.BigIntegerField(gettext_lazy("_id Kobo"), unique=True)
    cooperative = models.ForeignKey(Cooperative, verbose_name=gettext_lazy("coopérative"), on_delete=models.CASCADE,
                                    related_name="stock_movements")
    item = models.ForeignKey(StockItem, verbose_name=gettext_lazy("article"), on_delete=models.PROTECT, related_name="movements")
    day = models.DateField(gettext_lazy("date"))
    kind = models.CharField(gettext_lazy("type"), max_length=10, choices=list(KINDS.items()))
    reason = models.CharField(gettext_lazy("motif"), max_length=60)
    quantity = models.DecimalField(gettext_lazy("quantité"), max_digits=12, decimal_places=2)
    document = models.CharField(gettext_lazy("pièce justificative"), max_length=120, blank=True)
    submitted_by = models.CharField(gettext_lazy("saisi par (compte Kobo)"), max_length=60, blank=True)
    entered_at = models.DateTimeField(gettext_lazy("saisi le"), null=True, blank=True)

    class Meta:
        # Le même jour, les entrées passent avant les sorties (« entree » < « sortie »).
        ordering = ["day", "kind", "kobo_id"]
        indexes = [models.Index(fields=["cooperative", "item", "day"])]
        verbose_name = "mouvement de stock"
        verbose_name_plural = "mouvements de stock"

    def __str__(self) -> str:
        return f"{self.get_kind_display()} {self.quantity} {self.item.unit} de {self.item} ({self.cooperative}, {self.day})"

    @property
    def signed(self):
        return self.quantity if self.kind == IN else -self.quantity

    @property
    def label(self) -> str:
        """Libellé de la fiche de stock : motif, puis pièce justificative."""
        return f"{self.reason} ({self.document})" if self.document else self.reason
