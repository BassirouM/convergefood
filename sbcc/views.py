"""Pages du module « Nutrition et conseils » : séances SBCC, messages, conseils par filière, onglet « Conseils »."""
from __future__ import annotations

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.urls import reverse
from django.utils.translation import gettext, gettext_lazy, ngettext, pgettext

from core import permissions as perms
from core import review
from core.charts import CountBar, count_bars
from core.exports import xlsx_response
from core.filters import CoopFilters, ExtraFilter
from core.navigation import cooperative_tabs
from core.templatetags.fr import date_fr, nombre
from core.text_db import french_order
from kobo.entries import SENT, record_entry
from kobo.parsing import SubmissionError
from kobo.formats import KoboError
from plans.constants import SECTORS
from plans.models import Cooperative
from sbcc import services
from sbcc.forms import MessageImageForm, SessionForm, message_choices
from sbcc.models import FACILITATORS, KINDS, THEME_ICONS, THEMES, SbccMessage, SbccSession

NBSP = "\u00a0"
KEYS = ("cooperative", "periode", "theme", "type")
EXPORT_HEADERS = [gettext_lazy("Date"), gettext_lazy("Coopérative"), gettext_lazy("Code"), gettext_lazy("Commune"),
                  gettext_lazy("Partenaire"), gettext_lazy("Thème"), gettext_lazy("Type de séance"),
                  gettext_lazy("Messages utilisés"), gettext_lazy("Animée par"),
                  gettext_lazy("Participantes (femmes)"), gettext_lazy("Participants (hommes)"),
                  gettext_lazy("Dont jeunes (15 à 35 ans)"), gettext_lazy("Lieu"), gettext_lazy("Notes"),
                  gettext_lazy("Saisi par (compte Kobo)"), gettext_lazy("Identifiant Kobo")]


def _sessions(count: int) -> str:
    return ngettext("%(count)s séance", "%(count)s séances", count) % {"count": nombre(count)}


def _participants(count: int) -> str:
    return ngettext("%(count)s participant", "%(count)s participants", count) % {"count": nombre(count)}


def message_groups() -> list[dict]:
    """Les messages publiés, par thème. Ceux qui attendent la validation de la coordination restent dans « Contenus »."""
    items = list(review.published(SbccMessage.objects.all()))
    return [{"theme": code, "label": label, "icon": THEME_ICONS[code],
             "messages": [item for item in items if item.theme == code]}
            for code, label in THEMES.items() if any(item.theme == code for item in items)]


def _theme_chart(stats, filters, path: str):
    rows = [CountBar(row.label, row.count, f"{_sessions(row.count)}, {_participants(row.people)}",
                     url=path + filters.querystring(theme=row.code)) for row in stats.by_theme]
    desc = gettext("Séances par thème : %(values)s.") % {
        "values": ", ".join(f"{row.label} {row.count}" for row in stats.by_theme)}
    return count_bars(rows, gettext("Séances par thème"), desc, uid="g-sbcc-themes")


def _export(sessions):
    rows = [[item.day, item.cooperative.name, item.cooperative.code, item.cooperative.commune,
             item.cooperative.partner.name if item.cooperative.partner else "", THEMES[item.theme], KINDS[item.kind],
             ", ".join(message.code for message in item.messages.all()), FACILITATORS[item.facilitator],
             item.women, item.men, item.youth, item.place, item.notes, item.submitted_by, item.kobo_id]
            for item in sessions]
    return xlsx_response("seances_sbcc.xlsx", EXPORT_HEADERS, rows, title=gettext("Séances SBCC"))


@perms.requires_module("sbcc")
def sbcc_home(request):
    user = request.user
    if perms.is_cooperative(user):
        return redirect("sbcc:coop_tab")
    base = perms.scope_cooperatives(user)
    filters = CoopFilters.from_request(request, base, KEYS, extra={
        "periode": ExtraFilter(gettext("Période"), pgettext("filtre", "toutes"), tuple(services.session_months(
            SbccSession.objects.filter(cooperative__in=base)))),
        "theme": ExtraFilter(gettext("Thème"), pgettext("filtre", "tous"), tuple(THEMES.items())),
        "type": ExtraFilter(gettext("Type"), pgettext("filtre", "tous"), tuple(KINDS.items())),
    })
    sessions = services.filter_sessions(SbccSession.objects.filter(cooperative__in=filters.cooperatives),
                                        filters.values)
    sessions = sessions.select_related("cooperative", "cooperative__partner").prefetch_related("messages")
    if request.GET.get("format") == "xlsx":
        return _export(sessions)
    stats = services.session_stats(sessions)
    return render(request, "sbcc/accueil.html", {
        "filters": filters, "stats": stats, "sessions": list(sessions),
        "chart": _theme_chart(stats, filters, request.path) if stats.sessions else "",
        "can_add": perms.can_add_sbcc(user), "xlsx_url": filters.querystring(format="xlsx"),
    })


@perms.requires_module("sbcc")
def messages_page(request):
    return render(request, "sbcc/messages.html", {
        "groups": message_groups(), "can_edit": perms.can_edit_sbcc_messages(request.user),
        "can_propose": perms.can_propose_content(request.user),
    })


@require_POST
@perms.requires_module("sbcc")
@perms.allowed(perms.can_edit_sbcc_messages)
def message_image(request, code: str):
    """Remplace la photo d'un message par l'image de l'équipe, ou remet la photo d'origine."""
    message = get_object_or_404(SbccMessage, code=code)
    back = reverse("sbcc:messages") + f"#message-{message.code.lower()}"
    if request.POST.get("retirer"):
        message.remove_image()
        messages.success(request, gettext("La photo d'origine est remise."))
        return redirect(back)
    form = MessageImageForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, gettext("Image refusée : %(reason)s") % {
            "reason": " ".join(form.errors.get("image", [gettext("fichier illisible.")]))})
        return redirect(back)
    try:
        message.replace_image(form.cleaned_data["image"])
    except ValueError:
        messages.error(request, gettext("Image refusée : ce fichier est abîmé ou trop grand."))
        return redirect(back)
    messages.success(request, gettext("Image enregistrée."))
    return redirect(back)


@perms.requires_module("sbcc")
def advice_page(request):
    """Conseils d'une filière pour les équipes, avec les coopératives de cette filière."""
    user = request.user
    if perms.is_cooperative(user):
        return redirect("sbcc:coop_tab")
    base = perms.scope_cooperatives(user)
    counts = dict(base.order_by().values_list("sector").annotate(n=Count("id")))
    sectors = [{"code": code, "label": label, "count": counts.get(code, 0)} for code, label in SECTORS.items()]
    current = request.GET.get("filiere", "")
    if current not in SECTORS:
        current = next((sector["code"] for sector in sectors if sector["count"]), "riz")
    return render(request, "sbcc/conseils.html", {
        "sectors": sectors, "current": current, "advice": services.advice_for(sector=current),
        "cooperatives": list(base.filter(sector=current).order_by(*french_order("name"))),
        "can_propose": perms.can_propose_content(user),
    })


def _sessions_of(cooperative):
    return cooperative.sbcc_sessions.prefetch_related("messages")


def _stock_url(user, cooperative) -> str:
    """Lien « Voir le stock » des conseils liés à un article : onglet Stock pour une coopérative."""
    if not perms.module_enabled("stocks"):
        return ""
    if perms.is_cooperative(user):
        return reverse("stock:coop_tab")
    return reverse("stock:cooperative", args=[cooperative.code])


@perms.requires_module("sbcc")
def cooperative_sbcc(request, code: str):
    user = request.user
    cooperative = perms.get_visible_cooperative(user, code)
    if perms.is_cooperative(user):
        return redirect("sbcc:coop_tab")
    sessions = _sessions_of(cooperative)
    return render(request, "sbcc/cooperative.html", {
        "cooperative": cooperative, "tabs": cooperative_tabs(cooperative, "sbcc", user),
        "back_url": reverse("sbcc:home"), "back_label": gettext("Toutes les séances SBCC"),
        "advice": services.advice_for(cooperative), "sessions": list(sessions),
        "stats": services.session_stats(sessions), "can_add": perms.can_add_sbcc(user, cooperative),
        "stock_url": _stock_url(user, cooperative),
    })


@perms.requires_module("sbcc")
def coop_tab(request):
    user = request.user
    if not perms.is_cooperative(user):
        return redirect("sbcc:home")
    cooperative = perms.scope_cooperatives(user).first()
    if cooperative is None:
        raise Http404(gettext("Coopérative introuvable."))
    sessions = _sessions_of(cooperative)
    return render(request, "sbcc/onglet.html", {
        "cooperative": cooperative, "advice": services.advice_for(cooperative), "sessions": list(sessions),
        "stats": services.session_stats(sessions), "groups": message_groups(),
        "stock_url": _stock_url(user, cooperative),
    })


def _entry_fields(data: dict) -> dict:
    return {"cooperative": data["cooperative"], "date_seance": data["day"].isoformat(), "theme": data["theme"],
            "type_seance": data["kind"], "messages": " ".join(data["messages"]), "animateur": data["facilitator"],
            "femmes": data["women"], "hommes": data["men"], "jeunes": data["youth"],
            "lieu": data["place"].strip(), "notes": data["notes"].strip()}


@perms.requires_module("sbcc")
def session_add(request):
    user = request.user
    if not perms.can_add_sbcc(user):
        raise PermissionDenied(gettext("Seule la coordination enregistre une séance ici ; sur le terrain, elle se saisit dans KoboCollect."))
    if not message_choices():
        return render(request, "sbcc/seance_sans_message.html", {"back_url": reverse("sbcc:home")})
    initial = {"cooperative": request.GET.get("cooperative", "").upper()[:10]}
    form = SessionForm(request.POST or None, user=user, initial=initial)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        cooperative = Cooperative.objects.get(code=data["cooperative"])
        try:
            result = record_entry("sbcc", user, _entry_fields(data))
        except (SubmissionError, KoboError) as error:
            form.add_error(None, gettext("Séance non enregistrée\u00a0: %(error)s") % {"error": error})
        else:
            people = data["women"] + data["men"]
            values = {"kind": KINDS[data["kind"]].lower(), "coop": cooperative.name, "date": date_fr(data["day"]),
                      "people": _participants(people)}
            if result == SENT:
                text = gettext("Séance envoyée à Kobo\u00a0: %(kind)s à %(coop)s, %(date)s (%(people)s).")
            else:
                text = gettext("Séance enregistrée dans Kobo\u00a0: %(kind)s à %(coop)s, %(date)s (%(people)s).")
            messages.success(request, text % values)
            return redirect("sbcc:home")
    return render(request, "sbcc/seance.html", {"form": form, "back_url": reverse("sbcc:home")})
