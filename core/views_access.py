"""Pages d'accès : demande (publique), attente, « Membres et accès » ou « Comptes et accès », décisions,
code à usage unique, ajout d'un membre, création, désactivation et réactivation d'un compte."""
from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_not_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from django.utils.translation import gettext, gettext_lazy

from core import access, audit, codes, network, throttle
from core import permissions as perms
from core.forms import AccessRequestForm
from core.forms_accounts import EMPTY_DETAILS, AccountForm, MemberForm
from core.models import AccessRequest, AuditEntry
from core.templatetags.fr import english

LIMIT_SECONDS = 3600
ACCESS_SCOPE = "demande-acces"
SEARCH_MAX = 80
CREATION_FAILED = gettext_lazy("Ce compte n'a pas pu être créé : l'identifiant, ou l'administrateur de cette coopérative, vient d'être pris. Vérifiez, puis recommencez.")


def _too_many(request) -> bool:
    return throttle.count(ACCESS_SCOPE, network.client_ip(request)) >= settings.ACCESS_REQUEST_LIMIT


def _count_attempt(request) -> None:
    throttle.hit(ACCESS_SCOPE, network.client_ip(request), LIMIT_SECONDS)


@login_not_required
def request_access(request):
    """Un membre qui installe l'application demande l'accès : compte créé sans aucun droit, puis page d'attente."""
    if request.user.is_authenticated:
        return redirect("core:home")
    if request.method == "POST" and _too_many(request):
        return render(request, "core/demander_acces.html", {"form": AccessRequestForm(), "limited": True}, status=429)
    form = AccessRequestForm(request.POST or None)
    if request.method == "POST":
        _count_attempt(request)
        if form.is_valid():
            data = form.cleaned_data
            user = access.create_request(cooperative=data["cooperative"], display_name=data["display_name"],
                                         username=data["username"], password=data["password1"])
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            return redirect("core:access_pending")
    return render(request, "core/demander_acces.html", {"form": form})


def access_pending(request):
    """Ce que voit un compte sans accès : l'état de sa demande, et qui doit répondre."""
    if perms.has_data_access(request.user):
        return redirect("core:home")
    access_request = AccessRequest.objects.filter(user=request.user).select_related("cooperative").first()
    return render(request, "core/acces_en_attente.html", {"access_request": access_request})


def _search_text(raw: str) -> str:
    return " ".join(raw.split())[:SEARCH_MAX]


def _back_to_access(request):
    """Retour à la page des comptes, avec la recherche en cours : le super administrateur ne la retape pas."""
    query = _search_text(request.POST.get("q", ""))
    url = reverse("core:access")
    return redirect(f"{url}?{urlencode({'q': query})}" if query else url)


def _where(profile, access_request) -> str:
    """Rattachement du compte, pour le super administrateur qui voit tous les comptes."""
    if profile is None:
        return ""
    if profile.cooperative_id:
        return gettext("coopérative %(name)s") % {"name": profile.cooperative.name}
    if profile.role == perms.MEMBRE and access_request is not None:
        return gettext("coopérative %(name)s") % {"name": access_request.cooperative.name}
    if profile.role == perms.AGENT and profile.partner_id:
        return profile.partner.name
    return profile.get_organization_display() if profile.organization else ""


def account_summary(profile) -> str:
    """Une phrase sur le compte créé : son profil et ce qu'il voit."""
    if profile.role in perms.COOP_ROLES and profile.cooperative_id:
        if profile.role == perms.COOPERATIVE:
            return gettext("Administrateur de la coopérative %(name)s.") % {"name": profile.cooperative.name}
        return gettext("Membre de la coopérative %(name)s, en lecture seule.") % {
            "name": profile.cooperative.name}
    if profile.role == perms.AGENT and profile.partner_id:
        partner = profile.partner.name
        partner = partner if english() else partner[:1].lower() + partner[1:]
        return gettext("Agent de terrain du %(partner)s, en consultation.") % {"partner": partner}
    if profile.role == perms.LECTEUR:
        agency = f" ({profile.get_organization_display()})" if profile.organization else ""
        return gettext("Agence ou institution%(agency)s, en lecture seule.") % {"agency": agency}
    if profile.role == perms.AGENCY_ADMIN:
        return gettext("Administrateur des contenus de l'agence %(agency)s, publiés après validation de la coordination.") % {
            "agency": profile.get_organization_display()}
    if profile.role == perms.AGENT:
        return gettext("Agent de terrain, en consultation.")
    return f"{profile.get_role_display()}."


def _actions(user, account, profile, super_admin: bool) -> list:
    """Décisions d'accès possibles : seulement pour un membre de coopérative actif, jamais pour soi-même."""
    if profile is None or account.pk == user.pk or profile.role != perms.MEMBRE or not account.is_active:
        return []
    if profile.cooperative_id:
        names = [access.REVOKE] + ([access.ADMINISTRATOR, access.ALL] if super_admin else [])
    else:
        names = [access.ACCEPT, access.REFUSE] + ([access.ALL] if super_admin else [])
    return [(name, *access.ACTION_BUTTONS[name]) for name in names]


def _decision_rows(user, accounts):
    """Actions proposées pour chaque compte, selon le profil de celui qui regarde."""
    super_admin = perms.can_grant_all_cooperatives(user)
    rows = []
    for account in accounts:
        profile = getattr(account, "profile", None)
        access_request = getattr(account, "access_request", None)
        # Un code sert à un compte qui a un accès : pas à un membre dont la demande attend ou a été refusée.
        has_access = profile is not None and (bool(profile.cooperative_id) or profile.role not in perms.COOP_ROLES)
        rows.append({
            "account": account, "profile": profile, "request": access_request,
            "where": _where(profile, access_request),
            "actions": _actions(user, account, profile, super_admin),
            "give_code": has_access and perms.can_give_code(user, account),
            "disable": super_admin and account.is_active and account.pk != user.pk,
            "enable": super_admin and not account.is_active,
        })
    return rows


@perms.allowed(perms.can_manage_access)
def access_page(request):
    """« Membres et accès » : l'administrateur voit sa coopérative. « Comptes et accès » : le super administrateur
    voit tous les comptes, par profil, peut les chercher, en créer, les désactiver ou les réactiver."""
    super_admin = perms.can_grant_all_cooperatives(request.user)
    query = _search_text(request.GET.get("q", "")) if super_admin else ""
    cooperatives = perms.access_cooperatives(request.user)
    attached, asking = access.coop_accounts(cooperatives, query)
    pending = [account for account in asking if account.access_request.status == AccessRequest.PENDING]
    closed = [account for account in asking if account.access_request.status != AccessRequest.PENDING]
    context = {
        "own_cooperative": None if super_admin else cooperatives.first(),
        "pending_rows": _decision_rows(request.user, pending),
        "member_rows": _decision_rows(request.user, attached),
        "closed_rows": _decision_rows(request.user, closed),
        "super_admin": super_admin,
        "query": query,
    }
    if super_admin:
        groups = [(label, _decision_rows(request.user, users)) for label, users in access.staff_groups(query) if users]
        disabled = _decision_rows(request.user, access.disabled_accounts(query))
        context.update(staff_groups=groups, disabled_rows=disabled,
                       nothing_found=bool(query) and not (pending or attached or closed or groups or disabled))
    return render(request, "core/acces.html", context)


@never_cache
@perms.allowed(perms.can_manage_access)
def add_account(request):
    """« Ajouter un membre » (administrateur de la coopérative) ou « Créer un compte » (super administrateur).
    Le compte naît sans mot de passe ; la page suivante montre une seule fois son code de premier accès."""
    super_admin = perms.can_grant_all_cooperatives(request.user)
    own = None if super_admin else perms.access_cooperatives(request.user).first()
    form = (AccountForm if super_admin else MemberForm)(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        details = ({name: data[name] for name in ("role", *EMPTY_DETAILS)} if super_admin
                   else {"role": perms.MEMBRE, "cooperative": own})
        try:
            account = access.create_account(by=request.user, display_name=data["display_name"],
                                            username=data["username"], email=data["email"], **details)
        except IntegrityError:
            form.add_error(None, CREATION_FAILED)
        else:
            return render(request, "core/compte_cree.html", {
                "account": account, "summary": account_summary(account.profile),
                "code": codes.spaced(codes.issue(account, by=request.user)),
                "validity_days": codes.GIVEN_VALIDITY.days, "super_admin": super_admin, "own_cooperative": own,
            })
    return render(request, "core/compte_ajouter.html", {
        "form": form, "groups": form.groups() if super_admin else None,
        "super_admin": super_admin, "own_cooperative": own,
    })


@perms.allowed(perms.can_manage_access)
def journal(request):
    """« Journal des accès » : tout pour le super administrateur ; sa coopérative pour son administrateur."""
    super_admin = perms.can_grant_all_cooperatives(request.user)
    query = _search_text(request.GET.get("q", "")) if super_admin else ""
    entries = audit.entries_for(request.user, query)
    return render(request, "core/journal.html", {
        "rows": [{"entry": entry, "sentence": audit.sentence(entry)} for entry in entries],
        "super_admin": super_admin, "query": query, "limit": audit.LIMIT,
        "own_cooperative": None if super_admin else perms.access_cooperatives(request.user).first(),
    })


@require_POST
@perms.allowed(perms.can_grant_all_cooperatives)
def account_state(request, user_id: int, state: str):
    """« Désactiver » ou « Réactiver » un compte : super administrateur seulement, jamais son propre compte."""
    if state not in access.ACCOUNT_STATES:
        raise Http404(gettext("Action inconnue."))
    target = get_object_or_404(get_user_model().objects.select_related("profile"), pk=user_id)
    if target.pk == request.user.pk:
        raise Http404(gettext("Compte introuvable."))
    messages.success(request, access.set_active(target, access.ACCOUNT_STATES[state], request.user))
    return _back_to_access(request)


@require_POST
@perms.allowed(perms.can_manage_access)
def access_action(request, user_id: int, action: str):
    if action not in access.ACTIONS:
        raise Http404(gettext("Action inconnue."))
    if action in access.SUPER_ADMIN_ACTIONS and not perms.can_grant_all_cooperatives(request.user):
        raise PermissionDenied(gettext("Seul le super administrateur peut le faire."))
    target = get_object_or_404(get_user_model().objects.select_related("profile"), pk=user_id, is_active=True)
    cooperative = access.target_cooperative(target)
    profile = getattr(target, "profile", None)
    # Hors de son périmètre, ou un compte qui n'est pas un membre (soi-même, un administrateur) : 404.
    if (cooperative is None or profile is None or profile.role != perms.MEMBRE
            or not perms.can_manage_access(request.user, cooperative)):
        raise Http404(gettext("Compte introuvable."))
    try:
        messages.success(request, access.apply(action, target, request.user))
    except access.AccessError as error:
        messages.warning(request, str(error))
    return _back_to_access(request)


@require_POST
@never_cache
@perms.allowed(perms.can_manage_access)
def give_code(request, user_id: int):
    """« Donner un code » : valable 7 jours, affiché une seule fois, à remettre de vive voix ou par téléphone."""
    account = get_object_or_404(get_user_model().objects.select_related("profile"), pk=user_id, is_active=True)
    if not perms.can_give_code(request.user, account):
        raise Http404(gettext("Compte introuvable."))
    code = codes.issue(account, by=request.user)
    audit.record(AuditEntry.CODE_GIVEN, actor=request.user, target=account)
    return render(request, "core/code_donne.html", {
        "account": account, "code": codes.spaced(code), "validity_days": codes.GIVEN_VALIDITY.days,
        "super_admin": perms.can_grant_all_cooperatives(request.user),
    })
