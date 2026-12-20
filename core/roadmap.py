"""Feuille de route : les modules prévus. Même recette pour chacun (un formulaire Kobo, un traitement, des pages,
des alertes). Un module quitte cette liste de lui-même le jour où il est installé avec la même clé."""
from core.modules import PLANNED, ModuleSpec

PLANNED_MODULES: tuple[ModuleSpec, ...] = (
    ModuleSpec("ventes", "Ventes groupées et contrats d'achat",
               "Offres groupées, contrats avec les acheteurs, livraisons et paiements, dont les achats pour les cantines scolaires.",
               "partager", status=PLANNED, audience="Coopératives, acheteurs, coordination"),
    ModuleSpec("intrants", "Intrants et équipements",
               "Semences, engrais, bâches et sacs distribués ; suivi de leur utilisation.",
               "entree-stock", status=PLANNED, audience="MINADER, partenaires"),
    ModuleSpec("formations", "Formations",
               "Sessions, participants (dont femmes et jeunes), sujets, attestations.",
               "utilisateur", status=PLANNED, audience="Partenaires, coordination"),
    ModuleSpec("finances", "Finances de la coopérative",
               "Caisse, cotisations, épargne et crédit ; état simple pour l'assemblée générale.",
               "excel", status=PLANNED, audience="Coopératives, bailleurs"),
    ModuleSpec("recoltes", "Récoltes et pertes après récolte",
               "Volumes récoltés, séchage, pertes au stockage.",
               "stock", status=PLANNED, audience="MINADER, coordination"),
    ModuleSpec("carte", "Carte des coopératives et des magasins",
               "Localisation des coopératives, des magasins et des marchés.",
               "lieu", status=PLANNED, audience="Tous les profils"),
)
