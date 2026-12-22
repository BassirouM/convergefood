"""Fiche de la coopérative : son administrateur propose, le PAM confirme (et corrige lui-même une erreur), la fiche
confirmée part dans Kobo."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils.translation import gettext, gettext_lazy

from core import dates
from core import permissions as perms
from core.programme import PROJECT_REGIONS, REGION_NAMES
from core.templatetags.fr import date_fr, nombre
from plans.constants import SECTORS
from registry.models import ORGANIZATION_TYPES, PRODUCTION_PLANS, CooperativeSheet, SheetUpdate

logger = logging.getLogger(__name__)
NBSP = "\u00a0"


IDENTIFICATION, INSTITUTION = "identification", "institution"
SECTIONS = ((IDENTIFICATION, gettext_lazy("Identification et positionnement")),
            (INSTITUTION, gettext_lazy("Profil institutionnel, membres et capacités de base")))


@dataclass(frozen=True)
class SheetField:
    key: str
    label: str
    target: str  # "cooperative" (région, filière, membres… : utilisés par le tableau de bord) ou "sheet"
    kind: str  # "int", "decimal", "text", "date", "choice" ou "bool" (oui, non, non renseigné)
    unit: str = ""
    section: str = INSTITUTION
    choices: tuple = ()


FIELDS = (
    SheetField("region", gettext_lazy("Région"), "cooperative", "choice", section=IDENTIFICATION,
               choices=tuple((name, REGION_NAMES[name]) for name in PROJECT_REGIONS)),
    SheetField("department", gettext_lazy("Département"), "cooperative", "text", section=IDENTIFICATION),
    SheetField("commune", gettext_lazy("Arrondissement (commune)"), "cooperative", "text", section=IDENTIFICATION),
    SheetField("locality", gettext_lazy("Localité ou village"), "sheet", "text", section=IDENTIFICATION),
    SheetField("sector", gettext_lazy("Filière cible"), "cooperative", "choice", section=IDENTIFICATION, choices=tuple(SECTORS.items())),
    SheetField("organization_type", gettext_lazy("Type d'organisation"), "sheet", "choice", section=IDENTIFICATION,
               choices=tuple(ORGANIZATION_TYPES)),
    SheetField("registration", gettext_lazy("Numéro d'enregistrement"), "sheet", "text", section=IDENTIFICATION),
    SheetField("members", gettext_lazy("Membres"), "cooperative", "int"),
    SheetField("women_members", gettext_lazy("dont femmes"), "cooperative", "int"),
    SheetField("young_members", gettext_lazy("dont jeunes (moins de 35 ans)"), "sheet", "int"),
    SheetField("bank_account", gettext_lazy("Compte bancaire"), "sheet", "bool"),
    SheetField("production_plan", gettext_lazy("Plan de production"), "sheet", "choice", choices=tuple(PRODUCTION_PLANS)),
    SheetField("basic_processing", gettext_lazy("Transformation de base"), "sheet", "bool"),
    SheetField("area_ha", gettext_lazy("Superficie cultivée"), "sheet", "decimal", "ha"),
    SheetField("storage_t", gettext_lazy("Capacité de stockage"), "sheet", "decimal", "t"),
    SheetField("last_assembly", gettext_lazy("Dernière assemblée générale"), "sheet", "date"),
)
FIELD_BY_KEY = {field.key: field for field in FIELDS}


class UpdateError(Exception):
    """Mise à jour refusée ; le message dit quoi faire."""


@dataclass(frozen=True)
class Line:
    label: str
    value: str


@dataclass(frozen=True)
class ChangeLine:
    label: str
    old: str
    new: str


def own_cooperative(user):
    """La coopérative d'un compte de coopérative (administrateur ou membre accepté), sinon None."""
    from plans.models import Cooperative

    cooperative_id = perms.user_cooperative_id(user)
    if cooperative_id is None:
        return None
    return Cooperative.objects.select_related("partner").filter(pk=cooperative_id).first()


def sheet_of(cooperative) -> CooperativeSheet:
    sheet, _created = CooperativeSheet.objects.get_or_create(cooperative=cooperative)
    return sheet


def _owner(cooperative, sheet, field: SheetField):
    return cooperative if field.target == "cooperative" else sheet


def current_values(cooperative) -> dict:
    sheet = sheet_of(cooperative)
    return {field.key: getattr(_owner(cooperative, sheet, field), field.key) for field in FIELDS}


def stored(value):
    """Forme gardée dans le journal des changements (JSON) : entiers, textes, décimaux et dates en texte."""
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return str(value.quantize(Decimal("0.1")))
    if isinstance(value, date):
        return value.isoformat()
    return value


def _model_value(field: SheetField, value):
    if value is None:  # membres et femmes de la coopérative : 0 ; chiffres de la fiche : vides
        if field.kind in ("text", "choice"):
            return ""
        return 0 if field.kind == "int" and field.target == "cooperative" else None
    if field.kind == "int":
        return int(value)
    if field.kind == "decimal":
        return Decimal(str(value))
    if field.kind == "date":
        return date.fromisoformat(value) if isinstance(value, str) else value
    return value


def display(field: SheetField, value) -> str:
    if value is None or value == "":
        return gettext("non renseigné")
    if field.kind == "bool":
        return gettext("Oui") if value else gettext("Non")
    if field.kind == "choice":
        label = str(dict(field.choices).get(value, value))
        return label[:1].upper() + label[1:]
    if field.kind == "date":
        return date_fr(date.fromisoformat(value) if isinstance(value, str) else value)
    if field.kind in ("int", "decimal"):
        text = nombre(value)
        return f"{text}{NBSP}{field.unit}" if field.unit else text
    return str(value)


def facts(cooperative) -> list[Line]:
    """La fiche telle qu'elle est (confirmée) : membres, femmes (avec leur part), jeunes, terres, magasin…"""
    from core.numbers import pct

    values = current_values(cooperative)
    lines = []
    for field in FIELDS:
        text = display(field, values[field.key])
        if field.key == "women_members" and values["members"]:
            text = f"{text} ({pct(values['women_members'], values['members'])}{NBSP}%)"
        lines.append(Line(field.label, text))
    return lines


@dataclass(frozen=True)
class FactSection:
    key: str
    title: str
    lines: list[Line]


def fact_sections(cooperative) -> list[FactSection]:
    """La fiche en deux parties, comme les fiches du diagnostic : identification, puis profil institutionnel."""
    lines = facts(cooperative)
    return [FactSection(key, title, [line for line, field in zip(lines, FIELDS) if field.section == key])
            for key, title in SECTIONS]


def form_initial(cooperative) -> dict:
    """Valeurs de départ du formulaire de la fiche : « oui » ou « non » pour les cases à deux réponses."""
    values = current_values(cooperative)
    for field in FIELDS:
        if field.kind == "bool":
            values[field.key] = {True: "oui", False: "non"}.get(values[field.key], "")
    return values


def missing_count(cooperative) -> int:
    """Nombre d'informations de la fiche encore « non renseigné »."""
    values = current_values(cooperative)
    return sum(1 for field in FIELDS if values[field.key] is None or values[field.key] == "")


def pending_update(cooperative) -> SheetUpdate | None:
    return cooperative.sheet_updates.filter(status=SheetUpdate.PENDING).first()


def latest_decision(cooperative) -> SheetUpdate | None:
    return cooperative.sheet_updates.exclude(status=SheetUpdate.PENDING).order_by("-decided_at", "-id").first()


def change_lines(update: SheetUpdate) -> list[ChangeLine]:
    """Dans l'ordre de la fiche : PostgreSQL ne garde pas l'ordre des clés d'un champ JSON."""
    return [ChangeLine(field.label, display(field, update.changes[field.key][0]),
                       display(field, update.changes[field.key][1]))
            for field in FIELDS if field.key in update.changes]


def partner_label(cooperative) -> str:
    """« partenaire B » : le nom du partenaire dans une phrase."""
    name = cooperative.partner.name if cooperative.partner_id else "partenaire"
    return name[:1].lower() + name[1:]


def _changes(cooperative, values: dict) -> dict:
    """Ce qui change : seulement les informations données (une information absente reste telle quelle)."""
    current = current_values(cooperative)
    changes = {}
    for field in FIELDS:
        if field.key not in values:
            continue
        old, new = stored(current[field.key]), stored(values[field.key])
        if old != new:
            changes[field.key] = [old, new]
    if not changes:
        raise UpdateError(gettext("Aucun changement : la fiche est déjà à jour."))
    return changes


def _apply(cooperative, changes: dict, by, at) -> None:
    sheet = sheet_of(cooperative)
    for key, (_old, new) in changes.items():
        field = FIELD_BY_KEY.get(key)
        if field is not None:
            setattr(_owner(cooperative, sheet, field), key, _model_value(field, new))
    cooperative.save()
    sheet.confirmed_at, sheet.confirmed_by = at, by
    sheet.save()
    _record_in_kobo(cooperative, by)


def propose(cooperative, values: dict, by, note: str = "") -> SheetUpdate:
    if not perms.can_edit_sheet(by, cooperative):
        raise UpdateError(gettext("Seul l'administrateur de la coopérative met sa fiche à jour."))
    with transaction.atomic():
        if pending_update(cooperative) is not None:
            raise UpdateError(gettext("Une mise à jour attend déjà la confirmation de la coordination."))
        changes = _changes(cooperative, values)
        update = SheetUpdate.objects.create(
            cooperative=cooperative, changes=changes, note=(note or "").strip()[:300], proposed_by=by,
            proposed_at=dates.now(),
        )
    logger.info("Fiche de %s : mise à jour proposée par %s (%s).", cooperative.code, by.get_username(), ", ".join(changes))
    return update


def _record_in_kobo(cooperative, by) -> None:
    """Journal Kobo : la fiche confirmée part dans Kobo (Kobo simulé dans cette version)."""
    from kobo.models import KoboExchange

    if settings.KOBO_MODE == "live":
        logger.warning("Fiche de %s confirmée : aucun formulaire Kobo « fiche » configuré, rien n'est envoyé.",
                       cooperative.code)
        return
    KoboExchange.record(KoboExchange.WRITE, "fiche", f"Fiche de la coopérative {cooperative.name} confirmée",
                        count=1, user=by)


def confirm(update: SheetUpdate, by) -> str:
    cooperative = update.cooperative
    if not perms.can_confirm_update(by, cooperative):
        raise UpdateError(gettext("Seule la coordination confirme la fiche d'une coopérative."))
    with transaction.atomic():
        update = SheetUpdate.objects.select_for_update().get(pk=update.pk)
        if update.status != SheetUpdate.PENDING:
            raise UpdateError("Cette mise à jour a déjà reçu une réponse.")
        at = dates.now()
        _apply(cooperative, update.changes, by, at)
        update.status, update.decided_by, update.decided_at = SheetUpdate.CONFIRMED, by, at
        update.save()
    logger.info("Fiche de %s confirmée par %s.", cooperative.code, by.get_username())
    return gettext("Fiche de la coopérative %(name)s confirmée : elle part à jour dans Kobo.") % {
        "name": cooperative.name}


def correct(cooperative, values: dict, by, note: str = "") -> SheetUpdate:
    """La coordination corrige elle-même une erreur de la fiche : le changement compte tout de suite et reste dans
    l'historique des mises à jour, comme une mise à jour confirmée."""
    if not perms.can_correct_profile(by):
        raise UpdateError(gettext("Seule la coordination corrige la fiche d'une coopérative."))
    with transaction.atomic():
        if pending_update(cooperative) is not None:
            raise UpdateError(gettext("Une mise à jour de la coopérative attend votre réponse : confirmez-la ou renvoyez-la d'abord."))
        changes = _changes(cooperative, values)
        at = dates.now()
        update = SheetUpdate.objects.create(
            cooperative=cooperative, changes=changes, note=(note or "").strip()[:300] or "Correction de la coordination",
            proposed_by=by, proposed_at=at, status=SheetUpdate.CONFIRMED, decided_by=by, decided_at=at)
        _apply(cooperative, changes, by, at)
    logger.info("Fiche de %s corrigée par %s (%s).", cooperative.code, by.get_username(), ", ".join(changes))
    return update


def send_back(update: SheetUpdate, by, remark: str) -> str:
    cooperative = update.cooperative
    if not perms.can_confirm_update(by, cooperative):
        raise UpdateError(gettext("Seule la coordination répond à la mise à jour d'une coopérative."))
    remark = (remark or "").strip()
    if len(remark) < 3:
        raise UpdateError(gettext("Écrivez ce que la coopérative doit corriger."))
    with transaction.atomic():
        update = SheetUpdate.objects.select_for_update().get(pk=update.pk)
        if update.status != SheetUpdate.PENDING:
            raise UpdateError("Cette mise à jour a déjà reçu une réponse.")
        update.status, update.decided_by, update.decided_at = SheetUpdate.RETURNED, by, dates.now()
        update.remark = remark[:300]
        update.save()
    return gettext("Mise à jour renvoyée à la coopérative %(name)s, avec votre remarque.") % {
        "name": cooperative.name}


def scoped_updates(user):
    """Mises à jour visibles : toutes pour le PAM, celles des coopératives de son partenaire pour un agent."""
    updates = SheetUpdate.objects.select_related("cooperative__partner", "proposed_by__profile", "decided_by__profile")
    if perms.role(user) == perms.AGENT:
        partner_id = getattr(getattr(user, "profile", None), "partner_id", None)
        return updates.filter(cooperative__partner_id=partner_id) if partner_id else updates.none()
    return updates if perms.can_view_updates(user) else updates.none()


def pending_count(user) -> int:
    """Nombre affiché sur l'entrée du menu : ce que ce compte doit confirmer."""
    if not perms.can_confirm_update(user):
        return 0
    return scoped_updates(user).filter(status=SheetUpdate.PENDING).count()


def home_summary(user):
    """Chiffres du registre sur l'accueil (point d'extension) : pour le PAM et les agents seulement."""
    from django.urls import reverse

    from core.modules import Figure, Summary, plural
    from plans.models import Cooperative

    if not perms.can_view_updates(user):
        return None
    updates = scoped_updates(user)
    pending = updates.filter(status=SheetUpdate.PENDING).count()
    cooperatives = perms.dashboard_cooperatives(user)
    if perms.role(user) == perms.AGENT:
        cooperatives = Cooperative.objects.filter(partner_id=user.profile.partner_id)
    sheets = CooperativeSheet.objects.filter(cooperative__in=cooperatives).count()
    confirmed = updates.filter(status=SheetUpdate.CONFIRMED).count()
    return Summary(url=reverse("registry:updates"), figures=(
        Figure(sheets, plural(sheets, gettext("fiche"), gettext("fiches"))),
        Figure(pending, gettext("à confirmer"), alert=bool(pending)),
        Figure(confirmed, plural(confirmed, gettext("confirmée"), gettext("confirmées"))),
    ))
