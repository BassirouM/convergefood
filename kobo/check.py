"""Test de connexion : dit, formulaire par formulaire, si Kobo répond et quoi corriger sinon. Ne modifie rien."""
from __future__ import annotations

from kobo.formats import NBSP, CheckStep, KoboError
from kobo.models import KoboExchange
from kobo.registry import enabled_forms
from kobo.sources import get_kobo

OPERATION = "Test de connexion"


def run_check(user=None) -> list[CheckStep]:
    forms = enabled_forms()
    try:
        steps = get_kobo().check(forms)
    except KoboError as error:
        steps = [CheckStep("Réglages", False, str(error))]
    passed = sum(step.ok for step in steps)
    KoboExchange.record(KoboExchange.READ, "", f"{OPERATION}{NBSP}: {passed} sur {len(steps)}", ok=passed == len(steps),
                        detail=" ".join(f"{step.label}{NBSP}: {step.detail}" for step in steps if not step.ok), user=user)
    return steps
