"""Intergiciels de la plateforme.

- Compression des pages : indispensable sur un réseau 3G.
- Garde d'accès : un compte connecté sans accès aux données (membre en attente, accès retiré, compte sans profil)
  ne voit que la page d'attente, la déconnexion et le changement de mot de passe.
"""
from __future__ import annotations

from django.middleware.gzip import GZipMiddleware
from django.shortcuts import redirect

from core import permissions as perms

PENDING_URL = "/acces-en-attente/"
OPEN_PREFIXES = (
    PENDING_URL, "/deconnexion/", "/mot-de-passe/", "/connexion/", "/demander-un-acces/", "/demo/connexion-rapide/",
    "/hors-ligne/", "/manifest.webmanifest", "/sw.js", "/static/", "/admin/", "/a-propos/", "/langue/",
)


class TextGZipMiddleware(GZipMiddleware):
    """Compresse les pages et les autres textes. Les photos, les PDF, les fichiers Excel et les archives sont
    déjà compressés : ils passent tels quels."""

    TEXT_TYPES = ("text/", "application/json", "application/javascript", "application/manifest+json",
                  "application/xml", "image/svg+xml")

    def process_response(self, request, response):
        if not response.headers.get("Content-Type", "").startswith(self.TEXT_TYPES):
            return response
        return super().process_response(request, response)


class BrowserFeaturesMiddleware:
    """Coupe les fonctions du téléphone que l'application n'utilise jamais : position, micro, caméra en direct.
    Prendre une photo de preuve passe par l'appareil photo du téléphone, qui n'en dépend pas."""

    POLICY = "geolocation=(), microphone=(), camera=(), payment=(), usb=()"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Permissions-Policy", self.POLICY)
        return response


class AccessGateMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if (user is not None and user.is_authenticated and not request.path.startswith(OPEN_PREFIXES)
                and not perms.has_data_access(user)):
            return redirect(PENDING_URL)
        return self.get_response(request)
