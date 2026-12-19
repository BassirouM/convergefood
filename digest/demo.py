"""Points d'extension de démonstration du module « Courriel du lundi » (voir core/modules.py)."""
from __future__ import annotations

from pathlib import Path

from django.conf import settings

from core import dates
from core.templatetags.fr import date_fr, heure_fr
from digest.mail import writes_files
from digest.services import sending_time, send_weekly_digest, weekly_subject


def reset() -> None:
    """Efface les courriels de démonstration (.eml), seulement quand ils sont écrits dans des fichiers."""
    folder = Path(settings.EMAIL_FILE_PATH)
    if not writes_files() or not folder.is_dir():
        return
    for path in folder.glob("*.eml"):
        path.unlink(missing_ok=True)


def finish() -> str:
    """Envoie le courriel du lundi de la démonstration : le jour simulé (19 avril 2027) à 7 h 00."""
    at = sending_time(dates.today())
    sent = send_weekly_digest(at)
    where = " dans instance/courriels/" if writes_files() else ""
    plural = "s" if sent > 1 else ""
    return f"Courriel du lundi : {sent} envoyé{plural}{where} ({date_fr(at)} à {heure_fr(at)})."


def checks(expected: dict) -> list:
    """Contrôles de `verifier_demo` : objet et heure d'envoi du courriel du lundi de la démonstration."""
    from core.demo import Check

    exp = expected["courriel_du_lundi"]
    return [
        Check("Objet du courriel du lundi", exp["objet"], weekly_subject()),
        Check("Envoi du courriel du lundi", exp["date_envoi"], sending_time(dates.today()).isoformat()),
    ]
