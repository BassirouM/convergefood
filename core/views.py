"""Pages communes : connexion, déconnexion, mot de passe, accueil selon le profil."""
from __future__ import annotations

import logging

from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_not_required
from django.shortcuts import redirect, render
from django.urls import NoReverseMatch, reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST
from django.utils.translation import gettext

from core import audit, dates, modules
from core import permissions as perms
from core.accounts import is_shared_test_account
from core.forms import FrenchPasswordChangeForm, LoginForm
from core.models import AuditEntry
from core.overview import overview

logger = logging.getLogger(__name__)


@method_decorator(login_not_required, name="dispatch")
class LoginView(auth_views.LoginView):
    template_name = "core/connexion.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


class LogoutView(auth_views.LogoutView):
    next_page = reverse_lazy("core:login")


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "core/mot_de_passe.html"
    form_class = FrenchPasswordChangeForm
    success_url = reverse_lazy("core:home")

    @method_decorator(sensitive_post_parameters())  # ce qui est tapé ne va jamais dans un rapport d'erreur
    def dispatch(self, request, *args, **kwargs):
        if is_shared_test_account(request.user):
            return render(request, "core/mot_de_passe_partage.html", status=403)
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        audit.record(AuditEntry.PASSWORD_CHANGED, actor=self.request.user, target=self.request.user)
        messages.success(self.request, gettext("Mot de passe modifié."))
        return response


def _first_url(*names: str) -> str | None:
    for name in names:
        try:
            return reverse(name)
        except NoReverseMatch:
            continue
    return None


def more(request):
    """Onglet « Plus » du téléphone : les rubriques qui ne tiennent pas dans les cinq onglets du bas."""
    if not perms.is_cooperative(request.user):
        return redirect("core:home")
    return render(request, "core/plus.html")


def home(request):
    """Accueil : l'espace coopérative pour un compte de coopérative ; sinon la vue d'ensemble de la plateforme
    (régions du projet, données Kobo, chiffres de chaque module, modules prévus)."""
    if perms.is_cooperative(request.user):
        return redirect(_first_url("registry:coop_home", "plans:coop_home", "plans:dashboard") or "plans:dashboard")
    return render(request, "core/accueil.html", {**overview(request.user), "at": dates.today(),
                                                 "todo": modules.todo_items(request.user)})


@perms.allowed(perms.can_view_modules)
def modules_page(request):
    """Les modules en service et prévus, pour les équipes, l'IT et les partenaires."""
    from core import references

    active = [{"module": module, "forms": [form.title for form in module.forms]}
              for module in modules.listed_modules() if module.enabled]
    planned = [{"module": module, "forms": []} for module in modules.planned_modules()]
    lists = ([{"label": reference.label, "count": reference.count()} for reference in references.references()]
             if perms.can_load_references(request.user) else [])
    return render(request, "core/modules.html", {"active": active, "planned": planned, "lists": lists})


def list_not_ready(request, title: str, what: str, back_url: str):
    """Formulaire sans sa liste de référence (base neuve) : dire quoi faire plutôt que l'ouvrir vide."""
    return render(request, "core/liste_absente.html", {
        "title": title, "what": what, "back_url": back_url, "can_load": perms.can_load_references(request.user)})


@require_POST
@perms.allowed(perms.can_load_references)
def load_references(request):
    """Bouton du super administrateur : ajoute les listes de référence qui manquent (comme `charger_referentiels`)."""
    from core import references

    added = [f"{count}\u00a0{reference.label}" for reference, count in references.load_all() if count]
    logger.info("Listes de référence chargées par %s : %s.", request.user.get_username(), ", ".join(added) or "rien")
    messages.success(request, f"Listes de référence chargées\u00a0: {', '.join(added)}." if added
                     else "Listes de référence déjà chargées\u00a0: rien à ajouter.")
    return redirect(reverse("core:modules") + "#referentiels")
