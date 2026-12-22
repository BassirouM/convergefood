"""Socle des modules : la plateforme grandit module par module, sans toucher au reste.

Un module = une application Django (stocks, prix, SBCC…) qui dit, dans son fichier `module.py`, ce qu'elle apporte :

    MODULE = ModuleSpec("formations", "Formations", "Sessions, participants, attestations.", "utilisateur",
                        setting="formations", urls="formations.urls", nav=(…), coop_tabs=(…), forms=(…), hooks={…})

La plateforme lit ce fichier dans chaque application installée et s'en sert partout :
- `urls` : ses pages, ajoutées aux adresses de la plateforme ;
- `nav`, `coop_tabs` et `record_tabs` : ses entrées dans le menu principal, dans les onglets de l'espace des
  coopératives et dans les onglets de la fiche d'une coopérative (côté équipes) ;
- `forms` : ses formulaires Kobo (synchronisation, réception en direct, Kobo simulé, fichiers XLSForm) ;
- `alert_types` : les types d'alerte qu'il produit, avec leur libellé et leur icône ;
- `media` : les dossiers de fichiers téléversés qu'il garde, chacun avec sa règle d'accès ;
- `hooks` : ses points d'extension, appelés quand le module est actif :
  `alerts(user, at)`, `home_summary(user)` (ses chiffres sur l'accueil), `coop_summary(cooperative)` (ses chiffres
  sur l'accueil d'une coopérative), `todo(user)` (ce qu'il attend du compte : « À faire », « À traiter »),
  `coop_actions(user, cooperative)` (ses formulaires dans « Saisir », sur l'accueil de la coopérative),
  `coverage(cooperatives)` (sa colonne dans la vue « Convergence », voir core/coverage.py),
  `demo_reset()`, `demo_load()`, `demo_finish()`, `demo_checks(expected)`.
Un module se coupe avec le réglage `MODULES` (fichier .env). Les modules « prévus » (la feuille de route) sont dans
`core/roadmap.py`. Guide pas à pas : docs/MODULES.md.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import import_module
from typing import Callable

from django.apps import apps
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.translation import gettext, gettext_lazy

ACTIVE, PLANNED = "actif", "prévu"
ALL = "tous"  # dans le réglage MODULES : tous les modules installés sont actifs
HOOKS = ("alerts", "home_summary", "coop_summary", "todo", "coop_actions", "references", "coverage", "demo_reset",
         "demo_load", "demo_finish", "demo_checks")
DEFAULT_ORDER = 500


@dataclass(frozen=True)
class Figure:
    """Un chiffre clé d'un module sur l'accueil : « 128 engagements », « 42 % réalisés »."""
    value: int
    label: str
    percent: bool = False
    alert: bool = False


@dataclass(frozen=True)
class Summary:
    url: str
    figures: tuple[Figure, ...]
    note: str = ""
    label: str = ""  # remplace le nom du module (par exemple « Plan d'engagement » pour une coopérative)


HIGH, MEDIUM, INFO = "haute", "moyenne", "information"
LEVELS = {HIGH: gettext_lazy("Haute"), MEDIUM: gettext_lazy("Moyenne"), INFO: gettext_lazy("Information")}
NEUTRAL_ICON = "attention"


@dataclass(frozen=True)
class AlertType:
    """Un type d'alerte qu'un module produit (`ModuleSpec.alert_types`) : son libellé dans le filtre et son icône."""
    key: str
    label: str
    icon: str = NEUTRAL_ICON


@dataclass(frozen=True)
class Alert:
    """Une alerte, produite par un module (point d'extension `alerts(user, at)`) et rassemblée par le module Alertes."""
    type: str
    level: str
    title: str
    detail: str = ""
    url: str = ""
    cooperative: object = None
    sort_key: tuple = ()

    @property
    def icon(self) -> str:
        kind = alert_types().get(self.type)
        return kind.icon if kind is not None else NEUTRAL_ICON


@dataclass(frozen=True)
class NavEntry:
    """Une entrée du menu principal (`nav`), un onglet de l'espace des coopératives (`coop_tabs`) ou un onglet de la
    fiche d'une coopérative (`record_tabs` : son adresse reçoit le code de la coopérative)."""
    key: str
    label: str
    icon: str  # nom d'une icône de static/icons/
    url_name: str
    order: int = DEFAULT_ORDER  # rang dans le menu : du plus petit au plus grand
    prefixes: tuple[str, ...] = ()  # autres débuts d'adresse qui gardent l'entrée allumée (« * » : un segment)
    # « module.fonction » qui dit si ce compte voit l'entrée ; vide = tous. Elle reçoit le compte et, pour un onglet
    # de fiche, la coopérative : fonction(user) ou fonction(user, cooperative).
    allowed: str = ""
    badge: str = ""  # « module.fonction » : fonction(user) qui donne le nombre affiché sur l'entrée
    for_cooperatives: bool = False  # entrée du menu principal aussi proposée aux comptes de coopérative
    group: str = ""  # groupe du menu des équipes (core.navigation.GROUPS) ; vide : « Autres rubriques »


@dataclass(frozen=True)
class ModuleSpec:
    key: str
    label: str
    summary: str
    icon: str
    setting: str | None = None  # nom dans le réglage MODULES ; None = toujours actif
    status: str = ACTIVE
    forms: tuple = ()  # formulaires Kobo du module (`kobo.registry.KoboForm`)
    hooks: dict = field(default_factory=dict)
    audience: str = ""
    order: int = DEFAULT_ORDER  # rang : menus, page « Modules », ordre d'appel des points d'extension
    urls: str = ""  # fichier d'adresses du module, ajouté à celles de la plateforme
    nav: tuple[NavEntry, ...] = ()
    coop_tabs: tuple[NavEntry, ...] = ()
    record_tabs: tuple[NavEntry, ...] = ()
    alert_types: tuple[AlertType, ...] = ()
    media: dict = field(default_factory=dict)  # dossier de MEDIA_ROOT → « module.fonction »(user, nom) : le fichier est-il visible ?
    listed: bool = True  # False : pièce du socle, absente de la page « Modules »

    @property
    def enabled(self) -> bool:
        return self.status == ACTIVE and setting_enabled(self.setting)

    @property
    def kobo_forms(self) -> tuple[str, ...]:
        return tuple(form.key for form in self.forms)


def setting_enabled(name: str | None) -> bool:
    """Vrai si le réglage MODULES garde ce nom. Sans nom : toujours. Avec « tous » dans le réglage : tout est gardé."""
    return not name or ALL in settings.MODULES or name in settings.MODULES


# --- Découverte -------------------------------------------------------------------------


def _declared(app_name: str) -> ModuleSpec | None:
    """Le `MODULE` du fichier `module.py` d'une application ; None si elle n'en a pas."""
    path = f"{app_name}.module"
    try:
        found = import_module(path)
    except ModuleNotFoundError as error:
        if error.name == path:
            return None
        raise
    return getattr(found, "MODULE", None)


def _repeated(values) -> list:
    return [value for value, count in Counter(values).items() if count > 1]


def problems(specs) -> list[str]:
    """Ce qui empêche de brancher ces modules ensemble ; liste vide quand tout va bien."""
    found = [f"Deux modules portent la clé « {key} »." for key in _repeated(spec.key for spec in specs)]
    for spec in specs:
        found += [f"Le module « {spec.key} » déclare un point d'extension inconnu : « {name} ». "
                  f"Points possibles : {', '.join(HOOKS)}." for name in spec.hooks if name not in HOOKS]
        found += [f"Le formulaire « {form.key} » dépend du réglage « {form.module} », son module « {spec.key} » "
                  f"du réglage « {spec.setting} » : il faut le même." for form in spec.forms if form.module != spec.setting]
    for attribute, name in (("nav", "entrées de menu"), ("coop_tabs", "onglets"), ("record_tabs", "onglets de fiche")):
        keys = [entry.key for spec in specs for entry in getattr(spec, attribute)]
        found += [f"Deux {name} portent la clé « {key} »." for key in _repeated(keys)]
    found += [f"Deux types d'alerte portent la clé « {key} »."
              for key in _repeated(kind.key for spec in specs for kind in spec.alert_types)]
    found += [f"Deux modules gardent le dossier de fichiers « {folder} »."
              for folder in _repeated(folder for spec in specs for folder in spec.media)]
    forms = [form for spec in specs for form in spec.forms]
    for attribute in ("key", "id_string", "id_base", "default_mock_uid", "mock_setting", "live_setting"):
        found += [f"Deux formulaires Kobo ont la même valeur de `{attribute}` : « {value} »."
                  for value in _repeated(getattr(form, attribute) for form in forms)]
    return found


@lru_cache(maxsize=8)
def _discover(app_names: tuple[str, ...]) -> tuple[ModuleSpec, ...]:
    found = [spec for spec in map(_declared, app_names) if spec is not None]
    faults = problems(found)
    if faults:
        raise ImproperlyConfigured("Modules mal déclarés. " + " ".join(faults))
    return tuple(sorted(found, key=lambda spec: (spec.order, spec.key)))


def installed_modules() -> tuple[ModuleSpec, ...]:
    """Les modules de toutes les applications installées (pièces du socle comprises), dans l'ordre de leur rang."""
    return _discover(tuple(config.name for config in apps.get_app_configs()))


def active_modules() -> list[ModuleSpec]:
    return [module for module in installed_modules() if module.enabled]


def listed_modules() -> list[ModuleSpec]:
    """Les modules présentés sur la page « Modules », actifs ou coupés (les pièces du socle n'y sont pas)."""
    return [module for module in installed_modules() if module.listed]


def planned_modules() -> list[ModuleSpec]:
    """La feuille de route, sans les modules déjà installés."""
    from core.roadmap import PLANNED_MODULES

    installed = {module.key for module in installed_modules()}
    return [module for module in PLANNED_MODULES if module.key not in installed]


def alert_types() -> dict[str, AlertType]:
    """Les types d'alerte des modules actifs, dans l'ordre des modules : il sert aussi à trier les alertes."""
    return {kind.key: kind for module in active_modules() for kind in module.alert_types}


def media_rule(folder: str) -> Callable | None:
    """La règle d'accès d'un dossier de fichiers : celle du module actif qui le garde ; None si aucun ne le garde."""
    path = next((module.media[folder] for module in active_modules() if folder in module.media), None)
    return resolve(path) if path else None


def get_module(key: str) -> ModuleSpec | None:
    return next((module for module in (*installed_modules(), *planned_modules()) if module.key == key), None)


# --- Points d'extension -----------------------------------------------------------------


def resolve(path: str) -> Callable | None:
    """« module.fonction » → la fonction ; None si le module n'est pas encore installé."""
    module_path, _, name = path.rpartition(".")
    if not module_path:
        return None
    try:
        module = import_module(module_path)
    except ModuleNotFoundError as error:
        missing = error.name or ""
        if missing and (module_path == missing or module_path.startswith(missing + ".")):
            return None
        raise
    return getattr(module, name, None)


def hook(module: ModuleSpec, name: str) -> Callable | None:
    path = module.hooks.get(name)
    return resolve(path) if path else None


def run_hooks(name: str, *args, **kwargs) -> list:
    """Appelle le point d'extension `name` de chaque module actif qui le fournit."""
    results = []
    for module in active_modules():
        function = hook(module, name)
        if function is not None:
            results.append(function(*args, **kwargs))
    return results


# --- À faire ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Todo:
    """Une chose qu'un compte a à faire, en tête de son accueil (point d'extension `todo(user)`).
    `action` faux : une simple information (« 1 déclaration attend la vérification de la coordination »)."""

    text: str
    url: str
    action: bool = True
    icon: str = "attention"


def plural(count: int, one: str, many: str) -> str:
    """Le libellé d'un chiffre clé accordé à son nombre : en français, 0 et 1 prennent le singulier ; en anglais, 1."""
    from core.templatetags.fr import english

    return one if (count == 1 if english() else count <= 1) else many


def counted(count: int, one: str, many: str) -> str:
    """« 1 déclaration à vérifier », « 3 déclarations à vérifier » (espace insécable après le nombre)."""
    return one if count == 1 else f"{count}\u00a0{many}"


def _access_todo(user) -> list[Todo]:
    """Les demandes d'accès des membres : le cœur de la plateforme, pas un module."""
    from django.urls import reverse

    from core import permissions as perms
    from core.models import AccessRequest

    if not perms.can_manage_access(user):
        return []
    waiting = AccessRequest.objects.filter(status=AccessRequest.PENDING)
    cooperative_id = perms.user_cooperative_id(user)
    if cooperative_id is not None:
        waiting = waiting.filter(cooperative_id=cooperative_id)
    count = waiting.count()
    if not count:
        return []
    return [Todo(counted(count, gettext("1 demande d'accès d'un membre à traiter"),
                         gettext("demandes d'accès de membres à traiter")),
                 reverse("core:access"), icon="utilisateur")]


def todo_items(user) -> list[Todo]:
    """Ce que la plateforme et chaque module actif demandent à ce compte : les actions d'abord, puis les informations."""
    from core import references

    items = (references.todo(user) + _access_todo(user)
             + [item for result in run_hooks("todo", user) for item in (result or ())])
    return sorted(items, key=lambda item: not item.action)


@dataclass(frozen=True)
class Action:
    """Un bouton « Saisir » de l'accueil de la coopérative : un formulaire qu'un module lui propose
    (point d'extension `coop_actions(user, cooperative)`)."""

    label: str
    url: str
    icon: str = "ajouter"
    order: int = DEFAULT_ORDER  # rang du bouton, du plus petit au plus grand


def coop_actions(user, cooperative) -> list[Action]:
    """Les saisies que les modules actifs proposent à ce compte pour sa coopérative, dans l'ordre des modules."""
    if cooperative is None:
        return []
    actions = [action for result in run_hooks("coop_actions", user, cooperative) for action in (result or ())]
    return sorted(actions, key=lambda action: action.order)
