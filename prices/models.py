"""Prix des marchés : produits suivis et relevés hebdomadaires.

Un prix = un produit, un marché, une semaine (date du lundi). Les prix viennent du formulaire Kobo
« Relevé de prix » : une soumission couvre un marché et une semaine, avec un prix par produit ;
chaque prix garde le `_id` Kobo de la soumission qui l'a donné.
"""
from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy

from core.text_db import Plain
from plans.models import Market

# Produits de chaque filière : une coopérative voit les prix et les alertes de ces produits.
SECTOR_PRODUCTS = {
    "riz": ("riz_paddy", "riz_blanc"), "mais": ("mais",), "sorgho": ("sorgho",), "niebe": ("niebe",),
    "oignon": ("oignon",), "lait": ("lait",), "oeufs": ("oeufs",),
}


class PriceProduct(models.Model):
    code = models.CharField(gettext_lazy("code"), max_length=30, unique=True)
    label = models.CharField(gettext_lazy("libellé"), max_length=80)
    unit = models.CharField(gettext_lazy("unité"), max_length=30)  # « FCFA/kg »
    position = models.PositiveSmallIntegerField("ordre d'affichage", default=0)

    class Meta:
        ordering = ["position", Plain("label"), "label"]
        verbose_name = "produit suivi"
        verbose_name_plural = "produits suivis"

    def __str__(self) -> str:
        return self.label


class PriceRecord(models.Model):
    week = models.DateField("semaine (lundi)")
    market = models.ForeignKey(Market, verbose_name=gettext_lazy("marché"), on_delete=models.PROTECT, related_name="price_records")
    product = models.ForeignKey(PriceProduct, verbose_name=gettext_lazy("produit"), on_delete=models.PROTECT, related_name="records")
    price = models.PositiveIntegerField("prix (FCFA)")
    source = models.CharField(gettext_lazy("source"), max_length=120, blank=True)
    kobo_id = models.BigIntegerField(gettext_lazy("soumission Kobo"), null=True, blank=True)
    submitted_by = models.CharField(gettext_lazy("saisi par (compte Kobo)"), max_length=60, blank=True)
    entered_at = models.DateTimeField(gettext_lazy("reçu le"), null=True, blank=True)

    class Meta:
        ordering = ["week", "market__position", "product__position"]
        verbose_name = "prix relevé"
        verbose_name_plural = "prix relevés"
        constraints = [models.UniqueConstraint(fields=["week", "market", "product"], name="unique_price_per_week")]
        indexes = [models.Index(fields=["product", "market", "week"])]

    def __str__(self) -> str:
        return f"{self.product} à {self.market}, semaine du {self.week:%Y-%m-%d} : {self.price}"
