"""Listes de référence (code → libellé), dans l'ordre d'affichage. Les libellés suivent la langue de la page."""
from django.utils.translation import gettext_lazy

from core.programme import PROJECT_REGIONS  # les régions du programme et leur sous-bureau

DOMAINS = {
    "pratiques": gettext_lazy("Pratiques"),
    "gouvernance": gettext_lazy("Gouvernance"),
    "volumes_qualite": gettext_lazy("Volumes et qualité"),
    "femmes_jeunes": gettext_lazy("Femmes et jeunes"),
    "nutrition": gettext_lazy("Nutrition"),
}

# États saisis dans Kobo (formulaire de suivi).
STATES = {
    "pas_commence": gettext_lazy("Pas commencé"),
    "en_cours": gettext_lazy("En cours"),
    "realise": gettext_lazy("Réalisé"),
    "abandonne": gettext_lazy("Abandonné"),
}

# Catégorie affichée : une seule par engagement, dans l'ordre de priorité du calcul.
CATEGORIES = {
    "realise": gettext_lazy("Réalisé"),
    "abandonne": gettext_lazy("Abandonné"),
    "en_retard": gettext_lazy("En retard"),
    "en_cours": gettext_lazy("En cours"),
    "pas_commence": gettext_lazy("Pas commencé"),
}
CATEGORY_PLURALS = {
    "realise": gettext_lazy("Réalisés"),
    "abandonne": gettext_lazy("Abandonnés"),
    "en_retard": gettext_lazy("En retard"),
    "en_cours": gettext_lazy("En cours"),
    "pas_commence": gettext_lazy("Pas commencés"),
}
# Ordre des groupes sur la page d'un plan : ce qui demande une action d'abord.
GROUP_ORDER = ["en_retard", "en_cours", "pas_commence", "realise", "abandonne"]

SECTORS = {
    "riz": gettext_lazy("riz"),
    "mais": gettext_lazy("maïs"),
    "sorgho": gettext_lazy("sorgho"),
    "niebe": gettext_lazy("niébé"),
    "oignon": gettext_lazy("oignon"),
    "manioc": gettext_lazy("manioc"),
    "lait": gettext_lazy("lait"),
    "oeufs": gettext_lazy("œufs"),
}

REGIONS = list(PROJECT_REGIONS)

NEAR_DUE_DAYS = 14
NO_VISIT_DAYS = 30
LOW_PROGRESS_PCT = 25


def choices(mapping: dict[str, str]) -> list[tuple[str, str]]:
    return list(mapping.items())


# Statut de validation d'une visite, le même que dans Kobo (champ _validation_status).
APPROVED, ON_HOLD, REFUSED = "approved", "on_hold", "not_approved"
VALIDATION_STATES = {"": gettext_lazy("À valider"), APPROVED: gettext_lazy("Validé"), ON_HOLD: gettext_lazy("En attente"),
                     REFUSED: gettext_lazy("Refusé")}
