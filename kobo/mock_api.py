"""API Kobo simulée (démonstration seulement, jeton exigé) : mêmes adresses et mêmes formats que le vrai serveur.

Deux dialectes, pour essayer la liaison sans compte externe :
- KoboToolbox, API v2 : `kobo-mock/api/v2/assets/<uid>/…` ;
- Ona, API v1, la technologie de MoDa au PAM : `kobo-mock/api/v1/forms/<numéro>` et `kobo-mock/api/v1/data/<numéro>`.
Une saisie arrive au format OpenRosa, celui des téléphones : `kobo-mock/submission` (KoboToolbox) ou
`kobo-mock/api/v1/submissions` (Ona). Les photos (`kobo-mock/media/…`) sont communes.
"""
from __future__ import annotations

import mimetypes
from functools import wraps
from xml.etree import ElementTree
from xml.sax.saxutils import escape

from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.http import Http404, HttpResponse, JsonResponse
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.network import behind_relay
from kobo.formats import STATUS_FROM_UID, KoboError
from kobo.http import MAX_ATTACHMENT_BYTES, ONA_REVIEW
from kobo.models import MockSubmission
from kobo.parsing import json_body
from kobo.registry import KoboForm, form_for_id_string, form_for_mock_form_id, form_for_mock_uid, form_for_mock_uuid
from kobo.serializers import DEFAULT_LIMIT, MAX_LIMIT, data_page, ona_payload
from kobo.simulation import INSTANCE_KEY, build_payload, save_attachment
from kobo.sources import MockKobo

DEFAULT_MOCK_TOKEN = "demo-token"  # publié dans .env.exemple : jamais accepté en ligne (lien public, adresse durable)
API_ACCOUNT = "api"  # le compte du jeton : c'est lui que Kobo note comme auteur d'une écriture par l'API
MAX_XML_BYTES = 256 * 1024  # une soumission sans photo pèse quelques kilo-octets
MAX_FILES = 4  # fichiers joints à une soumission ; nos formulaires en demandent un au plus
XML_PART = "xml_submission_file"


def _refusal(request, write: bool) -> JsonResponse | None:
    if not settings.DEMO_MODE:
        raise Http404("API Kobo simulée désactivée.")
    given = request.headers.get("Authorization", "")
    if not given:
        return JsonResponse({"detail": "Authentication credentials were not provided."}, status=401)
    if not constant_time_compare(given, f"Token {settings.KOBO_MOCK_TOKEN}"):
        return JsonResponse({"detail": "Invalid token."}, status=401)
    if settings.PUBLIC_MODE and write:
        return JsonResponse({"detail": "Écriture fermée pendant la mise en ligne publique."}, status=403)
    if behind_relay() and settings.KOBO_MOCK_TOKEN == DEFAULT_MOCK_TOKEN:
        return JsonResponse({"detail": "Jeton de démonstration refusé en ligne : réglez KOBO_MOCK_TOKEN."}, status=403)
    return None


def simulated_api(write: bool = False):
    """Vue de l'API simulée : démonstration seulement, jeton exigé, sans session.
    Sur le lien public : lecture seule. En ligne (lien public ou adresse durable) : pas avec le jeton publié."""

    def decorate(view):
        @login_not_required
        @wraps(view)
        def guarded(request, *args, **kwargs):
            return _refusal(request, write) or view(request, *args, **kwargs)

        return guarded

    return decorate


def _json(data, status: int = 200) -> JsonResponse:
    return JsonResponse(data, status=status, safe=False, json_dumps_params={"ensure_ascii": False})


def _not_found() -> JsonResponse:
    return _json({"detail": "Not found."}, 404)


def form_questions(form: KoboForm) -> list[str]:
    return list(form.fields)


def _survey(form: KoboForm) -> list[dict]:
    return [{"name": name, "type": "image" if name == "photo" else "text"} for name in form_questions(form)]


def _count(form: KoboForm) -> int:
    return MockSubmission.objects.filter(asset_uid=form.mock_uid).count()


def _number(request, name: str, default: int) -> int:
    try:
        return int(request.GET.get(name, default))
    except (TypeError, ValueError):
        return default


# --- Commun aux deux dialectes -----------------------------------------------------------------------------


def _openrosa(message: str, status: int) -> HttpResponse:
    body = ('<?xml version="1.0" encoding="utf-8"?><OpenRosaResponse xmlns="http://openrosa.org/http/response">'
            f"<message>{escape(message)}</message></OpenRosaResponse>")
    return HttpResponse(body, status=status, content_type="text/xml; charset=utf-8", headers={"X-OpenRosa-Version": "1.0"})


def _read_submission(upload) -> tuple[str, dict[str, str]] | None:
    """(identifiant porté par la racine, réponses à plat) d'un fichier OpenRosa ; None s'il est illisible."""
    if upload is None or upload.size > MAX_XML_BYTES:
        return None
    data = upload.read()
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:  # un envoi normal ne déclare aucune entité
        return None
    try:
        data.decode("utf-8")
        root = ElementTree.fromstring(data)
    except (UnicodeDecodeError, ElementTree.ParseError):
        return None
    answers: dict[str, str] = {}

    def walk(node, path: tuple[str, ...]) -> None:
        for child in node:
            name = child.tag.rpartition("}")[2]
            if len(child):
                walk(child, (*path, name))
            elif (child.text or "").strip():
                answers["/".join([*path, name])] = child.text.strip()

    walk(root, ())
    return root.get("id", ""), answers


def _receive(request, by_name: bool) -> HttpResponse:
    """Range une soumission OpenRosa. Le formulaire est reconnu à son identifiant unique (« formhub/uuid ») ; Ona
    accepte aussi son nom. Une soumission déjà reçue sous le même numéro unique n'est pas gardée deux fois (202)."""
    read = _read_submission(request.FILES.get(XML_PART))
    uploads = [upload for name, upload in request.FILES.items() if name != XML_PART]
    if read is None or len(uploads) > MAX_FILES or any(upload.size > MAX_ATTACHMENT_BYTES for upload in uploads):
        return _openrosa("Soumission illisible.", 400)
    root_id, answers = read
    form = form_for_mock_uuid(answers.pop("formhub/uuid", "")) or (form_for_id_string(root_id) if by_name else None)
    if form is None:
        return _openrosa("Formulaire introuvable.", 404)
    uid = answers.pop(INSTANCE_KEY, "").removeprefix("uuid:")
    stored = MockSubmission.objects.filter(asset_uid=form.mock_uid)
    if uid and stored.filter(**{f"payload__{INSTANCE_KEY}": f"uuid:{uid}"}).exists():
        return _openrosa("Duplicate submission", 202)
    kobo = MockKobo()
    fields = {key: value for key, value in answers.items() if not key.startswith("_")}
    kobo_id = kobo.next_id(form)
    # Comme Kobo : un fichier joint appartient à la question dont la réponse porte son nom.
    questions = {value: key for key, value in fields.items()}
    attachments = [save_attachment(kobo_id, API_ACCOUNT, upload, questions.get(upload.name, ""))[1] for upload in uploads]
    kobo.submit(form, build_payload(form, API_ACCOUNT, fields, kobo_id, attachments, uid=uid or None))
    return _openrosa("Successful submission.", 201)


@csrf_exempt
@require_POST
@simulated_api(write=True)
def openrosa_submission(request):
    """Dialecte KoboToolbox : l'adresse où les téléphones envoient leurs soumissions."""
    return _receive(request, by_name=False)


@csrf_exempt
@require_POST
@simulated_api(write=True)
def ona_submissions(request):
    """Dialecte Ona : même format, et le formulaire peut être désigné par son nom."""
    return _receive(request, by_name=True)


@require_GET
@simulated_api()
def media(request, folder: str, name: str):
    """Photo d'une soumission, servie avec le jeton comme dans Kobo."""
    content = MockKobo().attachment({"download_url": f"{folder}/{name}"})
    if content is None:
        return _not_found()
    return HttpResponse(content, content_type=mimetypes.guess_type(name)[0] or "application/octet-stream")


# --- Dialecte KoboToolbox (API v2) ----------------------------------------------------------------------------


@require_GET
@simulated_api()
def asset(request, uid: str):
    """Description d'un formulaire : son titre, le nombre de soumissions, ses questions."""
    form = form_for_mock_uid(uid)
    if form is None:
        return _not_found()
    return _json({"uid": form.mock_uid, "name": form.kobo_title, "deployment__active": True,
                  "deployment__uuid": form.mock_uuid, "deployment__submission_count": _count(form),
                  "content": {"survey": _survey(form)}})


@require_GET
@simulated_api()
def mock_data(request, uid: str):
    form = form_for_mock_uid(uid)
    if form is None:
        return _not_found()
    return _json(data_page(request, MockSubmission.objects.filter(asset_uid=form.mock_uid)))


def _deleted(form: KoboForm | None, kobo_id: int) -> HttpResponse:
    try:
        if form is None:
            raise KoboError("Formulaire introuvable.")
        MockKobo().delete_submission(form, kobo_id)
    except KoboError:
        return _not_found()
    return HttpResponse(status=204)


@csrf_exempt
@require_http_methods(["DELETE"])
@simulated_api(write=True)
def mock_submission(request, uid: str, kobo_id: int):
    """Suppression d'une soumission (dialecte KoboToolbox)."""
    return _deleted(form_for_mock_uid(uid), kobo_id)


@csrf_exempt
@require_http_methods(["PATCH"])
@simulated_api(write=True)
def mock_validation_status(request, uid: str, kobo_id: int):
    form = form_for_mock_uid(uid)
    status = STATUS_FROM_UID.get(str((json_body(request) or {}).get("validation_status.uid", "")))
    if form is None or status is None:
        return _json({"detail": "Invalid validation status."}, 400)
    try:
        return _json(MockKobo().set_validation_status(form, kobo_id, status, API_ACCOUNT))
    except KoboError:
        return _not_found()


# --- Dialecte Ona (API v1), la technologie de MoDa ------------------------------------------------------------


@require_GET
@simulated_api()
def ona_form(request, form_id: int):
    form = form_for_mock_form_id(form_id)
    if form is None:
        return _not_found()
    return _json({"formid": form.mock_form_id, "id_string": form.id_string, "uuid": form.mock_uuid,
                  "title": form.title, "num_of_submissions": _count(form)})


@require_GET
@simulated_api()
def ona_form_json(request, form_id: int):
    form = form_for_mock_form_id(form_id)
    if form is None:
        return _not_found()
    return _json({"name": form.id_string, "title": form.title, "type": "survey", "children": _survey(form)})


@require_GET
@simulated_api()
def ona_data(request, form_id: int):
    """Un tableau de soumissions, pages numérotées à partir de 1 (`page`, `page_size`)."""
    form = form_for_mock_form_id(form_id)
    if form is None:
        return _not_found()
    size = min(max(_number(request, "page_size", DEFAULT_LIMIT), 1), MAX_LIMIT)
    page = _number(request, "page", 1)
    start = (page - 1) * size
    rows = MockSubmission.objects.filter(asset_uid=form.mock_uid).order_by("kobo_id")[start:start + size] if page >= 1 else []
    if page < 1 or (page > 1 and not rows):
        return _json({"detail": "Invalid page."}, 404)
    return _json([ona_payload(row.payload) for row in rows])


@csrf_exempt
@require_http_methods(["DELETE"])
@simulated_api(write=True)
def ona_submission(request, form_id: int, kobo_id: int):
    """Suppression d'une soumission (dialecte Ona)."""
    return _deleted(form_for_mock_form_id(form_id), kobo_id)


@csrf_exempt
@require_POST
@simulated_api(write=True)
def ona_review(request):
    """Revue d'une soumission : {"instance": numéro, "status": "1" | "2" | "3", "note": "…"}."""
    data = json_body(request) or {}
    status = ONA_REVIEW.get(str(data.get("status", "")))
    instance = str(data.get("instance", ""))
    row = MockSubmission.objects.filter(kobo_id=int(instance)).first() if instance.isdigit() else None
    form = form_for_mock_uid(row.asset_uid) if row else None
    if status is None or form is None:
        return _json({"detail": "Invalid review."}, 400)
    MockKobo().set_validation_status(form, row.kobo_id, status, API_ACCOUNT)
    return _json({"instance": row.kobo_id, "status": str(data["status"]), "note": str(data.get("note", ""))}, 201)
