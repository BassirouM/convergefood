"""Coopératives, plans d'engagement, engagements et suivis (une soumission Kobo = un suivi)."""
from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy

from core.text_db import Plain
from plans.constants import DOMAINS, SECTORS, STATES, choices, VALIDATION_STATES


class Partner(models.Model):
    code = models.CharField(gettext_lazy("code"), max_length=10, unique=True)
    name = models.CharField(gettext_lazy("nom"), max_length=100)

    class Meta:
        ordering = ["code"]
        verbose_name = "partenaire"
        verbose_name_plural = "partenaires"

    def __str__(self) -> str:
        return self.name


class Market(models.Model):
    code = models.CharField(gettext_lazy("code"), max_length=10, unique=True)
    name = models.CharField(gettext_lazy("nom"), max_length=100)
    position = models.PositiveSmallIntegerField("ordre d'affichage", default=0)

    class Meta:
        ordering = ["position", "code"]
        verbose_name = "marché"
        verbose_name_plural = "marchés"

    def __str__(self) -> str:
        return self.name


class Cooperative(models.Model):
    code = models.CharField(gettext_lazy("code"), max_length=10, unique=True)
    name = models.CharField(gettext_lazy("nom"), max_length=120)
    region = models.CharField(gettext_lazy("région"), max_length=60, default="Extrême-Nord")
    department = models.CharField(gettext_lazy("département"), max_length=60, blank=True)
    commune = models.CharField(gettext_lazy("commune"), max_length=60, blank=True)
    sector = models.CharField(gettext_lazy("filière"), max_length=20, choices=choices(SECTORS))
    partner = models.ForeignKey(
        Partner, verbose_name=gettext_lazy("partenaire"), on_delete=models.PROTECT, related_name="cooperatives"
    )
    reference_market = models.ForeignKey(
        Market,
        verbose_name=gettext_lazy("marché de référence"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="cooperatives",
    )
    members = models.PositiveIntegerField(gettext_lazy("membres"), default=0)
    women_members = models.PositiveIntegerField(gettext_lazy("dont femmes"), default=0)

    class Meta:
        ordering = [Plain("name"), "name"]  # ordre alphabétique français
        verbose_name = "coopérative"
        verbose_name_plural = "coopératives"

    def __str__(self) -> str:
        return self.name

    @property
    def sector_label(self) -> str:
        return SECTORS.get(self.sector, self.sector)


class Plan(models.Model):
    cooperative = models.ForeignKey(
        Cooperative, verbose_name=gettext_lazy("coopérative"), on_delete=models.CASCADE, related_name="plans"
    )
    year = models.PositiveSmallIntegerField(gettext_lazy("année"))
    title = models.CharField(gettext_lazy("titre"), max_length=120, default="Plan d'engagement 2027")
    validated_on = models.DateField(gettext_lazy("validé le"), null=True, blank=True)

    class Meta:
        ordering = [Plain("cooperative__name"), "cooperative__name", "-year"]
        verbose_name = "plan d'engagement"
        verbose_name_plural = "plans d'engagement"
        constraints = [
            models.UniqueConstraint(fields=["cooperative", "year"], name="plan_unique_par_cooperative_et_annee"),
        ]

    def __str__(self) -> str:
        return f"{self.title} : {self.cooperative.name}"


class Commitment(models.Model):
    code = models.CharField(gettext_lazy("code"), max_length=20, unique=True)
    plan = models.ForeignKey(Plan, verbose_name=gettext_lazy("plan"), on_delete=models.CASCADE, related_name="commitments")
    domain = models.CharField(gettext_lazy("domaine"), max_length=20, choices=choices(DOMAINS))
    text = models.CharField(gettext_lazy("engagement"), max_length=255)
    owner_role = models.CharField(gettext_lazy("responsable"), max_length=80, blank=True)
    target = models.DecimalField(gettext_lazy("cible"), max_digits=12, decimal_places=2, null=True, blank=True)
    unit = models.CharField(gettext_lazy("unité"), max_length=30, blank=True)
    due_date = models.DateField(gettext_lazy("échéance"))

    class Meta:
        ordering = ["code"]
        verbose_name = "engagement"
        verbose_name_plural = "engagements"

    def __str__(self) -> str:
        return f"{self.code} : {self.text}"

    @property
    def cooperative(self) -> Cooperative:
        return self.plan.cooperative

    @property
    def domain_label(self) -> str:
        return DOMAINS.get(self.domain, self.domain)


class FollowUp(models.Model):
    """Un suivi = une soumission du formulaire Kobo « Suivi d'un engagement »."""

    commitment = models.ForeignKey(
        Commitment, verbose_name=gettext_lazy("engagement"), on_delete=models.CASCADE, related_name="followups"
    )
    kobo_id = models.BigIntegerField(gettext_lazy("identifiant Kobo (_id)"), unique=True)
    kobo_uuid = models.CharField(gettext_lazy("_uuid Kobo"), max_length=64, blank=True)
    visit_date = models.DateField(gettext_lazy("date de la visite"))
    state = models.CharField(gettext_lazy("état"), max_length=20, choices=choices(STATES))
    value = models.DecimalField(gettext_lazy("valeur atteinte"), max_digits=12, decimal_places=2, null=True, blank=True)
    comment = models.TextField(gettext_lazy("commentaire"), blank=True)
    photo = models.FileField(gettext_lazy("photo de preuve"), upload_to="preuves/", blank=True)
    # Vignette légère pour les listes (réseau 3G) ; vide pour une visite enregistrée avant la refonte.
    photo_thumb = models.FileField(gettext_lazy("vignette de la photo"), upload_to="preuves/vignettes/", blank=True)
    photo_source = models.CharField(gettext_lazy("fichier d'origine de la photo"), max_length=255, blank=True)
    submitted_by = models.CharField(gettext_lazy("envoyé par (compte Kobo)"), max_length=80, blank=True)
    submitted_at = models.DateTimeField(gettext_lazy("envoyé le"), null=True, blank=True)
    raw = models.JSONField(gettext_lazy("soumission brute"), default=dict, blank=True)
    validation_status = models.CharField(
        gettext_lazy("validation"), max_length=20, blank=True, default="", choices=list(VALIDATION_STATES.items())
    )
    validated_by = models.CharField(gettext_lazy("validé par (compte)"), max_length=80, blank=True)
    validated_at = models.DateTimeField(gettext_lazy("validé le"), null=True, blank=True)
    created_at = models.DateTimeField(gettext_lazy("créé le"), auto_now_add=True)
    updated_at = models.DateTimeField(gettext_lazy("modifié le"), auto_now=True)

    class Meta:
        ordering = ["visit_date", "submitted_at", "kobo_id"]
        verbose_name = "suivi (visite)"
        verbose_name_plural = "suivis (visites)"

    def __str__(self) -> str:
        return f"Soumission {self.kobo_id} : {self.commitment.code} le {self.visit_date:%d/%m/%Y}"

    @property
    def state_label(self) -> str:
        return STATES.get(self.state, self.state)

    @property
    def validation_label(self) -> str:
        return VALIDATION_STATES.get(self.validation_status, "À valider")


class ImportRun(models.Model):
    created_at = models.DateTimeField(gettext_lazy("date"), auto_now_add=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("auteur"), on_delete=models.SET_NULL, null=True, blank=True
    )
    filename = models.CharField(gettext_lazy("fichier"), max_length=255, blank=True)
    ok = models.BooleanField(gettext_lazy("réussi"), default=False)
    cooperatives_created = models.PositiveIntegerField(gettext_lazy("coopératives créées"), default=0)
    cooperatives_updated = models.PositiveIntegerField(gettext_lazy("coopératives modifiées"), default=0)
    commitments_created = models.PositiveIntegerField(gettext_lazy("engagements créés"), default=0)
    commitments_updated = models.PositiveIntegerField(gettext_lazy("engagements modifiés"), default=0)
    errors = models.JSONField(gettext_lazy("erreurs"), default=list, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "import de plans"
        verbose_name_plural = "imports de plans"

    def __str__(self) -> str:
        return f"Import du {self.created_at:%d/%m/%Y %H:%M}"


def new_submission_uuid() -> str:
    return str(uuid.uuid4())


def declaration_photo_path(instance: "ProgressDeclaration", filename: str) -> str:
    """Nom impossible à deviner ; le fichier n'est servi qu'à qui voit la coopérative (`plans/media.py`)."""
    return f"declarations/{instance.submission_uuid}.jpg"


class ProgressDeclaration(models.Model):
    """Avancement d'un engagement déclaré par la coopérative. Il ne compte qu'une fois vérifié par la coordination : il part
    alors dans Kobo comme une soumission du formulaire « Suivi d'un engagement », sous le numéro `submission_uuid`."""

    PENDING = "attente"
    CONFIRMED = "confirmee"
    RETURNED = "renvoyee"
    STATUSES = [(PENDING, "À vérifier"), (CONFIRMED, "Confirmée"), (RETURNED, "Renvoyée")]

    commitment = models.ForeignKey(
        Commitment, verbose_name=gettext_lazy("engagement"), on_delete=models.CASCADE, related_name="declarations"
    )
    state = models.CharField(gettext_lazy("état déclaré"), max_length=20, choices=choices(STATES))
    value = models.DecimalField(gettext_lazy("valeur déclarée"), max_digits=12, decimal_places=2, null=True, blank=True)
    comment = models.TextField(gettext_lazy("mot de la coopérative"), blank=True)
    photo = models.FileField(gettext_lazy("photo de preuve"), upload_to=declaration_photo_path, blank=True)
    declared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("déclarée par"), on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+",
    )
    declared_at = models.DateTimeField(gettext_lazy("déclarée le"))
    status = models.CharField(gettext_lazy("statut"), max_length=12, choices=STATUSES, default=PENDING)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=gettext_lazy("vérifiée par"), on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+",
    )
    decided_at = models.DateTimeField(gettext_lazy("vérifiée le"), null=True, blank=True)
    remark = models.CharField(gettext_lazy("remarque de la coordination"), max_length=300, blank=True)
    submission_uuid = models.CharField(
        gettext_lazy("numéro unique de l'envoi dans Kobo"), max_length=64, unique=True, default=new_submission_uuid, editable=False
    )

    class Meta:
        ordering = ["-declared_at", "-pk"]
        verbose_name = "déclaration d'avancement"
        verbose_name_plural = "déclarations d'avancement"
        constraints = [
            models.UniqueConstraint(fields=["commitment"], condition=models.Q(status="attente"),
                                    name="une_declaration_en_attente_par_engagement"),
        ]

    def __str__(self) -> str:
        return f"{self.commitment.code} : {self.get_state_display()} ({self.get_status_display()})"
