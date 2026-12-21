# Déployer ConvergeFood pas à pas

On avance une étape à la fois. Chaque étape dit qui la fait, combien de temps elle prend, et à quoi on voit qu'elle est validée. On passe à la suivante seulement quand la validation est faite.

Les commandes détaillées sont dans `DEPLOIEMENT.md`. Les décisions à prendre avec les partenaires sont dans `MISE_EN_PRODUCTION.md`.

Pour une démonstration en ligne sans rien payer, commencez par `DEPLOIEMENT_GRATUIT.md`. Ce parcours-ci installe l'application sur un serveur loué, ou sur celui de votre organisation.

## Où en est-on

| Étape | Qui | État |
|---|---|---|
| 1. Le serveur et l'adresse du site | Responsable du projet | à faire |
| 2. Préparer le serveur | Informatique | à faire |
| 3. Installer l'application | Informatique | à faire |
| 4. Le premier compte et le contrôle de production | Informatique, responsable du projet | à faire |
| 5. Les comptes des équipes | Responsable du projet | à faire |
| 6. Relier Kobo ou MoDa | Informatique, suivi, développeur | à faire |
| 7. Les courriels | Informatique | à faire |
| 8. Tâches planifiées, sauvegardes et surveillance | Informatique | à faire |
| 9. Les vraies données et le pilote | Responsable du projet, suivi | à faire |
| 10. La recette, fonctionnalité par fonctionnalité | Tous, le développeur corrige | à faire |
| 11. Ouvrir, puis mettre à jour sans gêner personne | Responsable du projet, informatique | à faire |

## Qui fait quoi

| Rôle | Qui | Ce qu'il fait |
|---|---|---|
| Responsable du projet | la coordination du programme | choisit et paie l'hébergement, crée les comptes, valide chaque étape |
| Informatique | l'équipe informatique de l'organisation qui héberge, ou la personne qui tient le serveur | prépare le serveur, installe, sauvegarde, surveille |
| Suivi | le responsable du suivi et de l'évaluation | relie Kobo ou MoDa, charge les plans d'engagement |
| Développeur | la personne qui tient le code | prépare les réglages, corrige, publie les mises à jour |

Aucun mot de passe ne circule par courriel ou par message : chacun tape les siens.

## Le budget de la phase 1

| Poste | Choix proposé | Coût |
|---|---|---|
| Serveur | un serveur privé virtuel (VPS) Linux : 2 processeurs, 4 Go de mémoire, 40 Go de disque | environ 4,50 à 6 € par mois hors taxes (3 000 à 3 900 FCFA) |
| Sauvegarde du serveur | l'option de sauvegarde automatique de l'hébergeur : une copie de tout le disque chaque jour | environ 1 à 2 € par mois |
| Adresse du site | un sous-domaine donné par l'informatique de l'organisation qui héberge, ou un nom de domaine acheté | 0 à 20 € par an |
| Certificat HTTPS | Let's Encrypt, demandé tout seul par Caddy | gratuit |
| Kobo | KoboToolbox, plan Community, gratuit pour les agences des Nations unies (5 000 soumissions par mois, 1 Go de fichiers), ou MoDa du PAM | gratuit |
| Courriels | le serveur d'envoi de l'organisation qui héberge, ou l'offre gratuite d'un service d'envoi | gratuit |
| Surveillance | un service gratuit qui ouvre `/sante/` toutes les 5 minutes | gratuit |
| **Total** | | **environ 70 à 120 € par an (46 000 à 79 000 FCFA)** |

Prix relevés en décembre 2026 : OVHcloud VPS-1 à 4,49 € HT par mois sans engagement, Hetzner CX23 à 5,49 € HT par mois, centres de données en Europe. Les prix changent : vérifiez-les au moment de commander. 1 € = 655,957 FCFA.

Le temps des personnes (installation, formation, suivi) n'est pas compté ici. Il entre dans le coût estimatif sur un an et sur cinq ans, que tient le responsable du projet.

## Étape 1. Le serveur et l'adresse du site

Qui : le responsable du projet, avec l'informatique si une organisation du programme fournit le serveur. Durée : une heure, plus le délai de paiement.

1. Louer le serveur : « Ubuntu 24.04 LTS », 2 processeurs, 4 Go de mémoire, 40 Go de disque, centre de données en Europe. Cocher l'option de sauvegarde automatique. Si l'organisation préfère son propre serveur, de la même taille, le demander à l'informatique.
2. Choisir l'adresse : un sous-domaine de l'organisation qui héberge, par exemple `convergefood.<son domaine>`, ou un nom de domaine acheté. Si elle n'est pas encore choisie, on commence avec une adresse provisoire et on la change plus tard (voir « Changer d'adresse » à l'étape 3). Pour une adresse provisoire gratuite, prenez un nom DuckDNS (`<nom>.duckdns.org`) : le certificat HTTPS s'obtient normalement. Évitez les adresses construites sur l'adresse IP (`<ip>.sslip.io`, `<ip>.nip.io`) : tous leurs utilisateurs partagent la même limite de certificats.
3. Dans la zone DNS de ce nom, créer un enregistrement de type A qui pointe vers l'adresse IP du serveur.
4. Accès au serveur : une clé SSH, créée par la personne qui se connectera. L'hébergeur la demande à la commande.

C'est validé quand :

- `nslookup <adresse du site>` donne l'adresse IP du serveur ;
- `ssh <compte>@<adresse du site>` ouvre une session sur le serveur.

Ce qu'on transmet au développeur : l'adresse du site et l'adresse IP du serveur. Jamais de mot de passe.

## Étape 2. Préparer le serveur

Qui : l'informatique. Durée : 15 minutes.

```bash
sudo apt-get update && sudo apt-get install -y git
sudo git clone https://github.com/BassirouM/convergefood.git /srv/convergefood
cd /srv/convergefood
sudo sh deploy/preparer_serveur.sh
```

Le script met le système à jour, installe Docker, règle l'heure de Douala et ferme le pare-feu, sauf pour SSH, HTTP et HTTPS. On peut le relancer sans danger.

C'est validé quand la fin de l'affichage montre :

- le pare-feu actif, qui n'autorise que OpenSSH, 80 et 443 ;
- une version de `docker compose` ;
- le fuseau `Africa/Douala`.

## Étape 3. Installer l'application

Qui : l'informatique. Durée : 20 minutes.

```bash
cd /srv/convergefood
sudo sh deploy/installer.sh --adresse <adresse du site>
```

Le script écrit les réglages dans `deploy/.env`, crée sur le serveur le mot de passe de la base et la clé secrète, sans jamais les afficher, puis construit et lance l'application, PostgreSQL et le relais HTTPS. La première construction prend quelques minutes. Au démarrage, l'application crée sa base, ajoute les listes de référence et prépare ses fichiers.

C'est validé quand :

- le script finit par « Application en route » et montre trois services en marche (`app`, `db`, `relais`), avec `app` en bonne santé (`healthy`) ;
- `https://<adresse du site>/sante/` répond `{"etat": "ok", …}` ;
- la page de connexion s'ouvre en HTTPS, avec le cadenas, sur un ordinateur et sur un téléphone.

### Variante : une démonstration en ligne d'abord

Pour montrer l'application avant d'y mettre de vraies données, on ajoute `--demo` :

```bash
sudo sh deploy/installer.sh --adresse <adresse du site> --demo
```

Le script charge alors les données fictives, à la date simulée du 19 avril 2027, et vérifie les chiffres de la démonstration. En ligne, l'application refuse le mot de passe publié avec le code et ferme la connexion sans mot de passe : le script crée un mot de passe propre au serveur. Pour le lire :

```bash
sudo grep DEMO_PASSWORD /srv/convergefood/deploy/.env
```

Les identifiants sont ceux de `COMPTES_DE_TEST.md`. C'est validé quand le script finit par « Demonstration en ligne prete », et que le tableau de bord s'ouvre avec le compte `suivi.maroua`.

Pour passer ensuite à la production, on efface la démonstration, puis on installe de nouveau. Attention : la première commande supprime la base et les fichiers de la démonstration, sans retour possible.

```bash
cd /srv/convergefood
sudo docker compose -f deploy/compose.yml down -v
sudo rm deploy/.env
sudo sh deploy/installer.sh --adresse <adresse du site>
```

### Changer d'adresse

Si l'on a commencé avec une adresse provisoire, on passe à l'adresse définitive en une commande. Les secrets ne changent pas.

```bash
sudo sh deploy/installer.sh --adresse <nouvelle adresse>
```

Une application déjà installée sur un téléphone reste liée à l'ancienne adresse : il faut l'installer de nouveau depuis la nouvelle. On choisit donc l'adresse définitive avant d'ouvrir aux coopératives.

## Étape 4. Le premier compte et le contrôle de production

Qui : l'informatique, avec le responsable du projet pour le compte. Durée : 10 minutes.

```bash
sudo docker compose -f deploy/compose.yml exec app python manage.py createsuperuser
sudo docker compose -f deploy/compose.yml exec app python manage.py verifier_production
```

`createsuperuser` demande un identifiant, une adresse et un mot de passe : c'est le responsable du projet qui les tape.

`verifier_production` contrôle tout ce qui doit l'être avant d'ouvrir : mode démonstration coupé, adresse en HTTPS, clé secrète, contrôle de déploiement de Django, base à jour, fichiers prêts, super administrateur, aucun compte de démonstration, courriels, Kobo. Chaque ligne dit OK, À FAIRE (bloquant) ou ATTENTION (à surveiller), avec ce qu'il faut faire.

C'est validé quand `verifier_production` finit par « Rien de bloquant », sans aucune ligne « À FAIRE ». À cette étape, seules les lignes des courriels et de Kobo peuvent rester en « ATTENTION ».

## Étape 5. Les comptes des équipes

Qui : le responsable du projet, avec le compte super administrateur. Durée : 30 minutes.

Page « Comptes et accès », bouton « Créer un compte » : le sous-bureau, les agences (lecture), les administrateurs d'agence et les agents des partenaires. Chaque compte naît sans mot de passe. La page affiche un code à usage unique, que l'on remet à la personne : elle choisit son mot de passe avec ce code.

C'est validé quand chaque personne s'est connectée une fois et voit son propre accueil.

## Étape 6. Relier Kobo ou MoDa

Qui : l'informatique et le suivi, avec le développeur. Durée : une demi-journée.

1. Choisir le serveur : KoboToolbox, avec le compte du programme (plan Community gratuit), ou MoDa du PAM. Le compte de service et son jeton sont créés par le titulaire du compte.
2. Écrire dans `deploy/.env` : `KOBO_MODE=live`, `KOBO_API`, `KOBO_URL` et `KOBO_TOKEN`.
3. Avec KoboToolbox : `installer_formulaires_kobo --fichier .env` dépose les formulaires, retient leurs identifiants et branche la réception en direct (un service REST par formulaire, avec une clé de réception créée sans être affichée). Avec MoDa : déposer les fichiers XLSForm à la main et donner leurs numéros dans `.env`. Voir « Créer les quatre formulaires » dans `DEPLOIEMENT.md`. Puis relancer : `sudo docker compose -f deploy/compose.yml up -d`.
4. Essayer la liaison : `sudo docker compose -f deploy/compose.yml exec app python manage.py tester_kobo`, puis l'essai complet `essayer_kobo` sur les formulaires encore vides. Il vérifie aussi la réception en direct.

C'est validé quand :

- `tester_kobo` ne signale rien ;
- une visite d'essai saisie dans KoboCollect apparaît dans l'application ;
- une validation faite dans l'application apparaît dans Kobo ;
- la ligne Kobo de `verifier_production` est OK.

## Étape 7. Les courriels

Qui : l'informatique. Durée : 30 minutes.

Écrire dans `deploy/.env` : `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` et `DEFAULT_FROM_EMAIL`. Puis relancer et envoyer un courriel d'essai :

```bash
sudo docker compose -f deploy/compose.yml up -d
sudo docker compose -f deploy/compose.yml exec app python manage.py sendtestemail <votre adresse>
```

C'est validé quand le courriel d'essai arrive, et que la ligne des courriels de `verifier_production` est OK.

## Étape 8. Tâches planifiées, sauvegardes et surveillance

Qui : l'informatique. Durée : une heure.

Avec `sudo crontab -e` :

```
0 7 * * 1    cd /srv/convergefood && docker compose -f deploy/compose.yml exec -T app python manage.py send_weekly_digest
*/15 * * * * cd /srv/convergefood && docker compose -f deploy/compose.yml exec -T app python manage.py sync_kobo
30 1 * * *   cd /srv/convergefood && docker compose -f deploy/compose.yml exec -T app python manage.py sauvegarder --dossier instance/sauvegardes
```

Les heures sont celles de Douala, réglées à l'étape 2 : courriel du lundi à 7 h, lecture de Kobo tous les quarts d'heure, sauvegarde chaque nuit. Les archives de la nuit restent dans le volume de l'application. La sauvegarde automatique de l'hébergeur en garde une copie hors du serveur chaque jour.

Surveillance : inscrire `https://<adresse du site>/sante/` dans un service gratuit de surveillance, avec une alerte par courriel à l'informatique.

C'est validé quand :

- le lendemain, `sudo docker compose -f deploy/compose.yml exec app python manage.py verifier_production --sauvegardes instance/sauvegardes` montre la sauvegarde de la nuit ;
- l'informatique a restauré une archive sur une base d'essai (voir « Sauvegardes » dans `DEPLOIEMENT.md`) ;
- le service de surveillance montre le site en ligne.

## Étape 9. Les vraies données et le pilote

Qui : le responsable du projet et le suivi. Durée : une journée.

1. Page « Import » : charger les plans d'engagement réels avec le modèle Excel proposé sur la page.
2. Créer le compte de l'administrateur désigné de chaque coopérative du pilote (deux ou trois coopératives), et lui remettre son code.
3. L'aider à installer l'application sur son téléphone, depuis la page « Partager » et son QR code.

C'est validé quand chaque coopérative du pilote ouvre l'application sur son téléphone, avec le réseau de son village, et retrouve son plan.

## Étape 10. La recette, fonctionnalité par fonctionnalité

Qui : le responsable du projet, le suivi, une agence et les coopératives du pilote. Le développeur corrige. Durée : les quatre semaines du pilote.

On suit la liste de `RECETTE.md`, profil par profil. Pour chaque fonctionnalité : on l'essaie, puis on la note « validée » avec la date, ou l'on décrit ce qui ne va pas. Le développeur corrige et publie la correction (étape 11), puis on passe à la fonctionnalité suivante.

C'est validé quand toutes les lignes de la recette sont validées, et que les points de « Ce que le pilote doit vérifier », dans `MISE_EN_PRODUCTION.md`, sont tenus.

## Étape 11. Ouvrir, puis mettre à jour sans gêner personne

Qui : le responsable du projet pour l'ouverture, l'informatique pour les mises à jour.

On ouvre région par région : les comptes des autres coopératives se créent par vagues.

Pour chaque mise à jour :

```bash
cd /srv/convergefood
sudo docker compose -f deploy/compose.yml exec -T app python manage.py sauvegarder --dossier instance/sauvegardes
sudo git pull
sudo sh deploy/installer.sh
sudo docker compose -f deploy/compose.yml exec app python manage.py verifier_production
```

L'application met sa base à jour toute seule au démarrage. Les téléphones prennent la nouvelle version d'eux-mêmes dès qu'ils ont du réseau, sans bandeau ni rechargement. Pendant les quelques secondes du redémarrage, ils gardent les envois de formulaires et les renvoient ensuite.

C'est validé quand `verifier_production` ne signale rien de bloquant après la mise à jour.

## Sans Docker

Un serveur Linux installé à la main donne le même résultat : voir « Hébergement durable » dans `DEPLOIEMENT.md`. Les étapes 1, 2 et 4 à 11 ne changent pas. Seules les commandes de l'étape 3 et des mises à jour diffèrent.
