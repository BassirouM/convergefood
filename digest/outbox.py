"""Courriels écrits par la démonstration (dossier EMAIL_FILE_PATH) : liste et lecture des fichiers .eml."""
from __future__ import annotations

import email
import logging
from dataclasses import dataclass
from datetime import datetime
from email import policy
from pathlib import Path

from django.conf import settings
from django.utils.html import escape

from core.dates import DOUALA
from core.templatetags.fr import WEEKDAYS, date_fr, heure_fr

logger = logging.getLogger(__name__)
OLDEST = datetime.min.replace(tzinfo=DOUALA)


@dataclass(frozen=True)
class SentEmail:
    name: str
    path: Path
    subject: str
    from_name: str
    to_names: str
    sent_at: datetime | None
    html: str

    @property
    def date_label(self) -> str:
        """« lundi 19 avril, 7 h 00 »."""
        if self.sent_at is None:
            return ""
        moment = self.sent_at.astimezone(DOUALA)
        return f"{WEEKDAYS[moment.weekday()]} {date_fr(moment, 'court')}, {heure_fr(moment)}"


def _names(header) -> str:
    """« Sous-bureau de Maroua (démo) » plutôt que l'adresse, quand le nom est connu."""
    if header is None:
        return ""
    return ", ".join(address.display_name or address.addr_spec for address in header.addresses)


def _read(path: Path) -> SentEmail:
    message = email.message_from_bytes(path.read_bytes(), policy=policy.default)
    date_header = message["Date"]
    from_header = message["From"]
    to_header = message["To"]
    body = message.get_body(preferencelist=("html", "plain"))
    content = body.get_content() if body is not None else ""
    if body is not None and body.get_content_type() == "text/plain":
        content = f"<pre>{escape(content)}</pre>"
    return SentEmail(
        name=path.name,
        path=path,
        subject=str(message["Subject"] or "(sans objet)"),
        from_name=_names(from_header),
        to_names=_names(to_header),
        sent_at=date_header.datetime if date_header is not None else None,
        html=content,
    )


def sent_emails() -> list[SentEmail]:
    """Les courriels du dossier, du plus récent au plus ancien ; un fichier illisible est ignoré et noté."""
    folder = Path(settings.EMAIL_FILE_PATH)
    if not folder.is_dir():
        return []
    items = []
    for path in folder.glob("*.eml"):
        try:
            items.append(_read(path))
        except (OSError, ValueError, LookupError, AttributeError) as error:
            logger.warning("Courriel illisible ignoré : %s (%s)", path.name, error)
    return sorted(items, key=lambda item: (item.sent_at or OLDEST, item.name), reverse=True)


def find(name: str, items: list[SentEmail]) -> SentEmail | None:
    """Seuls les noms de la liste sont acceptés : aucun chemin n'est construit à partir de l'adresse."""
    return next((item for item in items if item.name == name), None)
