"""Formulaires communs : connexion, mot de passe, code à usage unique et demande d'accès, en français."""
import re

from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.core.exceptions import ValidationError
from django.utils.translation import gettext, gettext_lazy

from core import codes, identifiers, network, throttle
from core.text_db import french_order

MAX_FAILURES = 5  # essais ratés pour un même identifiant avant l'attente
LOCK_SECONDS = 15 * 60
LOGIN_SCOPE = "connexion"
ADMIN_PUBLIC = gettext_lazy("Les comptes d'administration ne s'ouvrent pas par le lien public : connectez-vous depuis l'ordinateur qui fait tourner l'application.")
PASSWORD_HINT = gettext_lazy("Au moins 8 caractères, pas uniquement des chiffres.")
SIX_DIGITS = re.compile(r"\d{6}")


IDENTIFIER_HINT = gettext_lazy("Votre numéro de téléphone (coopérative) ou votre adresse de courriel (agence ou institution).")

# Champ « Identifiant » : le clavier du téléphone le laisse tel qu'il est tapé (ni majuscule, ni correction)
USERNAME_ATTRS = {"autocomplete": "username", "autocapitalize": "none", "autocorrect": "off", "spellcheck": "false",
                  "autofocus": True}


class LoginForm(AuthenticationForm):
    username = forms.CharField(
        label=gettext_lazy("Identifiant"),
        max_length=150,
        widget=forms.TextInput(attrs=USERNAME_ATTRS),
    )
    password = forms.CharField(
        label=gettext_lazy("Mot de passe"),
        strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    error_messages = {
        "invalid_login": gettext_lazy("Identifiant ou mot de passe incorrect."),
        "inactive": gettext_lazy("Ce compte est désactivé."),
        "too_many": gettext_lazy("Trop d'essais pour cet identifiant : réessayez dans 15 minutes."),
        "admin_public": ADMIN_PUBLIC,
    }

    def clean_username(self):
        """Un numéro tapé avec des espaces ou l'indicatif, une adresse avec des majuscules : le même compte."""
        return identifiers.normalize(self.cleaned_data["username"])

    def clean(self):
        """Au plus 5 essais ratés par identifiant en 15 minutes ; un succès remet le compte à zéro."""
        username = self.cleaned_data.get("username") or ""
        if username and throttle.count(LOGIN_SCOPE, username) >= MAX_FAILURES:
            raise ValidationError(self.error_messages["too_many"], code="too_many")
        try:
            cleaned = super().clean()
        except ValidationError:
            if username:
                throttle.hit(LOGIN_SCOPE, username, LOCK_SECONDS)
            raise
        throttle.clear(LOGIN_SCOPE, username)
        return cleaned

    def confirm_login_allowed(self, user):
        """Lien public (PUBLIC_MODE) : les comptes d'administration restent réservés à l'ordinateur de l'application."""
        super().confirm_login_allowed(user)
        if network.admin_closed_here(user, self.request):
            raise ValidationError(self.error_messages["admin_public"], code="admin_public")


class FrenchPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].label = gettext("Mot de passe actuel")
        self.fields["new_password1"].label = gettext("Nouveau mot de passe")
        self.fields["new_password2"].label = gettext("Nouveau mot de passe (une seconde fois)")
        self.fields["new_password1"].help_text = PASSWORD_HINT


def _new_password_fields():
    """Les deux champs « nouveau mot de passe », pour un premier accès ou après un code."""
    return (
        forms.CharField(label=gettext("Nouveau mot de passe"), strip=False, help_text=PASSWORD_HINT,
                        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
                        error_messages={"required": gettext("Choisissez un mot de passe.")}),
        forms.CharField(label=gettext("Nouveau mot de passe (une seconde fois)"), strip=False,
                        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
                        error_messages={"required": gettext("Retapez le mot de passe.")}),
    )


class UseCodeForm(forms.Form):
    """Premier accès ou mot de passe oublié : identifiant, code reçu, puis le mot de passe choisi."""

    username = forms.CharField(
        label=gettext_lazy("Identifiant"), max_length=150, help_text=IDENTIFIER_HINT,
        widget=forms.TextInput(attrs=USERNAME_ATTRS),
        error_messages={"required": gettext_lazy("Écrivez votre identifiant.")},
    )
    code = forms.CharField(
        label=gettext_lazy("Code reçu"), max_length=20, help_text=gettext_lazy("Six chiffres."),
        widget=forms.TextInput(attrs={"autocomplete": "one-time-code", "inputmode": "numeric"}),
        error_messages={"required": gettext_lazy("Tapez le code reçu : six chiffres.")},
    )
    password1, password2 = _new_password_fields()

    error_messages = {
        "wrong_code": gettext_lazy("Ce code ne correspond pas à cet identifiant, ou il n'est plus valable. Vérifiez les deux, ou demandez un nouveau code."),
        "admin_public": ADMIN_PUBLIC,
    }

    def __init__(self, *args, request=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.request = request
        self.account = None

    def clean_code(self):
        return "".join(self.cleaned_data["code"].split())

    def clean(self):
        cleaned = super().clean()
        username, code = cleaned.get("username"), cleaned.get("code")
        if not username or not code:
            return cleaned
        account = codes.find_account(username)
        if account is None or not SIX_DIGITS.fullmatch(code) or not codes.check(account, code):
            raise ValidationError(self.error_messages["wrong_code"], code="wrong_code")
        if network.admin_closed_here(account, self.request):
            raise ValidationError(self.error_messages["admin_public"], code="admin_public")
        first, second = cleaned.get("password1"), cleaned.get("password2")
        if first and second and first != second:
            self.add_error("password2", gettext("Les deux mots de passe sont différents."))
        elif first:
            try:
                password_validation.validate_password(first, account)
            except ValidationError as error:
                self.add_error("password1", error)
        self.account = account
        return cleaned


class MailCodeForm(forms.Form):
    """« Recevoir un code par courriel » : l'identifiant seulement."""

    username = forms.CharField(
        label=gettext_lazy("Identifiant"), max_length=150, help_text=IDENTIFIER_HINT,
        widget=forms.TextInput(attrs=USERNAME_ATTRS),
        error_messages={"required": gettext_lazy("Écrivez votre identifiant.")},
    )


PHONE_NEEDED = gettext_lazy("Écrivez le numéro de téléphone complet : 9 chiffres, par exemple 6 99 11 22 33.")
EMAIL_NEEDED = gettext_lazy("Écrivez l'adresse de courriel complète, par exemple suivi@exemple.org.")
EITHER_NEEDED = gettext_lazy("Écrivez un numéro de téléphone complet (9 chiffres, par exemple 6 99 11 22 33) ou une adresse de courriel complète.")
NEEDED = {(identifiers.PHONE,): PHONE_NEEDED, (identifiers.EMAIL,): EMAIL_NEEDED}
TAKEN = {identifiers.PHONE: gettext_lazy("Ce numéro a déjà un compte. Mot de passe oublié ? Utilisez « Entrer un code »."),
         identifiers.EMAIL: gettext_lazy("Cette adresse a déjà un compte. Mot de passe oublié ? Utilisez « Entrer un code ».")}


def clean_new_identifier(raw: str, kinds: tuple[str, ...] = (identifiers.PHONE, identifiers.EMAIL)) -> str:
    """Identifiant d'un nouveau compte : un numéro de téléphone ou une adresse de courriel, sous sa forme
    enregistrée, et qui n'a pas encore de compte."""
    identifier = ((identifiers.phone(raw) if identifiers.PHONE in kinds else "")
                  or (identifiers.email(raw) if identifiers.EMAIL in kinds else ""))
    if not identifier:
        raise ValidationError(NEEDED.get(tuple(kinds), EITHER_NEEDED))
    if get_user_model().objects.filter(username__iexact=identifier).exists():
        raise ValidationError(TAKEN[identifiers.kind(identifier)])
    return identifier


class AccessRequestForm(forms.Form):
    """Demande d'accès d'un membre : le compte est créé sans aucun accès ; l'administrateur de la coopérative décide."""

    cooperative = forms.ModelChoiceField(
        label=gettext_lazy("Votre coopérative"), queryset=None, empty_label=gettext_lazy("Choisissez votre coopérative"),
        error_messages={"required": gettext_lazy("Choisissez votre coopérative."),
                        "invalid_choice": gettext_lazy("Cette coopérative n'existe pas. Choisissez-la dans la liste.")},
    )
    display_name = forms.CharField(
        label=gettext_lazy("Votre nom ou votre fonction"), max_length=80,
        help_text=gettext_lazy("L'administrateur de la coopérative le lit pour vous reconnaître. Par exemple : Trésorerie."),
        error_messages={"required": gettext_lazy("Écrivez votre nom ou votre fonction.")},
    )
    username = forms.CharField(
        label=gettext_lazy("Votre numéro de téléphone"), max_length=40,
        help_text=gettext_lazy("Ce sera votre identifiant pour vous connecter. Par exemple : 6 99 11 22 33."),
        widget=forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel"}),
        error_messages={"required": gettext_lazy("Écrivez votre numéro de téléphone.")},
    )
    password1 = forms.CharField(
        label=gettext_lazy("Mot de passe"), strip=False, help_text=gettext_lazy("Au moins 8 caractères, pas uniquement des chiffres."),
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        error_messages={"required": gettext_lazy("Choisissez un mot de passe.")},
    )
    password2 = forms.CharField(
        label=gettext_lazy("Mot de passe (une seconde fois)"), strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        error_messages={"required": gettext_lazy("Retapez le mot de passe.")},
    )
    # Champ piège : invisible pour une personne, rempli par les robots.
    site_web = forms.CharField(required=False, label=gettext_lazy("Laissez ce champ vide"),
                               widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))

    def __init__(self, *args, **kwargs):
        from plans.models import Cooperative

        super().__init__(*args, **kwargs)
        self.fields["cooperative"].queryset = Cooperative.objects.order_by(*french_order("name"))
        self.fields["cooperative"].label_from_instance = lambda coop: f"{coop.name} ({coop.commune})"

    def clean_site_web(self):
        if self.cleaned_data.get("site_web"):
            raise ValidationError(gettext("Demande refusée."))
        return ""

    def clean_display_name(self):
        return " ".join(self.cleaned_data["display_name"].split())

    def clean_username(self):
        return clean_new_identifier(self.cleaned_data["username"], (identifiers.PHONE,))

    def clean(self):
        cleaned = super().clean()
        first, second = cleaned.get("password1"), cleaned.get("password2")
        if first and second and first != second:
            self.add_error("password2", gettext("Les deux mots de passe sont différents."))
        elif first:
            probe = get_user_model()(username=cleaned.get("username") or "")
            try:
                password_validation.validate_password(first, probe)
            except ValidationError as error:
                self.add_error("password1", error)
        return cleaned

