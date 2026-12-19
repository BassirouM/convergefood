"""Listes de référence (code → libellé), dans l'ordre d'affichage."""

DOMAINS = {
    "pratiques": "Pratiques",
    "gouvernance": "Gouvernance",
    "volumes_qualite": "Volumes et qualité",
    "femmes_jeunes": "Femmes et jeunes",
    "nutrition": "Nutrition",
}

# États saisis dans Kobo (formulaire de suivi).
STATES = {
    "pas_commence": "Pas commencé",
    "en_cours": "En cours",
    "realise": "Réalisé",
    "abandonne": "Abandonné",
}

# Catégorie affichée : une seule par engagement, dans l'ordre de priorité du calcul.
CATEGORIES = {
    "realise": "Réalisé",
    "abandonne": "Abandonné",
    "en_retard": "En retard",
    "en_cours": "En cours",
    "pas_commence": "Pas commencé",
}
CATEGORY_PLURALS = {
    "realise": "Réalisés",
    "abandonne": "Abandonnés",
    "en_retard": "En retard",
    "en_cours": "En cours",
    "pas_commence": "Pas commencés",
}
# Ordre des groupes sur la page d'un plan : ce qui demande une action d'abord.
GROUP_ORDER = ["en_retard", "en_cours", "pas_commence", "realise", "abandonne"]

SECTORS = {
    "riz": "riz",
    "mais": "maïs",
    "sorgho": "sorgho",
    "niebe": "niébé",
    "oignon": "oignon",
    "lait": "lait",
    "oeufs": "œufs",
}

# Régions où le projet ConvergeFood est mis en œuvre, et le sous-bureau du PAM qui suit chacune.
PROJECT_REGIONS = {"Extrême-Nord": "Maroua", "Adamaoua": "Ngaoundéré", "Est": "Bertoua"}
REGIONS = list(PROJECT_REGIONS)

NEAR_DUE_DAYS = 14
NO_VISIT_DAYS = 30
LOW_PROGRESS_PCT = 25


def choices(mapping: dict[str, str]) -> list[tuple[str, str]]:
    return list(mapping.items())


# Statut de validation d'une visite, le même que dans Kobo (champ _validation_status).
APPROVED, ON_HOLD, REFUSED = "approved", "on_hold", "not_approved"
VALIDATION_STATES = {"": "À valider", APPROVED: "Validé", ON_HOLD: "En attente", REFUSED: "Refusé"}
