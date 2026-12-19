"""Démonstration : aucun courriel ne part ; chacun devient un fichier .eml dans EMAIL_FILE_PATH.

Le nom du fichier vient de la date d'envoi et du destinataire (« 20270419-070000-suivi.maroua.eml ») :
renvoyer le même courriel remplace le fichier au lieu d'en créer un double.
"""
from __future__ import annotations

import re
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

from core import dates
from core.dates import DOUALA

UNSAFE = re.compile(r"[^a-z0-9.-]+")


def file_name(message) -> str:
    stamp = None
    header = message.extra_headers.get("Date")
    if header:
        try:
            stamp = parsedate_to_datetime(header)
        except (TypeError, ValueError):
            stamp = None
    stamp = (stamp or dates.now()).astimezone(DOUALA)
    recipients = message.recipients()
    address = parseaddr(recipients[0])[1] if recipients else ""
    slug = UNSAFE.sub("-", address.split("@", 1)[0].lower()).strip("-.") or "courriel"
    return f"{stamp:%Y%m%d-%H%M%S}-{slug}.eml"


class FileEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages) -> int:
        messages = list(email_messages or [])
        if not messages:
            return 0
        folder = Path(settings.EMAIL_FILE_PATH)
        folder.mkdir(parents=True, exist_ok=True)
        for message in messages:
            (folder / file_name(message)).write_bytes(message.message().as_bytes())
        return len(messages)


def writes_files() -> bool:
    """Vrai quand les courriels sont écrits dans des fichiers (démonstration), faux en envoi réel ou en test."""
    return settings.EMAIL_BACKEND == f"{__name__}.FileEmailBackend"
