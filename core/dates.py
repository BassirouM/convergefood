"""Date du jour de l'application : seule source de « aujourd'hui » et « maintenant ».

En démonstration, settings.DEMO_TODAY fixe la date (lundi 19 avril 2027) ;
l'heure reste l'heure réelle à Douala. Ne jamais appeler date.today() ailleurs.
"""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone

DOUALA = ZoneInfo("Africa/Douala")


def today() -> date:
    """Date du jour (J) : la date simulée si elle est réglée, sinon la date à Douala."""
    simulated = getattr(settings, "DEMO_TODAY", None)
    if simulated:
        return simulated
    return timezone.now().astimezone(DOUALA).date()


def now() -> datetime:
    """Horodatage affiché : date simulée avec l'heure réelle, fuseau de Douala."""
    real = timezone.now().astimezone(DOUALA)
    simulated = getattr(settings, "DEMO_TODAY", None)
    if simulated:
        return real.replace(year=simulated.year, month=simulated.month, day=simulated.day)
    return real


def at_time(day: date, hour: int, minute: int = 0) -> datetime:
    """Moment précis à Douala (ex. le courriel du lundi à 7 h 00)."""
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=DOUALA)


def month_end(year: int, month: int) -> date:
    """Dernier jour du mois."""
    if month == 12:
        return date(year, 12, 31)
    return date.fromordinal(date(year, month + 1, 1).toordinal() - 1)


def monday_of(day: date) -> date:
    """Lundi de la semaine qui contient ce jour."""
    return date.fromordinal(day.toordinal() - day.weekday())
