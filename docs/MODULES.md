# Ajouter un module à ConvergeFood

ConvergeFood est un socle commun : comptes et droits, Kobo, alertes, accueil, exports Excel, application sur téléphone.
Chaque domaine de travail est un **module** branché sur ce socle. Les plans d'engagement sont un module parmi
d'autres, comme les stocks, les prix des marchés ou la nutrition (SBCC). Un nouveau module suit toujours la même
recette ; il ne modifie pas les autres, ni le socle.

Kobo reste au centre : les données d'un module arrivent par un formulaire Kobo du programme, et toute saisie faite dans la
plateforme part d'abord dans Kobo. La copie locale peut être reconstruite à tout moment depuis Kobo.

## En bref

```bash
python manage.py nouveau_module formations        # crée l'application formations/
# ajouter "formations" à INSTALLED_APPS, dans convergefood/settings.py
python manage.py check                            # vérifie le branchement du module
python manage.py test formations                  # lance ses tests
```

Le module a déjà sa page (`/formations/`), son entrée dans le menu des équipes, sa place sur la page « Modules »,
son interrupteur dans le réglage `MODULES` et deux tests. Pour un module de la feuille de route (`core/roadmap.py`),
le nom, la description et l'icône viennent de celle-ci, et le module quitte la liste « Prévus » dès qu'il est
installé. Pour un autre module, donnez son nom : `python manage.py nouveau_module recensement "Recensement des membres"`.

## Ce qu'un module déclare

Tout tient dans le fichier `module.py` de l'application, une variable `MODULE` de type `ModuleSpec`. La plateforme
lit ce fichier dans chaque application installée ; **aucun autre fichier n'est à modifier**.

| Champ de `ModuleSpec` | Ce que la plateforme en fait |
|---|---|
| `key`, `label`, `summary`, `icon`, `audience` | Le module sur la page « Modules ». |
| `setting` | Son nom dans le réglage `MODULES` (interrupteur). |
| `order` | Son rang : page « Modules », ordre des points d'extension et des types d'alerte. |
| `urls` | Son fichier d'adresses, ajouté à celles de la plateforme. |
| `nav` | Ses entrées dans le menu des équipes. |
| `coop_tabs` | Ses onglets dans l'espace des coopératives, sur téléphone. |
| `record_tabs` | Ses onglets sur la fiche d'une coopérative, côté équipes (l'adresse reçoit le code de la coopérative). |
| `forms` | Ses formulaires Kobo : synchronisation, réception en direct, Kobo simulé, fichiers XLSForm, essai de bout en bout. |
| `alert_types` | Ses types d'alerte : libellé dans le filtre de la page « Alertes » et icône. |
| `media` | Ses dossiers de fichiers téléversés, chacun avec sa règle d'accès. |
| `hooks` | Ses points d'extension : alertes, chiffres des pages d'accueil, données de démonstration. |

Une entrée de menu ou un onglet est un `NavEntry` : clé, libellé, icône (un nom de `static/icons/`), nom de la page,
rang, et au besoin `allowed` (la fonction qui dit si ce compte voit l'entrée), `badge` (la fonction qui donne le
nombre affiché), `for_cooperatives` (entrée du menu aussi montrée aux comptes de coopérative) et `group` (le groupe
du menu des équipes : `suivi`, `activites`, `verifier` ou `kobo` ; sans groupe, l'entrée va dans « Autres
rubriques »). La barre du bas du téléphone garde cinq onglets : au-delà, le cinquième devient « Plus », une page
qui liste les autres rubriques et porte leurs nombres.

Les fonctions se nomment par leur chemin, « module.fonction » : `"formations.services.home_summary"`. Elles ne sont
importées qu'au moment de servir ; un module coupé n'est jamais appelé.

## La recette, étape par étape

Exemple : le module prévu « Formations » (sessions, participants, sujets).

1. **Créer l'application** avec `python manage.py nouveau_module formations`, puis l'ajouter à `INSTALLED_APPS`.

2. **Ses données.** Une ligne correspond à une soumission Kobo : champ `kobo_id` unique (le numéro `_id` de Kobo)
   et `cooperative` (clé étrangère `PROTECT` vers `plans.Cooperative`). Modèle : `stock/models.py`. Créer la
   migration avec `python manage.py makemigrations formations`.

3. **Son formulaire Kobo**, déclaré dans `module.py` :

   ```python
   from core.modules import AlertType, ModuleSpec, NavEntry
   from kobo.registry import KoboForm

   MODULE = ModuleSpec(
       "formations", "Formations", "Sessions, participants (dont femmes et jeunes), sujets, attestations.",
       "utilisateur", setting="formations", order=90, urls="formations.urls", audience="Partenaires, agences",
       nav=(NavEntry("formations", "Formations", "utilisateur", "formations:accueil", order=85,
                     allowed="core.permissions.can_view_modules"),),
       record_tabs=(NavEntry("formations", "Formations", "utilisateur", "formations:cooperative", order=45),),
       forms=(KoboForm(
           "formations", "Session de formation", "session_formation", "formations", "aDemoSessionFormation27",
           "KOBO_MOCK_ASSET_UID_FORMATIONS", "KOBO_ASSET_UID_FORMATIONS", "formations.kobo.apply_session", 45_730_000,
           "Une session : sujet, participants, femmes et jeunes.",
           clear="formations.kobo.clear", fields=("cooperative", "date_session", "sujet", "participants"),
           xlsform="formations.kobo.xlsform",
       ),),
       alert_types=(AlertType("formation_attendue", "Formation attendue", "utilisateur"),),
       hooks={"alerts": "formations.alerts.training_alerts", "home_summary": "formations.services.home_summary",
              "coop_summary": "formations.services.coop_summary", "demo_reset": "formations.demo.reset",
              "demo_load": "formations.demo.load", "demo_checks": "formations.demo.checks"},
   )
   ```

   - Un `KoboForm` donne : la clé, le titre, l'`id_string` du XLSForm, le nom du réglage `MODULES` (le même que
     celui du module), l'identifiant du formulaire simulé, les noms des réglages des identifiants (simulé et réel),
     la fonction de traitement, la base des numéros du Kobo simulé (unique), la description, puis la fonction
     d'effacement pour la reconstruction, les questions attendues et la description du fichier XLSForm.
   - La fonction de traitement (`formations.kobo.apply_session(payload)`) renvoie `CREATED`, `UPDATED` ou
     `UNCHANGED`, et lève `kobo.parsing.SubmissionError` avec une phrase claire quand une soumission est fausse
     (« le nombre de jeunes (16) ne peut pas dépasser le nombre de participants (15) »).
   - Une saisie faite dans la plateforme passe par `kobo.entries.record_entry("formations", user, champs)` : elle
     part d'abord dans Kobo, puis la copie locale est mise à jour par le même traitement.
   - Le formulaire à déposer dans Kobo se décrit dans une fonction `xlsform()` du module (modèle :
     `stock/kobo.py`). `python manage.py export_xlsform` écrit alors le fichier, `installer_formulaires_kobo` le
     crée dans un compte KoboToolbox, et l'essai `essayer_kobo` l'utilise pour remplir une soumission d'essai.
   - Le formulaire profite, sans code en plus, de la synchronisation, de la réception en direct
     (`/api/kobo/formations/`), du journal des échanges et de la reconstruction (`sync_kobo --reconstruire`).

4. **Ses pages et ses droits.** Protéger chaque vue par `@perms.requires_module("formations")` (page introuvable
   quand le module est coupé) et utiliser les règles de `core/permissions.py` : `scope_cooperatives(user)` pour
   lire, `managed_cooperatives(user)` pour saisir, `get_visible_cooperative(user, code)` pour une fiche. Les
   agences lisent et téléchargent ; les membres d'une coopérative consultent seulement. Les onglets se déclarent
   dans `nav`, `coop_tabs` et `record_tabs`.

5. **Ses alertes, ses chiffres, sa démonstration** (tous facultatifs) :
   - `alert_types` donne le libellé et l'icône de chaque type d'alerte ; le point d'extension `alerts(user, at)`
     renvoie des `core.modules.Alert` (type, niveau `HIGH`, `MEDIUM` ou `INFO`, titre, détail, adresse). Le module
     Alertes les rassemble, les trie et les compte dans la cloche.
   - `home_summary(user)` et `coop_summary(cooperative)` renvoient un `Summary` fait de `Figure` : les chiffres du
     module sur l'accueil des équipes et sur l'accueil de la coopérative. `core.modules.plural` accorde le libellé
     au nombre : « 1 article suivi », « 2 articles suivis » (0 et 1 au singulier).
   - `todo(user)` renvoie des `core.modules.Todo` (texte, adresse, `action` vrai ou faux, icône) : ce que le module
     attend de ce compte, montré en tête de son accueil (« À faire » pour la coopérative, « À traiter » pour les
     équipes). Les actions passent avant les simples informations ; `core.modules.counted` écrit « 1 fiche »,
     « 3 fiches ».
   - `references()` renvoie des `core.references.Reference` (libellé, nombre d'éléments, fonction qui charge) : les
     listes dont les formulaires du module ont besoin dès le premier jour (articles, produits, marchés…).
     `python manage.py charger_referentiels` et le bouton de la page « Modules » ajoutent celles qui manquent, sans
     toucher à ce que le super administrateur a corrigé ; tant qu'une liste est vide, le super administrateur le voit dans « À traiter ».
   - `coop_actions(user, cooperative)` renvoie des `core.modules.Action` (libellé, adresse, icône, rang) : les
     formulaires que le module propose à la coopérative, en gros boutons dans « Saisir » sur son accueil.
   - `demo_reset()`, `demo_load()`, `demo_finish()` et `demo_checks(expected)` : données fictives écrites dans le
     Kobo simulé puis synchronisées, et contrôles affichés par `python manage.py verifier_demo`.

6. **Ses fichiers téléversés.** Un module qui garde des fichiers (photos, pièces) les range dans un dossier à lui et
   le déclare : `media={"formations": "formations.media.file_visible"}`. La fonction reçoit le compte et le nom du
   fichier, et dit s'il peut le voir. Un fichier d'un dossier sans règle, ou d'un module coupé, est introuvable.

7. **Ses tests.** Les deux tests créés par la commande, puis ceux du traitement Kobo, des refus expliqués, des
   pages et des exports ; une ligne par page dans la matrice des droits (`core/tests/test_permissions.py`).

8. **La charte.** Couleurs bleues des Nations unies, police Atkinson Hyperlegible, icônes de `static/icons/`, textes
   en français simple ; voir la partie « Charte » de `docs/ARCHITECTURE.md` et les maquettes de `design/`.

## Ce que la plateforme vérifie

- **Au démarrage.** Deux modules qui prennent la même clé, la même entrée de menu, le même onglet, le même type
  d'alerte, le même dossier de fichiers ou la même identité de formulaire Kobo arrêtent le démarrage avec une phrase
  qui dit lequel. Un point d'extension inconnu aussi.
- **`python manage.py check`.** Chaque fonction qu'un module nomme doit exister (erreur `core.E001`, avec le module
  et le chemin). Un nom du réglage `MODULES` qui ne correspond à aucun module est signalé (`core.W001`).
- **`python manage.py nouveau_module`** refuse un nom déjà pris : nom d'un module Python, clé d'un module, dossier
  existant, ou début d'adresse déjà utilisé par la plateforme.

## Couper ou activer un module

Dans `.env`, `MODULES=tous` (la valeur par défaut) met en service tous les modules installés. Pour n'en garder que
certains, donner leur liste : `MODULES=registre,alertes,stocks,prix`. Un module coupé disparaît du menu, des
onglets, des pages, des alertes, des chiffres de l'accueil, des fichiers servis et de la réception Kobo, sans
toucher aux autres. Le suivi des plans et la liaison Kobo restent toujours actifs. La page « Modules »
(`/modules/`) montre les modules en service et ceux qui sont prévus.

## Exemples à suivre

- `stock/module.py` : un module complet (menu, onglets, formulaire Kobo, alerte, chiffres, démonstration).
- `core/tests/sample_module/` : le module d'essai des tests. Il se branche sans toucher au reste et prouve que
  menu, onglets, formulaire Kobo, alertes, chiffres et fichiers suivent sa déclaration.

## Modules prévus

| Module | Ce qu'il fera | Pour qui |
|---|---|---|
| Ventes groupées et contrats d'achat | Offres groupées, contrats avec les acheteurs, livraisons et paiements, dont les achats pour les cantines scolaires | Coopératives, acheteurs, agences |
| Intrants et équipements | Semences, engrais, bâches et sacs distribués ; suivi de leur utilisation | MINADER, partenaires |
| Formations | Sessions, participants (dont femmes et jeunes), sujets, attestations | Partenaires, agences |
| Finances de la coopérative | Caisse, cotisations, épargne et crédit ; état simple pour l'assemblée générale | Coopératives, bailleurs |
| Récoltes et pertes après récolte | Volumes récoltés, séchage, pertes au stockage | MINADER, agences |
| Carte des coopératives et des magasins | Localisation des coopératives, des magasins et des marchés | Tous les profils |
