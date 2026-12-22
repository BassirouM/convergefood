"""Filtres communs : un seul composant, lu dans l'adresse et réutilisé par toutes les pages.

Les choix proposés viennent des données visibles par le compte ; une valeur inconnue est ignorée.
Un filtre réduit tous les chiffres, graphiques et tableaux de la page.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urlencode

from django.db.models import Q

from django.utils.translation import gettext, gettext_lazy, pgettext_lazy

from core import dates
from core.programme import region_name
from core.templatetags.fr import english, mois_fr
from core.text import fold, french_sort_key
from core.text_db import french_order
from plans.constants import CATEGORIES, DOMAINS, SECTORS

LABELS = {
    "region": gettext_lazy("Région"), "departement": gettext_lazy("Département"), "commune": gettext_lazy("Commune"),
    "filiere": gettext_lazy("Filière"), "partenaire": gettext_lazy("Partenaire"), "cooperative": gettext_lazy("Coopérative"),
    "domaine": gettext_lazy("Domaine"), "etat": gettext_lazy("État"), "mois": gettext_lazy("Mois"),
    "q": gettext_lazy("Recherche"),
}
_ALL_F, _ALL_M = pgettext_lazy("filtre", "toutes"), pgettext_lazy("filtre", "tous")
ALL_LABELS = {
    "region": _ALL_F, "departement": _ALL_M, "commune": _ALL_F, "filiere": _ALL_F, "partenaire": _ALL_M,
    "cooperative": _ALL_F, "domaine": _ALL_M, "etat": _ALL_M,
}
DASHBOARD_KEYS = ("region", "departement", "commune", "filiere", "partenaire", "cooperative", "domaine", "mois")
LIST_KEYS = ("region", "departement", "commune", "filiere", "partenaire", "cooperative", "domaine", "q")
MONTH_PATTERN = re.compile(r"^(\d{4})-(\d{2})$")
COOP_FIELDS = {"region": "region", "departement": "department", "commune": "commune", "filiere": "sector"}


@dataclass(frozen=True)
class ExtraFilter:
    """Filtre propre à un module (article, thème, niveau d'alerte…) : libellé, choix « tous », valeurs.
    La page applique elle-même ces filtres ; le composant les affiche, les valide et en fait des puces."""
    label: str
    default: str
    choices: tuple[tuple[str, str], ...]


@dataclass
class CoopFilters:
    keys: tuple[str, ...]
    base: object  # coopératives visibles par le compte (QuerySet)
    values: dict[str, str] = field(default_factory=dict)
    first_month: date | None = None
    extra: dict = field(default_factory=dict)  # clé → ExtraFilter

    # --- construction -------------------------------------------------------------------------

    @classmethod
    def from_request(cls, request, base, keys: tuple[str, ...] = DASHBOARD_KEYS, extra: dict | None = None) -> "CoopFilters":
        from plans.services import first_month_with_visit

        first_month = first_month_with_visit(base) if "mois" in keys else None
        filters = cls(keys=tuple(keys), base=base, first_month=first_month, extra=dict(extra or {}))
        raw = {key: request.GET.get(key, "").strip()[:80] for key in keys}
        filters.values = {key: value for key, value in raw.items() if value and filters._is_valid(key, value)}
        return filters

    @property
    def nothing_loaded(self) -> bool:
        """Aucune coopérative visible par ce compte : rien n'est encore chargé, ce n'est pas l'effet d'un filtre."""
        return not self.base.exists()

    def _is_valid(self, key: str, value: str) -> bool:
        if key == "q":
            return True
        return value in {option for option, _label in self.options().get(key, [])}

    # --- choix proposés ---------------------------------------------------------------------------

    def _distinct(self, field_name: str) -> list[str]:
        values = self.base.exclude(**{field_name: ""}).values_list(field_name, flat=True).distinct()
        return sorted(set(values), key=french_sort_key)

    def _regions(self) -> list[str]:
        """Les trois régions du projet, même sans donnée chargée, puis toute autre région trouvée."""
        from plans.constants import REGIONS

        found = self._distinct("region")
        if self.base.count() <= 1:  # une seule coopérative (espace coopérative) : sa région seulement
            return found
        return list(REGIONS) + [value for value in found if value not in REGIONS]

    def months(self) -> list[tuple[str, str]]:
        """Mois passés avec des visites ; le mois en cours (« situation au … ») est le choix par défaut."""
        today = dates.today()
        options, cursor = [], self.first_month
        while cursor and (cursor.year, cursor.month) < (today.year, today.month):
            options.append((f"{cursor:%Y-%m}", mois_fr(cursor)))
            cursor = date(cursor.year + cursor.month // 12, cursor.month % 12 + 1, 1)
        return list(reversed(options))

    def options(self) -> dict[str, list[tuple[str, str]]]:
        if hasattr(self, "_options"):
            return self._options
        from plans.models import Partner

        sectors = set(self.base.values_list("sector", flat=True))
        partners = Partner.objects.filter(cooperatives__in=self.base).distinct().order_by("code")
        options = {
            "region": [(value, region_name(value)) for value in self._regions()],
            "departement": [(value, value) for value in self._distinct("department")],
            "commune": [(value, value) for value in self._distinct("commune")],
            "filiere": [(key, label.capitalize()) for key, label in SECTORS.items() if key in sectors],
            "partenaire": [(partner.code, partner.name) for partner in partners],
            "cooperative": [(coop.code, coop.name) for coop in self.base.order_by(*french_order("name"))],
            "domaine": list(DOMAINS.items()),
            "etat": list(CATEGORIES.items()),
            "mois": self.months(),
        }
        options.update({key: list(spec.choices) for key, spec in self.extra.items()})
        self._options = options
        return options

    # --- application ------------------------------------------------------------------------------

    def apply(self, queryset):
        values = self.values
        for key, field_name in COOP_FIELDS.items():
            if values.get(key):
                queryset = queryset.filter(**{field_name: values[key]})
        if values.get("partenaire"):
            queryset = queryset.filter(partner__code=values["partenaire"])
        if values.get("cooperative"):
            queryset = queryset.filter(code=values["cooperative"])
        if values.get("q"):
            text = fold(values["q"])  # sans tenir compte des accents ni des majuscules
            queryset = queryset.filter(
                Q(name__plain__contains=text) | Q(commune__plain__contains=text)
                | Q(plans__commitments__text__plain__contains=text)
            ).distinct()
        return queryset

    @property
    def cooperatives(self):
        return self.apply(self.base)

    @property
    def domain(self) -> str | None:
        return self.values.get("domaine") or None

    @property
    def state(self) -> str | None:
        return self.values.get("etat") or None

    def month_end(self) -> date | None:
        match = MONTH_PATTERN.match(self.values.get("mois", ""))
        if not match:
            return None
        return min(dates.month_end(int(match.group(1)), int(match.group(2))), dates.today())

    @property
    def at(self) -> date:
        """Date de calcul : fin du mois choisi, sinon la date du jour."""
        return self.month_end() or dates.today()

    @property
    def active(self) -> bool:
        return bool(self.values)

    # --- liens ---------------------------------------------------------------------------------------

    def querystring(self, exclude: tuple[str, ...] = (), **extra) -> str:
        """« ?partenaire=B&mois=2027-03 » (vide sans filtre) : les liens entre pages gardent les filtres."""
        params = {key: value for key, value in self.values.items() if key not in exclude}
        params.update({key: value for key, value in extra.items() if value not in (None, "")})
        return f"?{urlencode(params)}" if params else ""

    def label(self, key: str) -> str:
        return self.extra[key].label if key in self.extra else LABELS[key]

    def label_for(self, key: str, value: str) -> str:
        if key == "q":
            return f"« {value} »"
        return dict(self.options().get(key, [])).get(value, value)

    def chips(self) -> list[dict]:
        return [
            {"key": key, "label": self.label(key), "value": self.label_for(key, value),
             "remove_url": self.querystring(exclude=(key,)) or "?"}
            for key, value in self.values.items()
        ]

    def fields(self) -> list[dict]:
        """Listes déroulantes à afficher (la recherche `q` est un champ à part)."""
        rows = []
        for key in self.keys:
            if key == "q":
                continue
            choices = self.options()[key]
            if key in self.extra:
                default = self.extra[key].default
            elif key == "mois":
                default = mois_fr(dates.today())
            elif len(choices) == 1 and not self.values.get(key):
                default, choices = choices[0][1], []  # une seule valeur possible : « Région : Extrême-Nord »
            else:
                default = ALL_LABELS[key]
            rows.append({"key": key, "label": self.label(key), "default": default, "choices": choices,
                         "value": self.values.get(key, "")})
        return rows

    @property
    def has_search(self) -> bool:
        return "q" in self.keys

    def describe(self) -> str:
        """« Partenaire : Partenaire B ; Mois : mars 2027 » (exports, titres)."""
        separator = "; " if english() else " ; "
        return separator.join(gettext("%(label)s : %(value)s") % {"label": chip["label"], "value": chip["value"]}
                              for chip in self.chips()) or gettext("aucun filtre")
