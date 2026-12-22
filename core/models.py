"""Profil de chaque compte (rôle, partenaire, coopérative) et demandes d'accès des membres de coopérative."""
from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy, pgettext_lazy

ROLES = [
    ("admin", gettext_lazy("Super administrateur")),
    ("suivi", gettext_lazy("Suivi (sous-bureau)")),
    ("lecteur", gettext_lazy("Agence ou institution (lecture)")),
    ("agence", gettext_lazy("Administrateur d'agence (contenus validés par la coordination)")),
    ("agent", gettext_lazy("Agent de terrain du partenaire (consultation)")),
    ("cooperative", gettext_lazy("Administrateur de la coopérative")),
    ("membre", gettext_lazy("Membre de la coopérative")),
]
# Agences du programme ConvergeFood et institutions nationales qui le suivent, par ordre alphabétique :
# aucune n'est mise en avant.
ORGANIZATIONS = [
    ("FAO", "FAO"),
    ("MINADER", "MINADER"),
    ("ONUDI", pgettext_lazy("sigle", "ONUDI")),
    ("PAM", pgettext_lazy("sigle", "PAM")),
    ("UNCDF", "UNCDF"),
    ("UNEP", "UNEP"),
]


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("compte"), on_delete=models.CASCADE, related_name="profile"
    )
    role = models.CharField(gettext_lazy("profil"), max_length=20, choices=ROLES)
    partner = models.ForeignKey(
        "plans.Partner", verbose_name="partenaire (agents)", on_delete=models.SET_NULL, null=True, blank=True
    )
    cooperative = models.ForeignKey(
        "plans.Cooperative",
        verbose_name=gettext_lazy("coopérative (administrateur ou membre ; vide tant que l'accès n'est pas donné)"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    kobo_username = models.CharField(gettext_lazy("nom d'utilisateur Kobo"), max_length=80, blank=True)
    organization = models.CharField(gettext_lazy("agence ou institution"), max_length=10, choices=ORGANIZATIONS, blank=True)
    display_name = models.CharField(gettext_lazy("nom affiché"), max_length=120, blank=True)
    # Langue du site et des courriels de ce compte (core/language.py).
    language = models.CharField(gettext_lazy("langue"), max_length=2, choices=[("fr", "Français"), ("en", "English")],
                                default="fr")

    class Meta:
        verbose_name = "profil"
        verbose_name_plural = "profils"
        constraints = [
            # Une seule personne administre une coopérative : c'est le seul compte qui modifie ses données.
            models.UniqueConstraint(
                fields=["cooperative"], condition=models.Q(role="cooperative"), name="un_administrateur_par_cooperative"
            ),
        ]

    def __str__(self) -> str:
        return self.display_name or self.user.get_username()


class AccessRequest(models.Model):
    """Demande d'accès d'un membre à sa coopérative : décidée par l'administrateur de la coopérative
    ou par le super administrateur. Garde la trace de qui a décidé et quand."""

    PENDING = "attente"
    APPROVED = "accepte"
    REFUSED = "refuse"
    REVOKED = "retire"
    STATUSES = [
        (PENDING, gettext_lazy("en attente")),
        (APPROVED, gettext_lazy("accès donné")),
        (REFUSED, gettext_lazy("refusée")),
        (REVOKED, gettext_lazy("accès retiré")),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("compte"), on_delete=models.CASCADE, related_name="access_request"
    )
    cooperative = models.ForeignKey(
        "plans.Cooperative", verbose_name=gettext_lazy("coopérative demandée"), on_delete=models.CASCADE, related_name="access_requests"
    )
    status = models.CharField(gettext_lazy("état"), max_length=10, choices=STATUSES, default=PENDING)
    all_cooperatives = models.BooleanField(gettext_lazy("accès à toutes les coopératives (super administrateur)"), default=False)
    created_at = models.DateTimeField(gettext_lazy("demandée le"))
    decided_at = models.DateTimeField(gettext_lazy("décidée le"), null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("décidée par"), on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = "demande d'accès"
        verbose_name_plural = "demandes d'accès"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.user.get_username()} : {self.cooperative} ({self.get_status_display()})"


class RateLimit(models.Model):
    """Compteur d'essais (connexion, demande d'accès, code à usage unique), partagé par tous les processus.
    `key` est une empreinte : ni l'identifiant tapé ni l'adresse du visiteur ne sont gardés en clair.
    Voir `core/throttle.py`."""

    key = models.CharField(gettext_lazy("empreinte"), max_length=64, unique=True)
    scope = models.CharField(gettext_lazy("usage"), max_length=30)
    count = models.PositiveIntegerField(gettext_lazy("essais"), default=0)
    expires_at = models.DateTimeField(gettext_lazy("fin du comptage"), db_index=True)

    class Meta:
        verbose_name = "compteur d'essais"
        verbose_name_plural = "compteurs d'essais"

    def __str__(self) -> str:
        return f"{self.scope} : {self.count}"


class OneTimeCode(models.Model):
    """Code à usage unique d'un compte : premier accès ou mot de passe oublié. Un seul par compte.
    Seule son empreinte est gardée, jamais le code lui-même. Voir `core/codes.py`."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("compte"), on_delete=models.CASCADE, related_name="one_time_code"
    )
    digest = models.CharField(gettext_lazy("empreinte"), max_length=64)
    created_at = models.DateTimeField(gettext_lazy("créé le"))
    expires_at = models.DateTimeField(gettext_lazy("valable jusqu'au"))
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("donné par (vide : envoyé par courriel)"), on_delete=models.SET_NULL,
        null=True, blank=True, related_name="+",
    )
    failures = models.PositiveSmallIntegerField(gettext_lazy("essais ratés"), default=0)

    class Meta:
        verbose_name = "code à usage unique"
        verbose_name_plural = "codes à usage unique"

    def __str__(self) -> str:
        return f"Code de {self.user}"


class AuditEntry(models.Model):
    """Journal des accès : une ligne par événement sur les comptes et les accès, jamais modifiée.
    Les identifiants sont recopiés pour rester lisibles si un compte est effacé ; aucun code n'y est écrit."""

    ACCESS_REQUESTED = "demande_acces"
    ACCESS_GIVEN = "acces_donne"
    ACCESS_REFUSED = "acces_refuse"
    ACCESS_REMOVED = "acces_retire"
    ACCESS_ALL = "acces_toutes"
    ADMINISTRATOR_NAMED = "administrateur_nomme"
    ACCOUNT_CREATED = "compte_cree"
    ACCOUNT_DISABLED = "compte_desactive"
    ACCOUNT_ENABLED = "compte_reactive"
    CODE_GIVEN = "code_donne"
    CODE_MAILED = "code_courriel"
    CODE_USED = "code_utilise"
    PASSWORD_CHANGED = "mot_de_passe_change"
    PRODUCTION_OPENED = "production_ouverte"
    CONSOLE_CODE = "code_console"
    BACKUP_DOWNLOADED = "sauvegarde_telechargee"
    ACTIONS = [
        (ACCESS_REQUESTED, gettext_lazy("Accès demandé")),
        (ACCESS_GIVEN, gettext_lazy("Accès donné")),
        (ACCESS_REFUSED, gettext_lazy("Demande refusée")),
        (ACCESS_REMOVED, gettext_lazy("Accès retiré")),
        (ACCESS_ALL, gettext_lazy("Accès à toutes les coopératives")),
        (ADMINISTRATOR_NAMED, gettext_lazy("Administrateur nommé")),
        (ACCOUNT_CREATED, gettext_lazy("Compte créé")),
        (ACCOUNT_DISABLED, gettext_lazy("Compte désactivé")),
        (ACCOUNT_ENABLED, gettext_lazy("Compte réactivé")),
        (CODE_GIVEN, gettext_lazy("Code donné")),
        (CODE_MAILED, gettext_lazy("Code envoyé par courriel")),
        (CODE_USED, gettext_lazy("Code utilisé")),
        (PASSWORD_CHANGED, gettext_lazy("Mot de passe changé")),
        (PRODUCTION_OPENED, gettext_lazy("Production ouverte")),
        (CONSOLE_CODE, gettext_lazy("Code créé depuis le serveur")),
        (BACKUP_DOWNLOADED, gettext_lazy("Sauvegarde téléchargée")),
    ]

    at = models.DateTimeField("le", db_index=True)
    action = models.CharField(gettext_lazy("événement"), max_length=30, choices=ACTIONS)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("fait par"), on_delete=models.SET_NULL,
                              null=True, blank=True, related_name="+")
    actor_name = models.CharField(gettext_lazy("identifiant de l'auteur"), max_length=150, blank=True)
    target = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("compte concerné"), on_delete=models.SET_NULL,
                               null=True, blank=True, related_name="+")
    target_name = models.CharField(gettext_lazy("identifiant du compte concerné"), max_length=150, blank=True)
    cooperative = models.ForeignKey("plans.Cooperative", verbose_name=gettext_lazy("coopérative"), on_delete=models.SET_NULL,
                                    null=True, blank=True, related_name="+")
    detail = models.CharField(gettext_lazy("précision"), max_length=200, blank=True)

    class Meta:
        verbose_name = "ligne du journal des accès"
        verbose_name_plural = "journal des accès"
        ordering = ["-at", "-pk"]

    def __str__(self) -> str:
        return f"{self.get_action_display()} : {self.target_name or self.actor_name}"


class SubmissionKey(models.Model):
    """Numéro d'un envoi de formulaire déjà reçu (`core/once.py`) : le même envoi reçu deux fois (double appui,
    renvoi du navigateur après une coupure) n'est enregistré qu'une fois. Oublié au bout d'une semaine."""

    key = models.CharField(gettext_lazy("numéro de l'envoi"), max_length=36, unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("compte"), on_delete=models.CASCADE,
                             related_name="+")
    path = models.CharField(gettext_lazy("adresse du formulaire"), max_length=200)
    result_url = models.CharField(gettext_lazy("adresse de la réponse"), max_length=300, blank=True)
    created_at = models.DateTimeField(gettext_lazy("reçu le"), auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "numéro d'envoi"
        verbose_name_plural = "numéros d'envoi"

    def __str__(self) -> str:
        return f"{self.key} ({self.path})"
