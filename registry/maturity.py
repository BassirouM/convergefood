"""Le profil de maturité d'une coopérative : dix domaines notés sur 100, la situation de référence et chaque
évaluation de suivi.

La référence (le diagnostic) reste toujours visible : chaque nouvelle évaluation s'affiche à côté, avec l'écart.
Les atouts et les points à renforcer se lisent dans la dernière évaluation.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from django.utils import translation
from django.utils.translation import gettext, gettext_lazy

from core import dates
from core import permissions as perms
from core.text import fold

DOMAINS = (
    ("gouvernance", gettext_lazy("Gouvernance")),
    ("gestion", gettext_lazy("Gestion")),
    ("production", gettext_lazy("Production")),
    ("commercialisation", gettext_lazy("Commercialisation")),
    ("transformation", gettext_lazy("Transformation")),
    ("post_recolte", gettext_lazy("Post-récolte et qualité")),
    ("inclusion", gettext_lazy("Inclusion")),
    ("climat", gettext_lazy("Climat et environnement")),
    ("nutrition", gettext_lazy("Nutrition")),
    ("digitalisation", gettext_lazy("Digitalisation")),
)
DOMAIN_LABELS = dict(DOMAINS)
SHOWN = 3  # atouts et points à renforcer : les trois domaines les mieux et les moins bien notés


def _plain(label: str) -> str:
    return " ".join(fold(label).replace("/", " ").replace("-", " ").replace("&", " ").split())


with translation.override("fr"):  # les fiches du diagnostic sont en français
    _FRENCH = {_plain(str(label)): key for key, label in DOMAINS}
ALIASES = _FRENCH | {
    "post recolte qualite": "post_recolte", "post recolte": "post_recolte", "climat environnement": "climat",
    "climat": "climat", "digital": "digitalisation", "numerique": "digitalisation",
}


def domain_key(label: str) -> str:
    """« Post-récolte/qualité » → « post_recolte » ; vide si le domaine est inconnu."""
    return ALIASES.get(_plain(label), "")


def domain_label(key: str) -> str:
    return DOMAIN_LABELS.get(key, key)


def priorities_of(diagnostic) -> list[dict]:
    """Les besoins et la programmation proposée (P1 à P3), avec le nom du domaine ; liste vide sans diagnostic."""
    if diagnostic is None:
        return []
    return [{**item, "label": domain_label(item.get("domain", ""))} for item in diagnostic.priorities]


@dataclass(frozen=True)
class DomainRow:
    key: str
    label: str
    reference: int | None
    latest: int | None
    change: int | None  # dernière évaluation moins la référence ; None s'il n'y a qu'une évaluation

    @property
    def trend(self) -> str:
        if self.change is None or self.change == 0:
            return "stable"
        return "hausse" if self.change > 0 else "baisse"


@dataclass(frozen=True)
class Ranked:
    label: str
    score: int


@dataclass(frozen=True)
class Profile:
    reference: object  # MaturityAssessment | None
    latest: object  # la dernière évaluation (la référence s'il n'y en a pas d'autre)
    rows: list[DomainRow]
    strengths: list[Ranked]
    weaknesses: list[Ranked]
    history: list  # toutes les évaluations, de la plus ancienne à la plus récente

    @property
    def followed(self) -> bool:
        """Vrai dès qu'une évaluation de suivi s'ajoute à la référence."""
        return self.latest is not None and self.reference is not None and self.latest.pk != self.reference.pk

    @property
    def index_change(self):
        if not self.followed or self.reference.index is None or self.latest.index is None:
            return None
        return self.latest.index - self.reference.index


def profile(cooperative) -> Profile | None:
    history = list(cooperative.maturity.all())
    if not history:
        return None
    reference = next((item for item in history if item.is_reference), history[0])
    latest = history[-1]
    rows = []
    for key, label in DOMAINS:
        start, end = reference.scores.get(key), latest.scores.get(key)
        change = end - start if latest.pk != reference.pk and start is not None and end is not None else None
        rows.append(DomainRow(key, label, start, end, change))
    scored = [Ranked(row.label, row.latest) for row in rows if row.latest is not None]
    strengths = sorted(scored, key=lambda item: -item.score)[:SHOWN]
    weaknesses = sorted(scored, key=lambda item: item.score)[:SHOWN]
    return Profile(reference, latest, rows, strengths, weaknesses, history)


class MaturityError(ValueError):
    """Évaluation refusée ; le message dit quoi corriger."""


def can_record(user) -> bool:
    """Le profil de maturité est tenu par la coordination (super administrateur et sous-bureau)."""
    return perms.is_pam(user)


def _check(cooperative, assessed_on: date, scores: dict, current=None) -> None:
    if assessed_on > dates.today():
        raise MaturityError(gettext("La date ne peut pas être dans le futur."))
    missing = [str(label) for key, label in DOMAINS if scores.get(key) is None]
    if missing:
        raise MaturityError(gettext("Notez chaque domaine, de 0 à 100. Manque : %(missing)s.") % {
            "missing": ", ".join(missing)})
    if any(not 0 <= value <= 100 for value in scores.values()):
        raise MaturityError(gettext("Chaque note va de 0 à 100."))
    reference = cooperative.maturity.filter(is_reference=True).first()
    is_reference = current is not None and current.is_reference
    if reference is not None and not is_reference and assessed_on <= reference.assessed_on:
        raise MaturityError(gettext("Une évaluation de suivi vient après la situation de référence (%(date)s).") % {
            "date": f"{reference.assessed_on:%d/%m/%Y}"})


def record(cooperative, data: dict, by):
    """Ajoute une évaluation de suivi. La première évaluation d'une coopérative devient sa situation de référence."""
    from registry.models import MaturityAssessment

    if not can_record(by):
        raise MaturityError(gettext("Seule la coordination tient le profil de maturité."))
    scores = {key: data[key] for key, _label in DOMAINS if data.get(key) is not None}
    _check(cooperative, data["assessed_on"], scores)
    first = not cooperative.maturity.exists()
    return MaturityAssessment.objects.create(
        cooperative=cooperative, assessed_on=data["assessed_on"], source=data["source"].strip(), is_reference=first,
        index=data.get("index"), scores=scores, recorded_by=by)


def correct(assessment, data: dict, by):
    """Corrige une évaluation, la situation de référence comprise : elle reste la référence."""
    if not can_record(by):
        raise MaturityError(gettext("Seule la coordination corrige le profil de maturité."))
    scores = {key: data[key] for key, _label in DOMAINS if data.get(key) is not None}
    _check(assessment.cooperative, data["assessed_on"], scores, current=assessment)
    assessment.assessed_on, assessment.source = data["assessed_on"], data["source"].strip()
    assessment.index, assessment.scores = data.get("index"), scores
    assessment.recorded_by, assessment.recorded_at = by, dates.now()
    assessment.save()
    return assessment
