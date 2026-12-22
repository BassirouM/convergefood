# Recette avant la mise en production

Recette faite le 19 décembre 2026, avant de passer l'application en production.

## En bref

- L'application a été installée comme sur un vrai serveur : base PostgreSQL vide, réglages de production, aucune donnée de démonstration.
- Chaque profil a fait ses parcours à la main, dans le navigateur, sur un écran de téléphone.
- Huit points relevés : sept défauts corrigés, chacun avec son test, et un choix gardé tel quel.
- Contrôles automatiques : aucune page en erreur serveur, pour dix profils ; en-têtes de sécurité ; essai de charge.

## Refaire la recette

Une commande installe une pré-production sur l'ordinateur, dans un dossier à part (`_essai_preprod/`) :

```
.venv\Scripts\python.exe outils\essai_preproduction.py
```

Elle copie le code, crée un environnement Python neuf avec les versions figées (`requirements.lock.txt`), démarre une base PostgreSQL vide, puis fait les étapes d'une vraie mise en service :

1. mise à jour de la base (`migrate`) ;
2. listes de référence (`charger_referentiels`) ;
3. fichiers statiques (`collectstatic`) ;
4. premier compte (`createsuperuser`) ;
5. contrôle de déploiement de Django avec les réglages HTTPS (`check --deploy`).

L'application répond ensuite sur http://127.0.0.1:8010/. L'identifiant et le mot de passe du premier compte sont dans `_essai_preprod/premier_compte.txt`. Pour tout arrêter : `outils\essai_preproduction.py --arreter` (ou Ctrl+C). Le serveur et la base s'arrêtent et le dossier est effacé, sauf avec `--garder`.

## Parcours essayés, profil par profil

| Profil | Parcours | Résultat |
|---|---|---|
| Super administrateur (premier compte) | Connexion ; accueil à la vraie date ; listes de référence chargées ; import du classeur des plans (16 coopératives, 128 engagements) ; création de comptes avec code de premier accès ; liaison Kobo (test de connexion, synchronisation) ; courriel du lundi | Conforme |
| Administrateur de coopérative | Premier accès par code ; rappel « Complétez la fiche » ; mise à jour de la fiche envoyée à l'agent ; entrée de stock de 2 500 kg de riz paddy ; déclaration d'avancement avec photo ; document de la coopérative ; acceptation de la demande d'un membre | Conforme après corrections |
| Agent du partenaire | Premier accès par code ; « À traiter » ; confirmation de la fiche, qui revient à la coopérative et à la coordination | Conforme |
| Agence (lecture seule) | Premier accès ; tableau de bord ; téléchargement Excel ; pages qui modifient refusées (code 403) | Conforme |
| Membre de coopérative | Demande d'accès ; page d'attente ; accès donné par l'administrateur de la coopérative | Conforme |
| Visiteur non connecté | Page introuvable en français ; photo protégée renvoyée vers la connexion ; page de santé | Conforme |

## Contrôles automatiques

- **Aucune erreur serveur** (`core/tests/test_no_server_error.py`) : chaque adresse de l'application est ouverte, en mode production, par neuf comptes de démonstration et par un visiteur non connecté. La réponse peut être une page, un renvoi, un refus ou « introuvable », jamais une erreur serveur. Le test a été essayé contre une page cassée exprès : il nomme les dix profils touchés.
- **Contrôle de déploiement de Django** avec les réglages HTTPS : aucun avertissement.
- **En-têtes de sécurité** : politique de contenu stricte, page impossible à afficher dans un cadre, type de fichier imposé, origine non transmise aux autres sites ; la page de connexion n'est jamais gardée en cache.
- **Charge** : dix personnes connectées en même temps ouvrent cent pages en 12,9 s, sans erreur. Une page met 1,1 s en médiane, et 95 % des pages moins de 2,4 s (ordinateur portable, base PostgreSQL locale).
- **Courriel du lundi** en mode production : envoyé à l'agence qui a une adresse (fictive, écrit dans un fichier), à la vraie date, avec le lien du tableau de bord. Sans aucune adresse, rien ne part et la commande le dit.
- **Synchronisation Kobo planifiée** (`sync_kobo`) : relit la saisie de stock faite dans l'application.

## Défauts trouvés et corrigés

| N° | Ce qui se passait | Correction | Test |
|---|---|---|---|
| F1 | La date simulée de la démonstration restait active en production si la ligne `DEMO_TODAY` restait dans `.env`. | La date simulée ne vaut qu'en démonstration ; en production, c'est la vraie date. | `core/tests/test_security.py` |
| F2 | Le guide de déploiement citait d'anciens noms de pages, oubliait une étape et faisait créer les comptes dans l'administration de Django. | Guide et script du conteneur corrigés ; les comptes se créent dans « Comptes et accès ». | Relecture |
| F3 | Le premier jour, l'accueil d'une coopérative disait « Rien à faire » alors que sa fiche était à moitié vide. | « Complétez la fiche de la coopérative : 5 informations manquent », jusqu'à la première confirmation par l'agent. | `registry/tests/test_first_day.py` |
| F4 | La fiche affichait « jeunes : 0 » alors que l'information n'avait jamais été donnée. | Le champ reste vide (« non renseigné ») tant que la coopérative ne l'a pas rempli. | `registry/tests/test_first_day.py` |
| F5 | Sur PostgreSQL, les changements proposés pour une fiche s'affichaient dans le désordre. | Toujours dans l'ordre de la fiche. | `registry/tests/test_first_day.py` |
| F7 | Sur un serveur neuf, les listes de référence étaient vides : l'entrée de stock n'avait aucun article à choisir et le relevé de prix tombait sur « introuvable ». | Commande `charger_referentiels`, ajoutée à l'installation et au conteneur ; bouton sur la page « Modules » ; rappel « À traiter » du super administrateur ; page claire si une liste manque. | `core/tests/test_references.py` |
| F8 | L'accueil affichait « 1 articles suivis ». | Les chiffres clés s'accordent : « 1 article suivi » (0 et 1 au singulier). | `core/tests/test_figure_labels.py` |

Choix gardé (F6) : sous une déclaration d'avancement, l'application montre l'identifiant du compte (« par coop.recette »), comme dans le journal des accès. C'est le seul nom qui ne change jamais.

## Ce qui n'a pas été essayé

- Un vrai serveur Kobo : il faut le compte de test que le responsable doit créer. MoDa : il faut un accès à MoDa.
- L'envoi réel de courriels : en recette, ils sont écrits dans des fichiers.
- HTTPS avec un vrai nom de domaine : les réglages sont vérifiés par le contrôle de Django, pas en conditions réelles.
- Un vrai téléphone en 3G sur le terrain : le poids et le temps des pages ont été mesurés sur un réseau 3G simulé pendant la refonte (`outils/mesurer_3g.py`), pas refaits ici.
- Docker : il n'est pas installé sur l'ordinateur de démonstration.

## Cahier de recette pour le pilote

À refaire sur le serveur du pilote, avec les vrais comptes. Chaque ligne dit ce qu'on fait et ce qu'on doit voir.

**Super administrateur (coordination du programme)**
- [ ] Ouvrir l'accueil : la date du jour est la vraie date.
- [ ] Page « Modules » : les listes de référence ont toutes des éléments.
- [ ] Importer le classeur des plans : le contrôle annonce les coopératives et les engagements, puis l'import les enregistre.
- [ ] Créer un compte : la page donne un code de premier accès à six chiffres.
- [ ] « Liaison Kobo » : « Tester la connexion » répond « Prêt » pour chaque formulaire.

**Administrateur d'une coopérative**
- [ ] Premier accès avec le code, puis choix du mot de passe.
- [ ] L'accueil demande de compléter la fiche ; la fiche s'envoie à la coordination.
- [ ] Une entrée de stock apparaît dans le stock du magasin.
- [ ] Une déclaration d'avancement avec photo attend la vérification de la coordination.
- [ ] La demande d'accès d'un membre apparaît dans « Membres et accès » ; l'accepter.

**Coordination (super administrateur ou sous-bureau)**
- [ ] « À traiter » montre la fiche et la déclaration à confirmer.
- [ ] Confirmer la fiche : la coopérative voit sa fiche à jour. Confirmer la déclaration : le plan avance, et elle ne revient pas dans « Visites à valider ».

**Agent du partenaire (visiteur)**
- [ ] Il consulte les coopératives de son partenaire, sans aucun bouton pour confirmer ni modifier.
- [ ] Ses visites, saisies dans KoboCollect, arrivent dans « Visites à valider » ; la coordination les valide.

**Agence (lecture seule)**
- [ ] Le tableau de bord s'ouvre ; le fichier Excel se télécharge.
- [ ] L'import, la création de comptes et les saisies sont refusés.
- [ ] Le courriel du lundi arrive à l'adresse du compte.

**Membre de coopérative**
- [ ] « Demander un accès » ; après l'accord, le plan s'ouvre en lecture seule.
