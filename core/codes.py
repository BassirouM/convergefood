"""Codes à usage unique : premier accès et mot de passe oublié.

- Six chiffres tirés au hasard. La base ne garde qu'une empreinte, liée à la clé secrète de l'application.
- Un seul code vivant par compte : en donner un nouveau annule l'ancien. Un code ne sert qu'une fois.
- Donné par un administrateur, de vive voix ou par téléphone : valable 7 jours.
  Envoyé par courriel à qui le demande : valable 1 heure.
- Cinq essais ratés annulent le code. Un appareil qui tape trop de codes faux attend une heure.
"""
from __future__ import annotations

import logging
import secrets
import smtplib
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db import transaction
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.translation import gettext

from core import audit, identifiers, throttle
from core.language import account_language
from core.models import AuditEntry, OneTimeCode

logger = logging.getLogger(__name__)

DIGITS = 6
GIVEN_VALIDITY = timedelta(days=7)
MAILED_VALIDITY = timedelta(hours=1)
MAX_FAILURES = 5  # essais ratés avant que le code ne soit annulé
DEVICE_LIMIT = 20  # codes faux tapés depuis un même appareil, par heure
MAIL_DEVICE_LIMIT = 10  # demandes de code par courriel depuis un même appareil, par heure
MAILS_PER_ACCOUNT = 3  # courriels de code pour un même compte, par heure
WINDOW_SECONDS = 3600
DEVICE_SCOPE, MAIL_DEVICE_SCOPE, MAIL_ACCOUNT_SCOPE = "code", "code-courriel", "code-courriel-compte"
SALT = "convergefood.code"


def _digest(user, code: str) -> str:
    return salted_hmac(SALT, f"{user.pk}:{code}", algorithm="sha256").hexdigest()


def spaced(code: str) -> str:
    """« 482 913 » : plus facile à lire au téléphone."""
    return f"{code[:3]} {code[3:]}"


def issue(user, *, by=None, validity: timedelta = GIVEN_VALIDITY) -> str:
    """Nouveau code pour ce compte ; l'ancien, s'il y en avait un, ne marche plus."""
    code = f"{secrets.randbelow(10 ** DIGITS):0{DIGITS}d}"
    now = timezone.now()
    OneTimeCode.objects.update_or_create(user=user, defaults={
        "digest": _digest(user, code), "created_at": now, "expires_at": now + validity, "created_by": by,
        "failures": 0,
    })
    return code


def find_account(username: str):
    """Compte actif de cet identifiant, sinon None : un numéro quelle que soit la façon de le taper, une adresse
    ou un nom sans tenir compte des majuscules."""
    return get_user_model().objects.filter(username__iexact=identifiers.normalize(username), is_active=True).first()


def check(user, code: str) -> bool:
    """Vrai si `code` est le code vivant de ce compte. Chaque essai raté compte ; le cinquième annule le code."""
    with transaction.atomic():
        row = OneTimeCode.objects.select_for_update().filter(user=user).first()
        if row is None:
            return False
        if row.expires_at <= timezone.now():
            row.delete()
            return False
        if constant_time_compare(row.digest, _digest(user, code)):
            return True
        row.failures += 1
        if row.failures >= MAX_FAILURES:
            row.delete()
        else:
            row.save(update_fields=["failures"])
        return False


def set_password(user, password: str) -> None:
    """Enregistre le mot de passe choisi et efface le code : il a servi. Le journal des accès le garde."""
    with transaction.atomic():
        user.set_password(password)
        user.save(update_fields=["password"])
        OneTimeCode.objects.filter(user=user).delete()
        audit.record(AuditEntry.CODE_USED, actor=user, target=user)


def _mail_body(user, code: str) -> str:
    page = f"{settings.SITE_URL}{reverse('core:use_code')}"
    return gettext(
        "Bonjour,\n\n"
        "Voici votre code ConvergeFood\u00a0: %(code)s\n"
        "Votre identifiant\u00a0: %(username)s\n\n"
        "Ce code sert une seule fois, pendant une heure, pour choisir un nouveau mot de passe.\n"
        "Ouvrez %(page)s, tapez votre identifiant, ce code, puis votre nouveau mot de passe.\n\n"
        "Vous n'avez rien demandé\u00a0? Ne faites rien\u00a0: votre mot de passe reste le même.\n\n"
        "Suivi des plans d'engagement ConvergeFood\n"
    ) % {"code": spaced(code), "username": user.get_username(), "page": page}


def request_by_mail(username: str) -> None:
    """« Recevoir un code par courriel ». Le code part seulement vers l'adresse du compte, au plus trois fois par heure.
    Rien n'est dit à celui qui demande : la page répond la même chose, que le compte existe ou non."""
    account = find_account(username)
    if account is None or not account.email:
        return
    if throttle.count(MAIL_ACCOUNT_SCOPE, str(account.pk)) >= MAILS_PER_ACCOUNT:
        return
    throttle.hit(MAIL_ACCOUNT_SCOPE, str(account.pk), WINDOW_SECONDS)
    code = issue(account, validity=MAILED_VALIDITY)
    try:
        with translation.override(account_language(account) or "fr"):  # la langue du compte, pas celle de la page
            subject, body = gettext("Votre code pour ConvergeFood"), _mail_body(account, code)
        send_mail(subject, body, None, [account.email])
    except (smtplib.SMTPException, OSError):
        # Serveur de courriel injoignable ou qui refuse : le journal le garde, le code envoyé nulle part est retiré.
        logger.exception("Courriel du code non envoyé (compte %s)", account.pk)
        OneTimeCode.objects.filter(user=account).delete()
    else:
        audit.record(AuditEntry.CODE_MAILED, target=account)
