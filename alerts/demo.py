"""Contrôles des alertes de la démonstration (`attendus_demo.json`)."""
from __future__ import annotations

from collections import Counter

from django.contrib.auth import get_user_model

KEYS = {"engagement_en_retard": "engagement_en_retard", "echeance_dans_14_jours": "echeance_proche",
        "cooperative_sans_visite_30_jours": "sans_visite", "stock_bas": "stock_bas",
        "variation_prix_plus_15_pct": "variation_prix"}


def _counts(username: str, wanted: dict, total_key: str) -> dict:
    from alerts.services import compute_alerts

    account = get_user_model().objects.filter(username=username).first()
    alerts = compute_alerts(account) if account else []
    found = Counter(alert.type for alert in alerts)
    counts = {key: found.get(KEYS[key], 0) for key in wanted if key in KEYS}
    counts[total_key] = len(alerts)
    return counts


def checks(expected: dict) -> list:
    from core.demo import Check

    team, espoir = expected["alertes"], expected["alertes_compte_espoir"]
    return [
        Check("Alertes du sous-bureau", team, _counts("suivi.maroua", team, "total_vue_suivi")),
        Check("Alertes du compte de la coopérative Espoir", espoir, _counts("coop.esp", espoir, "total")),
    ]
