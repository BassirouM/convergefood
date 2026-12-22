"""Pages du module Prix : prix de la semaine, évolution d'un produit, relevé, import, onglet coopérative."""
from __future__ import annotations

from datetime import date

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext, gettext_lazy, ngettext, pgettext

from core import permissions as perms
from core.views import list_not_ready
from core.charts import price_lines
from core.exports import xlsx_response
from core.filters import CoopFilters, ExtraFilter
from core.templatetags.fr import date_fr, english
from kobo.entries import SENT, record_entry
from kobo.parsing import SubmissionError
from kobo.formats import KoboError
from plans.models import Market
from prices import services
from prices.forms import ImportForm, SurveyChoiceForm, SurveyForm, week_choices
from prices.importer import ImportStopped, import_surveys, read_file
from prices.kobo import price_field
from prices.models import PriceProduct, PriceRecord

TABLE_KEYS = ("semaine", "marche", "produit")
EXPORT_HEADERS = [gettext_lazy("Semaine (lundi)"), gettext_lazy("Marché"), gettext_lazy("Produit"),
                  gettext_lazy("Unité"), gettext_lazy("Prix (FCFA)"),
                  gettext_lazy("Variation sur une semaine (%)"), gettext_lazy("Source"),
                  gettext_lazy("Saisi par (compte Kobo)")]
TEMPLATE_HEADER = "semaine;code_marche;marche;code_produit;produit;unite;prix_fcfa;source"


def _stopped_message(stopped: ImportStopped) -> str:
    if not stopped.sent:
        return gettext("Import arrêté, rien n'a été enregistré\u00a0: %(reason)s") % {"reason": stopped}
    return ngettext("Import arrêté, %(count)s relevé déjà envoyé à Kobo\u00a0: %(reason)s Synchronisez, puis réimportez "
                    "le fichier\u00a0: seuls les relevés manquants repartiront.",
                    "Import arrêté, %(count)s relevés déjà envoyés à Kobo\u00a0: %(reason)s Synchronisez, puis réimportez "
                    "le fichier\u00a0: seuls les relevés manquants repartiront.", stopped.sent) % {
        "count": stopped.sent, "reason": stopped}


def _filters(request, user) -> CoopFilters:
    return CoopFilters.from_request(request, perms.scope_cooperatives(user), TABLE_KEYS, extra={
        "semaine": ExtraFilter(gettext("Semaine"), gettext("la plus récente"),
                               tuple((week.isoformat(), date_fr(week)) for week in services.weeks())),
        "marche": ExtraFilter(gettext("Marché"), pgettext("filtre", "tous"), tuple((market.code, market.name) for market in Market.objects.all())),
        "produit": ExtraFilter(gettext("Produit"), pgettext("filtre", "tous"),
                               tuple((product.code, product.label) for product in PriceProduct.objects.all())),
    })


def _export(markets, products) -> HttpResponse:
    records = list(PriceRecord.objects.filter(market__in=markets, product__in=products).select_related("market", "product"))
    known = {(record.week, record.market_id, record.product_id): record.price for record in records}
    rows = []
    for record in records:
        found = services.variation(known.get((record.week - services.WEEK, record.market_id, record.product_id)),
                                   record.price)
        rows.append([record.week, record.market.name, record.product.label, record.product.unit, record.price,
                     found.pct if found else None, record.source, record.submitted_by])
    return xlsx_response("prix_des_marches.xlsx", EXPORT_HEADERS, rows, title=gettext("Prix des marchés"))


@perms.requires_module("prix")
def price_table_view(request):
    user = request.user
    if perms.is_cooperative(user):
        return redirect("prices:coop_tab")
    filters = _filters(request, user)
    values = filters.values
    markets = Market.objects.filter(code=values["marche"]) if values.get("marche") else Market.objects.all()
    products = (PriceProduct.objects.filter(code=values["produit"]) if values.get("produit")
                else PriceProduct.objects.all())
    if request.GET.get("format") == "xlsx":
        return _export(markets, products)
    week = date.fromisoformat(values["semaine"]) if values.get("semaine") else services.latest_week()
    return render(request, "prices/tableau.html", {
        "filters": filters,
        "table": services.price_table(week, markets, products),
        "can_edit": perms.can_edit_prices(user),
        "can_import": perms.can_import(user),
        "xlsx_url": filters.querystring(exclude=("semaine",), format="xlsx"),
    })


def _history_rows(weeks: list, series: list) -> list[dict]:
    rows = []
    for index in reversed(range(len(weeks))):
        follows = index > 0 and weeks[index] - weeks[index - 1] == services.WEEK
        cells = [{"market": line.market, "price": line.prices[index],
                  "variation": services.variation(line.prices[index - 1] if follows else None, line.prices[index])}
                 for line in series]
        rows.append({"week": weeks[index], "cells": cells})
    return rows


@perms.requires_module("prix")
def product_view(request, code: str):
    user = request.user
    product = get_object_or_404(PriceProduct, code=code)
    weeks, series = services.product_history(product)
    if not series:
        raise Http404(gettext("Aucun marché suivi."))
    codes = [line.market.code for line in series]
    chosen = request.GET.get("marche", "").upper()
    if chosen not in codes:
        cooperative = perms.scope_cooperatives(user).first() if perms.is_cooperative(user) else None
        market = cooperative.reference_market if cooperative else None
        chosen = market.code if market is not None and market.code in codes else codes[0]
    highlight = codes.index(chosen)
    title = gettext("Prix %(product)s sur %(markets)s marchés, en %(unit)s") % {
        "product": product.label if english() else product.label[:1].lower() + product.label[1:], "markets": len(series),
        "unit": product.unit}
    coop_account = perms.is_cooperative(user)
    return render(request, "prices/produit.html", {
        "product": product, "weeks": weeks, "markets": [line.market for line in series],
        "highlight": series[highlight].market,
        "chart": price_lines(weeks, [(line.market.name, line.prices) for line in series], highlight, product.unit, title),
        "rows": _history_rows(weeks, series),
        "back_url": reverse("prices:coop_tab" if coop_account else "prices:table"),
        "back_label": gettext("Prix de ma filière") if coop_account else gettext("Prix de la semaine"),
    })


@perms.requires_module("prix")
@perms.allowed(perms.can_edit_prices)
def survey_entry(request):
    params = request.POST if request.method == "POST" else request.GET
    weeks = [value for value, _label in week_choices()]
    week_value = params.get("semaine") if params.get("semaine") in weeks else weeks[0]
    markets = {market.code: market for market in Market.objects.all()}
    if not markets or not PriceProduct.objects.exists():
        return list_not_ready(request, gettext("Saisir un relevé de prix"),
                              gettext("marchés") if not markets else gettext("produits des relevés de prix"),
                              reverse("prices:table"))
    market = markets.get((params.get("marche") or "").upper()) or next(iter(markets.values()))
    week = date.fromisoformat(week_value)
    products = list(PriceProduct.objects.all())
    current = {record.product.code: record for record in
               PriceRecord.objects.filter(week=week, market=market).select_related("product")}
    previous = dict(PriceRecord.objects.filter(week=week - services.WEEK, market=market)
                    .values_list("product__code", "price"))
    initial = {"semaine": week_value, "marche": market.code,
               "source": next((record.source for record in current.values() if record.source), "")}
    initial.update({price_field(product.code): current[product.code].price if product.code in current
                    else previous.get(product.code) for product in products})
    form = SurveyForm(request.POST or None, products=products, previous=previous, initial=initial)
    if request.method == "POST" and form.is_valid():
        prices = form.prices()
        fields = {"semaine": week_value, "marche": market.code, "source": form.cleaned_data["source"].strip()}
        fields.update({price_field(code): str(price) for code, price in prices.items()})
        try:
            result = record_entry("prix", request.user, fields)
        except (SubmissionError, KoboError) as error:
            form.add_error(None, gettext("Relevé non enregistré\u00a0: %(error)s") % {"error": error})
        else:
            values = {"market": market.name, "week": date_fr(week), "count": len(prices)}
            if result == SENT:
                text = gettext("Relevé envoyé à Kobo\u00a0: %(market)s, semaine du %(week)s (%(count)s prix).")
            else:
                text = gettext("Relevé enregistré dans Kobo\u00a0: %(market)s, semaine du %(week)s (%(count)s prix).")
            messages.success(request, text % values)
            return redirect(reverse("prices:table") + f"?semaine={week_value}")
    return render(request, "prices/saisir.html", {
        "form": form, "week": week, "market": market, "existing": bool(current),
        "chooser": SurveyChoiceForm(initial={"semaine": week_value, "marche": market.code}, auto_id="choix_%s"),
    })


@perms.requires_module("prix")
@perms.allowed(perms.can_import)
def price_import(request):
    form = ImportForm(request.POST or None, request.FILES or None)
    errors: list[str] = []
    if request.method == "POST" and form.is_valid():
        parsed = read_file(form.cleaned_data["fichier"])
        errors = parsed.errors or ([] if parsed.surveys else [gettext("Le fichier ne contient aucun prix.")])
        if not errors:
            try:
                result = import_surveys(parsed, request.user)
            except SubmissionError as error:
                errors = [gettext("Import arrêté, rien n'a été enregistré\u00a0: %(reason)s") % {"reason": error}]
            except ImportStopped as stopped:
                errors = [_stopped_message(stopped)]
            else:
                read = ngettext("%(count)s relevé lu", "%(count)s relevés lus", result.surveys) % {"count": result.surveys}
                sent = ngettext("%(count)s envoyé à Kobo", "%(count)s envoyés à Kobo", result.sent) % {"count": result.sent}
                messages.success(request, gettext(
                    "Import terminé\u00a0: %(read)s (%(prices)s prix)\u00a0; %(sent)s, %(unchanged)s déjà à jour.") % {
                    "read": read, "prices": result.prices, "sent": sent, "unchanged": result.unchanged})
                return redirect("prices:table")
    return render(request, "prices/importer.html", {"form": form, "errors": errors})


@perms.requires_module("prix")
@perms.allowed(perms.can_import)
def import_template(request):
    """Modèle de fichier : l'en-tête et les prix de la dernière semaine sur le premier marché."""
    week, market = services.latest_week(), Market.objects.first()
    lines = [TEMPLATE_HEADER]
    if week and market:
        for record in PriceRecord.objects.filter(week=week, market=market).select_related("product"):
            lines.append(";".join([week.isoformat(), market.code, market.name, record.product.code,
                                   record.product.label, record.product.unit, str(record.price), record.source]))
    # Marque UTF-8 en tête : Excel ouvre alors le fichier avec ses accents (« Maïs », « Tchéré »).
    response = HttpResponse("\ufeff" + "\n".join(lines) + "\n", content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="modele_prix.csv"'
    return response


@perms.requires_module("prix")
def coop_tab(request):
    user = request.user
    if not perms.is_cooperative(user):
        return redirect("prices:table")
    cooperative = perms.scope_cooperatives(user).first()
    if cooperative is None:
        raise Http404(gettext("Coopérative introuvable."))
    reference = cooperative.reference_market
    markets = sorted(Market.objects.all(), key=lambda market: market != reference)
    return render(request, "prices/onglet.html", {
        "cooperative": cooperative, "reference": reference,
        "table": services.price_table(None, markets, services.sector_products(cooperative.sector)),
    })
