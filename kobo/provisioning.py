"""Dépose dans un compte KoboToolbox les formulaires de ce site, les déploie, et les remplace quand une liste change.

À la mise en service : `python manage.py installer_formulaires_kobo --fichier .env`. Ensuite, quand une coopérative, un
engagement, un article, un marché ou un message s'ajoute : le bouton « Mettre à jour les formulaires dans Kobo » de la
page « Liaison Kobo ». La plateforme garde l'identifiant et l'empreinte de ce qu'elle a déposé (`DeployedForm`) : elle
sait ainsi quels formulaires ne sont plus à jour, sans rien recopier dans .env. Un formulaire qui n'a encore rien à
proposer (le suivi, tant qu'aucun plan n'a d'engagement) attend : il est déposé dès que sa liste a une réponse.

Chaque formulaire déposé reçoit dans Kobo un service REST, la réception en direct : Kobo envoie chaque nouvelle
soumission au site (`/api/kobo/<formulaire>/`), avec la clé de réception du site (KOBO_WEBHOOK_TOKEN).

Un site de test et un site de production peuvent partager un compte Kobo. Leurs formulaires n'y portent pas le même
titre (`KoboForm.kobo_title`), et aucun des deux ne touche à ceux de l'autre. Un formulaire du même titre que ce site
n'a pas déposé n'est repris que s'il est vide. Avec Ona ou MoDa, les formulaires se déposent à la main (fichiers de
`python manage.py export_xlsform`).
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import requests
from django.conf import settings
from django.urls import reverse

from core import dates
from kobo import xlsform
from kobo.formats import NBSP, KoboError, submissions_label
from kobo.http import MAX_PAGES, WRONG_API, KoboToolboxClient, explain
from kobo.models import DeployedForm, KoboExchange
from kobo.registry import KoboForm, enabled_forms
from kobo.sources import get_kobo

IMPORT_TRIES, IMPORT_WAIT = 20, 1.5  # Kobo lit le fichier en arrière-plan : trente secondes au plus
LIST_PAGE = 100
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
SURVEY = "survey"  # un formulaire, par opposition aux éléments de la bibliothèque du compte
OPERATION = "Mise à jour du formulaire"
FAILURES = (KoboError, requests.RequestException, ValueError, KeyError, TypeError)
NO_COOPERATIVE = (f"Aucune coopérative n'est enregistrée{NBSP}: importez d'abord les coopératives et leurs plans "
                  f"(page «{NBSP}Import{NBSP}»). Les formulaires Kobo en donnent la liste.")
# Ce qui remplira une liste encore vide : le formulaire qui l'attend sera déposé à ce moment-là.
FILLED_WHEN = {
    "engagements": "dès qu'un plan d'engagement aura ses engagements",
    "marches": "dès qu'un marché sera ajouté",
    "articles": "dès qu'un article de stock sera ajouté",
}
RECEPTION_NAME = "ConvergeFood : réception en direct"
RECEPTION_CONNECTED = "réception en direct branchée"
RECEPTION_IN_PLACE = "réception en direct déjà branchée"
RECEPTION_UPDATED = "réception en direct remise à jour"
RECEPTION_REFUSED = f"réception en direct non branchée{NBSP}:"


@dataclass(frozen=True)
class Installed:
    form: KoboForm
    uid: str
    created: bool  # faux : le formulaire était déjà dans le compte
    deployed: bool  # vrai : il a fallu le déployer, ou le redéployer après un remplacement
    updated: bool = False  # vrai : son contenu a été remplacé par les listes d'aujourd'hui
    reception: str = ""  # ce qui a été fait pour la réception en direct ; vide si le site ne la demande pas

    @property
    def summary(self) -> str:
        if self.created:
            return "créé et déployé"
        if self.updated:
            return "mis à jour et redéployé"
        return "déjà à jour, et maintenant déployé" if self.deployed else "déjà à jour"


def remember(form: KoboForm, uid: str, fingerprint: str = "") -> None:
    """Note que Kobo a ce formulaire dans son état d'aujourd'hui."""
    fingerprint = fingerprint or xlsform.fingerprint(xlsform.definition(form))
    DeployedForm.objects.update_or_create(
        form=form.key, defaults={"uid": uid, "fingerprint": fingerprint, "sent_at": dates.now()})


def public_site() -> str:
    """L'adresse publique du site, en https ; vide sinon. Kobo n'envoie les soumissions qu'à une adresse sûre."""
    site = (settings.PUBLIC_URL or "").rstrip("/")
    return site if site.startswith("https://") else ""


def reception_endpoint(form: KoboForm) -> str:
    """L'adresse du site où Kobo envoie chaque nouvelle soumission du formulaire ; vide sans adresse publique."""
    site = public_site()
    return f"{site}{reverse('kobo:webhook', args=[form.key])}" if site else ""


def waiting(form: KoboForm) -> str:
    """Pourquoi ce formulaire ne peut pas encore être déposé dans Kobo, et quand il le sera ; vide s'il peut l'être."""
    empty = xlsform.empty_lists(xlsform.definition(form))
    if not empty:
        return ""
    if xlsform.COOPERATIVES in empty:
        return NO_COOPERATIVE
    name = empty[0]
    return (f"aucune réponse à proposer pour la liste «{NBSP}{name}{NBSP}». Il sera déposé "
            f"{FILLED_WHEN.get(name, 'dès que cette liste aura une réponse')}, avec le bouton «{NBSP}Mettre à jour les "
            f"formulaires dans Kobo{NBSP}» de la page «{NBSP}Liaison Kobo{NBSP}».")


def forms_to_update() -> list[KoboForm]:
    """Les formulaires de ce site que Kobo n'a pas dans leur état d'aujourd'hui : une liste a changé depuis le dernier
    dépôt, ou ce site ne les a jamais déposés et leurs listes ont maintenant des réponses. Rien avec le Kobo simulé, ni
    avec Ona ou MoDa (dépôt à la main)."""
    if settings.KOBO_MODE != "live" or settings.KOBO_API != KoboToolboxClient.api:
        return []
    sent = {key: (uid, fingerprint)
            for key, uid, fingerprint in DeployedForm.objects.values_list("form", "uid", "fingerprint")}
    stale = []
    for form in enabled_forms():
        definition = xlsform.definition(form)
        uid = form.live_uid
        if uid and sent.get(form.key) != (uid, xlsform.fingerprint(definition)):
            stale.append(form)
        elif not uid and not xlsform.empty_lists(definition):
            stale.append(form)
    return stale


def not_ready(forms) -> list[str]:
    """Ce qui empêche de déposer ces formulaires : une question sans aucune réponse à proposer, que Kobo refuserait."""
    empty = [(form, name) for form in forms for name in xlsform.empty_lists(xlsform.definition(form))]
    if any(name == xlsform.COOPERATIVES for _form, name in empty):
        return [NO_COOPERATIVE]
    return [f"Le formulaire «{NBSP}{form.title}{NBSP}» n'a aucune réponse à proposer pour la liste "
            f"«{NBSP}{name}{NBSP}»." for form, name in empty]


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
        """L'identifiant du formulaire du compte qui porte le titre que ce site lui donne, ou une chaîne vide."""
        if self._titles is None:
            self._titles = {}
            for row in self._rows():
                if row.get("asset_type") == SURVEY and row.get("uid"):
                    self._titles.setdefault(str(row.get("name") or ""), str(row["uid"]))
        return self._titles.get(form.kobo_title, "")

    def state(self, uid: str) -> dict:
        """Ce que Kobo dit du formulaire : son titre, ses soumissions, la version déposée et celle qui est déployée."""
        state = self.client._json(f"{self.api}/assets/{uid}/", params={"format": "json"})
        if not isinstance(state, dict):
            raise KoboError(WRONG_API)
        return state

    def send(self, form: KoboForm, sleep=time.sleep, into: str = "", definition=None) -> str:
        """Dépose le fichier XLSForm et attend que Kobo l'ait lu. `into` : le formulaire dont le fichier remplace le
        contenu ; sans lui, Kobo crée un formulaire. Renvoie son identifiant ; il porte ensuite le titre de ce site."""
        workbook = xlsform.workbook_bytes(definition or xlsform.definition(form))
        data = {"name": form.kobo_title, "library": "false"}
        if into:
            data["destination"] = f"{self.api}/assets/{into}/"
        started = self.client._write("POST", f"{self.api}/imports/", data=data,
                                     files={"file": (f"{form.id_string}.xlsx", workbook, XLSX)}).json()
        named = f"«{NBSP}{form.kobo_title}{NBSP}»"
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
                if into and uid != into:
                    raise KoboError(f"Kobo a créé un autre formulaire ({uid}) au lieu de remplacer {named}{NBSP}: "
                                    "supprimez cette copie dans Kobo, puis réessayez.")
                self.client._write("PATCH", f"{self.api}/assets/{uid}/", json={"name": form.kobo_title})
                return uid
            sleep(IMPORT_WAIT)
        raise KoboError(f"Kobo n'a pas fini de lire le fichier du formulaire {named} après "
                        f"{round(IMPORT_TRIES * IMPORT_WAIT)} secondes{NBSP}: relancez la commande.")

    def deploy(self, form: KoboForm, uid: str, state: dict, changed: bool) -> bool:
        """Déploie le formulaire s'il ne l'est pas ; le redéploie si son contenu vient d'être remplacé. Dit s'il a
        fallu le faire. Un formulaire inchangé n'est pas redéployé : un brouillon fait à la main dans Kobo y reste.
        Après un déploiement, relit dans Kobo que la version en service est bien la dernière."""
        target = f"{self.api}/assets/{uid}/deployment/"
        version = state.get("version_id")
        if not state.get("has_deployment"):
            self.client._write("POST", target, json={"active": True})
        elif not changed:
            return False
        elif not version:
            raise KoboError(WRONG_API)  # sans le numéro de la version déposée, Kobo ne redéploierait rien
        else:
            self.client._write("PATCH", target, json={"active": True, "version_id": str(version)})
        if version and self.state(uid).get("deployed_version_id") != version:
            raise KoboError(f"Kobo n'a pas mis en service la dernière version du formulaire «{NBSP}{form.kobo_title}"
                            f"{NBSP}»{NBSP}: ouvrez-le dans Kobo, cliquez sur «{NBSP}Redeploy{NBSP}», puis réessayez.")
        return True

    def _form_of_this_site(self, form: KoboForm) -> tuple[str, dict]:
        """Le formulaire de ce site dans le compte, et ce que Kobo en dit : celui du réglage, sinon celui qui porte son
        titre. Jamais celui de l'autre sorte de site, ni un formulaire rempli que ce site n'a pas déposé."""
        uid = form.live_uid
        if uid:
            state = self.state(uid)
            if state.get("name") != form.other_site_title:
                return uid, state
        uid = self.find(form)
        if not uid:
            return "", {}
        state = self.state(uid)
        count = state.get("deployment__submission_count") or 0
        if count and not DeployedForm.objects.filter(form=form.key, uid=uid).exists():
            raise KoboError(
                f"Le compte Kobo contient déjà un formulaire «{NBSP}{form.kobo_title}{NBSP}» avec "
                f"{submissions_label(count)}, que ce site n'a pas déposé. Renommez-le dans Kobo{NBSP}; ou, si c'est bien "
                f"le formulaire de ce site, donnez son identifiant dans .env ({form.live_setting}={uid}). "
                "Rien n'a été modifié.")
        return uid, state

    def connect_reception(self, form: KoboForm, uid: str, token: str | None = None) -> str:
        """Branche dans Kobo le service REST qui envoie chaque nouvelle soumission du formulaire au site, avec la clé de
        réception ; le remet d'aplomb s'il a une autre clé ou s'il est en pause. Les services des autres sites (un site
        de test sur le même compte) ne sont pas touchés. Vide si le site n'a pas d'adresse publique ou de clé."""
        token = settings.KOBO_WEBHOOK_TOKEN if token is None else token
        endpoint = reception_endpoint(form)
        if not token or not endpoint:
            return ""
        header = f"Token {token}"
        wanted = {"name": RECEPTION_NAME, "endpoint": endpoint, "active": True, "export_type": "json",
                  "auth_level": "no_auth", "email_notification": True,
                  "settings": {"custom_headers": {"Authorization": header}}}
        listing = self.client._json(f"{self.api}/assets/{uid}/hooks/", params={"format": "json"})
        if not isinstance(listing, dict):
            raise KoboError(WRONG_API)
        ours = next((hook for hook in listing.get("results") or []
                     if isinstance(hook, dict) and hook.get("endpoint") == endpoint), None)
        if ours is None:
            self.client._write("POST", f"{self.api}/assets/{uid}/hooks/", json=wanted)
            return RECEPTION_CONNECTED
        options = ours.get("settings") if isinstance(ours.get("settings"), dict) else {}
        headers = options.get("custom_headers") if isinstance(options.get("custom_headers"), dict) else {}
        if ours.get("active") is True and ours.get("export_type") == "json" and headers.get("Authorization") == header:
            return RECEPTION_IN_PLACE
        if not ours.get("uid"):
            raise KoboError(WRONG_API)
        self.client._write("PATCH", f"{self.api}/assets/{uid}/hooks/{ours['uid']}/", json=wanted)
        return RECEPTION_UPDATED

    def install(self, form: KoboForm, sleep=time.sleep, token: str | None = None) -> Installed:
        """Met le formulaire dans Kobo dans son état d'aujourd'hui : créé s'il manque, remplacé si une liste a changé,
        déployé dans les deux cas. Un formulaire déjà à jour n'est que lu. Branche ensuite la réception en direct ;
        un refus de Kobo n'y défait pas le dépôt, il est dit dans `Installed.reception`."""
        definition = xlsform.definition(form)
        fingerprint = xlsform.fingerprint(definition)
        uid, state = self._form_of_this_site(form)
        created = not uid
        changed = created or not DeployedForm.objects.filter(form=form.key, uid=uid, fingerprint=fingerprint).exists()
        if changed:
            uid = self.send(form, sleep, into=uid, definition=definition)
            state = self.state(uid)
        deployed = self.deploy(form, uid, state, changed)
        remember(form, uid, fingerprint)
        try:
            reception = self.connect_reception(form, uid, token)
        except FAILURES as error:
            reception = f"{RECEPTION_REFUSED} {explain(error, form, writing=True)}"
        return Installed(form, uid, created, deployed, updated=changed and not created, reception=reception)


def update_forms(user=None) -> list[Installed]:
    """Redépose dans Kobo les formulaires qui ne sont plus à jour, et l'inscrit au journal des échanges."""
    forms = forms_to_update()
    if not forms:
        return []
    problems = not_ready(forms)
    if problems:
        raise KoboError(" ".join(problems))
    account = Account(get_kobo())
    done = []
    for form in forms:
        operation = f"{OPERATION}{NBSP}: {form.title}"
        try:
            installed = account.install(form)
        except FAILURES as error:
            reason = explain(error, form, writing=True)
            KoboExchange.record(KoboExchange.WRITE, form.key, operation, ok=False, detail=reason, user=user)
            raise KoboError(f"{form.title}{NBSP}: {reason}") from error
        done.append(installed)
        KoboExchange.record(KoboExchange.WRITE, form.key, operation, detail=installed.reception, user=user)
    return done
