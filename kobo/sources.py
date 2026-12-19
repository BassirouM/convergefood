"""Accès à Kobo : le Kobo simulé de la démonstration ou le vrai Kobo du PAM.

Lecture : `fetch_all(form)`. Écriture : `set_validation_status(...)` (les validations faites dans la
plateforme repartent dans Kobo) et `submit(...)` (une saisie faite dans la plateforme devient une
soumission Kobo). Test de connexion : `check(forms)`. Le Kobo simulé et les clients HTTP (`kobo/http.py`)
ont la même interface : passer de la démonstration au vrai serveur ne change que les réglages
(`KOBO_MODE=live`, `KOBO_API`, `KOBO_URL`, `KOBO_TOKEN`, identifiants des formulaires).
"""
from __future__ import annotations

import threading
from pathlib import Path

from django.conf import settings
from django.db.models import Max

from kobo.formats import NBSP, CheckStep, KoboError, submissions_label, validation_record
from kobo.http import CLIENTS, MAX_ATTACHMENT_BYTES, HttpClient
from kobo.models import MockSubmission
from kobo.registry import KoboForm, get_form


def _mock_media_dirs() -> dict[str, Path]:
    return {
        "demo-media": Path(settings.DEMO_DATA_DIR) / "photos",
        "kobo-simule": Path(settings.MEDIA_ROOT) / "kobo-simule",
    }


class MockKobo:
    """Kobo simulé : les soumissions sont dans la table MockSubmission, au format exact de l'API v2."""

    mode = "mock"

    def fetch_all(self, form: KoboForm) -> list[dict]:
        rows = MockSubmission.objects.filter(asset_uid=form.mock_uid).order_by("kobo_id")
        return [dict(row.payload) for row in rows]

    def next_id(self, form: KoboForm) -> int:
        top = MockSubmission.objects.filter(asset_uid=form.mock_uid).aggregate(top=Max("kobo_id"))["top"]
        return max(top or 0, form.id_base) + 1

    def submit(self, form: KoboForm, payload: dict) -> MockSubmission:
        return MockSubmission.objects.create(kobo_id=int(payload["_id"]), asset_uid=form.mock_uid, payload=payload)

    def set_validation_status(self, form: KoboForm, kobo_id: int, status: str, by_whom: str) -> dict:
        row = MockSubmission.objects.filter(asset_uid=form.mock_uid, kobo_id=kobo_id).first()
        if row is None:
            raise KoboError(f"Soumission {kobo_id} introuvable dans Kobo.")
        record = validation_record(status, by_whom)
        row.payload = {**row.payload, "_validation_status": record}
        row.save(update_fields=["payload", "updated_at"])
        return record

    def delete_submission(self, form: KoboForm, kobo_id: int) -> None:
        deleted, _ = MockSubmission.objects.filter(asset_uid=form.mock_uid, kobo_id=kobo_id).delete()
        if not deleted:
            raise KoboError(f"Soumission {kobo_id} introuvable dans Kobo.")

    def check(self, forms: list[KoboForm]) -> list[CheckStep]:
        counts = {form.key: MockSubmission.objects.filter(asset_uid=form.mock_uid).count() for form in forms}
        return [CheckStep(form.title, True, f"{submissions_label(counts[form.key])} dans le Kobo simulé.") for form in forms]

    def attachment(self, attachment: dict) -> bytes | None:
        folder, _, name = str(attachment.get("download_url") or "").partition("/")
        base = _mock_media_dirs().get(folder)
        name = Path(name).name
        if base is None or not name:
            return None
        path = base / name
        if not path.is_file() or path.stat().st_size > MAX_ATTACHMENT_BYTES:
            return None
        return path.read_bytes()


class FormSource:
    """Un formulaire d'un Kobo : ce que lit la synchronisation."""

    def __init__(self, kobo, form: KoboForm):
        self.kobo, self.form = kobo, form

    def fetch_all(self) -> list[dict]:
        return self.kobo.fetch_all(self.form)


_kept = threading.local()  # un client par fil d'exécution : une session HTTP ne se partage pas entre fils


def get_kobo() -> MockKobo | HttpClient:
    """Le Kobo réglé. Le client HTTP est gardé : les photos d'une synchronisation passent par la même connexion."""
    if settings.KOBO_MODE != "live":
        return MockKobo()
    if not settings.KOBO_TOKEN:
        raise KoboError("Réglage KOBO_TOKEN absent : impossible de joindre Kobo.")
    client = CLIENTS.get(settings.KOBO_API)
    if client is None:
        raise KoboError(f"Réglage KOBO_API inconnu «{NBSP}{settings.KOBO_API}{NBSP}»{NBSP}: écrivez kobotoolbox ou ona.")
    key = (settings.KOBO_API, settings.KOBO_URL, settings.KOBO_TOKEN, settings.KOBO_SUBMISSION_URL,
           settings.KOBO_PAGE_SIZE, settings.KOBO_RETRY_BACKOFF)
    if getattr(_kept, "key", None) != key:  # premier appel de ce fil, ou réglages changés
        close_kobo()
        _kept.client, _kept.key = client(settings.KOBO_URL, settings.KOBO_TOKEN, settings.KOBO_SUBMISSION_URL), key
    return _kept.client


def close_kobo(**_signal) -> None:
    """Ferme la connexion gardée par ce fil. Appelée à la fin de chaque page (voir `kobo/apps.py`) : une connexion
    laissée ouverte finit coupée par le serveur, et l'écriture suivante échouerait."""
    client = getattr(_kept, "client", None)
    if client is not None:
        client.session.close()
    _kept.client = _kept.key = None


def get_source(form: KoboForm | None = None) -> FormSource:
    form = form or get_form("suivi")
    kobo = get_kobo()
    if kobo.mode == "live" and not form.live_uid:
        raise KoboError(f"Réglage {form.live_setting} absent pour « {form.title} ».")
    return FormSource(kobo, form)
