"""Pages du module « Nutrition et conseils » : séances SBCC, messages, conseils par filière, onglet « Conseils »."""
from __future__ import annotations

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.urls import reverse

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
EXPORT_HEADERS = ["Date", "Coopérative", "Code", "Commune", "Partenaire", "Thème", "Type de séance",
                  "Messages utilisés", "Animée par", "Participantes (femmes)", "Participants (hommes)",
                  "Dont jeunes (15 à 35 ans)", "Lieu", "Notes", "Saisi par (compte Kobo)", "Identifiant Kobo"]


def _plural(count: int, word: str) -> str:
    return f"{nombre(count)} {word}{'s' if count > 1 else ''}"


def message_groups() -> list[dict]:
    """Les messages publiés, par thème. Ceux qui attendent la validation de la coordination restent dans « Contenus »."""
    items = list(review.published(SbccMessage.objects.all()))
    return [{"theme": code, "label": label, "icon": THEME_ICONS[code],
             "messages": [item for item in items if item.theme == code]}
            for code, label in THEMES.items() if any(item.theme == code for item in items)]


def _theme_chart(stats, filters, path: str):
    rows = [CountBar(row.label, row.count, f"{_plural(row.count, 'séance')}, {_plural(row.people, 'participant')}",
                     url=path + filters.querystring(theme=row.code)) for row in stats.by_theme]
    desc = "Séances par thème : " + ", ".join(f"{row.label} {row.count}" for row in stats.by_theme) + "."
    return count_bars(rows, "Séances par thème", desc, uid="g-sbcc-themes")


def _export(sessions):
    rows = [[item.day, item.cooperative.name, item.cooperative.code, item.cooperative.commune,
             item.cooperative.partner.name if item.cooperative.partner else "", THEMES[item.theme], KINDS[item.kind],
             ", ".join(message.code for message in item.messages.all()), FACILITATORS[item.facilitator],
             item.women, item.men, item.youth, item.place, item.notes, item.submitted_by, item.kobo_id]
            for item in sessions]
    return xlsx_response("seances_sbcc.xlsx", EXPORT_HEADERS, rows, title="Séances SBCC")


@perms.requires_module("sbcc")
def sbcc_home(request):
    user = request.user
    if perms.is_cooperative(user):
        return redirect("sbcc:coop_tab")
    base = perms.scope_cooperatives(user)
    filters = CoopFilters.from_request(request, base, KEYS, extra={
        "periode": ExtraFilter("Période", "toutes", tuple(services.session_months(
            SbccSession.objects.filter(cooperative__in=base)))),
        "theme": ExtraFilter("Thème", "tous", tuple(THEMES.items())),
        "type": ExtraFilter("Type", "tous", tuple(KINDS.items())),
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
        messages.success(request, "La photo d'origine est remise.")
        return redirect(back)
    form = MessageImageForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, "Image refusée : " + " ".join(form.errors.get("image", ["fichier illisible."])))
        return redirect(back)
    try:
        message.replace_image(form.cleaned_data["image"])
    except ValueError:
        messages.error(request, "Image refusée : ce fichier est abîmé ou trop grand.")
        return redirect(back)
    messages.success(request, "Image enregistrée.")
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
        "back_url": reverse("sbcc:home"), "back_label": "Toutes les séances SBCC",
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
        raise Http404("Coopérative introuvable.")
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
        raise PermissionDenied("Seule la coordination enregistre une séance ici ; sur le terrain, elle se saisit dans KoboCollect.")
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
            form.add_error(None, f"Séance non enregistrée{NBSP}: {error}")
        else:
            verb = "envoyée à Kobo" if result == SENT else "enregistrée dans Kobo"
            people = data["women"] + data["men"]
            messages.success(request, f"Séance {verb}{NBSP}: {KINDS[data['kind']].lower()} à {cooperative.name}, "
                                      f"{date_fr(data['day'])} ({_plural(people, 'participant')}).")
            return redirect("sbcc:home")
    return render(request, "sbcc/seance.html", {"form": form, "back_url": reverse("sbcc:home")})
