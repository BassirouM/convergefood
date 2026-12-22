"""Page de démonstration /demo/courriels/ : les courriels écrits dans instance/courriels/, vus comme sur un téléphone."""
from __future__ import annotations

from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.views.decorators.http import require_GET, require_POST
from django.utils.translation import gettext

from core import permissions as perms
from core.permissions import allowed
from digest import outbox
from digest.mail import writes_files
from digest.services import build_weekly_digest, send_digest


def demo_only(view):
    """Hors démonstration (DEMO_MODE=0), ces pages n'existent pas : 404, avant même le contrôle des droits."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not settings.DEMO_MODE:
            raise Http404(gettext("Page réservée à la démonstration."))
        return view(request, *args, **kwargs)

    return wrapper


PREVIEW_STYLE = "html{scrollbar-width:none}html::-webkit-scrollbar{display:none}"


def _preview(html: str) -> str:
    """Aperçu seulement : police de l'application et barre de défilement masquée, comme sur un téléphone.
    Le courriel envoyé, lui, ne charge rien d'extérieur."""
    extra = f'<link rel="stylesheet" href="{static("fonts/fonts.css")}"><style>{PREVIEW_STYLE}</style>'
    return html.replace("</head>", extra + "</head>", 1)


@demo_only
@require_GET
@allowed(perms.can_view_emails)
def emails(request):
    items = outbox.sent_emails()
    name = request.GET.get("f", "")
    current = outbox.find(name, items) if name else (items[0] if items else None)
    if name and current is None:
        raise Http404(gettext("Courriel introuvable."))
    if current is not None and request.GET.get("format") == "eml":
        return FileResponse(current.path.open("rb"), as_attachment=True, filename=current.name,
                            content_type="message/rfc822")
    return render(request, "digest/courriels.html", {
        "items": items,
        "current": current,
        "preview": _preview(current.html) if current else "",
        "can_send": perms.can_send_digest(request.user),
        "writes_files": writes_files(),
    })


@demo_only
@require_POST
@allowed(perms.can_send_digest)
def send_now(request):
    digest = build_weekly_digest()
    sent = send_digest(digest)
    if sent:
        messages.success(request, f"Courriel du lundi envoyé à {sent} destinataire{'s' if sent > 1 else ''} : « {digest.subject} ».")
    else:
        messages.warning(request, gettext("Courriel non envoyé : aucun compte du sous-bureau ni d'agence n'a d'adresse."))
    return redirect("digest:emails")
