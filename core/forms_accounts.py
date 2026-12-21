"""Formulaires de « Comptes et accès ».

- L'administrateur d'une coopérative ajoute un membre de sa coopérative (lecture seule) : nom, identifiant, adresse.
- Le super administrateur crée un compte de tout profil, sauf super administrateur, avec les détails de ce profil.
Le compte naît sans mot de passe : la personne le choisit avec un code de premier accès (core/codes.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from django import forms

from core import identifiers
from core import permissions as perms
from core.forms import EMAIL_NEEDED, PHONE_NEEDED, clean_new_identifier
from core.models import ORGANIZATIONS, ROLES, UserProfile
from core.text_db import french_order

CREATABLE_ROLES = (perms.SUIVI, perms.LECTEUR, perms.AGENCY_ADMIN, perms.AGENT, perms.COOPERATIVE, perms.MEMBRE)
# Détails gardés pour chaque profil ; ceux des autres profils sont vidés.
DETAILS = {
    perms.SUIVI: (),
    perms.LECTEUR: ("organization",),
    perms.AGENCY_ADMIN: ("organization",),
    perms.AGENT: ("partner", "kobo_username"),
    perms.COOPERATIVE: ("cooperative",),
    perms.MEMBRE: ("cooperative",),
}
EMPTY_DETAILS = {"cooperative": None, "partner": None, "organization": "", "kobo_username": ""}
# L'identifiant de chaque profil : le téléphone pour une coopérative, le courriel pour une agence ou une institution.
# Un agent de terrain d'un partenaire utilise l'un ou l'autre.
IDENTIFIER_KIND = {
    perms.COOPERATIVE: identifiers.PHONE,
    perms.MEMBRE: identifiers.PHONE,
    perms.SUIVI: identifiers.EMAIL,
    perms.LECTEUR: identifiers.EMAIL,
    perms.AGENCY_ADMIN: identifiers.EMAIL,
}
KIND_NEEDED = {identifiers.PHONE: "Une coopérative se connecte avec un numéro de téléphone. " + PHONE_NEEDED,
               identifiers.EMAIL: "Une agence ou une institution se connecte avec une adresse de courriel. " + EMAIL_NEEDED}


@dataclass
class FieldGroup:
    """Une partie du formulaire, dans son propre cadre ; core/_champs.html l'affiche comme un formulaire."""

    legend: str
    fields: list
    errors: list = field(default_factory=list)

    def visible_fields(self) -> list:
        return self.fields

    def hidden_fields(self) -> list:
        return []

    def non_field_errors(self) -> list:
        return self.errors


class _IdentityForm(forms.Form):
    """Ce que tout nouveau compte demande : nom affiché, identifiant, adresse électronique facultative."""

    display_name = forms.CharField(
        label="Nom ou fonction", max_length=80,
        help_text="Ce que les autres comptes verront. Par exemple : Trésorerie, Secrétariat.",
        error_messages={"required": "Écrivez le nom ou la fonction."},
    )
    username = forms.CharField(
        label="Identifiant", max_length=identifiers.MAX_LENGTH,
        help_text="Le numéro de téléphone pour une coopérative (6 99 11 22 33), l'adresse de courriel pour une agence "
                  "ou une institution. La personne le tapera pour se connecter.",
        widget=forms.TextInput(attrs={"autocomplete": "off", "autocapitalize": "none", "spellcheck": "false"}),
        error_messages={"required": "Écrivez le numéro de téléphone ou l'adresse de courriel."},
    )
    email = forms.EmailField(
        label="Adresse électronique (facultatif)", required=False, max_length=254,
        help_text="Elle sert à recevoir un nouveau code si le mot de passe est oublié. Inutile si l'identifiant est "
                  "déjà une adresse.",
        widget=forms.EmailInput(attrs={"autocomplete": "off"}),
        error_messages={"invalid": "Écrivez une adresse électronique complète, par exemple tresorerie@exemple.org."},
    )

    def clean_display_name(self):
        return " ".join(self.cleaned_data["display_name"].split())

    def clean_username(self):
        return clean_new_identifier(self.cleaned_data["username"])


class MemberForm(_IdentityForm):
    """L'administrateur de la coopérative ajoute un membre : il consultera sa coopérative, sans rien modifier."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Numéro de téléphone"
        self.fields["username"].help_text = "Ce sera son identifiant pour se connecter. Par exemple : 6 99 11 22 33."
        self.fields["username"].error_messages["required"] = "Écrivez le numéro de téléphone."
        self.fields["username"].widget.attrs.update({"inputmode": "tel"})

    def clean_username(self):
        return clean_new_identifier(self.cleaned_data["username"], (identifiers.PHONE,))


class AccountForm(_IdentityForm):
    """Le super administrateur crée un compte : profil, identité, puis les détails de ce profil."""

    role = forms.ChoiceField(
        label="Profil du compte", widget=forms.RadioSelect(attrs={"class": "radios-long"}),
        choices=[(code, label) for code, label in ROLES if code in CREATABLE_ROLES],
        error_messages={"required": "Choisissez le profil du compte.",
                        "invalid_choice": "Choisissez le profil dans la liste."},
    )
    cooperative = forms.ModelChoiceField(
        label="Coopérative", queryset=None, required=False, empty_label="Aucune",
        help_text="Pour un administrateur ou un membre de coopérative.",
    )
    partner = forms.ModelChoiceField(
        label="Partenaire", queryset=None, required=False, empty_label="Aucun",
        help_text="Pour un agent de terrain : il suivra les coopératives de ce partenaire.",
    )
    kobo_username = forms.CharField(
        label="Nom d'utilisateur Kobo ou MoDa (facultatif)", required=False, max_length=80,
        help_text="Pour un agent : relie ses saisies sur le terrain à son compte.",
        widget=forms.TextInput(attrs={"autocomplete": "off", "autocapitalize": "none", "spellcheck": "false"}),
    )
    organization = forms.ChoiceField(
        label="Agence ou institution", required=False, choices=[("", "Aucune"), *ORGANIZATIONS],
        help_text="Pour une agence ou une institution (par exemple le MINADER) ; obligatoire pour un administrateur d'agence.",
    )

    field_order = ["role", "display_name", "username", "email", "cooperative", "partner", "kobo_username",
                   "organization"]

    def __init__(self, *args, **kwargs):
        from plans.models import Cooperative, Partner

        super().__init__(*args, **kwargs)
        self.fields["cooperative"].queryset = Cooperative.objects.order_by(*french_order("name"))
        self.fields["cooperative"].label_from_instance = lambda coop: f"{coop.name} ({coop.commune})"
        self.fields["partner"].queryset = Partner.objects.order_by(*french_order("name"))

    def clean_kobo_username(self):
        return self.cleaned_data["kobo_username"].strip()

    def clean(self):
        cleaned = super().clean()
        role = cleaned.get("role")
        if role not in DETAILS:
            return cleaned
        for name, empty in EMPTY_DETAILS.items():
            if name not in DETAILS[role]:
                cleaned[name] = empty
        self._check_identifier(role, cleaned)
        cooperative = cleaned.get("cooperative")
        if role == perms.AGENT and not cleaned.get("partner"):
            self.add_error("partner", "Choisissez le partenaire de cet agent.")
        if role == perms.AGENCY_ADMIN and cleaned.get("organization") in ("", "PAM"):
            self.add_error("organization", "Choisissez l'agence de cet administrateur (pas celle de la coordination, qui valide).")
        if role in perms.COOP_ROLES and cooperative is None and "cooperative" not in self.errors:
            self.add_error("cooperative", "Choisissez la coopérative de ce compte.")
        if role == perms.COOPERATIVE and cooperative is not None:
            current = UserProfile.objects.filter(role=perms.COOPERATIVE, cooperative=cooperative).select_related("user")
            if current.exists():
                self.add_error("cooperative", (
                    f"La coopérative {cooperative.name} a déjà un administrateur ({current[0].user.username}). "
                    "Pour le remplacer, créez un membre, puis choisissez « Nommer administrateur »."
                ))
        return cleaned

    def _check_identifier(self, role: str, cleaned: dict) -> None:
        """Le bon identifiant pour ce profil ; une adresse qui sert d'identifiant reçoit aussi les codes."""
        identifier = cleaned.get("username")
        if not identifier:
            return
        found, needed = identifiers.kind(identifier), IDENTIFIER_KIND.get(role)
        if needed and found != needed:
            self.add_error("username", KIND_NEEDED[needed])
        elif found == identifiers.EMAIL and not cleaned.get("email"):
            cleaned["email"] = identifier

    def groups(self) -> list[FieldGroup]:
        """Le formulaire en cadres : profil (sans titre, le champ a déjà le sien), identité, puis un cadre par profil
        qui demande des détails."""
        return [
            FieldGroup("", [self["role"]], list(self.non_field_errors())),
            FieldGroup("Identité", [self["display_name"], self["username"], self["email"]]),
            FieldGroup("Pour une coopérative", [self["cooperative"]]),
            FieldGroup("Pour un agent de terrain", [self["partner"], self["kobo_username"]]),
            FieldGroup("Pour une agence ou une institution", [self["organization"]]),
        ]
