"""Alertes calculées à la volée, jamais stockées.

Chaque module actif fournit les siennes par le point d'extension « alerts » (plans, stocks, prix…) :
un nouveau module ajoute ses alertes sans toucher à ce fichier. La portée suit `perms.alert_cooperatives`.
"""
from __future__ import annotations

from datetime import date

from core.modules import HIGH, INFO, LEVELS, MEDIUM, Alert, alert_types, run_hooks

LEVEL_ORDER = (HIGH, MEDIUM, INFO)
__all__ = ["Alert", "LEVELS", "LEVEL_ORDER", "alert_count", "compute_alerts", "group_by_level"]


def _order(alert: Alert, kinds: list[str]) -> tuple:
    level = LEVEL_ORDER.index(alert.level) if alert.level in LEVEL_ORDER else len(LEVEL_ORDER)
    kind = kinds.index(alert.type) if alert.type in kinds else len(kinds)
    return (level, kind, alert.sort_key, alert.title)


def compute_alerts(user, at: date | None = None) -> list[Alert]:
    """Toutes les alertes du compte, de la plus urgente à la moins urgente."""
    if user is None or not user.is_authenticated:
        return []
    found = [alert for alerts in run_hooks("alerts", user, at) for alert in (alerts or [])]
    kinds = list(alert_types())
    return sorted(found, key=lambda alert: _order(alert, kinds))


def alert_count(user) -> int:
    return len(compute_alerts(user))


def group_by_level(alerts: list[Alert]) -> list[dict]:
    return [{"level": level, "label": LEVELS[level], "alerts": [alert for alert in alerts if alert.level == level]}
            for level in LEVEL_ORDER if any(alert.level == level for alert in alerts)]
