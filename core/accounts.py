"""Description des comptes (profil, périmètre, droits) pour l'interface et les documents."""
from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils.translation import gettext, gettext_lazy, pgettext_lazy

ROLE_LABELS = {
    "admin": gettext_lazy("Super administrateur"),
    "suivi": gettext_lazy("Suivi (sous-bureau)"),
    "lecteur": gettext_lazy("Agence ou institution (lecture)"),
    "agence": gettext_lazy("Administrateur d'agence (contenus validés par la coordination)"),
    "agent": gettext_lazy("Agent de terrain du partenaire (consultation)"),
    "cooperative": gettext_lazy("Administrateur de la coopérative"),
    "membre": gettext_lazy("Membre de la coopérative (lecture seule)"),
}
ROLE_ORDER = ["admin", "suivi", "lecteur", "agence", "agent", "cooperative", "membre"]

# Les 16 coopératives de la démonstration.
DEMO_COOP_CODES = (
    "UNT", "LUM", "PAI", "COU", "HAR", "VIC", "REU", "CON",
    "REN", "ESP", "PRG", "EFF", "ENT", "UNI", "SOL", "AVE",
)
DEMO_STAFF_USERNAMES = ("admin", "suivi.maroua", "lecteur", "agent.a", "agent.b")


def demo_usernames() -> tuple[str, ...]:
    """Les 21 identifiants des comptes de test de départ (contrôlés par `verifier_demo`)."""
    return DEMO_STAFF_USERNAMES + tuple(f"coop.{code.lower()}" for code in DEMO_COOP_CODES)


# Membres de la démonstration : un membre de la coopérative Espoir qui a déjà l'accès,
# et une demande d'accès en attente. Identifiant, nom affiché, coopérative si l'accès est donné.
DEMO_MEMBER_ACCOUNTS = (
    ("membre.esp", "Membre de la coopérative Espoir", "ESP"),
    ("demande.esp", "Secrétariat de la coopérative Espoir", None),
)


# Agences du projet : tableau de bord, courriel du lundi et téléchargement des données, sans modification.
ORGANIZATION_NAMES = {
    "PAM": gettext_lazy("Programme alimentaire mondial"),
    "FAO": gettext_lazy("Organisation des Nations unies pour l'alimentation et l'agriculture"),
    "ONUDI": gettext_lazy("Organisation des Nations unies pour le développement industriel"),
    "UNEP": gettext_lazy("Programme des Nations unies pour l'environnement"),
    "UNCDF": gettext_lazy("Fonds d'équipement des Nations unies"),
    "MINADER": gettext_lazy("Ministère de l'Agriculture et du Développement rural"),
}
# Le sigle affiché : « PAM » et « ONUDI » deviennent « WFP » et « UNIDO » en anglais.
ORGANIZATION_LABELS = {"PAM": pgettext_lazy("sigle", "PAM"), "ONUDI": pgettext_lazy("sigle", "ONUDI")}
# « Conseil de la FAO », « message du PAM » : qui a proposé un contenu.
ORGANIZATION_OF = {"PAM": gettext_lazy("du PAM"), "FAO": gettext_lazy("de la FAO"),
                   "ONUDI": gettext_lazy("de l'ONUDI"), "UNEP": gettext_lazy("de l'UNEP"),
                   "UNCDF": gettext_lazy("de l'UNCDF")}


def organization_label(code: str) -> str:
    """Le sigle d'une agence dans la langue de la page (« ONUDI », « UNIDO »)."""
    return str(ORGANIZATION_LABELS.get(code, code))
# Comptes de lecture : les agences des Nations unies et le MINADER ont les mêmes écrans, sans aucune modification.
DEMO_AGENCY_ACCOUNTS = (("agence.fao", "FAO"), ("agence.onudi", "ONUDI"), ("agence.unep", "UNEP"),
                        ("agence.uncdf", "UNCDF"), ("minader", "MINADER"))
STAFF_ORGANIZATIONS = {"admin": "PAM", "suivi.maroua": "PAM"}
# Administrateurs d'agence : ils proposent des contenus de conseil et de sensibilisation, que le PAM valide.
DEMO_AGENCY_ADMIN_ACCOUNTS = (("admin.fao", "FAO"),)


def demo_agency_usernames() -> tuple[str, ...]:
    return tuple(username for username, _code in DEMO_AGENCY_ACCOUNTS)


def demo_agency_admin_usernames() -> tuple[str, ...]:
    return tuple(username for username, _code in DEMO_AGENCY_ADMIN_ACCOUNTS)


def demo_member_usernames() -> tuple[str, ...]:
    return tuple(spec[0] for spec in DEMO_MEMBER_ACCOUNTS)


def all_demo_usernames() -> tuple[str, ...]:
    """Tous les comptes de démonstration (connexion rapide, remise à zéro)."""
    return demo_usernames() + demo_member_usernames() + demo_agency_usernames() + demo_agency_admin_usernames()


def is_shared_test_account(user) -> bool:
    """Un compte de démonstration d'un site de test : toute une salle de formation s'en sert. Son mot de passe ne se
    change pas, pour qu'un participant ne bloque pas l'accès des autres."""
    return bool(settings.DEMO_MODE) and getattr(user, "username", "") in all_demo_usernames()

ROLE_RIGHTS = {
    "admin": gettext_lazy("Tout, dont la création, la désactivation et la réactivation des comptes, l'accès à toutes les coopératives, la nomination de l'administrateur de chaque coopérative, un code à usage unique pour tout compte, le journal des accès et l'administration Django."),
    "suivi": gettext_lazy("Tout voir ; importer les plans et les fiches du diagnostic ; synchroniser Kobo ; confirmer les mises à jour et les déclarations des coopératives ; tenir le profil de maturité et corriger une erreur dans une fiche ou un diagnostic ; valider les contenus et les ressources proposés par les agences ; formulaire Kobo ; stocks, prix et séances ; partager ; réinitialiser les données."),
    "lecteur": gettext_lazy("Agences des Nations unies (UNEP, ONUDI, UNCDF, FAO), MINADER et autres institutions, bailleurs : les mêmes écrans, en lecture (tableau de bord et filtres, convergence, coopératives et plans, profil et diagnostic des coopératives, alertes, stocks, prix, nutrition et conseils, ressources du projet), courriel du lundi, téléchargement des données (Excel). Aucune modification."),
    "agence": gettext_lazy("Proposer, au nom de son agence, des messages de sensibilisation, des conseils agricoles (texte, photo, audio, vidéo) et des ressources du projet, publiés après validation de la coordination ; tableaux de bord, courriel du lundi, téléchargement des données."),
    "agent": gettext_lazy("Consulter les coopératives de son partenaire (plans, fiches, profil et diagnostic, documents, alertes) et le tableau de bord. Aucune saisie : la coopérative met à jour, la coordination confirme."),
    "cooperative": gettext_lazy("Le point focal de la coopérative, un seul par coopérative : voir le tableau de bord, son plan, ses visites, ses alertes, les prix et les conseils ; seul à mettre à jour les informations de la coopérative (fiche, confirmée par la coordination ; stocks, documents) ; lit son profil de maturité et son diagnostic ; à ajouter des membres, à leur donner l'accès et à leur donner un code (premier accès, mot de passe oublié) ; lit le journal des accès de sa coopérative."),
    "membre": gettext_lazy("Voir sa coopérative en lecture seule (plan, visites, stocks, prix, conseils, documents, profil et diagnostic), une fois l'accès donné, ou le compte ajouté, par l'administrateur de la coopérative ou le super administrateur."),
}


@dataclass(frozen=True)
class AccountRow:
    username: str
    name: str
    role: str
    role_label: str
    scope: str
    rights: str


def role_of(user) -> str:
    profile = getattr(user, "profile", None)
    if profile is not None:
        return profile.role
    return "admin" if getattr(user, "is_superuser", False) else ""


def scope_label(user) -> str:
    profile = getattr(user, "profile", None)
    role = role_of(user)
    if role == "agent" and profile is not None and profile.partner_id:
        codes = ", ".join(profile.partner.cooperatives.order_by("code").values_list("code", flat=True))
        count = profile.partner.cooperatives.count()
        partner = profile.partner.name[:1].lower() + profile.partner.name[1:]
        return gettext("%(count)s coopératives du %(partner)s (%(codes)s)") % {
            "count": count, "partner": partner, "codes": codes}
    if role in {"cooperative", "membre"} and profile is not None and profile.cooperative_id:
        return gettext("Coopérative %(name)s (%(commune)s)") % {
            "name": profile.cooperative.name, "commune": profile.cooperative.commune}
    if role == "membre":
        return gettext("Aucune coopérative tant que l'accès n'est pas donné")
    if role == "lecteur":
        agency = getattr(profile, "organization", "") if profile is not None else ""
        if agency:
            return gettext("%(agency)s : toutes les coopératives, lecture seule") % {
                "agency": organization_label(agency)}
        return gettext("Toutes les coopératives, lecture seule")
    if role == "agence":
        agency = getattr(profile, "organization", "") if profile is not None else ""
        return gettext("%(agency)s : contenus de conseil et de sensibilisation, publiés après validation de la coordination") % {
            "agency": organization_label(agency)}
    if role in {"admin", "suivi"}:
        return gettext("Toutes les coopératives")
    return ""


def display_name(user) -> str:
    profile = getattr(user, "profile", None)
    if profile is not None and profile.display_name:
        return profile.display_name
    return user.get_full_name() or user.get_username()


def account_rows() -> list[AccountRow]:
    users = get_user_model().objects.filter(is_active=True).select_related(
        "profile", "profile__partner", "profile__cooperative"
    )
    rows = [
        AccountRow(
            username=user.username,
            name=display_name(user),
            role=role_of(user),
            role_label=ROLE_LABELS.get(role_of(user), ""),
            scope=scope_label(user),
            rights=ROLE_RIGHTS.get(role_of(user), ""),
        )
        for user in users
    ]
    order = {role: index for index, role in enumerate(ROLE_ORDER)}
    return sorted(rows, key=lambda row: (order.get(row.role, 99), row.username))
