"""Adresse du visiteur, y compris derrière le relais HTTPS (Caddy, tunnel)."""
from __future__ import annotations

import ipaddress

from django.conf import settings

LOCAL_ADDRESSES = {"127.0.0.1", "::1"}
# En-têtes ajoutés par Cloudflare et cloudflared (ou tout autre relais) : un visiteur ne peut pas les retirer.
FORWARDING_HEADERS = ("HTTP_CF_CONNECTING_IP", "HTTP_CF_RAY", "HTTP_X_FORWARDED_FOR", "HTTP_X_FORWARDED_HOST",
                      "HTTP_X_FORWARDED_PROTO", "HTTP_FORWARDED")


def behind_relay() -> bool:
    """Un relais de confiance est devant l'application : toutes les requêtes arrivent de lui, et lui seul connaît
    le visiteur. L'application ne doit alors être joignable que par ce relais (elle écoute sur 127.0.0.1)."""
    return bool(settings.PUBLIC_MODE or settings.PUBLIC_URL)


def hosted() -> bool:
    """L'application a une adresse durable sur Internet (PUBLIC_URL). Les valeurs publiées avec le code (mot de passe
    et jeton de démonstration, connexion sans mot de passe) n'y sont plus acceptées."""
    return bool(settings.PUBLIC_URL)


def client_ip(request) -> str:
    direct = request.META.get("REMOTE_ADDR", "") or "inconnue"
    if not behind_relay():
        return direct
    # Le relais ajoute l'adresse qu'il a vue à la fin de l'en-tête. Le début vient du visiteur : il ne prouve rien.
    last = request.META.get("HTTP_X_FORWARDED_FOR", "").rsplit(",", 1)[-1].strip()
    try:
        return str(ipaddress.ip_address(last))
    except ValueError:
        return direct


def from_this_computer(request) -> bool:
    """Adresse de l'ordinateur lui-même, en http, sans aucun en-tête de relais : jamais le nom d'hôte seul."""
    if request is None:
        return False
    meta = request.META
    return (meta.get("REMOTE_ADDR") in LOCAL_ADDRESSES and not request.is_secure()
            and not any(header in meta for header in FORWARDING_HEADERS))


def admin_closed_here(user, request) -> bool:
    """Lien public (PUBLIC_MODE) : un compte d'administration ne s'ouvre que depuis l'ordinateur de l'application."""
    return bool(settings.PUBLIC_MODE and (user.is_staff or user.is_superuser) and not from_this_computer(request))
