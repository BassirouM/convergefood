"""Profil de chaque compte (rôle, partenaire, coopérative) et demandes d'accès des membres de coopérative."""
from __future__ import annotations

from django.conf import settings
from django.db import models

ROLES = [
    ("admin", "Super administrateur"),
    ("suivi", "Suivi (sous-bureau)"),
    ("lecteur", "Agence ou institution (lecture)"),
    ("agence", "Administrateur d'agence (contenus validés par la coordination)"),
    ("agent", "Agent de terrain du partenaire (consultation)"),
    ("cooperative", "Administrateur de la coopérative"),
    ("membre", "Membre de la coopérative"),
]
# Agences du programme ConvergeFood et institutions nationales qui le suivent, par ordre alphabétique :
# aucune n'est mise en avant.
ORGANIZATIONS = [
    ("FAO", "FAO"),
    ("MINADER", "MINADER"),
    ("ONUDI", "ONUDI"),
    ("PAM", "PAM"),
    ("UNCDF", "UNCDF"),
    ("UNEP", "UNEP"),
]


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, verbose_name="compte", on_delete=models.CASCADE, related_name="profile"
    )
    role = models.CharField("profil", max_length=20, choices=ROLES)
    partner = models.ForeignKey(
        "plans.Partner", verbose_name="partenaire (agents)", on_delete=models.SET_NULL, null=True, blank=True
    )
    cooperative = models.ForeignKey(
        "plans.Cooperative",
        verbose_name="coopérative (administrateur ou membre ; vide tant que l'accès n'est pas donné)",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    kobo_username = models.CharField("nom d'utilisateur Kobo", max_length=80, blank=True)
    organization = models.CharField("agence ou institution", max_length=10, choices=ORGANIZATIONS, blank=True)
    display_name = models.CharField("nom affiché", max_length=120, blank=True)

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
        (PENDING, "en attente"),
        (APPROVED, "accès donné"),
        (REFUSED, "refusée"),
        (REVOKED, "accès retiré"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, verbose_name="compte", on_delete=models.CASCADE, related_name="access_request"
    )
    cooperative = models.ForeignKey(
        "plans.Cooperative", verbose_name="coopérative demandée", on_delete=models.CASCADE, related_name="access_requests"
    )
    status = models.CharField("état", max_length=10, choices=STATUSES, default=PENDING)
    all_cooperatives = models.BooleanField("accès à toutes les coopératives (super administrateur)", default=False)
    created_at = models.DateTimeField("demandée le")
    decided_at = models.DateTimeField("décidée le", null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="décidée par", on_delete=models.SET_NULL, null=True, blank=True,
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

    key = models.CharField("empreinte", max_length=64, unique=True)
    scope = models.CharField("usage", max_length=30)
    count = models.PositiveIntegerField("essais", default=0)
    expires_at = models.DateTimeField("fin du comptage", db_index=True)

    class Meta:
        verbose_name = "compteur d'essais"
        verbose_name_plural = "compteurs d'essais"

    def __str__(self) -> str:
        return f"{self.scope} : {self.count}"


class OneTimeCode(models.Model):
    """Code à usage unique d'un compte : premier accès ou mot de passe oublié. Un seul par compte.
    Seule son empreinte est gardée, jamais le code lui-même. Voir `core/codes.py`."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, verbose_name="compte", on_delete=models.CASCADE, related_name="one_time_code"
    )
    digest = models.CharField("empreinte", max_length=64)
    created_at = models.DateTimeField("créé le")
    expires_at = models.DateTimeField("valable jusqu'au")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="donné par (vide : envoyé par courriel)", on_delete=models.SET_NULL,
        null=True, blank=True, related_name="+",
    )
    failures = models.PositiveSmallIntegerField("essais ratés", default=0)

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
        (ACCESS_REQUESTED, "Accès demandé"),
        (ACCESS_GIVEN, "Accès donné"),
        (ACCESS_REFUSED, "Demande refusée"),
        (ACCESS_REMOVED, "Accès retiré"),
        (ACCESS_ALL, "Accès à toutes les coopératives"),
        (ADMINISTRATOR_NAMED, "Administrateur nommé"),
        (ACCOUNT_CREATED, "Compte créé"),
        (ACCOUNT_DISABLED, "Compte désactivé"),
        (ACCOUNT_ENABLED, "Compte réactivé"),
        (CODE_GIVEN, "Code donné"),
        (CODE_MAILED, "Code envoyé par courriel"),
        (CODE_USED, "Code utilisé"),
        (PASSWORD_CHANGED, "Mot de passe changé"),
        (PRODUCTION_OPENED, "Production ouverte"),
        (CONSOLE_CODE, "Code créé depuis le serveur"),
        (BACKUP_DOWNLOADED, "Sauvegarde téléchargée"),
    ]

    at = models.DateTimeField("le", db_index=True)
    action = models.CharField("événement", max_length=30, choices=ACTIONS)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="fait par", on_delete=models.SET_NULL,
                              null=True, blank=True, related_name="+")
    actor_name = models.CharField("identifiant de l'auteur", max_length=150, blank=True)
    target = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="compte concerné", on_delete=models.SET_NULL,
                               null=True, blank=True, related_name="+")
    target_name = models.CharField("identifiant du compte concerné", max_length=150, blank=True)
    cooperative = models.ForeignKey("plans.Cooperative", verbose_name="coopérative", on_delete=models.SET_NULL,
                                    null=True, blank=True, related_name="+")
    detail = models.CharField("précision", max_length=200, blank=True)

    class Meta:
        verbose_name = "ligne du journal des accès"
        verbose_name_plural = "journal des accès"
        ordering = ["-at", "-pk"]

    def __str__(self) -> str:
        return f"{self.get_action_display()} : {self.target_name or self.actor_name}"


class SubmissionKey(models.Model):
    """Numéro d'un envoi de formulaire déjà reçu (`core/once.py`) : le même envoi reçu deux fois (double appui,
    renvoi du navigateur après une coupure) n'est enregistré qu'une fois. Oublié au bout d'une semaine."""

    key = models.CharField("numéro de l'envoi", max_length=36, unique=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="compte", on_delete=models.CASCADE,
                             related_name="+")
    path = models.CharField("adresse du formulaire", max_length=200)
    result_url = models.CharField("adresse de la réponse", max_length=300, blank=True)
    created_at = models.DateTimeField("reçu le", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "numéro d'envoi"
        verbose_name_plural = "numéros d'envoi"

    def __str__(self) -> str:
        return f"{self.key} ({self.path})"
