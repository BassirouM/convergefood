"""Contrôle de santé : dit si l'application et sa base répondent (surveillance, relais HTTPS, Docker)."""
import logging

from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from core.source import head_commit

logger = logging.getLogger("convergefood.health")
OK, DOWN = "ok", "panne"


def _database_answers() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        logger.exception("Contrôle de santé : la base de données ne répond pas.")
        return False
    return True


@login_not_required
@never_cache
@require_safe
def health(request):
    """Sans compte et sans détail : la réponse ne dit jamais pourquoi la base ne répond pas (c'est dans le journal)."""
    state = OK if _database_answers() else DOWN
    return JsonResponse({"etat": state, "base": state, "version": settings.APP_VERSION, "code": head_commit()},
                        status=200 if state == OK else 503)
