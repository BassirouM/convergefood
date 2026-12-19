"""Aides communes aux tests de toutes les applications, et lanceur de tests qui ne sort pas de cet ordinateur."""
from __future__ import annotations

import ipaddress
import socket

from django.core.signals import request_finished
from django.db import close_old_connections
from django.test.runner import DiscoverRunner

VIOLATIONS: list[str] = []  # adresses extérieures qu'un test a voulu joindre


class OutsideNetworkError(AssertionError):
    """Un test a voulu joindre une adresse hors de cet ordinateur."""


def is_local(host) -> bool:
    """Vrai pour cet ordinateur seulement : adresses de bouclage, « localhost », ou aucune adresse (écoute)."""
    if not host:
        return True
    name = host.decode("ascii", "replace") if isinstance(host, bytes) else str(host)
    name = name.strip("[]").split("%")[0].lower()
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return name == "localhost" or name.endswith(".localhost")


def _refuse(host) -> None:
    VIOLATIONS.append(str(host))
    raise OutsideNetworkError(f"Un test a voulu joindre « {host} » : les tests ne sortent pas de cet ordinateur.")


class LocalOnlyRunner(DiscoverRunner):
    """Lanceur de tests du projet. Une connexion vers l'extérieur est refusée avant de partir, et la suite échoue.

    Le réglage `TEST_RUNNER` le désigne. Il garde les tests honnêtes : un réglage oublié dans un test ne peut pas
    envoyer une requête, un jeton ou des données d'essai à un vrai serveur."""

    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        connect, connect_ex, getaddrinfo = self._real = (socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo)

        def guarded_connect(sock, address):
            if isinstance(address, tuple) and not is_local(address[0]):
                _refuse(address[0])
            return connect(sock, address)

        def guarded_connect_ex(sock, address):
            if isinstance(address, tuple) and not is_local(address[0]):
                _refuse(address[0])
            return connect_ex(sock, address)

        def guarded_getaddrinfo(host, *args, **kwargs):
            if not is_local(host):
                _refuse(host)
            return getaddrinfo(host, *args, **kwargs)

        socket.socket.connect, socket.socket.connect_ex = guarded_connect, guarded_connect_ex
        socket.getaddrinfo = guarded_getaddrinfo

    def teardown_test_environment(self, **kwargs):
        socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = self._real
        super().teardown_test_environment(**kwargs)

    def suite_result(self, suite, result, **kwargs):
        failures = super().suite_result(suite, result, **kwargs)
        if VIOLATIONS:
            print(f"ÉCHEC : des tests ont voulu sortir de cet ordinateur ({', '.join(sorted(set(VIOLATIONS)))}).")
        return failures + len(VIOLATIONS)


def close_response(response) -> None:
    """Ferme une réponse (et libère son fichier, que Windows verrouille tant qu'il est ouvert) sans toucher à la base.

    À utiliser à la place de `response.close()`. Fermer une réponse annonce à Django la fin de la requête : il
    ferme alors la connexion à la base, au milieu de la transaction du test. Sans effet avec SQLite en mémoire,
    mais tous les tests suivants de la classe échouent avec PostgreSQL (« the connection is closed »).
    Le client de test de Django fait la même chose pour ses propres réponses."""
    request_finished.disconnect(close_old_connections)
    try:
        response.close()
    finally:
        request_finished.connect(close_old_connections)
