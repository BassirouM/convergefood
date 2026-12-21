#!/usr/bin/env bash
# ConvergeFood : démarrage sur Linux et macOS, les mêmes étapes que DEMARRER.bat sous Windows.
#   bash demarrer.sh        (ou ./demarrer.sh)
# L'application répond ensuite sur http://127.0.0.1:8000/ ; PORT=8001 bash demarrer.sh choisit un autre port.
set -eu
cd "$(dirname "$0")"
PORT="${PORT:-8000}"
URL="http://127.0.0.1:$PORT/"

fail() {
  echo
  echo " Une étape a échoué. Lisez le message ci-dessus, puis relancez : bash demarrer.sh"
  echo " Le journal de l'application est dans instance/logs/app.log."
  exit 1
}

echo
echo " ConvergeFood : démarrage"
echo " -------------------------------------------"
. outils/preparer_python.sh
echo " Préparation de la base de données..."
"$PY" manage.py migrate --noinput >/dev/null || fail
"$PY" manage.py collectstatic --noinput >/dev/null || fail
echo " Chargement de la démonstration (premier démarrage seulement)..."
"$PY" manage.py demo_setup --si-vide || fail
echo
echo " L'application est prête : $URL"
echo " Gardez ce terminal ouvert pendant la démonstration. Pour arrêter : Ctrl+C."
echo
if [ "$(uname -s)" = Darwin ]; then
  (sleep 2; open "$URL") >/dev/null 2>&1 &
elif command -v xdg-open >/dev/null 2>&1; then
  (sleep 2; xdg-open "$URL") >/dev/null 2>&1 &
fi
exec "$PY" -m waitress --listen=127.0.0.1:"$PORT" convergefood.wsgi:application
