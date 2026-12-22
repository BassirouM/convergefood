"""Déclarations d'avancement : la coopérative dit où en est un engagement, le PAM vérifie.

- Seul l'administrateur de la coopérative déclare ; une seule déclaration attend à la fois pour un engagement.
- Une déclaration ne compte pas tant qu'elle n'est pas vérifiée : les chiffres du plan ne bougent pas.
- Confirmée par la coordination, elle part dans Kobo comme une soumission du formulaire « Suivi d'un engagement ». Kobo reste
  la base de référence ; la plateforme la reçoit comme toute autre visite.
- Son numéro unique d'envoi est fixé dès la déclaration : si l'envoi est refait (double appui, réseau coupé), Kobo
  ne garde qu'une copie.
- Renvoyée, elle porte la remarque de la coordination ; la coopérative déclare de nouveau.
"""
from __future__ import annotations

import logging
from decimal import Decimal

from django.core.files.base import ContentFile, File
from django.db import IntegrityError, transaction
from django.utils import translation
from django.utils.translation import gettext, gettext_lazy

from core import dates, images
from core import permissions as perms
from core.templatetags.fr import date_fr
from kobo.entries import SENT, send_entry
from kobo.formats import KoboError
from kobo.parsing import decimal_text
from kobo.validation import approve_declared_copy
from plans.constants import STATES
from plans.display import amount
from plans.models import Commitment, FollowUp, ProgressDeclaration
from plans.services import statuses_for

logger = logging.getLogger("convergefood")

PHOTO_SIDE = 1280  # comme les photos du formulaire Kobo : quelques centaines de Ko sur un réseau 3G
DECLARABLE_STATES = ("en_cours", "realise")
STATE_CHOICE_ERROR = gettext_lazy("Choisissez «\u00a0En cours\u00a0» ou «\u00a0Réalisé\u00a0».")
COMMENT_MAX = 500
REMARK_MAX = 300
ANSWERED = gettext_lazy("Cette déclaration a déjà reçu une réponse.")
CLOSED = {"realise": gettext_lazy("déjà réalisé"), "abandonne": gettext_lazy("abandonné")}
SUIVI = "suivi"


class DeclarationError(Exception):
    """Déclaration refusée ou réponse impossible : le message dit pourquoi et quoi faire."""


def partner_label(cooperative) -> str:
    """« partenaire B » : le partenaire qui suit la coopérative."""
    name = cooperative.partner.name if cooperative.partner_id else "partenaire"
    return name[:1].lower() + name[1:]


def pending_for(commitment) -> ProgressDeclaration | None:
    return commitment.declarations.filter(status=ProgressDeclaration.PENDING).first()


def blocked_reason(commitment) -> str:
    """Pourquoi la coopérative ne peut pas déclarer maintenant ; vide si elle peut."""
    if pending_for(commitment) is not None:
        return gettext("Une déclaration attend déjà la vérification de la coordination.")
    category = statuses_for([commitment])[commitment.pk].category
    if category in CLOSED:
        return gettext("Cet engagement est %(state)s\u00a0: rien à déclarer.") % {"state": CLOSED[category]}
    return ""


def _reduced_photo(photo) -> ContentFile | None:
    """La photo réduite (1 280 pixels au plus, dans le bon sens, sans position GPS) ; l'original n'est pas gardé."""
    if not photo:
        return None
    data = photo.read() if hasattr(photo, "read") else bytes(photo)
    reduced = images.reduce(data, PHOTO_SIDE)
    if reduced is None:
        raise DeclarationError(gettext("Ce fichier n'est pas une photo lisible (JPEG, PNG ou WEBP)."))
    return ContentFile(reduced, name="preuve.jpg")


def declare(commitment, *, by, state: str, value: Decimal | None = None, comment: str = "",
            photo=None) -> ProgressDeclaration:
    """Enregistre la déclaration de la coopérative ; elle attend la vérification de la coordination."""
    cooperative = commitment.plan.cooperative
    if not perms.can_declare_progress(by, cooperative):
        raise DeclarationError(gettext("Seul l'administrateur de la coopérative déclare l'avancement de son plan."))
    if state not in DECLARABLE_STATES:
        raise DeclarationError(STATE_CHOICE_ERROR)
    if value is not None and value < 0:
        raise DeclarationError(gettext("La valeur ne peut pas être négative."))
    comment = (comment or "").strip()
    if len(comment) > COMMENT_MAX:
        raise DeclarationError(gettext("Commentaire trop long\u00a0: %(max)s caractères au plus.") % {"max": COMMENT_MAX})
    picture = _reduced_photo(photo)
    declaration = ProgressDeclaration(
        commitment=commitment, state=state, value=value if commitment.target is not None else None,
        comment=comment, declared_by=by, declared_at=dates.now(),
    )
    try:
        with transaction.atomic():
            reason = blocked_reason(commitment)
            if reason:
                raise DeclarationError(reason)
            if picture is not None:
                declaration.photo.save(picture.name, picture, save=False)
            declaration.save()
    except IntegrityError as error:  # deux envois en même temps : la base n'en garde qu'un en attente
        raise DeclarationError(blocked_reason(commitment) or ANSWERED) from error
    logger.info("Engagement %s : avancement déclaré par %s.", commitment.code, by.get_username())
    return declaration


def kobo_fields(declaration: ProgressDeclaration) -> dict:
    """Les réponses du formulaire Kobo « Suivi d'un engagement », au nom du compte du PAM qui confirme."""
    commitment = declaration.commitment
    day = declaration.declared_at.astimezone(dates.DOUALA).date()
    with translation.override("fr"):  # le formulaire Kobo et ses réponses restent en français
        note = f"Déclaration de la coopérative du {date_fr(day)}, vérifiée par la coordination."
    return {
        "cooperative": commitment.plan.cooperative.code,
        "engagement": commitment.code,
        "date_visite": day.isoformat(),
        "etat": declaration.state,
        "valeur_atteinte": decimal_text(declaration.value) if declaration.value is not None else None,
        "commentaire": f"{note} {declaration.comment}".strip(),
    }


def _send(declaration: ProgressDeclaration, by) -> str:
    """Envoie la déclaration dans Kobo, avec sa photo ; renvoie ce que la plateforme en a fait."""
    fields = kobo_fields(declaration)
    try:
        if not declaration.photo:
            return send_entry(SUIVI, by, fields, uid=declaration.submission_uuid).result
        with declaration.photo.open("rb") as handle:
            return send_entry(SUIVI, by, fields, photo=File(handle, name="preuve.jpg"),
                              uid=declaration.submission_uuid).result
    except KoboError as error:
        reason = getattr(error, "reason", "") or str(error)
        raise DeclarationError(gettext(
            "Kobo n'a pas reçu la déclaration. %(reason)s Elle reste à vérifier\u00a0: réessayez plus tard.") % {
            "reason": reason}) from error


def confirm(declaration: ProgressDeclaration, by) -> str:
    """Le PAM confirme : la déclaration part dans Kobo, puis elle compte dans le plan."""
    cooperative = declaration.commitment.plan.cooperative
    if not perms.can_verify_declaration(by, cooperative):
        raise DeclarationError(gettext("Seule la coordination vérifie la déclaration d'une coopérative."))
    declaration.refresh_from_db()
    if declaration.status != ProgressDeclaration.PENDING:
        raise DeclarationError(ANSWERED)
    # L'envoi se fait hors de toute transaction : un Kobo lent ne bloque pas la base. Envoyé deux fois, il n'est
    # gardé qu'une fois (même numéro unique) ; la réponse, elle, n'est enregistrée qu'une fois ci-dessous.
    result = _send(declaration, by)
    with transaction.atomic():
        current = ProgressDeclaration.objects.select_for_update().get(pk=declaration.pk)
        if current.status != ProgressDeclaration.PENDING:
            raise DeclarationError(ANSWERED)
        current.status, current.decided_by, current.decided_at = ProgressDeclaration.CONFIRMED, by, dates.now()
        current.save(update_fields=["status", "decided_by", "decided_at"])
    # La copie déjà revenue de Kobo (Kobo simulé, ou réception en direct plus rapide que la confirmation) est
    # validée tout de suite ; celle qui arrive plus tard l'est à son arrivée (kobo.sync).
    approve_declared_copy(FollowUp.objects.filter(kobo_uuid=current.submission_uuid).first())
    logger.info("Engagement %s : déclaration confirmée par %s.", declaration.commitment.code, by.get_username())
    if result == SENT:
        return gettext("Déclaration confirmée et envoyée dans Kobo\u00a0: elle comptera dans le plan à son retour de Kobo.")
    return gettext("Déclaration confirmée et envoyée dans Kobo\u00a0: le plan de la coopérative %(name)s est à jour.") % {
        "name": cooperative.name}


def send_back(declaration: ProgressDeclaration, by, remark: str) -> str:
    """Le PAM renvoie la déclaration à la coopérative, avec ce qu'elle doit corriger."""
    cooperative = declaration.commitment.plan.cooperative
    if not perms.can_verify_declaration(by, cooperative):
        raise DeclarationError(gettext("Seule la coordination répond à la déclaration d'une coopérative."))
    remark = " ".join((remark or "").split())
    if len(remark) < 3:
        raise DeclarationError(gettext("Écrivez ce que la coopérative doit corriger."))
    with transaction.atomic():
        current = ProgressDeclaration.objects.select_for_update().get(pk=declaration.pk)
        if current.status != ProgressDeclaration.PENDING:
            raise DeclarationError(ANSWERED)
        current.status, current.decided_by, current.decided_at = ProgressDeclaration.RETURNED, by, dates.now()
        current.remark = remark[:REMARK_MAX]
        current.save(update_fields=["status", "decided_by", "decided_at", "remark"])
    return gettext("Déclaration renvoyée à la coopérative %(name)s, avec votre remarque.") % {
        "name": cooperative.name}


def scoped(user):
    """Déclarations visibles : toutes pour le PAM, celles des coopératives de son partenaire pour un agent, celles de
    sa coopérative pour un compte de coopérative ; aucune pour les autres."""
    rows = ProgressDeclaration.objects.select_related(
        "commitment__plan__cooperative__partner", "declared_by", "decided_by")
    role = perms.role(user)
    if role in (perms.ADMIN, perms.SUIVI):
        return rows
    if role == perms.AGENT:
        partner_id = perms.user_partner_id(user)
        return rows.filter(commitment__plan__cooperative__partner_id=partner_id) if partner_id else rows.none()
    cooperative_id = perms.user_cooperative_id(user)
    return rows.filter(commitment__plan__cooperative_id=cooperative_id) if cooperative_id else rows.none()


def pending_count(user) -> int:
    """Nombre affiché sur l'entrée « Déclarations » du menu : ce que ce compte doit vérifier."""
    if not perms.can_verify_declaration(user):
        return 0
    return scoped(user).filter(status=ProgressDeclaration.PENDING).count()


def value_text(declaration: ProgressDeclaration) -> str:
    """« 8 t sur 10 t » ; vide sans valeur ou sans cible."""
    commitment = declaration.commitment
    if declaration.value is None or commitment.target is None:
        return ""
    return gettext("%(value)s sur %(target)s") % {
        "value": amount(commitment, declaration.value), "target": amount(commitment, commitment.target)}


def state_label(declaration: ProgressDeclaration) -> str:
    return STATES.get(declaration.state, declaration.state)


def author_label(user) -> str:
    """L'identifiant du compte (« coop.esp »), comme dans le journal des accès."""
    return user.get_username() if user is not None else gettext("un compte effacé")


def box_for(user, commitment: Commitment) -> dict | None:
    """Bloc « Avancement déclaré » de la page d'un engagement ; None s'il n'y a rien à montrer à ce compte."""
    from django.urls import reverse

    cooperative = commitment.plan.cooperative
    pending = pending_for(commitment)
    can_declare = perms.can_declare_progress(user, cooperative)
    returned = None
    if pending is None and perms.is_cooperative(user):
        last = commitment.declarations.exclude(status=ProgressDeclaration.PENDING).order_by("-decided_at", "-pk").first()
        returned = last if last is not None and last.status == ProgressDeclaration.RETURNED else None
    open_to_declare = can_declare and not blocked_reason(commitment)
    if pending is None and returned is None and not open_to_declare:
        return None
    return {
        "pending": pending,
        "state": state_label(pending) if pending is not None else "",
        "value": value_text(pending) if pending is not None else "",
        "declared_by": author_label(pending.declared_by) if pending is not None else "",
        "returned": returned,
        "can_declare": open_to_declare,
        "can_verify": pending is not None and perms.can_verify_declaration(user, cooperative),
        "partner_label": partner_label(cooperative),
        "declare_url": reverse("plans:declare", args=[commitment.code]),
    }
