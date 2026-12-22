"""Courriel du lundi : engagements en retard et coopératives sans visite, envoyés au sous-bureau à 7 h 00.

Les chiffres viennent des mêmes calculs que le tableau de bord (`plans.services.dashboard_data`).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from email.headerregistry import Address
from email.utils import format_datetime

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.core.mail import EmailMultiAlternatives, get_connection
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext, ngettext

from core import dates
from core.accounts import display_name
from core.dates import DOUALA
from core.programme import region_name
from plans.display import short_date
from plans.models import Cooperative
from plans.services import dashboard_data

SEND_TIME = time(7, 0)  # chaque lundi à 7 h 00 (heure de Douala)
RECIPIENT_ROLE = "suivi"
AGENCY_ROLES = ("lecteur", "agence")  # comptes d'agence : reçoivent le courriel s'ils sont rattachés à une agence


@dataclass(frozen=True)
class Digest:
    subject: str
    text: str
    html: str
    recipients: list[str]
    sent_at: datetime
    late_count: int
    late_coops: int


def subject_for(late: int, coops: int) -> str:
    """« Engagements en retard : 6 dans 5 coopératives », au singulier si besoin, ou aucun retard."""
    if late == 0:
        return gettext("Aucun engagement en retard cette semaine")
    if late == 1:
        return gettext("1 engagement en retard dans 1 coopérative")
    return ngettext("Engagements en retard : %(late)s dans %(coops)s coopérative",
                    "Engagements en retard : %(late)s dans %(coops)s coopératives", coops) % {"late": late, "coops": coops}


def sending_time(at: date | datetime | None = None) -> datetime:
    """Moment de l'envoi : une date donnée part à 7 h 00 (Douala) ; sans date, c'est maintenant."""
    if at is None:
        return dates.now()
    if isinstance(at, datetime):
        return at if at.tzinfo else at.replace(tzinfo=DOUALA)
    return datetime.combine(at, SEND_TIME, tzinfo=DOUALA)


def _report_day(sent_at: datetime) -> date:
    return sent_at.astimezone(DOUALA).date()


def weekly_subject(at: date | datetime | None = None) -> str:
    data = dashboard_data(Cooperative.objects.all(), at=_report_day(sending_time(at)))
    return subject_for(len(data.late_rows), data.late_coops)


def recipients() -> list[str]:
    """Sous-bureau, agences du projet (UNEP, ONUDI, UNCDF, FAO) et MINADER : comptes actifs avec une adresse,
    sous la forme « "Nom" <adresse> »."""
    agencies = Q(profile__role__in=AGENCY_ROLES) & ~Q(profile__organization="")
    users = (get_user_model().objects.filter(is_active=True).filter(Q(profile__role=RECIPIENT_ROLE) | agencies)
             .exclude(email="").select_related("profile").order_by("username"))
    return [str(Address(display_name=display_name(user), addr_spec=user.email)) for user in users]


def english_recipients() -> set[str]:
    """Les destinataires dont le compte est réglé en anglais : ils reçoivent le courriel en anglais."""
    from core.language import account_language

    users = get_user_model().objects.filter(is_active=True).exclude(email="").select_related("profile")
    return {str(Address(display_name=display_name(user), addr_spec=user.email)) for user in users
            if account_language(user) == "en"}


def build_weekly_digest(at: date | datetime | None = None, language: str = "fr") -> Digest:
    """Le courriel dans une langue (le français par défaut) ; `english` y ajoute la version anglaise."""
    with translation.override(language):
        return _build(at, language)


def _build(at, language: str) -> Digest:
    sent_at = sending_time(at)
    day = _report_day(sent_at)
    coops = Cooperative.objects.all()
    data = dashboard_data(coops, at=day)
    subject = subject_for(len(data.late_rows), data.late_coops)
    regions = sorted({coop.region for coop in coops if coop.region})
    context = {
        "subject": subject,
        "region": ", ".join(region_name(region) for region in regions) or gettext("Toutes les régions"),
        "week_start": day - timedelta(days=day.weekday()),
        "late_rows": data.late_rows,
        "late_count": len(data.late_rows),
        "no_visit": [
            {"name": row.cooperative.name, "commune": row.cooperative.commune,
             "last_visit": short_date(row.last_visit) if row.last_visit else ""}
            for row in data.no_visit_rows
        ],
        "dashboard_url": settings.SITE_URL + reverse("plans:dashboard"),
    }
    return Digest(
        subject=subject,
        text=render_to_string("digest/courriel.txt", context),
        html=render_to_string("digest/courriel.html", context),
        recipients=recipients(),
        sent_at=sent_at,
        late_count=len(data.late_rows),
        late_coops=data.late_coops,
    )


def send_digest(digest: Digest, english: Digest | None = None) -> int:
    """Un message par destinataire, dans la langue de son compte ; en démonstration, chacun devient un fichier
    (digest.mail). Sans version anglaise donnée, elle est préparée s'il le faut."""
    if not digest.recipients:
        return 0
    readers = english_recipients()
    if english is None and readers & set(digest.recipients):
        english = build_weekly_digest(digest.sent_at, language="en")
    headers = {"Date": format_datetime(digest.sent_at)}
    messages = []
    for recipient in digest.recipients:
        version = english if english is not None and recipient in readers else digest
        message = EmailMultiAlternatives(version.subject, version.text, settings.DEFAULT_FROM_EMAIL, [recipient],
                                         headers=headers)
        message.attach_alternative(version.html, "text/html")
        messages.append(message)
    return get_connection().send_messages(messages) or 0


def send_weekly_digest(at: date | datetime | None = None) -> int:
    return send_digest(build_weekly_digest(at))
