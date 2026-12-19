"""Contrôles de `python manage.py check` propres à la plateforme : le branchement des modules."""
from __future__ import annotations

from django.conf import settings
from django.core.checks import Error, Warning, register

from core import modules


def _named_functions(module) -> list[tuple[str, str]]:
    """Tout ce qu'un module nomme par un chemin « module.fonction » : (ce que c'est, le chemin)."""
    found = [(f"point d'extension « {name} »", path) for name, path in module.hooks.items()]
    for entry in (*module.nav, *module.coop_tabs, *module.record_tabs):
        found += [(f"entrée « {entry.key} »", path) for path in (entry.allowed, entry.badge) if path]
    found += [(f"dossier de fichiers « {folder} »", path) for folder, path in module.media.items()]
    for form in module.forms:
        found += [(f"formulaire Kobo « {form.key} »", path) for path in (form.handler, form.clear, form.xlsform) if path]
    return found


@register()
def module_wiring(app_configs, **kwargs) -> list:
    """Chaque fonction qu'un module nomme doit exister : sinon elle ne serait jamais appelée, sans un mot."""
    return [Error(f"Module « {module.key} », {what} : la fonction « {path} » est introuvable.",
                  hint="Corrigez le chemin dans le fichier module.py de ce module.", id="core.E001")
            for module in modules.installed_modules()
            for what, path in _named_functions(module) if modules.resolve(path) is None]


@register()
def module_names(app_configs, **kwargs) -> list:
    """Un nom du réglage MODULES qui ne correspond à aucun module installé est sans doute une faute de frappe."""
    known = sorted({module.setting for module in modules.installed_modules() if module.setting})
    return [Warning(f"Le réglage MODULES nomme « {name} », qui n'est le nom d'aucun module installé.",
                    hint=f"Noms possibles : {', '.join(known)}, ou « {modules.ALL} ».", id="core.W001")
            for name in settings.MODULES if name != modules.ALL and name not in known]
