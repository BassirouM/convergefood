# Passer en production

L'application est prête à recevoir de vraies données. Ce document dit où l'on en est, ce qu'il reste à faire et dans quel ordre, et ce qui dépend de la coordination du programme et de ses partenaires.

Les commandes pas à pas sont dans [DEPLOIEMENT_GRATUIT.md](DEPLOIEMENT_GRATUIT.md) pour le site gratuit, et dans [DEPLOIEMENT_PAS_A_PAS.md](DEPLOIEMENT_PAS_A_PAS.md) pour un serveur.

## Où l'on en est (20 décembre 2026)

| Sujet | État |
|---|---|
| Site de démonstration | En ligne, sur un compte gratuit de PythonAnywhere. Les données sont fictives et la date est simulée (19 avril 2027). Il reste en ligne pour les essais et les formations, et porte la mention « Site de test ». |
| Site de production | En ligne depuis le 20 décembre 2026, sur un second compte gratuit (système européen de PythonAnywhere), ouvert directement en production : base neuve, un seul compte, aucune coopérative, aucune donnée fictive. Contrôle de production : rien de bloquant, trois points à surveiller (base SQLite, pas de serveur d'envoi des courriels, Kobo encore simulé). |
| Un seul site, deux modes | Possible aussi : une commande passe un même site de la démonstration à la production, une autre le ramène. Rien n'est effacé dans un sens ni dans l'autre. |
| Comptes | Numéro de téléphone pour les coopératives, adresse de courriel pour les agences et les institutions. Chaque personne choisit son mot de passe avec un code de premier accès. |
| Plans d'engagement | La page « Import » donne un modèle Excel et charge les vrais plans. Le nombre d'engagements peut varier d'une coopérative à l'autre. |
| Liaison Kobo | Essayée le 20 décembre 2026 depuis un ordinateur, sur un compte gratuit de KoboToolbox : envoi, lecture, photo, validation et suppression. Chaque site a ses propres formulaires dans Kobo ; quand une liste change, le bouton « Mettre à jour les formulaires dans Kobo » les redépose et les remet en service (prouvé le même jour sur ce compte). Le site de production n'y est pas encore relié : ses formulaires donnent la liste des coopératives, ils se créent donc après l'import des vraies coopératives. |
| Sauvegardes | La commande existe et la restauration a été essayée. Sur le compte gratuit, rien n'est automatique : le super administrateur télécharge une sauvegarde depuis son menu, « Sauvegarde ». |
| Courriels | En démonstration, ils sont écrits dans des fichiers. L'envoi réel n'a pas été essayé. |

## Ce qu'il faut pour ouvrir

| Ce qu'il faut | Pour quoi faire | Qui |
|---|---|---|
| L'envoi du dernier code sur GitHub | Le site en ligne se met à jour à partir de GitHub. | Responsable |
| L'adresse de courriel du premier super administrateur | Ce sera son identifiant. Il crée ensuite tous les autres comptes. | Responsable |
| Un second compte gratuit chez PythonAnywhere | Fait le 20 décembre 2026 : le site de production y est installé. Le site de démonstration reste en ligne pour les essais et les formations. | Responsable |
| Un compte Kobo de test et sa clé | Essayer la liaison dans les deux sens (`ENREGISTRER_CLE_KOBO.bat`, puis `ESSAYER_KOBO.bat`). | Responsable |
| La liste des coopératives et leurs plans d'engagement | À saisir dans le modèle Excel de la page « Import ». | Coordination et partenaires |
| Le numéro de téléphone de l'administrateur de chaque coopérative | Ce sera son identifiant. Une seule personne désignée par coopérative. | Partenaires de terrain |
| Les adresses de courriel des agences et des institutions | Comptes de lecture, comptes des contenus, alertes. | Agences |
| Les messages de nutrition et les conseils agricoles | Le site de production n'en porte aucun au départ : les textes d'exemple restent sur le site de test. Chaque agence propose les siens, la coordination les valide. | Agences et coordination |

## Deux chemins

| | Site gratuit (PythonAnywhere) | Serveur loué, ou serveur d'une organisation |
|---|---|---|
| Pour quoi | Un essai pilote : deux ou trois coopératives, un partenaire. | Toutes les coopératives, des données de personnes. |
| Coût | Rien. Un clic par mois sur chaque compte pour prolonger les sites : PythonAnywhere prévient par courriel une semaine avant l'arrêt. | Voir le coût estimatif sur un an et sur cinq ans. |
| Base de données | SQLite, un seul processus. | PostgreSQL. |
| Sauvegardes | À la main : un bouton dans le menu du super administrateur. | Chaque nuit, avec une copie hors du serveur. |
| Kobo | KoboToolbox (`kf.kobotoolbox.org`) : oui. MoDa : non. | KoboToolbox, Ona ou MoDa. |
| Courriels | Pas essayé. Les codes se donnent de vive voix. | Par le serveur d'envoi de l'organisation. |

Le chemin gratuit sert à apprendre avec peu de monde. Dès que les données comptent, il faut le second.

## Dans quel ordre

1. Envoyer le dernier code sur GitHub, puis mettre les deux sites à jour, chacun dans sa console.
2. Essayer la liaison avec un vrai Kobo, d'abord sur l'ordinateur. Fait le 20 décembre 2026 : l'essai a réussi sur un compte gratuit de KoboToolbox.
3. Installer le site de production sur un second compte gratuit : `--production` avec l'adresse du premier super administrateur. Fait le 20 décembre 2026. Le site de démonstration reste en ligne.
4. Lancer le contrôle de production (`python manage.py verifier_production`) : aucune ligne « À FAIRE » ne doit rester. Fait le 20 décembre 2026 : rien de bloquant.
5. Charger les vraies coopératives et leurs plans d'engagement par la page « Import ».
6. Créer les comptes des équipes, puis celui de l'administrateur de chaque coopérative du pilote.
7. Faire proposer les premiers messages de nutrition et les premiers conseils par les agences ; la coordination les valide.
8. Relier le site de production au vrai Kobo, avec ses propres formulaires : ils donnent la liste des coopératives et des messages publiés. Jusque-là, ne rien saisir du terrain sur ce site (avancement, stocks, prix, séances). Ensuite, à chaque nouvelle coopérative ou à chaque nouveau message publié : page « Synchronisation », bouton « Mettre à jour les formulaires dans Kobo ».
9. Faire l'essai pilote, quatre semaines.
10. Corriger ce que le pilote a montré, puis choisir l'hébergement durable et ouvrir aux autres coopératives.

## Les décisions à prendre ensemble

| Sujet | Question | Proposition | Qui décide |
|---|---|---|---|
| Hébergement durable | Où tourne l'application après le pilote, et sous quelle adresse ? | Un serveur : 2 processeurs, 4 Go de mémoire, 40 Go de disque, PostgreSQL, une adresse en HTTPS. | Coordination et équipe informatique |
| Kobo ou MoDa | Quel serveur, quel compte de service, quels formulaires ? | Un compte de service qui lit les quatre formulaires, y ajoute des soumissions et les valide. | Équipe informatique et responsable du suivi |
| Comptes | Qui crée et qui retire les comptes ? | Le super administrateur pour les équipes. Un administrateur par coopérative pour ses membres. | Coordination |
| Données personnelles | Que garde-t-on, combien de temps, avec quel accord ? | Le moins possible : un compte, un rôle, un numéro de téléphone ou une adresse, les photos de preuve. Un accord écrit pour toute photo où l'on voit une personne. | Coordination et point focal de la protection des données |
| Sauvegardes | À quel rythme, où, et qui essaie la restauration ? | Chaque nuit, 14 archives gardées, une copie hors du serveur, une restauration essayée chaque trimestre. | Équipe informatique |
| Courriels | Par quel serveur partent-ils, avec quelle adresse ? | Le serveur d'envoi de l'organisation qui héberge, et une adresse réservée à l'application. | Équipe informatique |
| Connexion des équipes | Un mot de passe, ou le compte de leur organisation ? | Un mot de passe au départ. Le compte de l'organisation ensuite, si l'équipe informatique le propose. | Équipe informatique |
| Essai pilote | Avec qui, combien de temps, pour vérifier quoi ? | Deux ou trois coopératives et un partenaire, pendant quatre semaines. | Coordination et partenaires |

## Ce que le pilote doit vérifier

- Une coopérative ouvre l'application sur son téléphone, avec le réseau du village, et l'installe.
- Son administrateur se connecte avec son numéro de téléphone.
- Elle retrouve son plan, ses alertes et ses conseils sans aide.
- Une visite saisie dans KoboCollect apparaît dans l'application.
- Une validation faite dans l'application apparaît dans Kobo.
- Les agences et le ministère lisent le tableau de bord avec leur compte de lecture.

## Ce qui a été essayé, et ce qui ne l'a pas été

| Sujet | État |
|---|---|
| Recette en conditions de production | Faite le 19 décembre 2026 : base PostgreSQL vide, réglages de production, parcours de chaque profil, essai de charge. Voir `docs/RECETTE.md`. |
| Site de production gratuit | Répété le 20 décembre 2026 sur un ordinateur, des deux façons : un second site ouvert directement en production, puis mis à jour ; un seul site passé en production, ramené à la démonstration, puis à la production. Puis installé le même jour sur un vrai compte, le second, sur le système européen : site ouvert directement en production, page de connexion en HTTPS, connexion de démonstration refusée, contrôle de production sans point bloquant. Le passage d'un seul site d'un mode à l'autre n'a pas tourné sur un vrai compte. |
| Tests automatiques sur PostgreSQL 16 | Essayé sur l'ordinateur de démonstration, le 16 décembre 2026. Pas relancé depuis. |
| Sauvegarde et restauration | Essayé, sur SQLite et sur PostgreSQL. |
| Contrôle de déploiement de Django | Essayé avec les réglages de production. |
| Liaison Kobo ou MoDa | Essayée le 20 décembre 2026 sur un compte gratuit de KoboToolbox, depuis un ordinateur : réussie dans les deux sens. Mise à jour des formulaires prouvée le même jour sur ce compte, en quatre passages. Pas encore depuis le site en ligne, ni sur le serveur Kobo d'une organisation, ni sur MoDa. |
| Installation avec Docker | Essayée par le contrôle automatique de GitHub. Les fichiers Caddy et le service Linux sont écrits, pas exécutés. |
| Envoi réel de courriels | Pas essayé. |
| Installation sur un vrai téléphone | À faire par le responsable. |
