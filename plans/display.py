"""Textes d'affichage d'un engagement, calculés une fois pour toutes les pages.

Précision (« 6,5 t sur 10 t »), domaine et échéance (« Pratiques, avant le 31 mai »), cible et reste,
case du plan, visites de la frise et rôle du compte Kobo qui a fait la visite (jamais un nom de personne).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.urls import reverse
from django.utils.translation import gettext, gettext_lazy, pgettext_lazy

from core import dates
from core.templatetags.fr import SYMBOL_UNITS, date_fr, initiale_minuscule, jours, quantity_with_unit
from core.templatetags.ui import CATEGORY_CLASS
from plans.constants import APPROVED, CATEGORIES, DOMAINS, ON_HOLD, REFUSED, STATES
from plans.services import DONE, DROPPED, LATE, NOT_STARTED, ONGOING

ONGOING_MIN_FILL = 8  # une case « en cours » n'est jamais vide
NO_TARGET_FILL = 50   # sans cible chiffrée, la case est remplie à moitié
PLOT_ORDER = (DONE, ONGOING, LATE, NOT_STARTED, DROPPED)
GROUP_LABELS = {
    LATE: (gettext_lazy("En retard"), gettext_lazy("En retard")),
    ONGOING: (gettext_lazy("En cours"), gettext_lazy("En cours")),
    NOT_STARTED: (gettext_lazy("Pas commencé"), gettext_lazy("Pas commencés")),
    DONE: (gettext_lazy("Réalisé"), gettext_lazy("Réalisés")),
    DROPPED: (gettext_lazy("Abandonné"), gettext_lazy("Abandonnés")),
}
# Après « Visite » : « Visite validée. » (« Visit approved. »)
VISIT_VALIDATION = {"": pgettext_lazy("visite", "à valider"), APPROVED: pgettext_lazy("visite", "validée"),
                    ON_HOLD: pgettext_lazy("visite", "en attente"),
                    REFUSED: pgettext_lazy("visite", "refusée : elle ne compte pas")}


# --- petites briques ---------------------------------------------------------------------------------


def short_date(day: date) -> str:
    """« 31 mai » dans l'année en cours, sinon « 31 mai 2028 »."""
    return date_fr(day, "court") if day.year == dates.today().year else date_fr(day)


def word_unit(commitment) -> str:
    """Unité écrite en toutes lettres (« femmes ») ; vide pour les symboles (t, kg, ha, %)."""
    unit = (commitment.unit or "").strip()
    return "" if unit in SYMBOL_UNITS else unit


def amount(commitment, value) -> str:
    """« 6,5 t », « 30 % », « 1 » : le symbole suit chaque nombre, jamais les unités en toutes lettres."""
    return quantity_with_unit(value, (commitment.unit or "").strip())


def amount_with_word(commitment, value) -> str:
    """« 1 femme », « 3 démonstrations », « 6,5 t » : l'unité en toutes lettres, accordée."""
    unit = word_unit(commitment)
    if not unit:
        return amount(commitment, value)
    if abs(Decimal(value)) <= 1 and unit.endswith("s"):
        unit = unit[:-1]
    return f"{amount(commitment, value)} {unit}"


def _value(status) -> Decimal:
    return status.value if status.value is not None else Decimal(0)


def group_label(category: str, count: int) -> str:
    singular, plural = GROUP_LABELS[category]
    return singular if count <= 1 else plural


# --- textes d'un engagement --------------------------------------------------------------------------


def progress_text(commitment, status, with_unit: bool = False) -> str:
    """« En retard de 19 jours », « 6,5 t sur 10 t », « 1 sur 2 » (« 1 sur 2 femmes » sur la page de détail)."""
    if status.category == LATE:
        return gettext("En retard de %(days)s") % {"days": jours(status.days_late)}
    if status.category in (DONE, DROPPED) or commitment.target is None:
        return CATEGORIES[status.category]
    text = gettext("%(done)s sur %(target)s") % {"done": amount(commitment, _value(status)),
                                                "target": amount(commitment, commitment.target)}
    unit = word_unit(commitment)
    return f"{text} {unit}" if with_unit and unit else text


def domain_due_text(commitment, status) -> str:
    """« Gouvernance, échéance le 31 mars » ; ce qui reste à faire : « Pratiques, avant le 31 mai »."""
    domain = DOMAINS.get(commitment.domain, commitment.domain)
    if status.category in (ONGOING, NOT_STARTED):
        return gettext("%(domain)s, avant le %(date)s") % {"domain": domain, "date": short_date(commitment.due_date)}
    return gettext("%(domain)s, échéance le %(date)s") % {"domain": domain, "date": short_date(commitment.due_date)}


def due_text(commitment, status) -> str:
    """« 30 juin 2027, dans 72 jours », « 31 mars 2027, en retard de 19 jours »."""
    day = date_fr(commitment.due_date)
    if status.category == LATE:
        return gettext("%(date)s, en retard de %(days)s") % {"date": day, "days": jours(status.days_late)}
    if status.category in (DONE, DROPPED):
        return day
    if status.days_left == 0:
        return gettext("%(date)s, aujourd'hui") % {"date": day}
    return gettext("%(date)s, dans %(days)s") % {"date": day, "days": jours(status.days_left)}


def plot_fill(commitment, status) -> int:
    """Remplissage de la case d'un engagement en cours : valeur ÷ cible, ou la moitié sans cible."""
    if not commitment.target:
        return NO_TARGET_FILL
    share = int(_value(status) * 100 / commitment.target)
    return max(ONGOING_MIN_FILL, min(100, share))


@dataclass(frozen=True)
class TargetView:
    done: str
    target: str
    pct: int
    note: str
    complete: bool


def target_view(commitment, status) -> TargetView | None:
    """Bloc « 6,5 t sur 10 t », barre et « Il reste 3,5 t avant le 30 juin. » (rien sans cible)."""
    if commitment.target is None:
        return None
    value = _value(status)
    remaining = commitment.target - value
    if status.category == DONE:
        note = gettext("Engagement réalisé.")
    elif status.category == DROPPED:
        note = gettext("Engagement abandonné.")
    elif remaining <= 0:
        note = gettext("Cible atteinte : une visite doit encore confirmer que l'engagement est réalisé.")
    elif status.category == LATE:
        note = gettext("Il manque %(missing)s ; l'échéance était le %(date)s.") % {
            "missing": amount_with_word(commitment, remaining), "date": short_date(commitment.due_date)}
    else:
        note = gettext("Il reste %(left)s avant le %(date)s.") % {
            "left": amount_with_word(commitment, remaining), "date": short_date(commitment.due_date)}
    unit = word_unit(commitment)
    target_text = amount(commitment, commitment.target) + (f" {unit}" if unit else "")
    pct = 100 if status.category == DONE else (max(0, min(100, int(value * 100 / commitment.target))) if commitment.target else 0)
    return TargetView(done=amount(commitment, value), target=target_text, pct=pct, note=note,
                      complete=status.category == DONE)


# --- lignes, cases et groupes de la page d'un plan ---------------------------------------------------


@dataclass(frozen=True)
class RowView:
    commitment: object
    status: object
    css: str
    precision: str
    domain_due: str
    fill: int
    url: str

    @property
    def category(self) -> str:
        return self.status.category

    @property
    def title(self) -> str:
        return gettext("%(label)s : %(value)s") % {"label": self.commitment.text, "value": self.precision}


def row_view(row) -> RowView:
    commitment, status = row.commitment, row.status
    return RowView(
        commitment=commitment,
        status=status,
        css=CATEGORY_CLASS.get(status.category, "todo"),
        precision=progress_text(commitment, status),
        domain_due=domain_due_text(commitment, status),
        fill=plot_fill(commitment, status),
        url=reverse("plans:commitment", args=[commitment.code]),
    )


def plan_groups(plan) -> list[dict]:
    """Groupes de la page d'un plan (ordre du service), libellés accordés : « Pas commencé 1 », « Réalisés 3 »."""
    return [
        {"category": group["category"], "css": CATEGORY_CLASS.get(group["category"], "todo"),
         "label": group_label(group["category"], len(group["rows"])),
         "rows": [row_view(row) for row in group["rows"]]}
        for group in plan.groups
    ]


def plan_plots(plan) -> list[RowView]:
    """Une case par engagement : réalisés, en cours (les plus avancés d'abord), en retard, pas commencés."""
    views = [row_view(row) for row in plan.rows]
    return sorted(views, key=lambda view: (PLOT_ORDER.index(view.category), -view.fill, view.commitment.code))


# --- visites -------------------------------------------------------------------------------------------


def account_labels(usernames) -> dict[str, str]:
    """Rôle de chaque compte Kobo : « Agent du partenaire B », « Suivi (sous-bureau) »…"""
    from core.accounts import ROLE_LABELS
    from core.models import UserProfile

    names = {name for name in usernames if name}
    labels = {}
    for profile in UserProfile.objects.filter(kobo_username__in=names).select_related("partner"):
        if profile.role == "agent" and profile.partner_id:
            labels[profile.kobo_username] = gettext("Agent du %(partner)s") % {
                "partner": initiale_minuscule(profile.partner.name)}
        else:
            labels[profile.kobo_username] = ROLE_LABELS.get(profile.role) or gettext("Compte Kobo")
    return {name: labels.get(name) or gettext("Compte Kobo « %(name)s »") % {"name": name}
            for name in names}


@dataclass(frozen=True)
class VisitView:
    followup: object
    commitment: object
    css: str
    state_text: str
    by: str
    validation: str
    refused: bool
    photo_url: str
    thumb_url: str

    @property
    def visit_date(self) -> date:
        return self.followup.visit_date

    @property
    def category(self) -> str:
        return self.followup.state


def visit_views(followups, commitments: dict | None = None) -> list[VisitView]:
    """Visites du plus récent au plus ancien, prêtes pour la frise « Visites et preuves »."""
    items = sorted(followups, key=lambda item: (item.visit_date, item.submitted_at or dates.now(), item.kobo_id),
                   reverse=True)
    labels = account_labels(item.submitted_by for item in items)
    views = []
    for item in items:
        commitment = (commitments or {}).get(item.commitment_id) or item.commitment
        state_text = STATES.get(item.state, item.state)
        if item.value is not None and commitment.target is not None:
            state_text = gettext("%(label)s : %(value)s") % {"label": state_text, "value": amount_with_word(commitment, item.value)}
        views.append(VisitView(
            followup=item,
            commitment=commitment,
            css=CATEGORY_CLASS.get(item.state, "todo"),
            state_text=state_text,
            by=labels.get(item.submitted_by) or gettext("Compte Kobo non renseigné"),
            validation=VISIT_VALIDATION.get(item.validation_status, VISIT_VALIDATION[""]),
            refused=item.validation_status == REFUSED,
            photo_url=item.photo.url if item.photo else "",
            thumb_url=(item.photo_thumb or item.photo).url if item.photo else "",
        ))
    return views


def verifier_label(visits: list[VisitView]) -> str:
    """« Vérifié par » : le rôle du compte qui a fait la dernière visite prise en compte."""
    counted = [visit for visit in visits if not visit.refused]
    return counted[0].by if counted else gettext("Pas encore de visite")


def plan_title(cooperative) -> str:
    """Titre du plan le plus récent de la coopérative (« Plan d'engagement 2027 »)."""
    return cooperative.plans.order_by("-year").values_list("title", flat=True).first() or gettext("Plan d'engagement")
