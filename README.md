# ConvergeFood

**Agir ensemble, nourrir durablement.**

ConvergeFood est une application web libre pour suivre des coopératives agricoles et leurs plans d'engagement. Elle a été conçue pour le programme ConvergeFood, mis en œuvre dans l'Extrême-Nord, l'Adamaoua et l'Est du Cameroun par le gouvernement et cinq agences des Nations Unies (FAO, ONUDI, PAM, UNCDF, UNEP), avec le financement du Joint SDG Fund. Elle sert aussi bien sur un ordinateur de bureau que sur un téléphone d'entrée de gamme, en 3G ou sans réseau.

Version 1.0.0. Les données et les comptes fournis sont fictifs.

![Tableau de bord sur ordinateur](docs/captures/tableau-de-bord-ordinateur.png)

<p>
  <img src="docs/captures/coop-accueil-telephone.png" alt="Accueil d'une coopérative sur téléphone" width="230">
  <img src="docs/captures/coop-mon-plan-telephone.png" alt="Plan d'engagement d'une coopérative sur téléphone" width="230">
  <img src="docs/captures/tableau-de-bord-telephone.png" alt="Tableau de bord sur téléphone" width="230">
</p>

## Ce que fait l'application

- **Un tableau de bord pour tous les partenaires.** MINADER, FAO, ONUDI, PAM, UNCDF, UNEP et bailleurs voient l'avancement global, ce qu'il faut surveiller, et une case par engagement pour chaque coopérative. Filtres par région, filière, partenaire et coopérative ; téléchargement en Excel ; courriel chaque lundi.
- **Un espace sur téléphone pour chaque coopérative.** Il s'installe comme une application et reste consultable hors ligne. La personne désignée par la coopérative déclare l'avancement de ses engagements, avec une photo, ses stocks, ses documents et sa fiche. Une saisie faite sans réseau part seule au retour du réseau, une seule fois.
- **Kobo ou MoDa au centre.** La plateforme lit le serveur KoboToolbox ou le MoDa du PAM, y renvoie les validations, et y envoie ce qui est saisi chez elle. Les quatre formulaires sont fournis au format XLSForm.
- **Des contenus pour les producteurs.** Messages de sensibilisation et conseils agricoles par filière, avec photos, sons et vidéos. Une agence propose, la coordination du programme valide avant la publication.
- **Des modules que l'on ajoute au fil du temps.** Chaque module apporte ses pages, ses droits, ses formulaires Kobo et ses alertes. Le socle le découvre seul.

| Module | Ce qu'il apporte |
|---|---|
| Plans d'engagement | Engagements de chaque coopérative, visites et preuves, retards, avancement. |
| Convergence | Les interventions qui se rejoignent sur chaque coopérative, région par région, et la note de situation. |
| Alertes | Retards, échéances proches, coopératives sans visite, stocks bas, fortes variations de prix. |
| Stocks des magasins | Entrées et sorties, soldes, fiche de stock à imprimer. |
| Prix des marchés | Relevés hebdomadaires, variations, courbes sur 12 semaines. |
| Nutrition et SBCC | Séances de sensibilisation, messages illustrés, conseils par filière. |
| Registre des coopératives | Fiche de chaque coopérative, mises à jour confirmées par la coordination, documents ; profil de maturité (situation de référence et suivi) et diagnostic, importés des fiches du diagnostic. |
| Ressources du projet | Document de projet, évaluations, fiches d'information, rapports et articles, pour les agences, le MINADER et la coordination. |

Le guide pour ajouter un module est dans [docs/MODULES.md](docs/MODULES.md).

## Qui fait quoi

| Profil | Ce qu'il peut faire |
|---|---|
| Super administrateur (coordination du programme) | Tout voir, créer les comptes, valider ce que les autres proposent, corriger une erreur dans une fiche ou un diagnostic. |
| Sous-bureau | Suivre les coopératives, confirmer les déclarations, tenir le profil de maturité, relier Kobo. |
| Administrateur d'agence | Proposer des messages, des conseils et des ressources, que la coordination valide. |
| Agence ou institution (lecture) | Tableau de bord, profil des coopératives, ressources du projet, courriel du lundi, téléchargements. C'est le profil du MINADER et des agences des Nations unies. |
| Agent d'un partenaire | Consulter les coopératives qu'il suit. |
| Administrateur de coopérative | Mettre à jour le plan, les stocks, les documents et la fiche de sa coopérative. |
| Membre de coopérative | Consulter sa coopérative. |

## Essayer en cinq minutes

Il faut Python 3.12 ou plus récent.

**Sous Windows :** double-cliquer sur `DEMARRER.bat`. La première fois, l'installation prend quelques minutes, puis le navigateur s'ouvre sur http://127.0.0.1:8000/.

**Sous Linux ou macOS :** dans un terminal, depuis le dossier du projet, lancer `bash demarrer.sh`. Le script fait les mêmes étapes que `DEMARRER.bat` : environnement Python, bibliothèques, base de données, démonstration, puis l'application sur http://127.0.0.1:8000/ (`PORT=8001 bash demarrer.sh` pour un autre port).

Sur la page de connexion, un bouton par profil ouvre la démonstration sans taper de mot de passe. Les comptes de test sont décrits dans [docs/COMPTES_DE_TEST.md](docs/COMPTES_DE_TEST.md). Hors démonstration, une coopérative se connecte avec son numéro de téléphone, une agence ou une institution avec son adresse de courriel ; chaque personne choisit son mot de passe avec un code de premier accès.

Sous Windows, `METTRE_EN_LIGNE.bat` donne un lien public temporaire et son QR code, pour montrer l'application sur des téléphones ; sous Linux ou macOS, `bash mettre_en_ligne.sh`, avec cloudflared installé (macOS : `brew install cloudflared`). `REINITIALISER_DEMO.bat` revient aux données de départ.

`GARDER_ALLUME.bat` empêche la mise en veille de l'ordinateur pendant une présentation. Pour essayer la liaison avec un vrai Kobo : `ENREGISTRER_CLE_KOBO.bat`, puis `ESSAYER_KOBO.bat` (voir [docs/DEPLOIEMENT_GRATUIT.md](docs/DEPLOIEMENT_GRATUIT.md)). Le super administrateur télécharge une sauvegarde depuis son menu, « Sauvegarde ».

## Mettre en ligne

Pour une démonstration sans rien payer, deux commandes suffisent sur un compte PythonAnywhere gratuit : voir [docs/DEPLOIEMENT_GRATUIT.md](docs/DEPLOIEMENT_GRATUIT.md).

Pour la production, un petit serveur Ubuntu 24.04 suffit. Deux scripts font le travail, avec Docker, PostgreSQL et un certificat HTTPS automatique :

```bash
sudo sh deploy/preparer_serveur.sh
sudo sh deploy/installer.sh --adresse suivi.exemple.org
```

Avec `--demo`, le second script met en ligne une démonstration aux données fictives, protégée par un mot de passe propre au serveur. Le parcours complet, étape par étape, est dans [docs/DEPLOIEMENT_PAS_A_PAS.md](docs/DEPLOIEMENT_PAS_A_PAS.md). La commande `python manage.py verifier_production` dit ce qu'il reste à faire avant d'ouvrir aux utilisateurs.

## Pensée pour le terrain

- **3G et hors ligne.** Pages et styles compressés, fichiers gardés sur le téléphone, photos allégées et chargées à la demande. Un test contrôle le poids de chaque page.
- **Mises à jour silencieuses.** Les téléphones prennent la nouvelle version dès qu'ils ont du réseau, sans bandeau ni rechargement.
- **Français et anglais.** Le français par défaut, l'anglais d'un toucher (« Français / English »). Chacun retrouve sa langue sur tous ses appareils, et ses courriels arrivent dans sa langue.
- **Rien à l'extérieur.** Aucun CDN, aucun Node, aucun service tiers : tout est servi par l'application.
- **Sécurité.** Droits définis à un seul endroit et contrôlés page par page, politique de sécurité du contenu stricte, sauvegardes et restauration essayées.

## Pour les développeurs

```bash
python manage.py test
python manage.py verifier_demo
```

- `manage.py test` : les tests automatiques, sans réseau.
- `manage.py verifier_demo` : chaque chiffre de la démonstration comparé à `demo/attendus_demo.json`.
- `outils/captures.py` et `outils/verifier_mise_en_page.py` : captures d'écran, et contrôle de la mise en page de toutes les pages de 320 à 1 440 px. Ils demandent `requirements-dev.txt` (Playwright).

| Dossier | Contenu |
|---|---|
| `core/` | Comptes, droits, socle des modules, filtres, exports, application installable. |
| `plans/` | Plans d'engagement, visites, tableau de bord, import Excel. |
| `kobo/` | Lien avec Kobo ou MoDa dans les deux sens, test de connexion, et Kobo simulé. |
| `registry/`, `stock/`, `prices/`, `sbcc/`, `alerts/`, `convergence/`, `digest/` | Un dossier par module. |
| `templates/`, `static/` | Pages, styles, icônes, police, photos. |
| `deploy/` | Docker, relais HTTPS, scripts du serveur, modèle de réglages. |
| `demo/` | Données fictives et chiffres attendus. |

Technologies : Python, Django, SQLite ou PostgreSQL, waitress, WhiteNoise, Caddy.

## Documents

| Document | Contenu |
|---|---|
| [docs/guides/GUIDE_UTILISATION.md](docs/guides/GUIDE_UTILISATION.md) | Le guide d'utilisation pas à pas, profil par profil, sur ordinateur et sur téléphone, installation comprise (aussi en Word). |
| [docs/guides/FORMATION_COOPERATIVES.md](docs/guides/FORMATION_COOPERATIVES.md) | Le module de formation des coopératives : huit séances, exercices et évaluation (aussi en Word). |
| [docs/MAINTENANCE.md](docs/MAINTENANCE.md) | Faire vivre l'application : mises à jour, sauvegardes, comptes, ce qui reste à faire. |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Technologies, Kobo, droits, sécurité, confidentialité. |
| [docs/DEPLOIEMENT_GRATUIT.md](docs/DEPLOIEMENT_GRATUIT.md) | Mettre en ligne sans rien payer : lien temporaire, puis démonstration durable sur PythonAnywhere. |
| [docs/DEPLOIEMENT_PAS_A_PAS.md](docs/DEPLOIEMENT_PAS_A_PAS.md) | Le déploiement étape par étape : qui fait quoi, et à quoi on voit qu'une étape est validée. |
| [docs/DEPLOIEMENT.md](docs/DEPLOIEMENT.md) | Le détail : installation sur un serveur, HTTPS, sauvegardes, Kobo. |
| [docs/MISE_EN_PRODUCTION.md](docs/MISE_EN_PRODUCTION.md) | Ce qu'il faut décider avant la production. |
| [docs/RECETTE.md](docs/RECETTE.md) | La recette : ce qui a été essayé, et le cahier de recette du pilote. |
| [docs/MODULES.md](docs/MODULES.md) | Ajouter un module. |
| [docs/GUIDE_DEMO.docx](docs/GUIDE_DEMO.docx) | La démonstration, page par page. |
| [docs/SCENARIO_JURY.md](docs/SCENARIO_JURY.md) | Un déroulé de présentation en cinq minutes. |
| [docs/COMPTES_DE_TEST.md](docs/COMPTES_DE_TEST.md) | Les comptes de test, profil par profil. |
| [docs/CREDITS_PHOTOS.md](docs/CREDITS_PHOTOS.md) | Auteurs et licences des photos des messages. |
| [docs/logo/](docs/logo/) | Le logo en PNG, JPG et SVG. |

## Contribuer

Les propositions sont les bienvenues : voir [CONTRIBUTING.md](CONTRIBUTING.md). Pour signaler un problème de sécurité, voir [SECURITY.md](SECURITY.md).

## Licence

Code sous licence MIT (fichier [LICENSE](LICENSE)). Chaque personne peut l'utiliser, le modifier et le redistribuer. Les photos des messages de sensibilisation gardent leur propre licence : voir [docs/CREDITS_PHOTOS.md](docs/CREDITS_PHOTOS.md).

Les logos des partenaires (dossier `static/partenaires/`) appartiennent à leurs organisations et ne sont pas couverts par cette licence : voir [static/partenaires/SOURCES.md](static/partenaires/SOURCES.md).

## In English

ConvergeFood is an open-source web application for monitoring farmer cooperatives and their commitment plans, built for the ConvergeFood programme (WFP and partners) in Cameroon. It offers a partner dashboard, an installable offline-capable phone space for each cooperative, two-way integration with KoboToolbox or WFP's MoDa, and pluggable modules (stocks, market prices, nutrition and SBCC, alerts). The interface is in French and English (French by default; each person keeps their choice across devices, and their emails follow it). It runs on Python and Django, with SQLite or PostgreSQL, and ships with Docker files and scripts for a small server.
