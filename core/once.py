"""Un envoi de formulaire n'est enregistré qu'une fois.

Sur un réseau 3G, une page met du temps à répondre : on appuie deux fois, ou le navigateur renvoie le formulaire
quand on recharge la page. Chaque formulaire porte donc un numéro d'envoi (`{% envoi_unique %}`, champ « envoi »)
tiré au hasard à l'affichage. Le premier envoi reçu sous ce numéro est traité ; un autre envoi sous le même numéro
n'enregistre rien et ramène à la page de la réponse, avec un mot qui le dit.

- Un formulaire renvoyé avec des erreurs (aucune redirection) libère son numéro : on corrige et on renvoie.
- Le navigateur tire un numéro neuf à chaque affichage, même d'une page reprise du cache ou de l'historique : deux
  saisies distinctes faites depuis la même page ne se confondent pas.
- Un envoi sans numéro (ancien formulaire, script) est traité comme avant.
"""
from __future__ import annotations

import uuid
from datetime import timedelta

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect
from django.utils import timezone

from core.models import SubmissionKey

FIELD = "envoi"
KEEP_DAYS = 7  # au-delà, un renvoi du même formulaire est improbable : le numéro est oublié
REDIRECTS = (301, 302, 303)
OTHER_ACCOUNT = ("Ce formulaire a été rempli avec un autre compte\u00a0: il n'est pas enregistré. "
                 "Ouvrez-le à nouveau et saisissez les informations.")
REPEATED = "Cet envoi était déjà arrivé\u00a0: il n'a été enregistré qu'une fois."
IN_PROGRESS = ("Cet envoi est en cours d'enregistrement. Patientez quelques secondes, puis vérifiez qu'il apparaît "
               "dans la liste.")


def new_key() -> str:
    return str(uuid.uuid4())


def submitted_key(request) -> str | None:
    """Le numéro d'envoi d'une requête POST, s'il est bien formé ; sinon None."""
    value = request.POST.get(FIELD, "")
    if not value:
        return None
    try:
        return str(uuid.UUID(value))
    except ValueError:
        return None


def _forget_old_keys() -> None:
    SubmissionKey.objects.filter(created_at__lt=timezone.now() - timedelta(days=KEEP_DAYS)).delete()


class SingleSubmissionMiddleware:
    """Placé après l'authentification et les messages (voir `settings.MIDDLEWARE`)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method != "POST" or not request.user.is_authenticated:
            return self.get_response(request)
        account = request.POST.get("envoi_compte", "")
        if account and account != str(request.user.pk):
            return HttpResponseBadRequest(OTHER_ACCOUNT)
        key = submitted_key(request)
        if key is None:
            return self.get_response(request)
        try:
            with transaction.atomic():
                record = SubmissionKey.objects.create(key=key, user=request.user, path=request.path[:200])
        except IntegrityError:
            return self._repeated(request, key)
        try:
            response = self.get_response(request)
        except Exception:
            record.delete()
            raise
        if response.status_code in REDIRECTS and response.has_header("Location"):
            SubmissionKey.objects.filter(pk=record.pk).update(result_url=response["Location"][:300])
            _forget_old_keys()
        else:
            record.delete()
        return response

    def _repeated(self, request, key: str):
        record = SubmissionKey.objects.filter(key=key).first()
        if record is None:  # le premier envoi vient d'échouer et a libéré son numéro : celui-ci est traité
            return self.__call__(request)
        if record.user_id != request.user.pk:
            return HttpResponseBadRequest("Numéro d'envoi déjà utilisé par un autre compte.")
        if record.result_url:
            messages.info(request, REPEATED)
            return redirect(record.result_url)
        messages.info(request, IN_PROGRESS)
        return redirect(record.path)
