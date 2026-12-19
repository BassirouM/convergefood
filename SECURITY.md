# Sécurité

## Signaler un problème

N'ouvrez pas d'issue publique pour un problème de sécurité.

Dans l'onglet « Security » du dépôt, utilisez le bouton « Report a vulnerability » : le signalement reste privé entre vous et les responsables du projet. Dites ce que vous avez observé, sur quelle version, et comment le reproduire.

Les responsables du projet vous répondent dès que possible, et vous tiennent au courant de la correction.

## Versions suivies

Seule la dernière version publiée reçoit les corrections de sécurité.

## Ce que fait déjà l'application

- Les droits sont définis à un seul endroit (`core/permissions.py`) et contrôlés page par page par les tests.
- Le navigateur ne charge que ce que l'application sert elle-même (politique de sécurité du contenu), et aucun script n'est écrit dans une page.
- En ligne, l'application refuse le mot de passe et le jeton de démonstration publiés avec le code, et ferme la connexion sans mot de passe.
- Les secrets restent dans un fichier `.env` qui n'entre ni dans git ni dans l'image Docker. `deploy/installer.sh` les crée sur le serveur et ne les affiche jamais.
- `python manage.py verifier_production` contrôle les réglages avant l'ouverture aux utilisateurs.

## Pour qui installe l'application

- Gardez `DEMO_MODE=0` en production : le mode démonstration sert aux essais, avec des données fictives.
- Mettez le système du serveur à jour, et gardez une sauvegarde hors du serveur.
- Le détail est dans [docs/DEPLOIEMENT_PAS_A_PAS.md](docs/DEPLOIEMENT_PAS_A_PAS.md).
