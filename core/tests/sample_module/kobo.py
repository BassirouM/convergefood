"""Le traitement, le formulaire et les points d'extension du module d'essai."""
from core.modules import INFO, Alert, Figure, Summary
from kobo.sync import CREATED
from kobo.xlsform import Question, cooperative_choices, cooperative_question

RECEIVED: list[dict] = []  # ce que le traitement a reçu : le module d'essai n'a pas de table


def apply_record(payload: dict) -> str:
    RECEIVED.append(payload)
    return CREATED


def xlsform():
    return [cooperative_question(), Question("integer", "valeur", "Valeur relevée")], cooperative_choices()


def alerts(user, at):
    return [Alert("exemple", INFO, "Alerte du module d'essai")]


def file_visible(user, name: str) -> bool:
    """Règle d'accès du dossier `exemple/` : seuls les fichiers dont le nom dit « visible » sont servis."""
    return name.endswith("visible.txt")


def home_summary(user):
    return Summary(url="/exemple/", figures=(Figure(len(RECEIVED), "relevés d'essai"),))
