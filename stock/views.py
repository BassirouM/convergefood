"""Pages du module Stocks : stocks de toutes les coopératives, stock d'une coopérative, mouvement, fiche de stock."""
from __future__ import annotations

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext, gettext_lazy, pgettext

from core import dates
from core import permissions as perms
from core.exports import add_sheet, new_workbook, workbook_response
from core.filters import CoopFilters, ExtraFilter
from core.navigation import cooperative_tabs
from core.templatetags.fr import date_fr, english
from core.views import list_not_ready
from kobo.entries import SENT, record_entry
from kobo.parsing import SubmissionError
from kobo.formats import KoboError
from stock import services
from stock.forms import MovementForm, PeriodForm
from stock.kobo import reason_code
from stock.models import KINDS, StockItem, StockMovement

LIST_KEYS = ("commune", "filiere", "partenaire", "cooperative", "article", "etat")
STATES = (("correct", gettext_lazy("Correct")), ("bas", gettext_lazy("Stock bas")))
RECENT = 10
CARD_HEADERS = [gettext_lazy("Date"), gettext_lazy("Libellé"), gettext_lazy("Entrée"), gettext_lazy("Sortie"),
                gettext_lazy("Solde")]


@perms.requires_module("stocks")
def stock_list(request):
    user = request.user
    if perms.is_cooperative(user):
        return redirect("stock:coop_tab")
    filters = CoopFilters.from_request(request, perms.scope_cooperatives(user), LIST_KEYS, extra={
        "article": ExtraFilter(gettext("Article"), pgettext("filtre", "tous"), tuple((item.code, item.label) for item in StockItem.objects.all())),
        "etat": ExtraFilter(gettext("État"), pgettext("filtre", "tous"), STATES),
    })
    lines = services.stock_lines(filters.cooperatives)
    if filters.values.get("article"):
        lines = [line for line in lines if line.item.code == filters.values["article"]]
    if filters.values.get("etat"):
        lines = [line for line in lines if line.state == filters.values["etat"]]
    return render(request, "stock/liste.html", {
        "filters": filters,
        "lines": lines,
        "low_count": sum(1 for line in lines if line.low),
        "coops_count": len({line.cooperative.pk for line in lines}),
        "at": dates.today(),
    })


def _stock_context(user, cooperative) -> dict:
    lines = services.stock_lines([cooperative])
    recent = (StockMovement.objects.filter(cooperative=cooperative).select_related("item")
              .order_by("-day", "-kind", "-kobo_id")[:RECENT])
    return {"cooperative": cooperative, "lines": lines, "recent": list(recent), "at": dates.today(),
            "can_edit": perms.can_edit_stock(user, cooperative), "low_count": sum(1 for line in lines if line.low)}


@perms.requires_module("stocks")
def cooperative_stock(request, code: str):
    user = request.user
    cooperative = perms.get_visible_cooperative(user, code)
    if perms.is_cooperative(user):
        return redirect("stock:coop_tab")
    context = _stock_context(user, cooperative)
    context.update(tabs=cooperative_tabs(cooperative, "stock", user), back_url=reverse("stock:list"),
                   back_label=gettext("Tous les stocks"))
    return render(request, "stock/cooperative.html", context)


@perms.requires_module("stocks")
def coop_tab(request):
    user = request.user
    if not perms.is_cooperative(user):
        return redirect("stock:list")
    cooperative = perms.scope_cooperatives(user).first()
    if cooperative is None:
        raise Http404(gettext("Coopérative introuvable."))
    return render(request, "stock/onglet.html", _stock_context(user, cooperative))


def _stock_page(user, cooperative) -> str:
    return reverse("stock:coop_tab") if perms.is_cooperative(user) else reverse("stock:cooperative", args=[cooperative.code])


@perms.requires_module("stocks")
def movement_add(request, code: str, kind: str):
    user = request.user
    if kind not in KINDS:
        raise Http404(gettext("Type de mouvement inconnu."))
    cooperative = perms.get_visible_cooperative(user, code)
    if not perms.can_edit_stock(user, cooperative):
        raise PermissionDenied(gettext("Les mouvements de stock sont saisis par l'administrateur de la coopérative, "
                               "l'agent de son partenaire ou le sous-bureau."))
    if not StockItem.objects.exists():
        title = gettext("Ajouter une entrée") if kind == "entree" else gettext("Ajouter une sortie")
        return list_not_ready(request, title, gettext("articles de stock"), _stock_page(user, cooperative))
    initial = {"item": StockItem.objects.filter(code=request.GET.get("article", "")).first()}
    form = MovementForm(request.POST or None, cooperative=cooperative, kind=kind, initial=initial)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        fields = {"cooperative": cooperative.code, "article": data["item"].code, "date_mouvement": data["day"].isoformat(),
                  "type_mouvement": kind, "motif": reason_code(data["reason"]), "quantite": str(data["quantity"]),
                  "piece": data["document"].strip()}
        try:
            result = record_entry("stock", user, fields)
        except (SubmissionError, KoboError) as error:
            form.add_error(None, gettext("Mouvement non enregistré\u00a0: %(error)s") % {"error": error})
        else:
            quantity = services.quantity_text(data["quantity"], data["item"].unit)
            item = data["item"].label if english() else services.of_label(data["item"])
            values = {"kind": KINDS[kind], "what": f"{quantity} {item}", "reason": data["reason"]}
            if result == SENT:
                text = gettext("%(kind)s envoyée à Kobo\u00a0: %(what)s (%(reason)s).")
            else:
                text = gettext("%(kind)s enregistrée dans Kobo\u00a0: %(what)s (%(reason)s).")
            messages.success(request, text % values)
            return redirect(_stock_page(user, cooperative))
    return render(request, "stock/mouvement.html", {
        "form": form, "cooperative": cooperative, "kind": kind, "kind_label": KINDS[kind],
        "back_url": _stock_page(user, cooperative),
    })


def _card_workbook(card) -> object:
    workbook = new_workbook()
    unit = card.item.unit
    rows = [[card.start, gettext("Solde au début de la période"), None, None, card.opening]]
    rows += [[line.day, line.label, line.entry, line.exit, line.balance] for line in card.lines]
    rows.append([None, gettext("Totaux de la période"), card.total_in, card.total_out, card.closing])
    add_sheet(workbook, gettext("Fiche de stock"), CARD_HEADERS, rows, widths={2: 46})
    add_sheet(workbook, gettext("En-tête"), [gettext("Rubrique"), gettext("Valeur")], [
        [gettext("Coopérative"), card.cooperative.name], [gettext("Commune"), card.cooperative.commune],
        [gettext("Article"), card.item.label], [gettext("Unité"), unit],
        [gettext("Seuil d'alerte"), card.threshold if card.threshold is not None else gettext("aucun")],
        [gettext("Période"), gettext("du %(start)s au %(end)s") % {
            "start": date_fr(card.start), "end": date_fr(card.end)}],
        [gettext("Source"), gettext("Mouvements reçus du formulaire Kobo « Mouvement de stock »")],
    ])
    return workbook


@perms.requires_module("stocks")
def stock_card_page(request, code: str, article: str):
    user = request.user
    cooperative = perms.get_visible_cooperative(user, code)
    item = get_object_or_404(StockItem, code=article)
    period = PeriodForm(request.GET or None)
    start = end = None
    if period.is_bound and period.is_valid():
        start, end = period.cleaned_data.get("du"), period.cleaned_data.get("au")
    card = services.stock_card(cooperative, item, start, end)
    if request.GET.get("format") == "xlsx":
        filename = f"fiche_de_stock_{cooperative.code}_{item.code}_{card.end:%Y-%m-%d}.xlsx"
        return workbook_response(_card_workbook(card), filename)
    query = request.GET.copy()
    query["format"] = "xlsx"
    return render(request, "stock/fiche.html", {
        "card": card, "period": period, "xlsx_url": f"?{query.urlencode()}", "back_url": _stock_page(user, cooperative),
        "now": dates.now(),
    })
