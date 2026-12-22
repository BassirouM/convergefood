"""Synchronisation Kobo → plateforme.

Chaque soumission devient un enregistrement local repéré par son `_id` Kobo : création, mise à jour
(une soumission corrigée dans Kobo garde son `_id`) ou rien si elle n'a pas changé. Aucune suppression
locale. Une soumission illisible est listée avec la correction à faire, sans arrêter les autres.
La plateforme ne garde que les champs utiles (voir `FOLLOWUP_KEYS`) : Kobo reste la base de référence.
"""
from __future__ import annotations

import logging
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

import requests
from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction

from core import dates, images
from core.templatetags.fr import nombre
from kobo.models import KoboExchange, SentEntry, SyncRun
from kobo.parsing import SubmissionError, parse_day, parse_decimal, parse_submission_time, text
from kobo.registry import enabled_forms, get_form
from kobo.formats import NBSP, STATUS_FROM_UID, KoboError
from kobo.http import explain
from kobo.sources import get_kobo, get_source
from plans.constants import STATES
from plans.models import Commitment, FollowUp, ProgressDeclaration

logger = logging.getLogger("convergefood")

CREATED, UPDATED, UNCHANGED = "created", "updated", "unchanged"
PHOTO_SIDE = 1280  # plus grand côté de la copie gardée : un bon de livraison reste lisible
THUMB_SIDE = 240  # vignette des listes, affichée en 120 pixels de large
RESULT_LABELS = {CREATED: "créée", UPDATED: "modifiée", UNCHANGED: "inchangée"}

# Champs gardés par la plateforme (minimisation) : ni géolocalisation, ni horodatages de saisie, ni appareil.
FOLLOWUP_KEYS = (
    "_id", "_uuid", "_xform_id_string", "__version__", "cooperative", "engagement", "date_visite", "etat",
    "valeur_atteinte", "commentaire", "photo", "_submitted_by", "_submission_time", "_validation_status",
)


def minimal(payload: dict, keys=FOLLOWUP_KEYS) -> dict:
    return {key: payload[key] for key in keys if payload.get(key) not in (None, "", [], {})}


def with_author(payload: dict, authors: dict[str, str]) -> dict:
    """Une saisie faite dans la plateforme revient de Kobo sous le compte du jeton : on rétablit la personne.
    `authors` : numéro unique de la soumission → compte (table SentEntry)."""
    author = authors.get(str(payload.get("_uuid") or ""))
    return {**payload, "_submitted_by": author} if author else payload


def validation_from(payload: dict) -> tuple[str, str, datetime | None]:
    """(statut, compte, date) à partir du champ `_validation_status` de Kobo."""
    record = payload.get("_validation_status") or {}
    if not isinstance(record, dict):
        return "", "", None
    status = STATUS_FROM_UID.get(str(record.get("uid", "")), "")
    stamp = record.get("timestamp")
    moment = datetime.fromtimestamp(stamp, tz=timezone.utc) if isinstance(stamp, (int, float)) else None
    return status, str(record.get("by_whom", "")) if status else "", moment if status else None


def _photo_content(payload: dict, photo_name: str) -> bytes | None:
    for attachment in payload.get("_attachments") or []:
        if attachment.get("is_deleted"):  # photo remplacée ou retirée dans Kobo : il la liste encore
            continue
        filename = str(attachment.get("filename") or "")
        if attachment.get("question_xpath") == "photo" or Path(filename).name == photo_name:
            try:
                return get_kobo().attachment(attachment)
            except (KoboError, requests.RequestException) as error:
                logger.warning("Photo de la soumission %s non téléchargée : %s", payload.get("_id"), error)
                return None
    return None


def _forget_photo(followup: FollowUp) -> None:
    """Supprime les fichiers de la photo précédente : une preuve remplacée ou retirée ne reste pas sur le disque."""
    for stored in (followup.photo, followup.photo_thumb):
        if stored:
            stored.delete(save=False)


def _store_photo(followup: FollowUp, kobo_id: int, photo_name: str, content: bytes) -> None:
    """Garde une copie réduite de la preuve, sans métadonnées, et une vignette pour les listes.
    L'original reste dans Kobo."""
    _forget_photo(followup)
    reduced = images.reduce(content, PHOTO_SIDE)
    thumb = images.reduce(content, THUMB_SIDE, images.WEBP)
    if reduced is None or thumb is None:
        # Fichier que la plateforme ne sait pas lire comme image : gardé tel quel, sans vignette.
        followup.photo.save(f"{kobo_id}_{photo_name}", ContentFile(content), save=False)
        return
    stem = Path(photo_name).stem
    followup.photo.save(f"{kobo_id}_{stem}.jpg", ContentFile(reduced), save=False)
    followup.photo_thumb.save(f"{kobo_id}_{stem}.webp", ContentFile(thumb), save=False)


def submission_id(payload: dict) -> int:
    try:
        return int(payload.get("_id"))
    except (TypeError, ValueError) as error:
        raise SubmissionError("identifiant _id absent") from error


def apply_followup(payload: dict) -> str:
    """Formulaire « Suivi d'un engagement » → un suivi (visite) local."""
    kobo_id = submission_id(payload)
    code = text(payload, "engagement").upper()
    commitment = Commitment.objects.filter(code=code).first() if code else None
    if commitment is None:
        raise SubmissionError(f"engagement inconnu {code or '(vide)'}")
    state = text(payload, "etat")
    if state not in STATES:
        raise SubmissionError(f"état inconnu « {state} »")
    visit = parse_day(payload.get("date_visite"), "date de visite")
    value = parse_decimal(payload.get("valeur_atteinte"))
    raw = minimal(payload)
    current = FollowUp.objects.filter(kobo_id=kobo_id).first()
    photo_name = Path(text(payload, "photo")).name
    same_answers = current is not None and current.raw == raw
    photo_missing = bool(photo_name) and current is not None and not current.photo  # téléchargement raté avant
    if same_answers and not photo_missing:
        return UNCHANGED
    followup = current or FollowUp(kobo_id=kobo_id)
    status, by_whom, validated_at = validation_from(payload)
    if current is not None and status and status == current.validation_status:
        # Même statut qu'ici : la plateforme sait qui l'a donné. Kobo ne connaît que le compte du jeton (ou rien).
        by_whom, validated_at = current.validated_by, current.validated_at
    followup.commitment = commitment
    followup.kobo_uuid = text(payload, "_uuid")[:64]
    followup.visit_date = visit
    followup.state = state
    followup.value = value
    followup.comment = text(payload, "commentaire")
    followup.submitted_by = text(payload, "_submitted_by")[:80]
    followup.submitted_at = parse_submission_time(payload.get("_submission_time"))
    followup.validation_status, followup.validated_by, followup.validated_at = status, by_whom[:80], validated_at
    followup.raw = raw
    fetched = False
    if not photo_name:
        _forget_photo(followup)
    elif photo_name != followup.photo_source or not followup.photo:
        content = _photo_content(payload, photo_name)
        if content:
            _store_photo(followup, kobo_id, photo_name, content)
            fetched = True
    if same_answers and not fetched:
        return UNCHANGED  # la photo manque toujours : elle sera redemandée à la prochaine synchronisation
    followup.photo_source = photo_name[:255]
    followup.save()
    return CREATED if current is None else UPDATED


def _plural(count: int, singular: str, plural: str) -> str:
    return f"{nombre(count)} {singular if count <= 1 else plural}"


def sync_summary(run: SyncRun) -> str:
    """« 297 reçues, 0 nouvelle, 0 modifiée, 0 erreur »."""
    if run.failed:
        return "Kobo n'a pas répondu"
    return ", ".join((
        _plural(run.received, "reçue", "reçues"),
        _plural(run.created, "nouvelle", "nouvelles"),
        _plural(run.updated, "modifiée", "modifiées"),
        _plural(run.error_count, "erreur", "erreurs"),
    ))


def confirmed_copies_waiting() -> set[str]:
    """Numéros uniques des déclarations confirmées par la coordination dont la copie Kobo n'est pas encore validée
    ici (pas encore arrivée, ou arrivée sans statut) : seules celles-là sont examinées pendant la synchronisation."""
    confirmed = set(ProgressDeclaration.objects.filter(status=ProgressDeclaration.CONFIRMED)
                    .values_list("submission_uuid", flat=True))
    settled = set(FollowUp.objects.filter(kobo_uuid__in=confirmed).exclude(validation_status="")
                  .values_list("kobo_uuid", flat=True))
    return confirmed - settled


def run_sync(source=None, triggered_by=None, form: str = "suivi", batch: str = "") -> SyncRun:
    """Lit un formulaire Kobo et met la plateforme à jour."""
    spec = get_form(form)
    user = triggered_by if getattr(triggered_by, "is_authenticated", False) else None
    run = SyncRun(
        started_at=dates.now(), triggered_by=user, form=spec.key, batch=batch,
        mode="live" if settings.KOBO_MODE == "live" else "mock",
    )
    try:
        payloads = (source or get_source(spec)).fetch_all()
    except (KoboError, requests.RequestException, ValueError) as error:
        logger.warning("Synchronisation Kobo impossible (%s) : %s", spec.key, error)
        reason = explain(error, spec)
        run.failed = True
        run.errors = [f"Formulaire «{NBSP}{spec.title}{NBSP}» non lu. {reason}"]
        run.save()
        KoboExchange.record(KoboExchange.READ, spec.key, f"Synchronisation : {spec.title}", ok=False,
                            detail=reason, user=user)
        return run
    from kobo.trial import is_trial  # l'essai lit les formulaires que la synchronisation déclare

    payloads = [payload for payload in payloads if not is_trial(payload)]  # un essai interrompu, resté dans Kobo
    counts = {CREATED: 0, UPDATED: 0, UNCHANGED: 0}
    errors: list[str] = []
    authors = dict(SentEntry.objects.filter(form=spec.key).values_list("uuid", "author"))
    declared = confirmed_copies_waiting() if spec.key == "suivi" else set()
    for payload in payloads:
        try:
            with transaction.atomic():
                counts[spec.apply(with_author(payload, authors))] += 1
        except SubmissionError as error:
            errors.append(f"Soumission {payload.get('_id', '?')} : {error}")
            continue
        uid = str(payload.get("_uuid") or "")
        if uid in declared:
            _approve_declared(uid)
    run.received = len(payloads)
    run.created, run.updated, run.unchanged = counts[CREATED], counts[UPDATED], counts[UNCHANGED]
    run.errors = errors
    run.save()
    KoboExchange.record(KoboExchange.READ, spec.key, f"Synchronisation : {spec.title}", len(payloads),
                        ok=not errors, detail=sync_summary(run), user=user)
    return run


def sync_all(triggered_by=None) -> list[SyncRun]:
    """Lit tous les formulaires actifs (un lot) : le bouton « Synchroniser maintenant »."""
    batch = uuid.uuid4().hex
    return [run_sync(triggered_by=triggered_by, form=spec.key, batch=batch) for spec in enabled_forms()]


def clear_followups() -> int:
    """Efface les visites locales et leurs photos ; Kobo n'est pas touché (reconstruction)."""
    count = FollowUp.objects.count()
    FollowUp.objects.all().delete()
    root = Path(settings.MEDIA_ROOT).resolve()
    folder = (root / "preuves").resolve()
    if folder.is_dir() and folder.parent == root:
        shutil.rmtree(folder)
    return count


def clear_local_copies() -> int:
    """Reconstruction : efface la copie locale de chaque formulaire actif (puis `sync_all` relit tout Kobo)."""
    with transaction.atomic():
        return sum(spec.clear_local_copy() for spec in enabled_forms())


def apply_one(spec, payload: dict) -> str:
    """Traite une seule soumission (réception en direct ou saisie dans la plateforme)."""
    uid = str(payload.get("_uuid") or "")
    authors = dict(SentEntry.objects.filter(uuid=uid).values_list("uuid", "author")) if uid else {}
    with transaction.atomic():
        result = spec.apply(with_author(payload, authors))
    if spec.key == "suivi" and uid:
        _approve_declared(uid)
    return result


def _approve_declared(uid: str) -> None:
    """Après le traitement d'un suivi, hors de toute transaction (la validation écrit dans Kobo) : la copie d'une
    déclaration déjà confirmée par la coordination est validée (kobo.validation)."""
    from kobo.validation import approve_declared_copy  # la validation écrit dans Kobo avec le même client

    approve_declared_copy(FollowUp.objects.filter(kobo_uuid=uid).first())
