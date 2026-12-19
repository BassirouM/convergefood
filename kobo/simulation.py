"""Saisies faites dans la plateforme → soumissions Kobo.

En démonstration, elles vont dans le Kobo simulé avec l'identifiant suivant et le format exact de
Kobo (toutes les réponses en chaînes, champs vides absents). La synchronisation les reprend ensuite
comme n'importe quelle soumission venue d'un téléphone.
"""
from __future__ import annotations

import re
import uuid
from datetime import timedelta, timezone
from pathlib import Path

from django.conf import settings
from django.db import IntegrityError, transaction

from core import dates
from kobo.models import MockSubmission
from kobo.parsing import decimal_text
from kobo.registry import KoboForm, get_form
from kobo.formats import KoboError
from kobo.sources import MockKobo

FORMHUB_UUID = "3b1c9a7d2e4f4a6b8c0d1e2f3a4b5c6d"
INSTANCE_KEY = "meta/instanceID"  # numéro unique d'une soumission : Kobo n'en garde qu'une sous ce numéro
FORM_VERSION = "v2027-01"


def kobo_username(user) -> str:
    if user is None:
        return "api"
    profile = getattr(user, "profile", None)
    return getattr(profile, "kobo_username", "") or user.username


def safe_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name or "").name).strip("._")
    return cleaned[-80:] or "photo.jpg"


def build_payload(form: KoboForm, username: str, fields: dict, kobo_id: int, attachments=(),
                  moment=None, uid: str | None = None) -> dict:
    moment = moment or dates.now()
    uid = uid or str(uuid.uuid4())
    payload = {
        "_id": kobo_id,
        "_uuid": uid,
        "formhub/uuid": FORMHUB_UUID,
        "start": (moment - timedelta(minutes=6)).isoformat(timespec="milliseconds"),
        "end": moment.isoformat(timespec="milliseconds"),
        "today": moment.date().isoformat(),
        "username": username,
    }
    payload.update({key: str(value) for key, value in fields.items() if value not in (None, "")})
    payload.update({
        "_attachments": list(attachments),
        "__version__": FORM_VERSION,
        INSTANCE_KEY: f"uuid:{uid}",
        "_xform_id_string": form.id_string,
        "_status": "submitted_via_web",
        "_submission_time": moment.astimezone(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds"),
        "_submitted_by": username,
        "_validation_status": {},
        "_geolocation": [None, None],
        "_tags": [],
        "_notes": [],
    })
    return payload


def save_attachment(kobo_id: int, username: str, upload, question: str = "photo") -> tuple[str, dict]:
    """Range le fichier d'une soumission du Kobo simulé ; renvoie son nom et sa fiche au format de Kobo."""
    name = f"{kobo_id}_{safe_name(upload.name)}"
    folder = Path(settings.MEDIA_ROOT) / "kobo-simule"
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / name, "wb") as handle:
        for chunk in upload.chunks():
            handle.write(chunk)
    attachment = {
        "id": kobo_id,
        "download_url": f"kobo-simule/{name}",
        "filename": f"{username}/attachments/{name}",
        "mimetype": getattr(upload, "content_type", "") or "image/jpeg",
        "question_xpath": question,
    }
    return name, attachment


def submit_simulated(form: KoboForm, user, fields: dict, photo=None, uid: str | None = None) -> MockSubmission:
    """Enregistre une soumission dans le Kobo simulé avec l'identifiant suivant. Comme Kobo, une soumission déjà reçue
    sous le même numéro unique (`uid`) n'est pas gardée deux fois : la première est renvoyée."""
    if uid:
        existing = MockSubmission.objects.filter(
            asset_uid=form.mock_uid, **{f"payload__{INSTANCE_KEY}": f"uuid:{uid}"}).first()
        if existing is not None:
            return existing
    kobo = MockKobo()
    username = kobo_username(user)
    for _attempt in range(3):
        kobo_id = kobo.next_id(form)
        values = dict(fields)
        attachments = []
        if photo is not None:
            values["photo"], attachment = save_attachment(kobo_id, username, photo)
            attachments.append(attachment)
        payload = build_payload(form, username, values, kobo_id, attachments, uid=uid)
        try:
            with transaction.atomic():
                return kobo.submit(form, payload)
        except IntegrityError:
            continue
    raise KoboError("Le Kobo simulé n'a pas pu enregistrer la soumission : réessayez.")


def create_mock_submission(user, cleaned_data: dict, photo=None) -> MockSubmission:
    """Formulaire « Suivi d'un engagement » rempli dans la plateforme."""
    commitment = cleaned_data["engagement"]
    value = cleaned_data.get("valeur_atteinte")
    fields = {
        "cooperative": commitment.plan.cooperative.code,
        "engagement": commitment.code,
        "date_visite": cleaned_data["date_visite"].isoformat(),
        "etat": cleaned_data["etat"],
        "valeur_atteinte": decimal_text(value) if value is not None else None,
        "commentaire": (cleaned_data.get("commentaire") or "").strip(),
    }
    return submit_simulated(get_form("suivi"), user, fields, photo=photo)
