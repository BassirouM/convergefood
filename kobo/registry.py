"""Formulaires Kobo de la plateforme : toute donnée de terrain arrive par l'un d'eux.

Un formulaire = un « asset » Kobo (MoDa au PAM). La synchronisation, la réception en direct,
le Kobo simulé de la démonstration et l'export XLSForm s'appuient tous sur ce registre.
Chaque module déclare ses formulaires dans son fichier `module.py` (champ `forms` de son `ModuleSpec`) et écrit
leur traitement : une fonction qui reçoit la soumission au format Kobo et renvoie « created », « updated » ou
« unchanged ». Rien à ajouter ici.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from importlib import import_module

from django.conf import settings

from core import brand, modules


def site_title(title: str, test_site: bool) -> str:
    """Le titre d'un formulaire dans Kobo. Celui d'un site de test le dit : un agent ne le confond pas avec le vrai, et
    un site de test peut partager le compte Kobo de la production sans toucher à ses formulaires."""
    return f"{title} ({brand.TEST_SITE.lower()})" if test_site else title


@dataclass(frozen=True)
class KoboForm:
    key: str
    title: str
    id_string: str
    module: str | None  # clé du réglage MODULES qui l'active ; None = toujours actif
    default_mock_uid: str
    mock_setting: str
    live_setting: str
    handler: str  # chemin de la fonction de traitement
    id_base: int  # les _id du Kobo simulé commencent juste après
    description: str = ""
    clear: str = ""  # fonction qui efface la copie locale (reconstruction depuis Kobo)
    fields: tuple[str, ...] = ()  # questions que le formulaire Kobo doit contenir (test de connexion)
    xlsform: str = ""  # fonction qui décrit le formulaire à déposer dans Kobo (voir `kobo/xlsform.py`)

    @property
    def mock_uid(self) -> str:
        return getattr(settings, self.mock_setting, "") or self.default_mock_uid

    @property
    def live_uid(self) -> str:
        """L'identifiant du formulaire dans le vrai Kobo : celui du réglage, sinon celui du formulaire que ce site y a
        déposé. La plateforme le retient elle-même : rien à recopier dans .env."""
        configured = getattr(settings, self.live_setting, "") or ""
        if configured:
            return configured
        from kobo.models import DeployedForm  # le registre est lu avant que les modèles soient prêts

        return DeployedForm.objects.filter(form=self.key).values_list("uid", flat=True).first() or ""

    @property
    def asset_uid(self) -> str:
        return self.live_uid if settings.KOBO_MODE == "live" else self.mock_uid

    @property
    def kobo_title(self) -> str:
        """Le titre que ce site donne au formulaire dans Kobo, et que le téléphone affiche."""
        return site_title(self.title, settings.DEMO_MODE)

    @property
    def other_site_title(self) -> str:
        """Le titre du même formulaire pour l'autre sorte de site (de test ou de production)."""
        return site_title(self.title, not settings.DEMO_MODE)

    @property
    def mock_form_id(self) -> int:
        """Numéro du formulaire dans le Kobo simulé quand il parle le dialecte Ona (un formulaire y a un numéro)."""
        return self.id_base // 10_000

    @property
    def mock_uuid(self) -> str:
        """Identifiant unique du formulaire déployé dans le Kobo simulé : il faut le donner pour y envoyer une saisie."""
        return uuid.uuid5(uuid.NAMESPACE_URL, f"convergefood/kobo-simule/{self.key}").hex

    @property
    def enabled(self) -> bool:
        if not modules.setting_enabled(self.module):
            return False
        try:
            import_module(self.handler.rpartition(".")[0])
        except ModuleNotFoundError:
            return False
        return True

    def apply(self, payload: dict) -> str:
        module_path, _, name = self.handler.rpartition(".")
        return getattr(import_module(module_path), name)(payload)

    def clear_local_copy(self) -> int:
        if not self.clear:
            return 0
        module_path, _, name = self.clear.rpartition(".")
        return getattr(import_module(module_path), name)()


def all_forms() -> tuple[KoboForm, ...]:
    """Les formulaires que déclarent les modules installés (champ `forms` de leur `ModuleSpec`), actifs ou non."""
    return tuple(form for module in modules.installed_modules() for form in module.forms)


def enabled_forms() -> list[KoboForm]:
    return [form for form in all_forms() if form.enabled]


def get_form(key: str) -> KoboForm:
    for form in all_forms():
        if form.key == key:
            return form
    raise KeyError(key)


def form_for_mock_uid(uid: str) -> KoboForm | None:
    return next((form for form in all_forms() if form.mock_uid == uid and form.enabled), None)


def form_for_mock_form_id(form_id: int) -> KoboForm | None:
    return next((form for form in all_forms() if form.mock_form_id == form_id and form.enabled), None)


def form_for_mock_uuid(mock_uuid: str) -> KoboForm | None:
    return next((form for form in all_forms() if form.mock_uuid == mock_uuid and form.enabled), None)


def form_for_id_string(id_string: str) -> KoboForm | None:
    return next((form for form in all_forms() if form.id_string == id_string and form.enabled), None)
