"""Application installable : manifeste, service worker (/sw.js) et page hors ligne."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.contrib.staticfiles import finders
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.utils import translation
from django.utils.cache import get_conditional_response
from django.utils.http import quote_etag
from django.views.decorators.http import require_GET

from core import brand, pwa
from core.language import FRENCH, SUPPORTED

BACKGROUND_COLOR = "#F2F4F0"


@login_not_required
@require_GET
def manifest(request):
    """Un manifeste par langue (?lang=en) : le navigateur le demande sans cookie, la page dit lequel."""
    language = request.GET.get("lang", FRENCH)
    language = language if language in SUPPORTED else FRENCH
    with translation.override(language):
        name, short_name = brand.app_names(settings.DEMO_MODE)
        description = f"ConvergeFood. {translation.gettext(brand.SLOGAN)}"
    suffix = brand.icon_suffix(settings.DEMO_MODE)
    data = {
        "id": "/",
        "name": name,
        "short_name": short_name,
        "description": description,
        "lang": language,
        "dir": "ltr",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "background_color": BACKGROUND_COLOR,
        "theme_color": brand.theme_color(settings.DEMO_MODE),
        "icons": [
            {"src": static(f"icons/pwa-192{suffix}.png"), "sizes": "192x192", "type": "image/png"},
            {"src": static(f"icons/pwa-512{suffix}.png"), "sizes": "512x512", "type": "image/png"},
            {"src": static(f"icons/pwa-maskable-512{suffix}.png"), "sizes": "512x512", "type": "image/png",
             "purpose": "maskable"},
        ],
    }
    return JsonResponse(data, content_type="application/manifest+json", json_dumps_params={"ensure_ascii": False})


@login_not_required
@require_GET
def service_worker(request):
    source = Path(finders.find("js/sw.js")).read_text(encoding="utf-8")
    values = {
        "__VERSION__": f"{settings.APP_VERSION}-{pwa.static_version()}",
        "__OFFLINE_URL__": pwa.OFFLINE_URL,
        "__KEPT_URL__": pwa.KEPT_URL,
        "__LOGIN_PATH__": settings.LOGIN_URL,
        "__PRECACHE__": json.dumps(pwa.precache_urls()),
        "__NEVER_CACHED__": json.dumps(pwa.NEVER_CACHED),
        "__START_FALLBACKS__": json.dumps(pwa.START_FALLBACKS),
    }
    for placeholder, value in values.items():
        source = source.replace(placeholder, value)
    response = HttpResponse(source, content_type="application/javascript; charset=utf-8")
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache"  # le navigateur vérifie la version à chaque ouverture
    response["ETag"] = quote_etag(hashlib.sha256(source.encode()).hexdigest()[:20])
    # Version inchangée : une réponse vide (304) au lieu du script entier, ce qui compte en 3G.
    return get_conditional_response(request, etag=response["ETag"], response=response)


@login_not_required
@require_GET
def offline(request):
    return render(request, "core/hors_ligne.html")


@login_not_required
@require_GET
def kept(request):
    """Montrée par le service worker quand un envoi est gardé sur le téléphone : sans donnée d'aucun compte."""
    return render(request, "core/envoi_garde.html")
