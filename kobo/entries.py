"""Saisies faites dans la plateforme : mouvement de stock, relevé de prix, séance SBCC.

Une saisie part d'abord dans Kobo, la base de référence du PAM, au format exact d'une soumission ;
la copie locale suit aussitôt, avec le traitement de la synchronisation (un seul circuit, aucun double).
Avec le vrai Kobo (KOBO_MODE=live), la copie locale arrive par la réception en direct ou la synchronisation suivante.
Le formulaire de la page vérifie tout avant l'envoi ; une soumission refusée par le traitement n'est pas gardée.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import requests
from django.db import transaction

from core import dates
from kobo.formats import KoboError
from kobo.http import explain
from kobo.models import KoboExchange, SentEntry
from kobo.registry import KoboForm, get_form
from kobo.simulation import build_payload, kobo_username, safe_name, submit_simulated
from kobo.sources import get_kobo
from kobo.sync import apply_one

logger = logging.getLogger("convergefood")

SENT = "sent"  # envoyée au vrai Kobo ; la copie locale suivra


@dataclass(frozen=True)
class Sent:
    """Saisie envoyée : ce que la plateforme en a fait, et son numéro unique (`_uuid`) pour la retrouver au retour."""

    result: str  # « created », « updated », « unchanged » ou « sent » (vrai Kobo : la copie locale suivra)
    uuid: str


class NotReceived(KoboError):
    """Kobo n'a pas reçu la saisie ; `reason` dit pourquoi, en mots simples."""

    def __init__(self, reason: str):
        super().__init__(f"Kobo n'a pas reçu la saisie. {reason}")
        self.reason = reason


def _send(kobo, spec: KoboForm, user, fields: dict, photo=None, uid: str | None = None) -> str:
    """Envoie la saisie au vrai Kobo, avec sa photo ; renvoie son numéro unique. La plateforme note d'abord qui la
    fait : Kobo, lui, notera le compte du jeton. Renvoyée sous le même numéro, elle n'est gardée qu'une fois."""
    author = kobo_username(user)
    values, attachments = dict(fields), []
    if photo is not None:
        name = safe_name(photo.name)
        attachments.append((name, photo.read(), getattr(photo, "content_type", "") or "image/jpeg"))
        values["photo"] = name
    payload = build_payload(spec, author, values, kobo_id=0, uid=uid)
    SentEntry.objects.update_or_create(uuid=payload["_uuid"], defaults={
        "form": spec.key, "author": author, "sent_at": dates.now(), "user": user if getattr(user, "pk", None) else None,
    })
    try:
        kobo.submit(spec, payload, attachments=attachments)
    except (KoboError, requests.RequestException, ValueError) as error:
        logger.warning("Saisie non reçue par Kobo (%s) : %s", spec.key, error)
        reason = explain(error, spec, writing=True)
        KoboExchange.record(KoboExchange.WRITE, spec.key, f"Saisie dans la plateforme : {spec.title}", 1, ok=False,
                            detail=reason, user=user)
        raise NotReceived(reason) from error
    return payload["_uuid"]


def send_entry(form_key: str, user, fields: dict, photo=None, uid: str | None = None) -> Sent:
    """Envoie la saisie dans Kobo et met la plateforme à jour. `uid` : numéro unique fixé d'avance, pour qu'une saisie
    envoyée deux fois (double appui, réseau coupé puis repris) ne soit gardée qu'une fois ; sinon un numéro neuf."""
    spec = get_form(form_key)
    kobo = get_kobo()
    if kobo.mode == "live":
        sent = Sent(SENT, _send(kobo, spec, user, fields, photo=photo, uid=uid))
    else:
        with transaction.atomic():
            row = submit_simulated(spec, user, fields, photo=photo, uid=uid)
            sent = Sent(apply_one(spec, row.payload), row.payload["_uuid"])
    KoboExchange.record(KoboExchange.WRITE, spec.key, f"Saisie dans la plateforme : {spec.title}", 1, user=user)
    return sent


def record_entry(form_key: str, user, fields: dict) -> str:
    """Envoie la saisie dans Kobo et met la plateforme à jour ; renvoie « created », « updated » ou « sent »."""
    return send_entry(form_key, user, fields).result
