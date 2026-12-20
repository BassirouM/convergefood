"""Pages d'erreur écrites pour les utilisateurs."""
from django.shortcuts import render

FORBIDDEN = 403


def expired_form(request, reason=""):
    """Un formulaire resté ouvert trop longtemps, ou envoyé après une connexion faite dans un autre onglet.

    Django refuse alors l'envoi (contrôle CSRF) ; sa page par défaut est en anglais et ne dit pas quoi faire."""
    return render(request, "core/page_expiree.html", status=FORBIDDEN)
