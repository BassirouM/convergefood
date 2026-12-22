# Architecture de ConvergeFood : dossier pour l'équipe informatique

> Version 1.0.0, démonstration. Données et comptes fictifs.

## En bref

![Schéma d'architecture de ConvergeFood](architecture.png)

Le schéma et le dossier Word pour la direction (`docs/ARCHITECTURE.docx`) se refont avec `outils/documenter_architecture.py`.

- **Une application web Django** (Python). Une seule base de données : SQLite en démonstration, PostgreSQL en production (réglage `DATABASE_URL`). Le serveur waitress sert les pages, WhiteNoise sert les fichiers statiques.
- **Kobo au centre.** Le serveur Kobo du programme (KoboToolbox, ou MoDa du PAM) reste la base de référence. La plateforme lit les soumissions et ne garde que les champs utiles. Les validations du sous-bureau repartent dans Kobo, et les saisies faites dans la plateforme partent d'abord dans Kobo.
- **Une seule installation pour tous les profils** : la coordination du programme (super administrateur), les sous-bureaux, les agences et les institutions (FAO, MINADER, ONUDI, PAM, UNCDF, UNEP), avec ou sans compte administrateur, les partenaires et les coopératives (administrateur et membres). Chacun ne voit que son périmètre.
- **Installable sur téléphone** (application web progressive). Les pages déjà ouvertes restent consultables sans réseau.
- **Modulaire.** Les plans d'engagement sont un module parmi d'autres : stocks, prix, nutrition et SBCC (avec les photos, sons et vidéos proposés par les agences), registre des coopératives, alertes, convergence des agences.
- **La coordination du programme valide tout** : fiches des coopératives, déclarations d'avancement, visites reçues de Kobo et contenus proposés par les agences.
- **Code ouvert** sous licence MIT, téléchargeable depuis la page « À propos et code source ».

## Technologies

| Rôle | Choix | Pourquoi |
|---|---|---|
| Langage et cadre | Python 3.12 ou plus récent, Django 6 (essayé avec Python 3.14 et Django 6.1) | Cadre très répandu, sûr par défaut, avec une administration intégrée. |
| Base de données | SQLite (`instance/db.sqlite3`) ou PostgreSQL | Rien à installer pour la démonstration. En production, `DATABASE_URL` désigne PostgreSQL : toute la suite de tests y passe (PostgreSQL 16). |
| Serveur d'application | waitress | Marche sous Windows et sous Linux, sans compilation. |
| Fichiers statiques | WhiteNoise | Pas de serveur séparé à configurer. |
| Graphiques | SVG produits par Python | Aucune bibliothèque JavaScript. Les graphiques s'impriment et restent lisibles hors ligne. |
| Exports et documents | openpyxl (Excel), python-docx (Word) | Formats ouverts dans les bureaux. |
| Images et QR code | Pillow, qrcode | Contrôle des images envoyées. QR code du lien à partager. |
| JavaScript | Un seul petit fichier, `static/js/app.js`, sans cadre | Les filtres et les formulaires marchent aussi sans JavaScript. |
| Langues | Catalogues de Django (`locale/`), écrits par `outils/traductions.py` | Français par défaut, anglais au choix. Les outils gettext, absents de Windows, ne sont pas nécessaires. |

Dépendances : `requirements.txt` (neuf paquets, tous sur PyPI).

## Organisation du code

| Dossier | Contenu |
|---|---|
| `convergefood/` | Réglages (lus dans `.env`) et adresses des pages. |
| `core/` | Comptes, profils et droits (`permissions.py`), socle des modules (`modules.py`), filtres, exports Excel, application installable, démonstration, page « Partager », archive du code source. |
| `plans/` | Plans d'engagement, engagements, visites, tableau de bord, import des plans depuis Excel. |
| `kobo/` | Lien avec Kobo : lecture, réception en direct, écriture, journal des échanges et Kobo simulé. |
| `registry/` | Registre des coopératives : fiche, mises à jour confirmées par la coordination, documents ; profil de maturité (situation de référence et suivi) et diagnostic, importés du document Word des fiches du diagnostic (`fiches.py`, `maturity.py`). |
| `resources/` | Ressources du projet : document de projet, évaluations, fiches d'information, rapports, articles ; proposées par une agence, publiées par la coordination. |
| `stock/` | Stocks des magasins : mouvements, soldes, fiche de stock imprimable. |
| `prices/` | Prix des marchés : relevés, variations, courbes sur 12 semaines. |
| `sbcc/` | Nutrition et SBCC : séances, messages illustrés, conseils par filière ; photos, sons et vidéos proposés par les agences et publiés après validation de la coordination. |
| `convergence/` | Vue de direction : ce que chaque coopérative reçoit, module par module (point d'extension `coverage`), priorités et note de situation en Word. |
| `alerts/` | Alertes calculées : retards, échéances proches, visites manquantes, stocks bas, fortes variations de prix. |
| `digest/` | Courriel du lundi. |
| `templates/`, `static/` | Pages, styles, icônes, police, photos des messages. |
| `outils/` | Captures d'écran, documents de démonstration, guides d'utilisation et de formation, fichiers du logo, mise en ligne temporaire. |
| `demo/` | Données fictives et chiffres attendus de la démonstration. |

## Le socle des modules

Chaque module se déclare lui-même, dans le fichier `module.py` de son application : son nom, ce qu'il fait, son public, ses pages, ses entrées de menu et ses onglets, ses formulaires Kobo, ses types d'alerte, ses dossiers de fichiers et ses points d'extension. La plateforme lit ces fichiers au démarrage (`core/modules.py`) : aucun autre fichier n'est à modifier pour brancher un module. Les points d'extension sont les alertes, les contrôles et la réinitialisation de la démonstration, et les résumés des pages d'accueil.

| Modules actifs | Modules prévus |
|---|---|
| Plans d'engagement, Alertes, Stocks des magasins, Prix des marchés, Nutrition et SBCC, Registre des coopératives, Convergence, Ressources du projet | Ventes groupées et contrats d'achat, Intrants et équipements, Formations, Finances de la coopérative, Récoltes et pertes après récolte, Carte des coopératives et des magasins |

- La page « Modules » montre le catalogue à tous les profils.
- Le réglage `MODULES` du fichier `.env` choisit les modules actifs : `tous` par défaut, ou la liste de ceux à garder. Un module coupé disparaît des menus, des onglets, des pages, des alertes, des fichiers servis et de la réception Kobo.
- `python manage.py nouveau_module formations` crée un module prêt à brancher (page, entrée de menu, tests). `python manage.py check` vérifie que chaque fonction qu'un module nomme existe ; deux modules qui prennent la même clé, la même entrée de menu ou le même formulaire Kobo arrêtent le démarrage avec une phrase claire. Le guide pas à pas est dans `docs/MODULES.md`.

## Kobo au centre

### Les formulaires

| Clé | Formulaire Kobo | Module | Réglage de l'identifiant |
|---|---|---|---|
| `suivi` | `suivi_engagement` | Plans d'engagement | `KOBO_ASSET_UID` |
| `stock` | `mouvement_stock` | Stocks des magasins | `KOBO_ASSET_UID_STOCK` |
| `prix` | `releve_prix` | Prix des marchés | `KOBO_ASSET_UID_PRIX` |
| `sbcc` | `seance_sbcc` | Nutrition et SBCC | `KOBO_ASSET_UID_SBCC` |

### Les quatre circuits

1. **Lecture (synchronisation).** Le bouton « Synchroniser maintenant » ou la commande `python manage.py sync_kobo` lit les soumissions page par page, par l'API v2 de KoboToolbox ou l'API v1 d'Ona (MoDa).
   - Chaque soumission est repérée par son `_id` Kobo : elle est créée, mise à jour si elle a été corrigée dans Kobo, ou laissée telle quelle.
   - Rien n'est supprimé localement.
   - Une soumission illisible est listée avec la correction à faire, sans bloquer les autres.
   - La plateforme ne garde que les champs utiles.
   - `sync_kobo --reconstruire` refait toute la copie locale à partir de Kobo.
2. **Réception en direct.** Kobo prévient la plateforme à chaque soumission (service REST de Kobo) : `POST /api/kobo/<clé>/`, avec l'en-tête `Authorization: Token <KOBO_WEBHOOK_TOKEN>`. `installer_formulaires_kobo --fichier .env` branche ce service dans Kobo pour chaque formulaire qu'il dépose. Une soumission de l'essai de liaison est reconnue et n'est pas gardée.
3. **Validation.** Le sous-bureau valide, met en attente ou refuse une visite. Le statut est d'abord écrit dans Kobo (`validation_status`, ou une revue dans MoDa), donc Kobo garde la décision. Si Kobo refuse, rien ne change ici et la page dit pourquoi.
4. **Saisies faites dans la plateforme.** Un mouvement de stock, un relevé de prix ou une séance SBCC part d'abord dans Kobo comme une soumission ordinaire, au format OpenRosa des téléphones. La copie locale suit par le même traitement que la synchronisation : un seul circuit, pas de doublon. Kobo note le compte de service comme auteur ; la plateforme garde le nom de la personne (table `SentEntry`) et le rétablit au retour.

Chaque échange (lecture, réception, écriture, test de connexion) est inscrit dans un journal, visible sur la page « Synchronisation ». Un échec y est écrit avec sa raison et la correction à faire.

### Réponses de la réception en direct

| Code | Signification |
|---|---|
| 201 | Soumission créée. |
| 200 | Soumission déjà connue, mise à jour ou inchangée. |
| 400 | Contenu illisible. |
| 401 | Jeton faux ou absent. |
| 404 | Formulaire inconnu, ou module coupé. |
| 503 | Aucun jeton configuré : la réception est fermée. |

### Du Kobo simulé au vrai Kobo

En démonstration (`KOBO_MODE=mock`), un Kobo simulé répond aux mêmes adresses que le vrai serveur, sous `/kobo-mock/`, dans les deux dialectes. Le vrai Kobo et le Kobo simulé ont la même interface dans le code. Pour passer au vrai serveur, seuls les réglages du fichier `.env` changent :

```
KOBO_MODE=live
KOBO_API=kobotoolbox
KOBO_URL=https://kf.kobotoolbox.org
KOBO_TOKEN=<jeton d'un compte de service>
KOBO_WEBHOOK_TOKEN=<clé de réception, créée par installer_formulaires_kobo --fichier .env>
```

Avec KoboToolbox, la plateforme retient l'identifiant des formulaires qu'elle dépose (table `DeployedForm`) : les réglages `KOBO_ASSET_UID…` ne servent que pour un formulaire créé à la main.

Pour MoDa : `KOBO_API=ona`, l'adresse de MoDa dans `KOBO_URL`, et le numéro de chaque formulaire à la place de son identifiant. Le détail des réglages, le test de connexion et ce qui reste à confirmer sur un vrai serveur sont dans `docs/DEPLOIEMENT.md` (« Relier Kobo ou MoDa »).

| Fichier | Rôle |
|---|---|
| `kobo/registry.py` | Les formulaires que déclarent les modules : clé, questions attendues, traitement d'une soumission. |
| `kobo/sources.py` | Le Kobo réglé : simulé ou réel. La connexion au vrai serveur est gardée le temps d'une page, puis fermée. |
| `kobo/http.py` | Le vrai serveur par HTTP : les deux dialectes, les reprises, les photos, l'envoi d'une saisie, les messages d'erreur. |
| `kobo/sync.py` | La synchronisation et le traitement d'une soumission reçue. |
| `kobo/entries.py`, `kobo/validation.py` | Les écritures : saisie envoyée, statut de validation. |
| `kobo/check.py` | Le test de connexion (`python manage.py tester_kobo`). |
| `kobo/xlsform.py` | Les formulaires au format XLSForm (`export_xlsform`). Chaque module décrit le sien. |
| `kobo/provisioning.py` | Création et déploiement des formulaires dans un compte KoboToolbox (`installer_formulaires_kobo`). |
| `kobo/trial.py` | L'essai de bout en bout sur le serveur réglé (`essayer_kobo`). |
| `kobo/mock_api.py` | Le serveur simulé de la démonstration et des tests. |

## Profils et droits

| Profil | Ce qu'il voit | Ce qu'il fait |
|---|---|---|
| Super administrateur (coordination du programme) | Tout | Tout, dont la création, la désactivation et la réactivation des comptes (« Comptes et accès »), la nomination de l'administrateur de chaque coopérative, un code à usage unique pour tout compte, la validation des fiches, des déclarations et des contenus, et l'administration Django. |
| Suivi (sous-bureau) | Tout | Importer les plans, synchroniser Kobo, valider les visites, confirmer les fiches et les déclarations, valider les contenus des agences, saisir stocks, prix et séances, partager le lien. |
| Administrateur d'agence (FAO, MINADER, ONUDI, PAM, UNCDF, UNEP) | Comme une agence | Proposer des messages, des conseils, des photos, des sons et des vidéos : ils sont publiés après validation de la coordination. |
| Agence ou institution (UNEP, ONUDI, UNCDF, FAO, MINADER, bailleurs) | Tableaux de bord, plans, alertes, stocks, prix, SBCC | Filtrer, télécharger en Excel, recevoir le courriel du lundi. Aucune modification. |
| Agent du partenaire | Tout, en lecture | Consulter. Les visites se saisissent dans KoboCollect, puis la coordination les valide. |
| Administrateur de la coopérative | Sa coopérative | Seul à mettre à jour la fiche, les documents et le plan d'engagement (déclarations d'avancement) ; saisir les stocks ; ajouter des membres, leur donner l'accès et leur donner un code (premier accès, mot de passe oublié). Un seul par coopérative. |
| Membre de la coopérative | Sa coopérative, en lecture seule | Consulter. L'accès est donné, ou le compte ajouté, par l'administrateur de la coopérative ou par le super administrateur. |

- Toutes les règles sont dans un seul fichier, `core/permissions.py`. Chaque page déclare la règle qui l'ouvre.
- Le périmètre (les coopératives qu'un compte voit ou gère) est calculé au même endroit, pour les pages, les exports, les alertes et les photos.
- Un compte de coopérative (administrateur ou membre) ne voit que sa coopérative, partout : tableau de bord, accueil, listes, exports, alertes, photos. Un test ouvre toutes les pages avec ces comptes et y cherche les autres coopératives (`core/tests/test_coop_isolation.py`).
- Un compte en attente d'accès ne voit que la page d'attente, la déconnexion et le changement de mot de passe.
- Mot de passe oublié ou premier accès : « Entrer un code » sur la page de connexion. Le code vient de l'administrateur de la coopérative (pour ses membres), du super administrateur (pour tout compte) ou d'un courriel (compte qui a une adresse). Personne n'a besoin de l'équipe informatique.
- Nouveaux comptes : l'administrateur d'une coopérative ajoute ses membres ; le super administrateur crée tout compte, sauf super administrateur (`core/forms_accounts.py`, `access.create_account`). Le compte naît sans mot de passe : la personne le choisit avec le code de premier accès montré une seule fois. Un compte désactivé ne se connecte plus, session ouverte comprise ; rien n'est effacé et il peut être réactivé.

## Sécurité

- **Mots de passe** : chiffrés par Django, quatre règles de solidité. Après 5 essais ratés, un identifiant attend 15 minutes. Le compteur est dans la base : il vaut pour tous les processus et survit à un redémarrage. Ce qui a été tapé n'est gardé que sous forme d'empreinte.
- **Sessions** : 8 heures, cookie inaccessible au JavaScript, protection contre la falsification de requêtes sur tous les formulaires, pages interdites dans un cadre (`X-Frame-Options: DENY`).
- **HTTPS** : quand `PUBLIC_URL` commence par `https://`, l'application accepte cette adresse, fait confiance au relais HTTPS (en-tête `X-Forwarded-Proto`) et n'envoie ses cookies qu'en HTTPS. Une requête arrivée en clair est renvoyée vers HTTPS. L'en-tête HSTS se règle par `SECURE_HSTS_SECONDS`.
- **Navigateur** : une règle CSP n'autorise que ce que l'application sert elle-même. Aucun script n'est écrit dans une page, aucun site extérieur n'est appelé : un script injecté ne s'exécute pas. Un test le vérifie dans tous les gabarits. La position, le micro et la caméra en direct sont coupés (`Permissions-Policy`).
- **Lien public temporaire** (`PUBLIC_MODE`) : le mode débogage est forcé à l'arrêt et seule l'adresse du tunnel est acceptée. Le compte `admin` ne s'ouvre que sur l'ordinateur de démonstration, reconnu par son adresse locale et l'absence d'en-têtes de relais.
- **Fichiers envoyés** : type et taille contrôlés (images de 5 Mo au plus, Excel et CSV de 2 Mo au plus).
- **Fichiers servis** : photos de preuve, documents des coopératives et images des messages passent par un contrôle des droits du lecteur. Aucun dossier de fichiers n'est public.
- **Demandes d'accès** : 5 au plus par adresse et par heure. Derrière le relais HTTPS, l'adresse est celle que le relais a vue.
- **Codes à usage unique** : six chiffres tirés au hasard ; la base n'en garde qu'une empreinte liée à la clé secrète. Un seul code vivant par compte, qui ne sert qu'une fois : 7 jours quand un administrateur le donne (page jamais gardée par le navigateur), 1 heure par courriel. Cinq essais ratés l'annulent ; un appareil qui tape 20 codes faux attend une heure ; un compte reçoit au plus 3 courriels de code par heure. La page « Recevoir un code par courriel » répond la même chose que le compte existe ou non. Par le lien public, un compte d'administration ne s'ouvre pas avec un code.
- **Journal des accès** (`core/audit.py`) : une ligne par événement, jamais modifiée (accès demandé, donné, refusé ou retiré ; administrateur nommé ; compte créé, désactivé ou réactivé ; code donné, envoyé ou utilisé ; mot de passe changé). Les identifiants y sont recopiés, aucun code n'y est écrit. Le super administrateur lit tout, l'administrateur d'une coopérative ce qui concerne la sienne ; l'administration Django le montre en lecture seule.
- **Durée de session selon le profil** : un mois sur le terrain (coopérative, membre, agent), pour ne pas retaper le mot de passe à chaque passage de réseau ; 8 heures au bureau. Un compte désactivé perd aussitôt sa session.
- **Déclaration d'avancement** (`plans/declarations.py`) : l'administrateur de la coopérative déclare où en est un engagement (état, valeur, photo, mot) ; la coordination confirme ou renvoie avec une remarque. Confirmée, la déclaration part dans Kobo par `kobo.entries.send_entry` sous un numéro unique fixé d'avance, puis revient dans le plan comme une visite. Kobo reste la source des chiffres du plan.
- **Envoi unique** (`core/once.py`) : chaque formulaire qui enregistre porte un numéro d'envoi tiré à l'affichage ; un envoi reçu deux fois (double appui, renvoi après une coupure du réseau) n'est enregistré qu'une fois. Le navigateur bloque le second appui et réduit les photos avant l'envoi (`static/js/app.js`).
- **Boîte d'envoi hors ligne** (`static/js/sw.js`) : un envoi qui ne passe pas faute de réseau est gardé sur le téléphone, puis part à la prochaine ouverture d'une page avec du réseau, sous le même compte seulement ; le numéro d'envoi évite tout doublon.
- **Mises à jour silencieuses** (`static/js/sw.js`, `static/js/app.js`) : la nouvelle version s'installe seule, sans bandeau ni rechargement, dès que le réseau revient ou que l'application revient à l'écran (au plus toutes les 30 minutes). Le cache des pages gardées ne dépend pas de la version : une mise à jour ne l'efface pas. Les fichiers de la version précédente restent (deux versions au plus). `/sw.js` porte une empreinte (ETag) : réponse 304 quand rien n'a changé. Testé dans un vrai navigateur (`core/tests/test_update_browser.py`).
- **À faire** (`core.modules.todo_items`) : en tête de l'accueil, ce que la plateforme et chaque module attendent du compte (point d'extension `todo`) : demandes d'accès, déclarations et fiches à vérifier, visites reçues de Kobo à valider. Sur l'accueil de la coopérative, « Saisir » réunit ses formulaires (point d'extension `coop_actions`) ; la barre du bas du téléphone garde cinq onglets, dont « Plus ».
- **Menu regroupé** (`core/navigation.py`) : Suivre, Activités, Vérifier, Kobo ; chaque module range ses entrées dans un groupe. Des mots simples : « Coopératives », « Nutrition », « Visites à valider », « Liaison Kobo ».
- **Exports sûrs** (`core/exports.py`) : un texte saisi reste du texte dans Excel, jamais une formule.
- **Formulaires pour le téléphone** : clavier numérique pour les nombres, identifiant laissé tel qu'il est tapé, case « Afficher le mot de passe ».
- **Exploitation** : contrôle de santé sans détail (`/sante/`), journal borné, sauvegarde relue avant d'être gardée (`python manage.py sauvegarder`), versions des dépendances figées (`requirements.lock.txt`).
- **Secrets** : uniquement dans `.env`, ignoré par git. La clé secrète est créée au premier démarrage.
- **Archive du code** : seulement les fichiers suivis par git, sans `.env`, médias ni fichiers qui ressemblent à des secrets.
- **Liaison Kobo** : le jeton ne part que vers le serveur réglé, une écriture ne suit jamais une redirection, et les photos ne viennent que de ce serveur (10 Mo au plus). La réception en direct est fermée sans jeton et refusée avec un jeton faux.
- **Journaux** : `instance/logs/`.

## Confidentialité

- Kobo reste la base de référence. La plateforme n'en garde que les champs utiles, et le super administrateur peut refaire ou effacer la copie locale à tout moment.
- Chaque profil ne voit que son périmètre. Les agences et les membres des coopératives sont en lecture seule.
- L'application ne fait aucune requête Internet en dehors de Kobo et, une fois configuré, du serveur de courriel. Police, icônes, photos et graphiques sont servis par l'application elle-même.
- Les données de démonstration sont fictives et ne contiennent aucun nom de personne : seulement des rôles (Présidence, Trésorerie, Agent du partenaire B).
- Les photos des messages de sensibilisation sont des illustrations sous licence libre, créditées (`docs/CREDITS_PHOTOS.md`). Avant un usage réel, l'équipe nutrition les remplace par des images validées, prises avec le consentement des personnes.

## Interfaces pour d'autres systèmes

| Adresse | Usage |
|---|---|
| `POST /api/kobo/<clé>/` | Réception en direct des soumissions Kobo (jeton obligatoire). |
| Boutons « Télécharger (Excel) » | Exports du tableau de bord, des plans, des stocks, des prix et des séances, filtrés selon le profil connecté. |
| `/manifest.webmanifest`, `/sw.js` | Installation sur téléphone et consultation hors ligne. |
| `/kobo-mock/…` | Kobo simulé, en démonstration seulement. |

Cette version n'a pas d'interface de programmation publique en lecture : les agences passent par le tableau de bord et les exports Excel. Une telle interface s'ajouterait comme un module, avec les mêmes règles de périmètre.

## Tests et contrôles

- `python manage.py test` : 1 105 tests automatiques (droits de 8 profils page par page, calculs, import, synchronisation, réception Kobo, stocks, prix, contenus, convergence, réglages de sécurité, documents).
- `python manage.py verifier_demo` : compare chaque chiffre de la démonstration à `demo/attendus_demo.json`, y compris le scénario du jury, joué puis annulé.
- `outils/verifier_mise_en_page.py` : ouvre 65 pages à 8 largeurs, de 320 à 1 440 points, et signale ce qui déborde.
- `outils/captures.py` : capture les pages principales sur ordinateur et sur téléphone. Il signale une page qui ne répond pas, qui déborde, qui écrit une erreur ou dont un texte manque de contraste (norme WCAG AA, menus ouverts).

## Charte

- **Couleurs** : le bleu des Nations unies (`--un` #009EDB) pour les repères, un bleu plus soutenu (`--un-strong` #006BA6) pour les en-têtes et les boutons, un bleu profond (`--un-deep` #0B4A6E) pour le survol et les titres, un bleu très clair (`--un-tint` #E2F2FB) pour les fonds d'information.
- **Site de test en orange** : la feuille de style redéfinit ces variables sous `body.is-test` (orange #E07000 pour les repères, #AD5200 pour les boutons et les liens, #733A00 pour les titres et les chiffres), avec les icônes `-test.png` et le nom « Test ConvergeFood » pour l'application installée. Chaque teinte du bleu passe par une variable ; un test refuse un bleu écrit en dur. Le site de production garde le bleu.
- **Couleurs d'état**, toujours accompagnées d'un mot et d'un glyphe : feuille #2E7D5B (réalisé), paddy #C8902A (en cours), latérite #B5532D (en retard, à réserver à ce qui demande une action), gris #5F6B66 (texte secondaire).
- **Police** : Atkinson Hyperlegible, servie par l'application. Elle reste lisible sur les téléphones d'entrée de gamme et en plein soleil.
- **Icônes** : Lucide (`static/icons/`), insérées dans les pages. Jamais d'emoji.
- **Logo** : cinq cercles blancs qui se croisent autour d'un point, sur un carré bleu #007DBC (orange #D0600A sur le site de test) : les partenaires qui convergent vers la coopérative. Un seul dessin (`core/brand.py`) pour l'en-tête, les pages de connexion, la fiche de stock imprimable et les icônes du téléphone (`python manage.py make_pwa_icons`) ; les fichiers à mettre dans les documents sont dans `docs/logo/`.
- **Motif** : la parcelle. Une case par engagement, comme des parcelles côte à côte : pleine et cochée quand c'est réalisé, remplie selon l'avancement, triangle en cas de retard, pointillée si rien n'a commencé.
- **Textes** : français simple, phrases courtes, typographie française (« 1 500 », « 6,5 t », espace insécable avant « : ; ? ! % »). Des rôles plutôt que des noms.
- **Accessibilité** : contraste AA au moins, zones tactiles de 44 px, focus visible au clavier, textes de remplacement pour les images.
- **Référence** : les maquettes du dossier `design/`.

## Langues

- **Français et anglais**, sur les deux sites. Le français est la langue par défaut. Le choix se fait par le bouton « Français / English » : page de connexion, pages de code et de demande d'accès, menu du compte.
- **Où le choix est gardé** : dans le navigateur (témoin `django_language`) et, une fois connecté, dans le compte (`UserProfile.language`), qui l'emporte. Le réglage de langue du téléphone est ignoré (`core/language.py`, `LanguageMiddleware`).
- **Courriels** : le courriel du lundi et le courriel du code partent dans la langue du compte, quelle que soit la page d'où vient la demande.
- **Formats** : `core/templatetags/fr.py` écrit nombres, pourcentages, dates et heures selon la langue (« 1 500 », « 6,5 », « 42 % », « 19 avril 2027 », « 8 h 12 » ; en anglais « 1,500 », « 6.5 », « 42% », « 19 April 2027 », « 8:12 »). Les balises `dp`, `pc` et `pv` placent l'espace insécable devant « : », « % » et « ; » en français seulement.
- **Ce qui reste en français** : les données saisies (noms, commentaires, fiches, messages des agences), les formulaires Kobo et leurs réponses, les documents Word, les colonnes des fichiers à importer et leurs messages de contrôle, le journal, les messages techniques de Kobo et de la console, les motifs de stock, les noms de ville et les noms des fichiers téléchargés.
- **Catalogue** : `python outils/traductions.py` relit gabarits et code, puis écrit `locale/en/LC_MESSAGES/django.po` et le fichier compilé que lit le site. Le test `core/tests/test_translation_catalog.py` échoue s'il manque une traduction ou si le fichier compilé est en retard. 1 998 textes traduits le 22 décembre 2026.

## Limites connues

- **Base de données** : SQLite convient à la démonstration et à un essai sur un seul serveur. La production utilise PostgreSQL : essayé ici sur PostgreSQL 16 embarqué, pas encore sur le serveur d'une organisation.
- **Fichiers de déploiement** (`deploy/` : Docker, Caddy, service Linux) : écrits, mais pas exécutés sur l'ordinateur de démonstration. L'équipe informatique les valide sur son serveur.
- **Vrai Kobo ou MoDa** : la liaison parle les deux dialectes (KoboToolbox et Ona). Le site de production est relié au KoboToolbox du programme depuis le 21 décembre 2026, avec un essai de bout en bout réussi. MoDa (Ona) n'a été essayé qu'avec le serveur simulé livré avec l'application ; ce qui reste à confirmer est listé dans `docs/DEPLOIEMENT.md` (« Relier Kobo ou MoDa »).
- **Courriels** : en démonstration, ils sont écrits dans `instance/courriels/`. Les réglages SMTP sont prêts (`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`).
- **Courriel du lundi** : il faut une tâche planifiée qui lance `send_weekly_digest` chaque lundi à 7 h (voir `docs/DEPLOIEMENT.md`).
