"""Page « Partager » : le lien de l'application, son QR code et ce que chacun en fait.

Le lien vient du réglage PUBLIC_URL (hébergement durable, voir docs/DEPLOIEMENT.md) ou, pour la démonstration,
du tunnel rapide ouvert par METTRE_EN_LIGNE.bat : outils/mettre_en_ligne.py écrit instance/lien_public.txt.
Ce fichier n'est lu que par le serveur lancé avec PUBLIC_MODE=1 : un lien resté d'une ancienne séance ne compte pas.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import qrcode
from qrcode.constants import ERROR_CORRECT_M
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.shortcuts import render
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext

from core import permissions as perms

TUNNEL, HOSTED = "tunnel", "hosted"
MAX_LENGTH = 200
QR_BORDER = 2  # modules blancs autour du code, assez pour les lecteurs des téléphones
QR_COLOR = "#0B4A6E"
_TUNNEL_LINK = re.compile(r"^https://[a-z0-9-]+\.trycloudflare\.com/?$")
_https_url = URLValidator(schemes=["https"])


@dataclass(frozen=True)
class PublicLink:
    url: str
    source: str  # TUNNEL ou HOSTED

    @property
    def hosted(self) -> bool:
        return self.source == HOSTED


def _hosted_url() -> str:
    url = (settings.PUBLIC_URL or "").strip()
    if not url or len(url) > MAX_LENGTH:
        return ""
    try:
        _https_url(url)
    except ValidationError:
        return ""
    return url


def _tunnel_url() -> str:
    if not settings.PUBLIC_MODE:
        return ""
    try:
        url = settings.PUBLIC_LINK_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return url if _TUNNEL_LINK.match(url) else ""


def public_link() -> PublicLink | None:
    hosted = _hosted_url()
    if hosted:
        return PublicLink(hosted, HOSTED)
    tunnel = _tunnel_url()
    return PublicLink(tunnel, TUNNEL) if tunnel else None


def qr_svg(text: str) -> str:
    """QR code en SVG (bibliothèque qrcode), une ligne de chemin par suite de modules noirs."""
    code = qrcode.QRCode(border=QR_BORDER, error_correction=ERROR_CORRECT_M)
    code.add_data(text)
    code.make(fit=True)
    rows = code.get_matrix()
    size = len(rows)
    runs = []
    for y, row in enumerate(rows):
        x = 0
        while x < size:
            if not row[x]:
                x += 1
                continue
            start = x
            while x < size and row[x]:
                x += 1
            runs.append(f"M{start} {y}h{x - start}v1h-{x - start}z")
    return format_html(
        '<svg class="qr" viewBox="0 0 {0} {0}" role="img" aria-label="{4} {1}" '
        'xmlns="http://www.w3.org/2000/svg" shape-rendering="crispEdges">'
        '<rect width="{0}" height="{0}" fill="#fff"/><path d="{2}" fill="{3}"/></svg>',
        size, text, "".join(runs), QR_COLOR, gettext("QR code du lien"),
    )


@perms.allowed(perms.can_share)
def share(request):
    link = public_link()
    context = {
        "link": link,
        "qr": qr_svg(link.url) if link else "",
        "accounts_url": reverse("core:demo_accounts") if settings.DEMO_MODE else "",
    }
    return render(request, "core/partager.html", context)
