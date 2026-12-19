"""Le formulaire Kobo « Suivi d'un engagement » tel qu'un agent le remplit sur son téléphone."""
from __future__ import annotations

from core.templatetags.fr import nombre
from kobo.formats import NBSP
from kobo.xlsform import Choice, Question, choices_from, cooperative_choices, cooperative_question, past_date
from plans.constants import STATES
from plans.models import Commitment

PHOTO_PIXELS = 1280  # le téléphone réduit la photo avant l'envoi : quelques centaines de Ko sur un réseau 3G


def _commitment_label(commitment: Commitment) -> str:
    label = f"{commitment.code}{NBSP}: {commitment.text}"
    if commitment.target is None:
        return label
    target = f"{nombre(commitment.target)} {commitment.unit}".strip()
    return f"{label} (cible{NBSP}: {target})"


def xlsform() -> tuple[list[Question], list[Choice]]:
    questions = [
        cooperative_question(),
        Question("select_one engagements", "engagement", "Engagement suivi", choice_filter="coop=${cooperative}",
                 appearance="minimal"),
        past_date("date_visite", "Date de la visite", "La date de la visite"),
        Question("select_one etats", "etat", "État de l'engagement"),
        Question("decimal", "valeur_atteinte", "Valeur atteinte",
                 hint="Dans l'unité de la cible de l'engagement. Laissez vide si rien n'est mesuré.",
                 required=False, constraint=". >= 0", constraint_message="Un nombre positif ou nul."),
        Question("text", "commentaire", "Commentaire", required=False, appearance="multiline"),
        Question("image", "photo", "Photo de preuve", hint="Un bon de livraison, une parcelle, un registre…",
                 required=False, parameters=f"max-pixels={PHOTO_PIXELS}"),
    ]
    commitments = Commitment.objects.select_related("plan__cooperative").order_by("code")
    choices = [
        *cooperative_choices(),
        *(Choice("engagements", commitment.code, _commitment_label(commitment),
                 (("coop", commitment.plan.cooperative.code),)) for commitment in commitments),
        *choices_from("etats", STATES.items()),
    ]
    return questions, choices
