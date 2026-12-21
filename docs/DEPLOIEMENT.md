# Déploiement de ConvergeFood

Le parcours pas à pas, avec qui fait quoi et comment valider chaque étape : `docs/DEPLOIEMENT_PAS_A_PAS.md`. Le modèle des réglages de production : `deploy/production.env.exemple`.

Trois façons de faire tourner l'application, de la plus simple à la plus durable :

1. **Démonstration sur un ordinateur Windows**, en local.
2. **Lien public temporaire** pour la démonstration, sans compte ni hébergeur.
3. **Hébergement durable** sur un serveur loué ou sur celui d'une organisation du programme, avec HTTPS et le vrai Kobo.

## 1. Démonstration sur un ordinateur Windows

**Il faut** Windows 10 ou 11 et Python 3.12 ou plus récent ([python.org](https://www.python.org/downloads/), case « Add python.exe to PATH » cochée). Internet sert seulement à la première installation des bibliothèques.

**Démarrer** : double-cliquer sur `DEMARRER.bat`. Le script :

1. crée l'environnement Python `.venv` dans le dossier du projet ;
2. installe les bibliothèques de `requirements.txt` (la première fois seulement) ;
3. crée `.env` à partir de `.env.exemple`, avec une clé secrète neuve ;
4. prépare la base (`migrate`) et les fichiers statiques (`collectstatic`) ;
5. charge les données de démonstration si la base est vide ;
6. ouvre http://127.0.0.1:8000/ et démarre le serveur.

**Arrêter** : fermer la fenêtre, ou Ctrl+C.

**Revenir aux données de départ** : `REINITIALISER_DEMO.bat`, ou le menu du compte « Réinitialiser la démonstration » (profil sous-bureau ou super administrateur).

Tout reste dans le dossier du projet : rien n'est installé ailleurs sur l'ordinateur.

## 2. Lien public temporaire (démonstration)

`METTRE_EN_LIGNE.bat` donne un lien `https://….trycloudflare.com`, sans compte. Avec ce lien, les téléphones et les autres ordinateurs ouvrent l'application.

1. Il prépare l'application comme `DEMARRER.bat`, puis la démarre en mode « lien public ». Dans ce mode, le débogage est coupé et seule l'adresse du tunnel est acceptée.
2. Il cherche l'outil `cloudflared`. S'il ne le trouve pas, il l'installe avec winget, ou à défaut le télécharge depuis la page des versions de Cloudflare.
3. Il ouvre le tunnel, affiche le lien et ouvre la page « Partager l'application » avec le QR code.

Le lien marche tant que la fenêtre reste ouverte. À la fermeture, le lien s'arrête et il est effacé.

À savoir :

- le compte `admin` ne s'ouvre pas par le lien public, seulement sur l'ordinateur de démonstration ;
- ce lien est fait pour une démonstration avec des données fictives : pas pour des données réelles.

## 3. Hébergement durable (serveur d'une organisation du programme)

Deux chemins mènent au même résultat : un serveur Linux installé à la main, ou Docker. Dans les deux cas, l'application tourne derrière un relais HTTPS (Caddy), avec PostgreSQL et le vrai Kobo.

Les tailles ci-dessous sont des estimations, à confirmer par l'équipe informatique.

| Élément | Proposition |
|---|---|
| Serveur | Ubuntu Server 24.04 LTS, 2 processeurs, 4 Go de mémoire, 40 Go de disque |
| Adresse | un nom de l'organisation qui héberge, par exemple `suivi.exemple.org`, avec HTTPS |
| Logiciels | Python 3.12 ou plus récent, PostgreSQL 16 ou plus récent, Caddy (relais HTTPS, certificat automatique), git |
| Comptes externes | un compte de service sur le serveur Kobo du programme (KoboToolbox, ou MoDa du PAM) ; un serveur de courriel (SMTP) |

Ce qui a été essayé sur l'ordinateur de démonstration : toute la suite de tests sur un vrai PostgreSQL 16, la sauvegarde et sa restauration sur PostgreSQL, et le contrôle de déploiement de Django avec les réglages de production. Les fichiers du dossier `deploy/` (Docker, Caddy, service Linux) n'y ont pas été exécutés : l'équipe informatique les valide sur son serveur.

### Installation

```bash
sudo adduser --system --group --home /srv/convergefood convergefood
sudo -u convergefood git clone <adresse du dépôt> /srv/convergefood/app
cd /srv/convergefood/app
sudo -u convergefood python3 -m venv .venv
sudo -u convergefood .venv/bin/python -m pip install -r requirements.lock.txt
sudo -u convergefood cp .env.exemple .env
sudo -u postgres createuser --pwprompt convergefood
sudo -u postgres createdb --owner convergefood convergefood
```

`requirements.lock.txt` donne les versions exactes qui ont été essayées, pilote PostgreSQL compris. Après une mise à jour des dépendances, `outils/figer_dependances.py` le réécrit.

### Réglages de production (`.env`)

```
DEBUG=0
DEMO_MODE=0
DEMO_QUICK_LOGIN=0
PUBLIC_MODE=0
PUBLIC_URL=https://suivi.exemple.org
SITE_URL=https://suivi.exemple.org
DATABASE_URL=postgres://convergefood:<mot de passe>@127.0.0.1:5432/convergefood
SECURE_HSTS_SECONDS=2592000
MODULES=tous
FIELD_SESSION_DAYS=30
KOBO_MODE=live
KOBO_API=<kobotoolbox ou ona>
KOBO_URL=<adresse du serveur Kobo, ou du MoDa du PAM>
KOBO_TOKEN=<jeton du compte de service>
KOBO_WEBHOOK_TOKEN=<long jeton aléatoire, créé par installer_formulaires_kobo --fichier .env>
EMAIL_HOST=<serveur SMTP>
EMAIL_PORT=587
EMAIL_HOST_USER=<compte d'envoi>
EMAIL_HOST_PASSWORD=<mot de passe du compte d'envoi>
EMAIL_USE_TLS=1
DEFAULT_FROM_EMAIL=Suivi ConvergeFood <adresse d'envoi>
```

- `SECRET_KEY` se crée seule au premier démarrage. Le fichier `.env` doit rester lisible par le seul compte `convergefood` : `chmod 600 .env`.
- `PUBLIC_URL` en `https://` suffit pour accepter cette adresse, faire confiance au relais HTTPS, n'envoyer les cookies qu'en HTTPS et renvoyer vers HTTPS toute requête arrivée en clair. Une autre adresse s'ajoute dans `ALLOWED_HOSTS`, séparée par des virgules.
- `DATABASE_URL` vide garde SQLite (`instance/db.sqlite3`), suffisant pour un essai sur un seul serveur. Dans l'adresse, un caractère spécial du mot de passe s'écrit encodé (`%40` pour `@`). Une adresse mal écrite arrête le démarrage avec un message clair.
- `SECURE_HSTS_SECONDS` oblige les navigateurs à n'utiliser que HTTPS pour ce site pendant ce nombre de secondes (ici 30 jours). À activer quand l'adresse est stable. L'étendre aux sous-domaines (`SECURE_HSTS_INCLUDE_SUBDOMAINS=1`) engage tout le domaine : c'est une décision de l'équipe informatique.
- `DEMO_MODE=0` retire le bandeau de démonstration, la date simulée, la connexion rapide et la réinitialisation. Les courriels partent alors par SMTP. Une ligne `DEMO_TODAY` restée dans `.env` ne compte plus : la date du jour est la vraie date à Douala.
- Le serveur de courriel sert au courriel du lundi et aux codes « mot de passe oublié ». Sans lui, les administrateurs donnent les codes depuis « Membres et accès » : la page de connexion reste utilisable.
- `MODULES=tous` met en service tous les modules installés. Pour en couper un, donner la liste de ceux à garder, par exemple `MODULES=registre,alertes,stocks,prix`. Un nom inconnu est signalé par `python manage.py check`.
- `FIELD_SESSION_DAYS=30` : durée de session, en jours, des comptes de terrain (coopérative, membre, agent). Les autres comptes se reconnectent après 8 heures.
- Les quatre formulaires Kobo sont fournis au format XLSForm : voir « Créer les quatre formulaires » ci-dessous.

### Relier Kobo ou MoDa

La plateforme parle deux dialectes. Le réglage `KOBO_API` choisit lequel.

| Réglage | KoboToolbox | MoDa du PAM (technologie Ona) |
|---|---|---|
| `KOBO_API` | `kobotoolbox` | `ona` |
| `KOBO_URL` | Adresse du serveur, par exemple `https://kf.kobotoolbox.org`. | Adresse du serveur MoDa. |
| `KOBO_ASSET_UID` et les trois autres | Facultatif : la plateforme retient l'identifiant des formulaires qu'elle dépose. À donner seulement pour un formulaire créé à la main (`aXy…`, visible dans son adresse). | Le numéro du formulaire, visible dans son adresse. |
| `KOBO_SUBMISSION_URL` | Vide sur `kobotoolbox.org`. Sur un autre serveur : l'adresse où il reçoit les soumissions, par exemple `https://kc.mon-serveur.org/submission`. | Vide : la plateforme utilise `<KOBO_URL>/api/v1/submissions`. |
| `KOBO_TOKEN` | Jeton d'un compte de service. | Jeton d'un compte de service. |

Le compte de service doit pouvoir lire les quatre formulaires, y ajouter des soumissions et changer leur statut de validation.

Ce que fait la liaison :

- **Lecture.** Page après page (`KOBO_PAGE_SIZE`, 1 000 soumissions par défaut). Une courte panne du serveur est reprise trois fois avant d'échouer.
- **Validation.** Le statut donné dans la plateforme est d'abord écrit dans Kobo. Un statut donné dans Kobo revient à la synchronisation suivante.
- **Saisies faites dans la plateforme.** Elles partent au format OpenRosa, celui des téléphones (KoboCollect). Kobo note le compte de service comme auteur ; la plateforme garde le nom de la personne et le rétablit au retour de la soumission.
- **Photos.** 10 Mo au plus, téléchargées seulement depuis le serveur réglé. Une photo qui n'a pas pu être lue est redemandée à la synchronisation suivante.
- **Réception en direct.** `installer_formulaires_kobo --fichier .env` ajoute dans Kobo, pour chaque formulaire déposé, un service REST vers `https://<adresse du site>/api/kobo/<formulaire>/`, avec la clé de réception du site (`KOBO_WEBHOOK_TOKEN`, créée si elle manque, jamais affichée). Kobo envoie alors chaque nouvelle soumission au site dès qu'elle arrive. Il faut une adresse publique en https (`PUBLIC_URL`).
- **Prudence.** Le jeton ne part que vers le serveur réglé. Une écriture ne suit jamais une redirection, et une saisie n'est jamais renvoyée d'office.

#### Créer les quatre formulaires

La plateforme écrit elle-même ses formulaires au format XLSForm, avec ses listes : coopératives, engagements, articles, marchés et messages. Sur le téléphone, la liste des engagements suit la coopérative choisie, et la photo est réduite avant l'envoi.

```bash
sudo -u convergefood .venv/bin/python manage.py export_xlsform
```

Les quatre fichiers arrivent dans `exports/`. Deux façons de les mettre en place :

- **KoboToolbox.** `python manage.py installer_formulaires_kobo --fichier .env` crée dans le compte du jeton les formulaires qui ont des réponses à proposer, les déploie et branche leur réception en direct. La plateforme retient leurs identifiants : rien à copier dans `.env`. Un formulaire dont une liste est encore vide attend, et la commande dit pourquoi : le suivi des engagements, tant qu'aucun plan n'a d'engagement. Il sera déposé plus tard avec le bouton « Mettre à jour les formulaires dans Kobo » (page « Liaison Kobo »). Si la commande a créé la clé de réception, rechargez le site. Elle peut être relancée : un formulaire déjà là n'est pas recréé.
- **MoDa, ou à la main dans Kobo.** Déposez chaque fichier (« Nouveau », « Importer un XLSForm »), déployez-le, puis copiez son identifiant dans `.env`.

Quand une liste change (nouvelle coopérative, nouveau plan, nouvel article), la page « Liaison Kobo » le signale. Avec KoboToolbox, le bouton « Mettre à jour les formulaires dans Kobo » remplace les formulaires concernés. Avec MoDa, relancez `export_xlsform` et remplacez le formulaire à la main. Les soumissions déjà reçues restent.

#### Tester, puis essayer

Avant la première synchronisation, testez la liaison :

```bash
sudo -u convergefood .venv/bin/python manage.py tester_kobo
```

La page « Liaison Kobo » propose le même test (bouton « Tester la connexion »). Il lit la description de chaque formulaire et ne modifie rien. Il dit ce qui ne va pas :

| Message | Ce qu'il faut faire |
|---|---|
| Jeton refusé (401) | Vérifier `KOBO_TOKEN`. |
| Accès refusé (403) | Donner au compte de service le droit de lire le formulaire. |
| Formulaire introuvable (404) | Vérifier l'identifiant du formulaire et `KOBO_URL`. |
| Réponse inattendue du serveur | Vérifier `KOBO_URL` et `KOBO_API` : l'adresse mène à une page web, pas à l'API. |
| Serveur injoignable | Vérifier l'adresse, le réseau et le pare-feu du serveur. |
| Des questions manquent ou sont dans un groupe | Reprendre les noms de questions attendus, hors de tout groupe. |
| Envoi des saisies : réglage absent, ou adresse sur un autre serveur | Corriger `KOBO_SUBMISSION_URL`. |

Le test ne vérifie pas le droit d'écrire. L'essai complet le fait, avant la mise en service, sur des formulaires encore vides :

```bash
sudo -u convergefood .venv/bin/python manage.py essayer_kobo
```

Pour chaque formulaire déposé, il envoie une soumission d'essai comme depuis un téléphone, la relit, vérifie que le site la reçoit quand la réception en direct est branchée (sans la garder), l'envoie une seconde fois (elle ne doit pas doubler), télécharge la photo, écrit un statut de validation, fait lire la soumission par la plateforme, puis la supprime. Rien n'est gardé dans la plateforme. Chaque étape est affichée, avec quoi corriger si elle échoue. Le compte du jeton doit donc aussi pouvoir supprimer une soumission ; sinon, l'essai donne le numéro à supprimer à la main. L'option `--garder` laisse les soumissions d'essai dans Kobo, l'option `--forcer` accepte un formulaire qui contient déjà des soumissions.

Ce qui est prouvé, et ce qui reste à confirmer :

- **Prouvé ici.** Les deux dialectes sont essayés par de vraies requêtes HTTP contre le serveur simulé livré avec l'application (`/kobo-mock/`) : lecture par pages, validation écrite puis relue, saisie envoyée puis relue, photo envoyée puis téléchargée, suppression, pannes expliquées. Les quatre fichiers XLSForm sont acceptés sans avertissement par pyxform, le convertisseur qu'utilisent Kobo et Ona. Les adresses et les formats de KoboToolbox suivent sa documentation et son schéma d'API publics.
- **Essayé le 20 décembre 2026 sur le serveur public `kf.kobotoolbox.org`**, avec un compte gratuit : les quatre formulaires créés et déployés, puis l'envoi, la relecture, la photo, la validation et la suppression d'une soumission d'essai (`essayer_kobo`). Pas encore essayé sur un serveur Kobo d'organisation ni sur MoDa. Sur un poste Windows, deux fichiers à double-cliquer le font sans rien taper d'autre que la clé : `ENREGISTRER_CLE_KOBO.bat`, puis `ESSAYER_KOBO.bat` (voir « Relier un vrai Kobo » dans [DEPLOIEMENT_GRATUIT.md](DEPLOIEMENT_GRATUIT.md)). Le dialecte Ona est écrit d'après l'API publique d'Ona.
- **À confirmer avec l'équipe MoDa, au premier essai réel :**
  - l'adresse de l'API de MoDa et le jeton d'un compte de service ;
  - le droit de ce compte d'ajouter des soumissions et de les valider ;
  - le format du statut de revue (`_review_status`) et l'adresse d'envoi des saisies, si ce n'est pas `<KOBO_URL>/api/v1/submissions`.
- **À confirmer sur un serveur KoboToolbox d'organisation :** l'adresse où il reçoit les soumissions (`…/submission`), et le fait qu'elle accepte le jeton.

### Première mise en service

```bash
cd /srv/convergefood/app
sudo -u convergefood .venv/bin/python manage.py migrate
sudo -u convergefood .venv/bin/python manage.py charger_referentiels
sudo -u convergefood .venv/bin/python manage.py collectstatic --noinput
sudo -u convergefood .venv/bin/python manage.py createsuperuser
sudo -u convergefood .venv/bin/python manage.py check --deploy
sudo -u convergefood .venv/bin/python manage.py verifier_production
```

`charger_referentiels` ajoute les listes dont les formulaires ont besoin dès le premier jour : marchés, articles de stock, produits des relevés de prix (fichiers `data/` de chaque module). Il ne change rien à ce qui existe. Si cette étape est oubliée, le super administrateur la voit dans « À faire » et la lance depuis la page « Modules ». Les messages de nutrition et les conseils par filière livrés avec le code sont des exemples : seul un site de démonstration les charge. En production, les agences proposent leurs textes et la coordination les valide.

`check --deploy` ne doit rien signaler avec les réglages ci-dessus. Deux remarques de Django sont volontairement écartées dans les réglages (HSTS sur les sous-domaines et liste des navigateurs), pour la raison donnée plus haut.

Ensuite, avec le compte super administrateur :

1. Page « Import » : charger les plans d'engagement avec le modèle Excel proposé sur la page. Les coopératives, les plans et les engagements sont créés.
2. Page « Comptes et accès », bouton « Créer un compte » : le sous-bureau, les agences, les agents des partenaires et l'administrateur de chaque coopérative. Chaque compte naît sans mot de passe : la page affiche un code de premier accès à donner à la personne, de vive voix ou par téléphone. Sur la page de connexion, elle choisit « Entrer un code » puis son mot de passe. Les membres d'une coopérative demandent leur accès sur la page « Demander un accès », et l'administrateur de leur coopérative répond.
3. Page « Liaison Kobo » : « Tester la connexion », puis « Synchroniser maintenant » pour lire Kobo une première fois.

### Service et relais HTTPS

Les deux fichiers sont prêts dans `deploy/` :

```bash
sudo cp deploy/convergefood.service /etc/systemd/system/
sudo mkdir -p /srv/convergefood/sauvegardes && sudo chown convergefood: /srv/convergefood/sauvegardes
sudo systemctl daemon-reload
sudo systemctl enable --now convergefood
sudo cp deploy/Caddyfile /etc/caddy/Caddyfile     # puis y écrire le nom du site à la place de {$SITE_ADDRESS}
sudo systemctl reload caddy
```

L'application n'écoute que sur 127.0.0.1 : seul Caddy est ouvert sur Internet (ports 80 et 443). C'est aussi ce qui permet de faire confiance au relais pour l'adresse du visiteur, dont dépend la limite des demandes d'accès. Le service ne peut écrire que dans `instance/`, `staticfiles/` et le dossier des sauvegardes.

### Avec Docker

`deploy/compose.yml` lance les trois services : l'application, PostgreSQL et Caddy. Dans un fichier `deploy/.env` : le nom du site (`SITE_ADDRESS`), le mot de passe de la base (`POSTGRES_PASSWORD`), une `SECRET_KEY` longue et gardée, et les réglages Kobo et courriel ci-dessus.

```bash
docker compose -f deploy/compose.yml up -d --build
docker compose -f deploy/compose.yml exec app python manage.py createsuperuser
```

Au démarrage, le conteneur met la base à jour, ajoute les listes de référence qui manquent et prépare les fichiers statiques. Docker relance l'application si son contrôle de santé échoue trois fois de suite.

### Surveillance

- `https://suivi.exemple.org/sante/` répond `{"etat": "ok", ...}` avec le code 200 quand l'application et sa base répondent, et le code 503 sinon. La réponse ne donne aucun détail ; la raison est dans le journal. Depuis le serveur : `python deploy/sante.py`.
- Journal de l'application : `instance/logs/app.log`, borné à 12 Mo (6 fichiers de 2 Mo). En production, les avertissements et les erreurs vont aussi sur la sortie du service : `journalctl -u convergefood` ou `docker compose logs app`.
- Les connexions ratées sont limitées à 5 essais par identifiant, puis 15 minutes d'attente. Ce compteur est dans la base : il vaut pour tous les processus et survit à un redémarrage.

### Tâches planifiées

Courriel du lundi à 7 h (heure de Douala), synchronisation Kobo tous les quarts d'heure et sauvegarde chaque nuit, avec `crontab -u convergefood -e`. La planification des tâches d'Ubuntu suit l'heure du serveur : régler d'abord le fuseau de Douala avec `sudo timedatectl set-timezone Africa/Douala`.

```
0 7 * * 1   cd /srv/convergefood/app && .venv/bin/python manage.py send_weekly_digest
*/15 * * * * cd /srv/convergefood/app && .venv/bin/python manage.py sync_kobo
30 1 * * *  cd /srv/convergefood/app && .venv/bin/python manage.py sauvegarder --dossier /srv/convergefood/sauvegardes
```

La réception en direct rend la synchronisation planifiée presque inutile : `installer_formulaires_kobo --fichier .env` l'a branchée dans Kobo (un service REST par formulaire, vers `https://suivi.exemple.org/api/kobo/<formulaire>/`, avec l'en-tête `Authorization: Token <KOBO_WEBHOOK_TOKEN>`). La synchronisation planifiée rattrape ce qui aurait manqué.

Sur un serveur Windows, le Planificateur de tâches fait la même chose :

```powershell
schtasks /Create /SC WEEKLY /D MON /ST 07:00 /TN "ConvergeFood courriel du lundi" /TR "C:\convergefood\.venv\Scripts\python.exe C:\convergefood\manage.py send_weekly_digest"
```

### Sauvegardes

```bash
.venv/bin/python manage.py sauvegarder --dossier /srv/convergefood/sauvegardes
```

La commande écrit une archive datée, `convergefood-sauvegarde-AAAAMMJJ-HHMMSS.zip`, sans arrêter l'application. L'archive contient la base (copie faite par SQLite, ou `pg_dump` pour PostgreSQL), les fichiers envoyés (`media/`) et une notice. Elle est relue avant d'être gardée : une sauvegarde interrompue ne laisse aucune archive. Les 14 archives les plus récentes sont gardées (`--garder 30` pour en garder 30, `--sans-medias` pour la base seule).

- Avec PostgreSQL, `pg_dump` doit être installé sur le serveur, dans la même version majeure que la base (paquet `postgresql-client`).
- Le fichier `.env` n'est pas dans l'archive : gardez-le à part, dans un coffre de mots de passe.
- Une sauvegarde gardée sur le même disque ne protège pas d'une panne du serveur : l'équipe informatique copie le dossier des sauvegardes ailleurs chaque nuit.
- Sans ligne de commande : le super administrateur ouvre son menu, « Sauvegarde », puis « Télécharger une sauvegarde ». L'archive est faite à la demande, envoyée, puis effacée du serveur. Elle part sans les sessions ouvertes : après une restauration, chacun se reconnecte. Chaque téléchargement est écrit dans le journal des accès.

Pour restaurer : arrêter l'application, puis remettre la base (`pg_restore --clean --if-exists --no-owner -d convergefood base.dump`, ou copier `base.sqlite3` à la place de `instance/db.sqlite3`) et le dossier `media/` à la place de `instance/media/`, et redémarrer. Faites cet essai une fois avant l'ouverture.

Kobo reste la base de référence : si la base locale est perdue, `python manage.py sync_kobo --reconstruire` refait les visites, les mouvements de stock, les relevés de prix et les séances à partir des soumissions.

### Mettre à jour l'application

```bash
cd /srv/convergefood/app
sudo -u convergefood .venv/bin/python manage.py sauvegarder --dossier /srv/convergefood/sauvegardes
sudo -u convergefood git pull
sudo -u convergefood .venv/bin/python -m pip install -r requirements.lock.txt
sudo -u convergefood .venv/bin/python manage.py migrate
sudo -u convergefood .venv/bin/python manage.py charger_referentiels
sudo -u convergefood .venv/bin/python manage.py collectstatic --noinput
sudo systemctl restart convergefood
```

Les téléphones qui ont installé l'application prennent la nouvelle version d'eux-mêmes, sans rien demander à personne : dès que le réseau revient, quand l'application revient à l'écran, et au plus tard à la page suivante. La page affichée n'est pas rechargée. Les pages gardées pour le hors-ligne restent consultables, et les fichiers de la version précédente restent sur le téléphone le temps que ces pages soient rafraîchies. Tant que rien ne change, le téléphone ne retélécharge rien : le serveur répond « inchangé » (code 304).

Pendant les quelques secondes du redémarrage du service, un téléphone montre les pages gardées et garde les envois de formulaires : ils partent dès que le serveur répond. Les utilisateurs ne voient pas la mise à jour.

### Avant d'ouvrir aux utilisateurs

`python manage.py verifier_production` contrôle d'un coup la plupart de ces points : une ligne OK, À FAIRE (bloquant) ou ATTENTION par point, et un code de sortie 1 tant qu'un point bloquant reste à faire. Avec `--sauvegardes <dossier>`, il vérifie aussi qu'une sauvegarde de moins de 26 heures existe.

- `DEBUG=0` et `DEMO_MODE=0`.
- `python manage.py check --deploy` ne signale rien.
- Aucun compte de démonstration : une base neuve n'en contient pas.
- Le site répond en HTTPS, Caddy est le seul service ouvert sur Internet, et `/sante/` répond 200.
- Une sauvegarde a été faite, puis restaurée sur une base d'essai.
- Kobo : `python manage.py tester_kobo` ne signale rien, une visite d'essai remonte dans l'application, et une validation d'essai apparaît dans Kobo.

### Pour plus d'utilisateurs

Un serveur de cette taille, avec PostgreSQL, sert tout le programme. Pour aller plus loin, on augmente d'abord les fils du serveur (`--threads`), puis on lance plusieurs processus derrière Caddy : rien dans l'application ne dépend d'un processus unique, les limites d'essais et les sessions étant dans la base.
