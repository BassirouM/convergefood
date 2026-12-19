#!/bin/sh
# Étape 2 du déploiement : prépare un serveur Ubuntu 24.04 neuf (mises à jour, Docker, pare-feu, heure de Douala).
# À lancer une fois, en root :   sudo sh deploy/preparer_serveur.sh
# Sans danger à relancer : une étape déjà faite ne change rien.
set -eu

if [ "$(id -u)" -ne 0 ]; then
  echo "A lancer en root : sudo sh deploy/preparer_serveur.sh" >&2
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a

echo "== Mises a jour du systeme"
apt-get update
apt-get -y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold upgrade

echo "== Docker, git et mises a jour de securite automatiques"
apt-get -y install git docker.io docker-compose-v2 unattended-upgrades ufw openssl curl
systemctl enable --now docker

echo "== Heure de Douala"
timedatectl set-timezone Africa/Douala

# Seuls SSH, HTTP et HTTPS entrent. La base et l'application ne sont jamais publiées : seul le relais HTTPS l'est.
echo "== Pare-feu"
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

echo
echo "== Controle"
ufw status | sed -n '1,12p'
docker compose version
timedatectl | grep "Time zone"
echo "Serveur pret. Etape suivante : sudo sh deploy/installer.sh --adresse <adresse du site>"
