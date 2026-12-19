# Passer en production : ce qu'il reste à décider ensemble

L'application peut tourner sur un serveur. Ce qui manque ne s'écrit pas dans le code : ce sont des décisions du PAM et de ses partenaires. Ce document les liste, avec une proposition pour chacune.

Le parcours pas à pas, avec qui fait quoi et comment valider chaque étape, est dans `docs/DEPLOIEMENT_PAS_A_PAS.md`. Les commandes détaillées sont dans `docs/DEPLOIEMENT.md`.

## Les décisions

| Sujet | Question | Proposition | Qui décide |
|---|---|---|---|
| Hébergement | Où tourne l'application, et sous quelle adresse ? | Un serveur du PAM : 2 processeurs, 4 Go de mémoire, 40 Go de disque, PostgreSQL, une adresse en HTTPS. | Équipe informatique |
| Kobo ou MoDa | Quel serveur, quel compte de service, quels formulaires ? | Un compte de service qui lit les quatre formulaires, y ajoute des soumissions et les valide. | Équipe informatique et responsable du suivi |
| Comptes | Qui crée et qui retire les comptes ? | Le super administrateur du PAM pour les équipes. Un administrateur par coopérative pour ses membres. | Responsable du programme |
| Données personnelles | Que garde-t-on, combien de temps, avec quel accord ? | Le moins possible : un compte, un rôle, les photos de preuve. Un accord écrit pour toute photo où l'on voit une personne. | Responsable du programme et point focal de la protection des données |
| Sauvegardes | À quel rythme, où, et qui essaie la restauration ? | Chaque nuit, 14 archives gardées, une copie hors du serveur, une restauration essayée chaque trimestre. | Équipe informatique |
| Courriels | Par quel serveur partent-ils, avec quelle adresse ? | Le serveur d'envoi du PAM et une adresse réservée à l'application. | Équipe informatique |
| Connexion des agents | Un mot de passe, ou le compte de leur organisation ? | Un mot de passe au départ. Le compte de l'organisation ensuite, si l'équipe informatique le propose. | Équipe informatique |
| Essai pilote | Avec qui, combien de temps, pour vérifier quoi ? | Deux ou trois coopératives et un partenaire, pendant quatre semaines. | Responsable du programme et partenaires |

## Ce qu'il faut demander à l'équipe informatique

- Un serveur et un nom de domaine.
- Le jeton d'un compte de service sur Kobo ou sur MoDa, et l'identifiant des quatre formulaires.
- Les réglages du serveur d'envoi des courriels.
- Un lieu pour la copie des sauvegardes.
- Une relecture des fichiers du dossier `deploy/` (Docker, Caddy, service Linux) : ils sont écrits, mais n'ont pas été exécutés sur l'ordinateur de démonstration.

## Dans quel ordre

1. Choisir le serveur et l'adresse.
2. Installer l'application et lancer le contrôle de production (`python manage.py verifier_production`).
3. Relier Kobo ou MoDa : créer les quatre formulaires (`export_xlsform`, puis `installer_formulaires_kobo` sur KoboToolbox), `python manage.py tester_kobo`, puis l'essai complet `python manage.py essayer_kobo` sur les formulaires encore vides.
4. Charger les vrais plans d'engagement par la page « Import ».
5. Créer les comptes des équipes, puis ceux des administrateurs des coopératives du pilote.
6. Faire l'essai pilote.
7. Corriger ce que le pilote a montré, puis ouvrir aux autres coopératives.

## Ce que le pilote doit vérifier

- Une coopérative ouvre l'application sur son téléphone, avec le réseau du village.
- Elle retrouve son plan, ses alertes et ses conseils sans aide.
- Une visite saisie dans KoboCollect apparaît dans l'application.
- Une validation faite dans l'application apparaît dans Kobo.
- Le courriel du lundi arrive aux bonnes personnes.

## Ce qui a été essayé, et ce qui ne l'a pas été

| Sujet | État |
|---|---|
| Recette en conditions de production | Faite le 19 décembre 2026 : base PostgreSQL vide, réglages de production, parcours de chaque profil, essai de charge. Voir `docs/RECETTE.md`. |
| Tests automatiques sur PostgreSQL 16 | Essayé sur l'ordinateur de démonstration. |
| Sauvegarde et restauration | Essayé, sur SQLite et sur PostgreSQL. |
| Contrôle de déploiement de Django | Essayé avec les réglages de production. |
| Liaison Kobo ou MoDa | Essayé contre le serveur simulé livré avec l'application. Pas sur un vrai serveur. |
| Fichiers Docker, Caddy et service Linux | Écrits. Pas exécutés. |
| Envoi réel de courriels | Pas essayé : en démonstration, les courriels sont écrits dans des fichiers. |
