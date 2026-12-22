"""Menu principal, onglets de l'espace coopérative et informations sur l'utilisateur connecté.

Les entrées viennent des modules (`nav` et `coop_tabs` de leur `ModuleSpec`) : rien à ajouter ici pour un nouveau module.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.urls import NoReverseMatch, reverse
from django.utils.translation import gettext_lazy

from core import access, modules
from core import permissions as perms
from core.accounts import ROLE_LABELS, display_name, is_shared_test_account
from core.modules import NavEntry

# Cinq onglets au plus en bas de l'écran du téléphone : au-delà, les derniers passent sous « Plus », une page qui
# les liste. La barre reste lisible sur un écran de 320 px, quel que soit le nombre de modules.
TAB_LIMIT = 5

# Groupes du menu des équipes, dans l'ordre des rangs : un module range ses entrées dans l'un d'eux (NavEntry.group).
GROUPS = {"suivi": gettext_lazy("Suivre"), "activites": gettext_lazy("Activités"),
          "verifier": gettext_lazy("Vérifier"), "kobo": "Kobo", "autres": gettext_lazy("Autres rubriques")}
DEFAULT_GROUP = "autres"  # entrée d'un module qui ne dit pas son groupe


@dataclass(frozen=True)
class NavItem:
    key: str
    label: str
    icon: str
    url: str
    prefixes: tuple[str, ...] = ()
    active: bool = False
    badge: int = 0
    group: str = ""
    group_label: str = ""  # titre du groupe, sur la première entrée de chaque groupe seulement


def _reverse(name: str, *args) -> str | None:
    try:
        return reverse(name, args=args)
    except NoReverseMatch:
        return None


def _item(key: str, label: str, icon: str, url_name: str, *args, prefixes: tuple[str, ...] = ()) -> NavItem | None:
    url = _reverse(url_name, *args)
    if url is None:
        return None
    return NavItem(key=key, label=label, icon=icon, url=url, prefixes=(url, *prefixes))


def _starts(path: str, prefix: str) -> bool:
    """L'adresse commence par ce début ; un « * » y tient la place d'un segment (le code d'un contenu, par exemple)."""
    if "*" not in prefix:
        return path.startswith(prefix)
    pattern = "/".join("[^/]+" if part == "*" else re.escape(part) for part in prefix.split("/"))
    return re.match(pattern, path) is not None


def _mark(items: list[NavItem | None], path: str, badges: dict[str, int]) -> list[NavItem]:
    present = [item for item in items if item is not None]
    best, best_length = None, 0
    if path == "/":
        best = next((item.key for item in present if item.url == "/"), None)
    for item in present:
        for prefix in item.prefixes:
            if prefix != "/" and _starts(path, prefix) and len(prefix) > best_length:
                best, best_length = item.key, len(prefix)
    return [replace(item, active=item.key == best, badge=badges.get(item.key, 0)) for item in present]


def _call(entry: NavEntry, path: str, *args):
    """Appelle la fonction « module.fonction » qu'une entrée déclare (champ `allowed` ou `badge`)."""
    function = modules.resolve(path)
    if function is None:
        raise ImproperlyConfigured(f"Entrée de menu « {entry.key} » : la fonction « {path} » est introuvable.")
    return function(*args)


def _entries(user, attribute: str) -> list[NavEntry]:
    """Les entrées que déclarent les modules actifs (`nav` ou `coop_tabs`) et que ce compte peut voir, par rang."""
    declared = [entry for module in modules.active_modules() for entry in getattr(module, attribute)]
    return [entry for entry in sorted(declared, key=lambda entry: entry.order)
            if not entry.allowed or _call(entry, entry.allowed, user)]


def _items(entries: list[NavEntry], user, path: str) -> list[NavItem]:
    built = [_item(entry.key, entry.label, entry.icon, entry.url_name, prefixes=entry.prefixes) for entry in entries]
    built = [replace(item, group=entry.group or DEFAULT_GROUP) if item is not None else None
             for item, entry in zip(built, entries)]
    badges = {entry.key: int(_call(entry, entry.badge, user)) for entry in entries if entry.badge}
    return _grouped(_mark(built, path, badges))


def _grouped(items: list[NavItem]) -> list[NavItem]:
    """Donne son titre de groupe à la première entrée de chaque groupe (séparateur et titre dans le menu)."""
    result, previous = [], None
    for item in items:
        label = GROUPS.get(item.group, item.group.capitalize()) if item.group != previous else ""
        result.append(replace(item, group_label=label))
        previous = item.group
    return result


def cooperative_tabs(cooperative, current: str, user) -> list[dict]:
    """Onglets de la fiche d'une coopérative, côté équipes : chaque module actif déclare les siens (`record_tabs`)."""
    declared = [entry for module in modules.active_modules() for entry in module.record_tabs]
    tabs = []
    for entry in sorted(declared, key=lambda entry: entry.order):
        if entry.allowed and not _call(entry, entry.allowed, user, cooperative):
            continue
        url = _reverse(entry.url_name, cooperative.code)
        if url is not None:
            tabs.append({"key": entry.key, "label": entry.label, "url": url, "on": entry.key == current})
    return tabs


def _phone_tabs(tabs: list[NavItem], path: str) -> tuple[list[NavItem], list[NavItem]]:
    """Les onglets du bas et ceux qui passent sous « Plus » (allumé si l'un d'eux est ouvert, avec leurs nombres)."""
    url = _reverse("core:more")
    if len(tabs) <= TAB_LIMIT or url is None:
        return tabs, []
    kept, more = tabs[:TAB_LIMIT - 1], tabs[TAB_LIMIT - 1:]
    on_plus = path.startswith(url)
    if on_plus:  # la page « Plus » est sous /ma-cooperative/ : seul « Plus » s'allume
        kept = [replace(item, active=False) for item in kept]
    plus = NavItem(key="more", label=gettext_lazy("Plus"), icon="autres", url=url, prefixes=(url,),
                   active=on_plus or any(item.active for item in more),
                   badge=sum(item.badge for item in more))
    return [*kept, plus], more


def user_context(request) -> dict:
    user = request.user
    role = perms.role(user)
    path = request.path
    coop_account = perms.is_cooperative(user)
    menu = _entries(user, "nav")
    if coop_account:
        all_tabs = _items(_entries(user, "coop_tabs"), user, path)
        tabs, more_tabs = _phone_tabs(all_tabs, path)
        shared = _items([entry for entry in menu if entry.for_cooperatives], user, path)
        nav = all_tabs[:1] + shared + all_tabs[1:]
        menu_nav = shared
    else:
        tabs, more_tabs = [], []
        nav = _items(menu, user, path)
        menu_nav = nav
    cooperative = getattr(getattr(user, "profile", None), "cooperative", None) if coop_account else None
    manage_access = perms.can_manage_access(user)
    return {
        "USER_NAME": display_name(user),
        "USER_ROLE": ROLE_LABELS.get(role, ""),
        "USER_ROLE_CODE": role,
        "USER_COOPERATIVE": cooperative,
        "IS_COOP": coop_account,
        "IS_COOP_MEMBER": role == perms.MEMBRE,
        "BASE_TEMPLATE": "base_mobile.html" if coop_account else "base.html",
        "CAN_MANAGE_ACCESS": manage_access,
        "CAN_SHARE": perms.can_share(user) and _reverse("core:share") is not None,
        "CAN_BACKUP": perms.can_download_backup(user),
        "CAN_CHANGE_PASSWORD": not is_shared_test_account(user),
        "CAN_IMPORT": perms.can_import(user) and _reverse("plans:import") is not None,
        "PENDING_ACCESS": access.pending_count(user) if manage_access else 0,
        "NAV": nav,
        "MENU_NAV": menu_nav,
        "COOP_TABS": tabs,
        "MORE_TABS": more_tabs,
        # Les liens du menu n'apparaissent que si la page existe (modules livrés au fil des tâches).
        "CAN_RESET_DEMO": perms.can_reset_demo(user) and _reverse("core:demo_reset") is not None,
        "CAN_SEE_EMAILS": bool(settings.DEMO_MODE) and perms.can_view_emails(user)
        and _reverse("digest:emails") is not None,
    }
