#!/usr/bin/env python
"""Point d'entrée des commandes Django (python manage.py ...)."""
import os
import sys


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "convergefood.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:  # pragma: no cover - message pour l'utilisateur
        raise ImportError(
            "Django est introuvable. Lancez DEMARRER.bat pour installer l'application."
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
