"""Réponse de l'API Kobo simulée : même format et même pagination que l'API v2 de Kobo ; forme Ona à côté."""
from __future__ import annotations

from kobo.formats import STATUS_FROM_UID
from kobo.http import ONA_REVIEW_CODES

DEFAULT_LIMIT = 100
MAX_LIMIT = 1000
MEDIA_PATH = "/kobo-mock/media/"


def _with_photo_links(payload: dict, prefix: str) -> dict:
    """Dans le Kobo simulé, une photo est rangée sous « dossier/nom » ; par HTTP, on donne son adresse."""
    attachments = [{**item, "download_url": f"{prefix}{item.get('download_url', '')}"}
                   for item in payload.get("_attachments") or [] if isinstance(item, dict)]
    return {**payload, "_attachments": attachments}


def served_payload(payload: dict, request) -> dict:
    """Une soumission telle que KoboToolbox la sert : adresse complète des photos."""
    return _with_photo_links(payload, request.build_absolute_uri(MEDIA_PATH))


def ona_payload(payload: dict) -> dict:
    """La même soumission telle qu'Ona la sert : revue sous forme de code, adresse des photos sans le serveur."""
    row = _with_photo_links(payload, MEDIA_PATH)
    record = row.pop("_validation_status", None) or {}
    status = STATUS_FROM_UID.get(str(record.get("uid", ""))) if isinstance(record, dict) else None
    if status:
        row["_review_status"] = ONA_REVIEW_CODES[status]
    return row


def _number(request, name: str, default: int) -> int:
    try:
        return int(request.GET.get(name, default))
    except (TypeError, ValueError):
        return default


def data_page(request, queryset) -> dict:
    """`count`, `next`, `previous`, `results` ; paramètres `limit` et `start` comme dans Kobo."""
    limit = min(max(_number(request, "limit", DEFAULT_LIMIT), 1), MAX_LIMIT)
    start = max(_number(request, "start", 0), 0)
    count = queryset.count()
    rows = list(queryset.order_by("kobo_id")[start:start + limit])

    def link(position: int) -> str:
        query = request.GET.copy()
        query["start"] = str(position)
        query["limit"] = str(limit)
        return request.build_absolute_uri(f"{request.path}?{query.urlencode()}")

    return {
        "count": count,
        "next": link(start + limit) if start + limit < count else None,
        "previous": link(max(start - limit, 0)) if start > 0 else None,
        "results": [served_payload(row.payload, request) for row in rows],
    }
