"""Pages du module Stocks : stocks de toutes les coopératives, stock d'une coopérative, mouvement, fiche de stock."""
from __future__ import annotations

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from core import dates
from core import permissions as perms
from core.exports import add_sheet, new_workbook, workbook_response
from core.filters import CoopFilters, ExtraFilter
from core.navigation import cooperative_tabs
from core.templatetags.fr import date_fr
from core.views import list_not_ready
from kobo.entries import SENT, record_entry
from kobo.parsing import SubmissionError
from kobo.formats import KoboError
from stock import services
from stock.forms import MovementForm, PeriodForm
from stock.kobo import reason_code
from stock.models import KINDS, StockItem, StockMovement

LIST_KEYS = ("commune", "filiere", "partenaire", "cooperative", "article", "etat")
STATES = (("correct", "Correct"), ("bas", "Stock bas"))
RECENT = 10
CARD_HEADERS = ["Date", "Libellé", "Entrée", "Sortie", "Solde"]


@perms.requires_module("stocks")
def stock_list(request):
    user = request.user
    if perms.is_cooperative(user):
        return redirect("stock:coop_tab")
    filters = CoopFilters.from_request(request, perms.scope_cooperatives(user), LIST_KEYS, extra={
        "article": ExtraFilter("Article", "tous", tuple((item.code, item.label) for item in StockItem.objects.all())),
        "etat": ExtraFilter("État", "tous", STATES),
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
                   back_label="Tous les stocks")
    return render(request, "stock/cooperative.html", context)


@perms.requires_module("stocks")
def coop_tab(request):
    user = request.user
    if not perms.is_cooperative(user):
        return redirect("stock:list")
    cooperative = perms.scope_cooperatives(user).first()
    if cooperative is None:
        raise Http404("Coopérative introuvable.")
    return render(request, "stock/onglet.html", _stock_context(user, cooperative))


def _stock_page(user, cooperative) -> str:
    return reverse("stock:coop_tab") if perms.is_cooperative(user) else reverse("stock:cooperative", args=[cooperative.code])


@perms.requires_module("stocks")
def movement_add(request, code: str, kind: str):
    user = request.user
    if kind not in KINDS:
        raise Http404("Type de mouvement inconnu.")
    cooperative = perms.get_visible_cooperative(user, code)
    if not perms.can_edit_stock(user, cooperative):
        raise PermissionDenied("Les mouvements de stock sont saisis par l'administrateur de la coopérative, "
                               "l'agent de son partenaire ou le sous-bureau.")
    if not StockItem.objects.exists():
        return list_not_ready(request, f"Ajouter une {KINDS[kind].lower()}", "articles de stock",
                              _stock_page(user, cooperative))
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
            form.add_error(None, f"Mouvement non enregistré{chr(160)}: {error}")
        else:
            what = f"{services.quantity_text(data['quantity'], data['item'].unit)} {services.of_label(data['item'])}"
            verb = "envoyée à Kobo" if result == SENT else "enregistrée dans Kobo"
            messages.success(request, f"{KINDS[kind]} {verb}{chr(160)}: {what} ({data['reason']}).")
            return redirect(_stock_page(user, cooperative))
    return render(request, "stock/mouvement.html", {
        "form": form, "cooperative": cooperative, "kind": kind, "kind_label": KINDS[kind],
        "back_url": _stock_page(user, cooperative),
    })


def _card_workbook(card) -> object:
    workbook = new_workbook()
    unit = card.item.unit
    rows = [[card.start, "Solde au début de la période", None, None, card.opening]]
    rows += [[line.day, line.label, line.entry, line.exit, line.balance] for line in card.lines]
    rows.append([None, "Totaux de la période", card.total_in, card.total_out, card.closing])
    add_sheet(workbook, "Fiche de stock", CARD_HEADERS, rows, widths={2: 46})
    add_sheet(workbook, "En-tête", ["Rubrique", "Valeur"], [
        ["Coopérative", card.cooperative.name], ["Commune", card.cooperative.commune],
        ["Article", card.item.label], ["Unité", unit],
        ["Seuil d'alerte", card.threshold if card.threshold is not None else "aucun"],
        ["Période", f"du {date_fr(card.start)} au {date_fr(card.end)}"],
        ["Source", "Mouvements reçus du formulaire Kobo « Mouvement de stock »"],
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
