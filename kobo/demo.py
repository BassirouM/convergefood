"""Chargement des soumissions de démonstration dans le Kobo simulé."""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from django.conf import settings

from kobo.models import MockSubmission
from kobo.registry import KoboForm, get_form

FOLLOWUP_FILE = "kobo_soumissions_demo.json"


def store_submissions(form: KoboForm, payloads: list[dict]) -> int:
    """Remplace les soumissions simulées d'un formulaire par celles données."""
    MockSubmission.objects.filter(asset_uid=form.mock_uid).delete()
    MockSubmission.objects.bulk_create(
        [MockSubmission(kobo_id=int(payload["_id"]), asset_uid=form.mock_uid, payload=payload) for payload in payloads],
        batch_size=500,
    )
    return len(payloads)


def load_demo_submissions(path: Path | None = None) -> int:
    """`demo/kobo_soumissions_demo.json` (format exact de l'API v2) → Kobo simulé, formulaire de suivi."""
    data = json.loads(Path(path or Path(settings.DEMO_DATA_DIR) / FOLLOWUP_FILE).read_text(encoding="utf-8"))
    return store_submissions(get_form("suivi"), data["results"])


def demo_payload(form: KoboForm, kobo_id: int, username: str, fields: dict, moment) -> dict:
    """Une soumission de démonstration au format Kobo v2, identique à chaque chargement (même `_uuid`)."""
    from kobo.simulation import build_payload

    uid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"convergefood-demo/{form.key}/{kobo_id}"))
    return build_payload(form, username, fields, kobo_id, moment=moment, uid=uid)
