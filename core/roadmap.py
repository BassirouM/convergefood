"""Feuille de route : les modules prévus. Même recette pour chacun (un formulaire Kobo, un traitement, des pages,
des alertes). Un module quitte cette liste de lui-même le jour où il est installé avec la même clé."""
from django.utils.translation import gettext_lazy as _

from core.modules import PLANNED, ModuleSpec

PLANNED_MODULES: tuple[ModuleSpec, ...] = (
    ModuleSpec("ventes", _("Ventes groupées et contrats d'achat"),
               _("Offres groupées, contrats avec les acheteurs, livraisons et paiements, dont les achats pour les cantines scolaires."),
               "partager", status=PLANNED, audience=_("Coopératives, acheteurs, coordination")),
    ModuleSpec("intrants", _("Intrants et équipements"),
               _("Semences, engrais, bâches et sacs distribués ; suivi de leur utilisation."),
               "entree-stock", status=PLANNED, audience=_("MINADER, partenaires")),
    ModuleSpec("formations", _("Formations"),
               _("Sessions, participants (dont femmes et jeunes), sujets, attestations."),
               "utilisateur", status=PLANNED, audience=_("Partenaires, coordination")),
    ModuleSpec("finances", _("Finances de la coopérative"),
               _("Caisse, cotisations, épargne et crédit ; état simple pour l'assemblée générale."),
               "excel", status=PLANNED, audience=_("Coopératives, bailleurs")),
    ModuleSpec("recoltes", _("Récoltes et pertes après récolte"),
               _("Volumes récoltés, séchage, pertes au stockage."),
               "stock", status=PLANNED, audience=_("MINADER, coordination")),
    ModuleSpec("carte", _("Carte des coopératives et des magasins"),
               _("Localisation des coopératives, des magasins et des marchés."),
               "lieu", status=PLANNED, audience=_("Tous les profils")),
)
