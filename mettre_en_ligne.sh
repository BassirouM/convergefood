#!/usr/bin/env bash
# ConvergeFood : lien public temporaire de la démonstration, sur Linux et macOS (comme METTRE_EN_LIGNE.bat).
# Données fictives uniquement ; le lien marche tant que ce terminal reste ouvert. Il faut cloudflared :
# macOS : brew install cloudflared ; Linux : le script dit où le trouver s'il manque.
set -eu
cd "$(dirname "$0")"
echo
echo " ConvergeFood : mise en ligne temporaire de la démonstration"
echo " -----------------------------------------------------------"
echo " Données fictives uniquement. Le lien marche tant que ce terminal reste ouvert."
echo
. outils/preparer_python.sh
exec "$PY" outils/mettre_en_ligne.py
