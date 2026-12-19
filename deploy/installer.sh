#!/bin/sh
# Étape 3 du déploiement : installe ConvergeFood avec Docker, ou le remet en route après une mise à jour.
# À lancer en root, depuis le dossier du projet :
#   sudo sh deploy/installer.sh --adresse suivi.exemple.org           production
#   sudo sh deploy/installer.sh --adresse suivi.exemple.org --demo    démonstration en ligne, données fictives
#   sudo sh deploy/installer.sh                                       après « git pull » : reconstruit et relance
# Sans danger à relancer : le fichier deploy/.env déjà écrit est gardé, avec ses secrets.
# Les secrets sont créés sur le serveur et n'en sortent pas : ce script ne les affiche jamais.
set -eu

ADDRESS=""
DEMO=0
while [ $# -gt 0 ]; do
  case "$1" in
    --adresse)
      [ $# -ge 2 ] || { echo "Il manque l'adresse apres --adresse." >&2; exit 2; }
      ADDRESS="$2"
      shift 2
      ;;
    --demo)
      DEMO=1
      shift
      ;;
    *)
      echo "Option inconnue : $1" >&2
      exit 2
      ;;
  esac
done

case "$ADDRESS" in
  *://* | */* | *" "*)
    echo "Donnez le nom du site seul, sans https:// ni barre oblique : suivi.exemple.org" >&2
    exit 2
    ;;
esac

cd "$(dirname "$0")/.."
ENV_FILE=deploy/.env
COMPOSE="docker compose -f deploy/compose.yml"

# Remplace la valeur d'un réglage du fichier, ou ajoute la ligne s'il n'y est pas.
set_value() {
  if grep -q "^$1=" "$ENV_FILE"; then
    sed -i "s|^$1=.*|$1=$2|" "$ENV_FILE"
  else
    printf '%s=%s\n' "$1" "$2" >> "$ENV_FILE"
  fi
}

# Trois groupes de quatre caractères : assez long pour un mot de passe, assez court pour un téléphone.
readable_password() {
  printf '%s-%s-%s' "$(openssl rand -hex 2)" "$(openssl rand -hex 2)" "$(openssl rand -hex 2)"
}

if [ ! -f "$ENV_FILE" ]; then
  if [ -z "$ADDRESS" ]; then
    echo "Premiere installation : donnez l'adresse du site avec --adresse suivi.exemple.org" >&2
    exit 2
  fi
  umask 077
  cp deploy/production.env.exemple "$ENV_FILE"
  set_value SITE_ADDRESS "$ADDRESS"
  set_value POSTGRES_PASSWORD "$(openssl rand -hex 24)"
  set_value SECRET_KEY "$(openssl rand -hex 32)"
  if [ "$DEMO" = 1 ]; then
    # L'application refuse en ligne le mot de passe et le jeton publiés avec le code : ceux-ci sont propres au serveur.
    set_value DEMO_MODE 1
    set_value SECURE_HSTS_SECONDS 0
    set_value DEMO_PASSWORD "$(readable_password)"
    set_value KOBO_MOCK_TOKEN "$(openssl rand -hex 24)"
  fi
  echo "Reglages ecrits dans $ENV_FILE (secrets crees sur ce serveur)."
elif [ -n "$ADDRESS" ]; then
  set_value SITE_ADDRESS "$ADDRESS"
  echo "Adresse du site : $ADDRESS"
fi
chmod 600 "$ENV_FILE"

echo "== Construction et demarrage (quelques minutes la premiere fois)"
$COMPOSE up -d --build

echo "== Attente de l'application"
tries=0
until [ "$(docker inspect --format '{{.State.Health.Status}}' "$($COMPOSE ps -q app)" 2>/dev/null)" = "healthy" ]; do
  tries=$((tries + 1))
  if [ "$tries" -gt 60 ]; then
    echo "L'application ne repond pas apres 5 minutes. Journal : $COMPOSE logs --tail 80 app" >&2
    $COMPOSE ps
    exit 1
  fi
  sleep 5
done
$COMPOSE ps

if grep -q "^DEMO_MODE=1" "$ENV_FILE"; then
  echo "== Donnees de demonstration"
  $COMPOSE exec -T app python manage.py demo_setup --si-vide
  $COMPOSE exec -T app python manage.py verifier_demo
  echo "Demonstration en ligne prete. Mot de passe des comptes : ligne DEMO_PASSWORD de $ENV_FILE."
else
  echo "Application en route. Etape suivante : le premier compte (createsuperuser), puis verifier_production."
fi
echo "Site : https://$(sed -n 's/^SITE_ADDRESS=//p' "$ENV_FILE")/"
