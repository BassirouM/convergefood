#!/bin/sh
# Démarrage dans le conteneur : met la base à jour, ajoute les listes de référence qui manquent,
# prépare les fichiers statiques, lance le serveur.
set -e
python manage.py migrate --noinput
python manage.py charger_referentiels
python manage.py collectstatic --noinput
exec python -m waitress --listen=0.0.0.0:8000 --threads="${WAITRESS_THREADS:-8}" convergefood.wsgi:application
