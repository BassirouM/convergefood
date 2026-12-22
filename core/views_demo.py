"""Démonstration : connexion rapide, liste des comptes de test, remise à zéro.

La connexion rapide n'ouvre que les 21 comptes de test connus (jamais un compte créé à part) ;
avec le lien public (PUBLIC_MODE=1), elle n'ouvre pas les comptes d'administration.
"""
from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_not_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_http_methods, require_POST

from core import permissions as perms
from core.accounts import account_rows, all_demo_usernames
from core.demo import DemoRefused, run_demo_setup
from core.network import hosted

# Les profils proposés sur la page de connexion et dans « Changer de profil ».
_QUICK_ACCOUNTS = (
    {"username": "suivi.maroua", "label": gettext_lazy("Sous-bureau de Maroua"), "icon": "tableau-de-bord"},
    {"username": "lecteur", "label": gettext_lazy("Lecteur"), "icon": "voir"},
    {"username": "admin.fao", "label": gettext_lazy("Administrateur des contenus FAO"), "icon": "message"},
    {"username": "minader", "label": gettext_lazy("MINADER (lecture)"), "icon": "voir"},
    {"username": "agent.a", "label": gettext_lazy("Agent du partenaire A"), "icon": "utilisateur"},
    {"username": "agent.b", "label": gettext_lazy("Agent du partenaire B"), "icon": "utilisateur"},
    {"username": "coop.esp", "label": gettext_lazy("Coopérative Espoir (administrateur)"), "icon": "cooperative"},
    {"username": "membre.esp", "label": gettext_lazy("Membre de la coopérative Espoir"), "icon": "voir"},
    {"username": "admin", "label": gettext_lazy("Administrateur"), "icon": "reglages"},
)
ADMIN_USERNAMES = {"admin"}


def quick_login_enabled() -> bool:
    """Jamais sur une adresse durable : un clic y ouvrirait un compte à n'importe quel visiteur."""
    return bool(settings.DEMO_MODE and settings.DEMO_QUICK_LOGIN) and not hosted()


def quick_login_allowed(username: str) -> bool:
    if not quick_login_enabled() or username not in all_demo_usernames():
        return False
    return not (settings.PUBLIC_MODE and username in ADMIN_USERNAMES)


def quick_accounts() -> tuple[dict, ...]:
    return tuple(account for account in _QUICK_ACCOUNTS if quick_login_allowed(account["username"]))


QUICK_ACCOUNTS = _QUICK_ACCOUNTS


def _safe_next(request) -> str:
    target = request.POST.get("next") or request.GET.get("next") or ""
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return target
    return ""


@login_not_required
@require_POST
def quick_login(request, username: str):
    """Ouvre une session avec un compte de test (POST protégé par CSRF)."""
    if not quick_login_allowed(username):
        raise Http404("Connexion rapide indisponible pour ce compte.")
    user = get_user_model().objects.filter(username=username, is_active=True).first()
    if user is None or (settings.PUBLIC_MODE and (user.is_staff or user.is_superuser)):
        messages.error(request, "Ce compte de démonstration n'existe pas. Réinitialisez la démonstration.")
        return redirect("core:login")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect(_safe_next(request) or "core:home")


@login_not_required
def demo_accounts(request):
    """Les comptes de test, avec un bouton de connexion rapide pour chacun."""
    if not quick_login_enabled():
        raise Http404("Connexion rapide désactivée.")
    allowed = set(all_demo_usernames())
    rows = [
        {"row": row, "quick": quick_login_allowed(row.username)}
        for row in account_rows()
        if row.username in allowed
    ]
    return render(request, "core/comptes_demo.html", {"accounts": rows})


@require_http_methods(["GET", "POST"])
@perms.allowed(perms.can_reset_demo)
def demo_reset(request):
    """« Réinitialiser les données » : confirmation, puis rechargement complet.
    Les comptes de test sont recréés : la personne est reconnectée avec le même identifiant."""
    if request.method == "GET":
        return render(request, "core/reinitialiser.html")
    username = request.user.username
    try:
        run_demo_setup(reset=True)
    except DemoRefused as error:
        messages.error(request, str(error))
        return redirect("core:demo_reset")
    user = get_user_model().objects.filter(username=username, is_active=True).first()
    if user is None:
        return redirect("core:login")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    messages.success(request, "Données réinitialisées : tout est revenu à l'état du lundi 19 avril 2027.")
    return redirect("core:home")

