"""Essai de bout en bout de la liaison, sur le serveur réglé : `python manage.py essayer_kobo`.

Pour chaque formulaire déposé dans Kobo, une soumission d'essai part comme depuis un téléphone. Elle est relue,
reçue par le site si la réception en direct est branchée, envoyée une seconde fois (elle ne doit pas doubler),
validée, lue par la plateforme, puis supprimée. Rien n'est gardé dans la plateforme : sa lecture se fait dans une
transaction annulée, et le site reconnaît la soumission d'essai qu'il reçoit (une de ses réponses écrites est la note
de l'essai). À lancer avant la mise en service, sur des formulaires encore vides.
"""
from __future__ import annotations

import io
import re
import time
import uuid
from datetime import date

import requests
from django.conf import settings
from django.db import transaction

from core import dates
from core.templatetags.fr import nombre
from kobo import xlsform
from kobo.formats import NBSP, STATUS_UIDS, CheckStep, KoboError, submissions_label
from kobo.http import explain
from kobo.models import KoboExchange
from kobo.parsing import SubmissionError
from kobo.provisioning import reception_endpoint
from kobo.registry import KoboForm, enabled_forms
from kobo.simulation import build_payload
from kobo.sources import get_kobo

OPERATION = "Essai de liaison"
ACCOUNT = "essai"
TRIAL_STATUS = "on_hold"
READ_TRIES, READ_WAIT = 6, 2.0  # le serveur peut mettre quelques secondes à montrer une soumission reçue
INSTANCE = "meta/instanceID"
PHOTO_SIZE, PHOTO_COLOR = (320, 240), (0, 158, 219)
FAILURES = (KoboError, SubmissionError, requests.RequestException, ValueError, KeyError, TypeError)
FIX_FIRST = "Corrigez d'abord les réglages signalés ci-dessus : aucune soumission d'essai n'a été envoyée."
TRIAL_NOTE = re.compile(rf"{OPERATION} [0-9a-f]{{8}}")  # la note que l'essai écrit dans chaque réponse en texte
RECEIVED = "Soumission d'essai reçue"
RECEPTION_TRIES, RECEPTION_WAIT = 20, 3.0  # Kobo transmet une soumission au site en quelques secondes
NOT_IN_KOBO = (f"Pas encore dans Kobo{NBSP}: rien à essayer pour ce formulaire. Il y sera déposé dès que ses listes "
               "auront des réponses.")
NOTHING_IN_KOBO = (f"Aucun formulaire de ce site n'est encore dans Kobo{NBSP}: lancez d'abord "
                   f"«{NBSP}python manage.py installer_formulaires_kobo --fichier .env{NBSP}».")


def is_trial(payload: dict) -> bool:
    """Vrai pour une soumission envoyée par l'essai de liaison : une de ses réponses écrites est la note de l'essai."""
    return any(isinstance(value, str) and TRIAL_NOTE.fullmatch(value.strip())
               for key, value in payload.items() if not str(key).startswith("_"))


def reception_detail(kobo_id: int) -> str:
    """Ce que le site note quand il reçoit une soumission d'essai ; l'essai le cherche pour savoir qu'elle est arrivée."""
    return f"Soumission n°{NBSP}{kobo_id}{NBSP}: essai de liaison, non gardée."


def reception_expected(form: KoboForm) -> bool:
    """Vrai si le site a une clé et une adresse publique : Kobo doit alors lui transmettre chaque soumission."""
    return bool(settings.KOBO_WEBHOOK_TOKEN and reception_endpoint(form))


def wait_for_reception(spec: KoboForm, kobo_id: int, since, sleep=time.sleep) -> str:
    """Attend que le site ait reçu de Kobo la soumission d'essai (réception en direct). Le site et cet essai partagent
    la même base : la réception y laisse sa trace."""
    for attempt in range(RECEPTION_TRIES):
        if KoboExchange.objects.filter(direction=KoboExchange.RECEIVE, form=spec.key, operation=RECEIVED, at__gte=since,
                                       detail=reception_detail(kobo_id)).exists():
            return f"Kobo a transmis la soumission n°{NBSP}{kobo_id} au site, qui l'a reçue sans la garder."
        if attempt < RECEPTION_TRIES - 1:
            sleep(RECEPTION_WAIT)
    raise KoboError(f"Le site n'a pas reçu la soumission n°{NBSP}{kobo_id} après {RECEPTION_TRIES * RECEPTION_WAIT:.0f} "
                    f"secondes. Dans Kobo, ouvrez le formulaire, «{NBSP}Paramètres{NBSP}», «{NBSP}Services REST{NBSP}» : "
                    "le journal du service dit pourquoi. Si la clé de réception vient d'être créée, rechargez le site.")


class _Stopped(Exception):
    """Une étape a échoué : les suivantes n'ont pas de sens pour ce formulaire."""


def trial_photo() -> bytes:
    from PIL import Image  # chargé seulement pour un essai

    buffer = io.BytesIO()
    Image.new("RGB", PHOTO_SIZE, PHOTO_COLOR).save(buffer, "JPEG", quality=80)
    return buffer.getvalue()


class _FormTrial:
    """L'essai d'un formulaire : ses étapes, dans l'ordre, et ce qu'il faut retirer à la fin."""

    def __init__(self, kobo, spec: KoboForm, sleep):
        self.kobo, self.spec, self.sleep = kobo, spec, sleep
        self.note = f"{OPERATION} {uuid.uuid4().hex[:8]}"
        self.since = dates.now()
        self.steps: list[CheckStep] = []
        self.answers: dict[str, str] = {}
        self.payload: dict = {}
        self.attachments: list[tuple[str, bytes, str]] = []
        self.photo_question = ""
        self.row: dict = {}
        self.kobo_id: int | None = None
        self.sent = False

    def step(self, name: str, action, writing: bool = False) -> None:
        label = f"{self.spec.title}{NBSP}: {name}"
        try:
            detail = action()
        except FAILURES as error:
            refused = isinstance(error, SubmissionError)
            reason = f"La plateforme refuse la soumission{NBSP}: {error}." if refused else explain(error, self.spec, writing)
            self.steps.append(CheckStep(label, False, reason))
            raise _Stopped from error
        self.steps.append(CheckStep(label, True, detail))

    def _prepare(self) -> None:
        definition = xlsform.definition(self.spec)
        day = min(date.today(), dates.today())
        try:
            self.answers = xlsform.sample_answers(definition, day.isoformat(), note=self.note)
        except ValueError as error:
            raise KoboError(f"{error} Chargez d'abord les plans et les listes dans la plateforme.") from error
        image = next((question for question in definition.questions if question.type == "image"), None)
        if image is not None:
            name = f"essai-{self.note[-8:]}.jpg"
            self.photo_question, self.answers[image.name] = image.name, name
            self.attachments = [(name, trial_photo(), "image/jpeg")]
        self.payload = build_payload(self.spec, ACCOUNT, self.answers, kobo_id=0)

    def _rows(self) -> list[dict]:
        return [row for row in self.kobo.fetch_all(self.spec) if row.get(INSTANCE) == self.payload[INSTANCE]]

    def _send(self) -> str:
        self._prepare()
        self.kobo.submit(self.spec, self.payload, attachments=self.attachments)
        self.sent = True
        return "Soumission d'essai reçue par le serveur."

    def _read_back(self) -> str:
        for _try in range(READ_TRIES):
            rows = self._rows()
            if rows:
                break
            self.sleep(READ_WAIT)
        else:
            raise KoboError("Le serveur a reçu la soumission mais ne la montre pas encore : relancez l'essai dans une minute.")
        self.row, self.kobo_id = rows[0], int(rows[0]["_id"])
        wrong = [name for name, value in self.answers.items() if str(self.row.get(name, "")) != value]
        if wrong:
            raise KoboError(f"Ces réponses ne reviennent pas comme elles sont parties{NBSP}: {', '.join(wrong)}. Les "
                            "questions sont peut-être dans un groupe, ou ce formulaire n'est pas celui de la plateforme.")
        return f"Soumission n°{NBSP}{self.kobo_id} relue{NBSP}: {len(self.answers)} réponses identiques à l'envoi."

    def _reception(self) -> str:
        return wait_for_reception(self.spec, self.kobo_id, self.since, self.sleep)

    def _send_again(self) -> str:
        self.kobo.submit(self.spec, self.payload, attachments=self.attachments)
        count = len(self._rows())
        if count != 1:
            raise KoboError(f"La même soumission, envoyée deux fois, apparaît {count} fois{NBSP}: le serveur ne "
                            "reconnaît pas les doublons.")
        return "Envoyée une seconde fois, elle n'apparaît qu'une fois."

    def _photo(self) -> str:
        kept = [item for item in self.row.get("_attachments") or [] if not item.get("is_deleted")]
        if not kept:
            raise KoboError("La photo envoyée avec la soumission n'apparaît pas dans Kobo.")
        content = self.kobo.attachment(kept[0])
        if not content:
            raise KoboError("La photo est dans Kobo, mais elle n'a pas pu être téléchargée (adresse refusée ou fichier trop lourd).")
        same = "identique à l'envoi" if content == self.attachments[0][1] else "différente de l'envoi"
        return f"Photo téléchargée depuis Kobo{NBSP}: {nombre(len(content))} octets, {same}."

    def _validate(self) -> str:
        self.kobo.set_validation_status(self.spec, self.kobo_id, TRIAL_STATUS, ACCOUNT)
        record = (self._rows() or [{}])[0].get("_validation_status") or {}
        if record.get("uid") != STATUS_UIDS[TRIAL_STATUS]:
            raise KoboError("Le statut écrit dans Kobo ne revient pas à la lecture suivante.")
        return f"Statut «{NBSP}en attente{NBSP}» écrit dans Kobo, puis relu."

    def _platform_reads(self) -> str:
        row = {key: value for key, value in self.row.items() if key not in ("_attachments", self.photo_question)}
        with transaction.atomic():
            self.spec.apply({**row, "_attachments": []})
            transaction.set_rollback(True)  # un essai ne laisse rien dans la plateforme
        return "La plateforme lit la soumission telle que Kobo la donne. Rien n'est gardé ici."

    def _delete(self) -> str:
        if self.kobo_id is None:
            rows = self._rows()
            if not rows:
                raise KoboError(f"Soumission d'essai introuvable{NBSP}: si elle apparaît dans Kobo, supprimez-la à la "
                                f"main (cherchez «{NBSP}{self.note}{NBSP}»).")
            self.kobo_id = int(rows[0]["_id"])
        by_hand = f"Supprimez à la main la soumission n°{NBSP}{self.kobo_id} («{NBSP}{self.note}{NBSP}»)."
        try:
            self.kobo.delete_submission(self.spec, self.kobo_id)
        except FAILURES as error:
            raise KoboError(f"{explain(error, self.spec, writing=True)} {by_hand}") from error
        if self._rows():
            raise KoboError(f"La soumission est encore dans Kobo après la suppression. {by_hand}")
        return f"Soumission n°{NBSP}{self.kobo_id} supprimée{NBSP}: le formulaire est comme avant l'essai."

    def run(self, keep: bool) -> list[CheckStep]:
        try:
            self.step("envoi", self._send, writing=True)
            self.step("relecture", self._read_back)
            if reception_expected(self.spec):
                self.step("réception en direct", self._reception)
            self.step("doublon", self._send_again, writing=True)
            if self.attachments:
                self.step("photo", self._photo)
            self.step("validation", self._validate, writing=True)
            self.step("lecture par la plateforme", self._platform_reads)
        except _Stopped:
            pass
        if self.sent and keep:
            where = f"n°{NBSP}{self.kobo_id}" if self.kobo_id else f"«{NBSP}{self.note}{NBSP}»"
            self.steps.append(CheckStep(f"{self.spec.title}{NBSP}: suppression", True, f"Soumission {where} gardée dans Kobo, à votre demande."))
        elif self.sent:
            try:
                self.step("suppression", self._delete, writing=True)
            except _Stopped:
                pass
        return self.steps


def _used(kobo, forms: list[KoboForm]) -> list[str]:
    """Les formulaires qui contiennent déjà des soumissions, avec leur nombre."""
    counts = [(form, kobo.form_info(form).submissions or 0) for form in forms]
    return [f"«{NBSP}{form.title}{NBSP}» contient déjà {submissions_label(count)}" for form, count in counts if count]


def _trials(kobo, forms: list[KoboForm], keep: bool, force: bool, sleep) -> list[CheckStep]:
    if not force:
        try:
            used = _used(kobo, forms)
        except FAILURES as error:
            return [CheckStep(OPERATION, False, explain(error, forms[0]))]
        if used:
            return [CheckStep(OPERATION, False, f"{' ; '.join(used)}. L'essai se fait sur des formulaires vides, avant "
                              "la mise en service. Pour l'accepter quand même : option --forcer.")]
    steps: list[CheckStep] = []
    for form in forms:
        steps += _FormTrial(kobo, form, sleep).run(keep)
    return steps


def run_trial(keep: bool = False, force: bool = False, sleep=time.sleep, user=None) -> list[CheckStep]:
    """Fait l'essai sur le serveur réglé et renvoie chaque étape, réussie ou non, avec quoi corriger. Avec KoboToolbox,
    un formulaire que ce site n'a pas encore déposé (sa liste n'a pas de réponse) est dit en attente ; avec Ona ou
    MoDa, chaque formulaire doit être réglé à la main dans .env."""
    kobo, forms = get_kobo(), enabled_forms()
    steps: list[CheckStep] = []
    if settings.KOBO_API == "kobotoolbox":
        steps = [CheckStep(f"{form.title}{NBSP}: en attente", True, NOT_IN_KOBO) for form in forms if not form.live_uid]
        forms = [form for form in forms if form.live_uid]
    if not forms:
        steps.append(CheckStep(OPERATION, False, NOTHING_IN_KOBO))
    else:
        checks = list(kobo.check(forms))
        steps += checks
        if all(step.ok for step in checks):
            steps += _trials(kobo, forms, keep, force, sleep)
        else:
            steps.append(CheckStep(OPERATION, False, FIX_FIRST))
    failed = [step for step in steps if not step.ok]
    KoboExchange.record(KoboExchange.WRITE, "", f"{OPERATION}{NBSP}: {len(steps) - len(failed)} étapes réussies sur {len(steps)}",
                        ok=not failed, detail=" ".join(f"{step.label}{NBSP}: {step.detail}" for step in failed), user=user)
    return steps
