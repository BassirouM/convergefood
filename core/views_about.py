"""Page « À propos et code source » et archive du code, ouvertes à tous (code source ouvert)."""
from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import render
from django.utils.translation import gettext, gettext_lazy

from core.source import head_commit, head_day, prepared_archive, source_archive
from core.templatetags.fr import english

LICENSE_NAME = "MIT"
NBSP = chr(160)


@dataclass(frozen=True)
class Component:
    name: str
    role: str
    license: str


COMPONENTS = (
    Component("Django", gettext_lazy("Cadre de l'application web"), "BSD"),
    Component("waitress", gettext_lazy("Serveur web"), "ZPL 2.1"),
    Component("WhiteNoise", gettext_lazy("Envoi des styles, scripts et images"), "MIT"),
    Component("openpyxl", gettext_lazy("Exports Excel"), "MIT"),
    Component("python-docx", gettext_lazy("Documents Word"), "MIT"),
    Component("qrcode", gettext_lazy("QR code du lien à partager"), "BSD"),
    Component("Pillow", gettext_lazy("Photos des visites"), "MIT-CMU"),
    Component("requests", gettext_lazy("Échanges avec l'API de Kobo"), "Apache 2.0"),
    Component("python-dotenv", gettext_lazy("Réglages locaux (fichier .env)"), "BSD"),
    Component("Atkinson Hyperlegible", gettext_lazy("Police de caractères lisible sur petit écran"), "SIL OFL 1.1"),
    Component("Lucide", gettext_lazy("Icônes"), "ISC"),
)


SHORT_COMMIT = 7  # comme sur GitHub : le même début d'identifiant se lit sur les deux sites


def _size_label(size: int) -> str:
    if english():
        return f"{size / 1_000_000:.1f}{NBSP}MB"
    return f"{size / 1_000_000:.1f}".replace(".", ",") + f"{NBSP}Mo"


def _archive_size() -> str:
    archive = source_archive(settings.APP_VERSION)
    return _size_label(len(archive)) if archive else ""


@login_not_required
def about(request):
    context = {
        "version": settings.APP_VERSION,
        "code_commit": head_commit()[:SHORT_COMMIT],
        "code_day": head_day(),
        "license_name": LICENSE_NAME,
        "archive_size": _archive_size(),
        "components": COMPONENTS,
    }
    return render(request, "core/a_propos.html", context)


@login_not_required
def source_download(request):
    version = settings.APP_VERSION
    prepared = prepared_archive()
    if prepared is not None:
        response = FileResponse(prepared.open("rb"), content_type="application/zip")
    else:
        archive = source_archive(version)
        if archive is None:
            raise Http404(gettext("Archive du code indisponible sur cette installation."))
        response = HttpResponse(archive, content_type="application/zip")
    response["Content-Disposition"] = f'attachment; filename="convergefood-{version}-code-source.zip"'
    return response
