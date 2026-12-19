"""Crée dans un compte KoboToolbox les formulaires de la plateforme, puis les déploie.

Sert une fois, à la mise en service ou pour un essai : `python manage.py installer_formulaires_kobo`.
Un formulaire déjà réglé (`KOBO_ASSET_UID…`) ou déjà présent dans le compte sous le même titre n'est pas recréé :
la commande peut être relancée sans risque. Avec Ona ou MoDa, les formulaires se déposent à la main
(fichiers de `python manage.py export_xlsform`).
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from kobo import xlsform
from kobo.formats import NBSP, KoboError
from kobo.http import MAX_PAGES, WRONG_API, KoboToolboxClient
from kobo.registry import KoboForm

IMPORT_TRIES, IMPORT_WAIT = 20, 1.5  # Kobo lit le fichier en arrière-plan : trente secondes au plus
LIST_PAGE = 100
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
SURVEY = "survey"  # un formulaire, par opposition aux éléments de la bibliothèque du compte


@dataclass(frozen=True)
class Installed:
    form: KoboForm
    uid: str
    created: bool  # faux : le formulaire était déjà dans le compte
    deployed: bool  # faux : il était déjà déployé


class Account:
    """Le compte KoboToolbox du jeton. La liste de ses formulaires n'est lue qu'une fois."""

    def __init__(self, client: KoboToolboxClient):
        self.client = client
        self.api = f"{client.url}/api/v2"
        self._titles: dict[str, str] | None = None

    def _rows(self):
        """Tous les éléments du compte, page après page."""
        url: str | None = f"{self.api}/assets/"
        params: dict | None = {"format": "json", "limit": LIST_PAGE}
        seen: set[str] = set()
        while url and url not in seen and len(seen) < MAX_PAGES:
            seen.add(url)
            data = self.client._json(url, params=params)
            if not isinstance(data, dict):
                raise KoboError(WRONG_API)
            yield from (row for row in data.get("results") or [] if isinstance(row, dict))
            url, params = self.client._own(data.get("next")), None

    def find(self, form: KoboForm) -> str:
        """L'identifiant du formulaire du compte qui porte ce titre, ou une chaîne vide."""
        if self._titles is None:
            self._titles = {}
            for row in self._rows():
                if row.get("asset_type") == SURVEY and row.get("uid"):
                    self._titles.setdefault(str(row.get("name") or ""), str(row["uid"]))
        return self._titles.get(form.title, "")

    def create(self, form: KoboForm, sleep=time.sleep) -> str:
        """Dépose le fichier XLSForm, attend que Kobo l'ait lu, donne au formulaire son titre ; renvoie son identifiant."""
        workbook = xlsform.workbook_bytes(xlsform.definition(form))
        started = self.client._write("POST", f"{self.api}/imports/", data={"name": form.title, "library": "false"},
                                     files={"file": (f"{form.id_string}.xlsx", workbook, XLSX)}).json()
        named = f"«{NBSP}{form.title}{NBSP}»"
        for _try in range(IMPORT_TRIES):
            state = self.client._json(f"{self.api}/imports/{started['uid']}/", params={"format": "json"})
            messages = state.get("messages") or {}
            if state.get("status") == "error":
                raise KoboError(f"Kobo a refusé le fichier du formulaire {named}{NBSP}: "
                                f"{messages.get('error') or 'raison non donnée'}")
            if state.get("status") == "complete":
                done = [*(messages.get("created") or []), *(messages.get("updated") or [])]
                if not done or not done[0].get("uid"):
                    raise KoboError(WRONG_API)
                uid = str(done[0]["uid"])
                self.client._write("PATCH", f"{self.api}/assets/{uid}/", json={"name": form.title})
                return uid
            sleep(IMPORT_WAIT)
        raise KoboError(f"Kobo n'a pas fini de lire le fichier du formulaire {named} après "
                        f"{round(IMPORT_TRIES * IMPORT_WAIT)} secondes{NBSP}: relancez la commande.")

    def deploy_if_needed(self, uid: str) -> bool:
        """Déploie le formulaire s'il ne l'est pas encore ; dit s'il a fallu le faire."""
        state = self.client._json(f"{self.api}/assets/{uid}/", params={"format": "json"})
        if not isinstance(state, dict):
            raise KoboError(WRONG_API)
        if state.get("has_deployment"):
            return False
        self.client._write("POST", f"{self.api}/assets/{uid}/deployment/", json={"active": True})
        return True

    def install(self, form: KoboForm, sleep=time.sleep) -> Installed:
        uid = form.live_uid or self.find(form)
        created = not uid
        if created:
            uid = self.create(form, sleep)
        return Installed(form, uid, created, self.deploy_if_needed(uid))
