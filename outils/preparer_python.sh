#!/usr/bin/env bash
# Prépare Python pour demarrer.sh et mettre_en_ligne.sh (Linux, macOS), comme les fichiers .bat sous Windows :
# environnement .venv, bibliothèques, fichier de réglages .env. Lu par « . outils/preparer_python.sh » depuis le
# dossier du projet ; il fixe PY, l'interpréteur de .venv. PYTHON=… choisit l'interpréteur qui crée .venv.
set -eu

venv_python() {
  if [ -x .venv/bin/python ]; then
    echo .venv/bin/python
  elif [ -x .venv/Scripts/python.exe ]; then  # Git Bash sous Windows
    echo .venv/Scripts/python.exe
  fi
}

if [ -z "$(venv_python)" ]; then
  for candidate in "${PYTHON:-}" python3 python; do
    if [ -n "$candidate" ] && command -v "$candidate" >/dev/null 2>&1 \
        && "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 12))' >/dev/null 2>&1; then
      echo " Création de l'environnement Python (.venv)..."
      "$candidate" -m venv .venv
      break
    fi
  done
fi
PY="$(venv_python)"
if [ -z "$PY" ]; then
  echo
  echo " Python 3.12 ou plus récent est introuvable."
  echo " macOS : installez-le depuis https://www.python.org/downloads/"
  echo " Linux : installez les paquets python3 et python3-venv de votre distribution."
  echo " Puis relancez le script."
  exit 1
fi
if ! "$PY" -c "import django, openpyxl, requests, whitenoise, waitress, dotenv, PIL, qrcode, docx" >/dev/null 2>&1; then
  echo " Installation des bibliothèques (première fois : quelques minutes)..."
  if ! "$PY" -m pip install --disable-pip-version-check -q -r requirements.txt; then
    echo
    echo " L'installation des bibliothèques a échoué. Vérifiez la connexion Internet"
    echo " (nécessaire seulement la première fois), puis relancez le script."
    exit 1
  fi
fi
[ -f .env ] || cp .env.exemple .env
