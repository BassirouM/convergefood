# Mettre en ligne gratuitement

ConvergeFood peut se montrer et s'essayer sans rien payer. Ce guide donne les trois façons gratuites, de la plus simple à la plus durable, puis dit quand passer à un hébergement payant.

| Besoin | Solution gratuite | Limite |
|---|---|---|
| Essayer sur un ordinateur | `DEMARRER.bat` | visible sur cet ordinateur seulement |
| Montrer sur des téléphones, tout de suite | `METTRE_EN_LIGNE.bat` : un lien temporaire | l'ordinateur reste allumé ; l'adresse change à chaque lancement |
| Démonstration en ligne, à une adresse qui reste | PythonAnywhere, compte gratuit | voir « Les limites du compte gratuit » |
| Essai pilote avec de vraies données | un second site gratuit, ouvert directement en production | pas de sauvegarde automatique : à faire à la main |
| Liaison avec un vrai Kobo | KoboToolbox, compte gratuit « Community » | 5 000 envois par mois, 1 Go |

Les données de la démonstration sont fictives. Pour un essai pilote, voir « Deux sites : la démonstration pour former, la production pour travailler ». Pour toutes les coopératives, suivez [DEPLOIEMENT_PAS_A_PAS.md](DEPLOIEMENT_PAS_A_PAS.md).

## La démonstration en ligne sur PythonAnywhere

PythonAnywhere héberge gratuitement une application Python, sans carte bancaire. L'adresse du site est `https://<nom du compte>.pythonanywhere.com`. Elle est en HTTPS : l'application s'installe donc sur les téléphones.

### 1. Créer le compte

1. Ouvrir https://www.pythonanywhere.com/pricing/ et choisir « Create a Beginner account ».
2. Remplir « Username », « Email » et le mot de passe (deux fois), cocher la case des conditions, puis valider. Choisir le nom du compte (« Username ») avec soin : il fait partie de l'adresse du site. Par exemple `convergefood`.
3. Confirmer l'adresse de courriel si PythonAnywhere le demande.

### 2. Créer le jeton de l'API

Menu « Account », onglet « API Token », bouton « Create a new API token ». Le jeton reste dans le compte : il n'y a rien à copier. Le script d'installation s'en sert pour créer le site.

### 3. Installer

Ouvrir une console : menu « Consoles », puis « Bash ». Lancer ces deux commandes, l'une après l'autre :

```bash
git clone https://github.com/BassirouM/convergefood.git
```

```bash
python3.13 convergefood/deploy/pythonanywhere.py
```

Le script installe les bibliothèques, crée les réglages et les secrets du site, charge les données fictives, crée le site et vérifie qu'il répond. Il finit par « C'est en ligne », avec l'adresse. Comptez quelques minutes. La dernière étape peut attendre jusqu'à trois minutes : après un rechargement, PythonAnywhere laisse l'ancienne page répondre un moment avant de démarrer le site.

C'est validé quand :

- l'adresse s'ouvre sur la page de connexion, en HTTPS ;
- le compte `admin` ouvre le tableau de bord.

### 4. Se connecter

Les comptes sont ceux de [COMPTES_DE_TEST.md](COMPTES_DE_TEST.md). Leur mot de passe est propre à ce site : celui qui est publié avec le code est refusé en ligne. Pour le lire, dans la console :

```bash
grep DEMO_PASSWORD ~/convergefood/.env
```

### Mettre à jour

```bash
python3.13 ~/convergefood/deploy/pythonanywhere.py
```

La commande télécharge le nouveau code, met la base à jour et recharge le site. Les réglages, les secrets et les données sont gardés. Les téléphones prennent ensuite la nouvelle version seuls.

### Deux sites : la démonstration pour former, la production pour travailler

Le plus sûr est de tenir deux sites, chacun sur son compte gratuit :

- le premier reste en démonstration : il sert aux essais et aux formations, avec ses données fictives. Il est orange : le logo, les boutons, les liens et l'icône de l'application installée (« Test ConvergeFood ») ; il porte aussi la mention « Site de test » en tête de chaque page et au début du titre de l'onglet ;
- le second ne reçoit que les vraies données : ni donnée fictive, ni texte d'exemple, ni mention de test. Il garde le bleu des Nations unies.

Personne ne risque alors de saisir un essai au milieu des vraies données. PythonAnywhere accepte un second compte gratuit pour cet usage, avec la même adresse de courriel. On s'y connecte alors avec le nom du compte, pas avec l'adresse.

1. Créer le second compte sur le site européen de PythonAnywhere, `eu.pythonanywhere.com`. C'est un système à part, avec ses serveurs en Europe : le navigateur y reste connecté en même temps qu'au premier compte. L'adresse du site sera `https://<nom du compte>.eu.pythonanywhere.com`.
2. Créer son jeton de l'API, comme à l'étape 2 plus haut.
3. Dans une console Bash de ce second compte :

```bash
git clone https://github.com/BassirouM/convergefood.git
python3.13 convergefood/deploy/pythonanywhere.py --production coordination@exemple.org
```

Remplacez l'adresse par celle du premier super administrateur : ce sera son identifiant. Le site ouvre directement en production : une base neuve, les listes de référence, aucune donnée fictive ni texte d'exemple, et le code de premier accès du super administrateur dans un fichier. La suite est la même que pour un seul site : voir « Ensuite », plus bas.

Chaque site se met à jour dans la console de son compte, par la commande de « Mettre à jour ». Seul le site de production se relie au vrai Kobo : la démonstration garde son Kobo simulé.

### Pendant une formation

- Donnez aux participants l'adresse du site de test et les comptes de [COMPTES_DE_TEST.md](COMPTES_DE_TEST.md). Leur mot de passe est commun et propre à ce site : il se lit dans la console du compte de démonstration, avec `grep DEMO_PASSWORD ~/convergefood/.env`.
- Sur le site de test, le mot de passe d'un compte de démonstration ne se change pas : un participant ne peut pas bloquer l'accès de la salle.
- Entre deux séances, un compte « Super administrateur » ou « Suivi » remet tout à zéro : menu, « Réinitialiser les données ». Les données et les comptes de test reviennent à leur état de départ.
- Le compte gratuit n'a qu'un processus : les demandes passent l'une après l'autre. Une page peut attendre quelques secondes quand toute la salle clique au même moment.

### Un seul site : le passer en production

Avec un seul compte, le même site peut quitter la démonstration et recevoir de vraies données, pour un essai pilote. La démonstration n'est pas effacée : elle est mise de côté, et une commande la fait revenir.

```bash
python3.13 ~/convergefood/deploy/pythonanywhere.py --production coordination@exemple.org
```

Remplacez l'adresse par celle du premier super administrateur : ce sera son identifiant. La commande :

- range les données de la démonstration dans le dossier `instance-demonstration` ;
- crée une base neuve, avec les listes de référence (articles, produits, marchés), sans donnée fictive ni texte d'exemple ;
- coupe le mode démonstration : plus de date simulée, plus de connexion rapide, plus de Kobo simulé ;
- crée le compte du super administrateur, sans mot de passe, et écrit son code de premier accès dans un fichier que le compte seul peut lire.

Pendant le passage, une minute environ, le site peut répondre par une erreur.

Ensuite :

1. Lire le code : `cat ~/premier-acces-convergefood.txt`.
2. Sur le site, ouvrir « Entrer un code », taper l'adresse et le code, puis choisir un mot de passe. Le code sert une seule fois et vaut sept jours.
3. Supprimer le fichier : `rm ~/premier-acces-convergefood.txt`.
4. Lancer le contrôle de production. La commande exacte est affichée à la fin du passage ; elle se termine par `manage.py verifier_production`. Il ne doit rester aucune ligne « À FAIRE ».
5. Charger les plans d'engagement par la page « Import », qui donne un modèle Excel à remplir. Créer ensuite les comptes depuis « Membres et accès ».

Les identifiants : un numéro de téléphone pour une coopérative, une adresse de courriel pour une agence ou une institution. Chaque personne choisit son mot de passe avec un code de premier accès, donné par celui qui crée son compte.

Code perdu ou périmé ? Relancez la même commande, avec la même adresse : elle donne un nouveau code et ne change rien d'autre.

Pour revenir à la démonstration :

```bash
python3.13 ~/convergefood/deploy/pythonanywhere.py --demonstration
```

La production est mise de côté à son tour, dans `instance-production`. Pour y revenir, avec toutes ses données : la même commande avec `--production`, sans adresse.

C'est validé quand :

- la page de connexion ne propose plus les comptes de démonstration ;
- le super administrateur ouvre sa session avec son adresse et le mot de passe qu'il a choisi ;
- le contrôle de production ne laisse aucune ligne « À FAIRE ».

Les deux façons ont été répétées sur un ordinateur, avec de vraies commandes et une fausse API de PythonAnywhere : un second site ouvert directement en production, puis mis à jour ; et, sur un seul site, production, retour à la démonstration, retour à la production, sans rien perdre. La première a ensuite tourné le 20 décembre 2026 sur un vrai compte gratuit du système européen : site ouvert directement en production, page de connexion en HTTPS, contrôle de production sans point bloquant. La seconde, sur un seul site, n'a pas encore tourné sur un vrai compte.

### Relier un vrai Kobo

KoboToolbox offre un compte gratuit, « Community », aux organisations à but non lucratif, aux agences des Nations Unies et aux États : 5 000 envois par mois et 1 Go. Son serveur `kf.kobotoolbox.org` fait partie des sites qu'un compte gratuit de PythonAnywhere a le droit d'appeler.

D'abord sur l'ordinateur, pour essayer :

1. Créer le compte sur https://kf.kobotoolbox.org/accounts/signup/.
2. Double-cliquer sur `ENREGISTRER_CLE_KOBO.bat` et coller la clé d'API du compte. Rien ne s'affiche : c'est voulu.
3. Double-cliquer sur `ESSAYER_KOBO.bat`. Il crée les formulaires dans le compte, vérifie la liaison, puis envoie, valide et supprime une soumission d'essai par formulaire.

Puis sur le site en ligne, dans la console, quatre commandes :

```bash
cd ~/convergefood && ~/.virtualenvs/convergefood/bin/python manage.py enregistrer_cle_kobo --fichier .env
```

```bash
cd ~/convergefood && ~/.virtualenvs/convergefood/bin/python manage.py installer_formulaires_kobo --fichier .env
```

```bash
python3.13 ~/convergefood/deploy/pythonanywhere.py
```

```bash
cd ~/convergefood && ~/.virtualenvs/convergefood/bin/python manage.py essayer_kobo
```

La première range la clé dans les réglages du site, sans l'afficher. La deuxième crée ou retrouve les formulaires qui ont des réponses à proposer, les déploie, branche leur réception en direct et crée la clé de réception du site, sans l'afficher ; la plateforme retient l'identifiant de chaque formulaire. La troisième recharge le site, qui parle alors au vrai Kobo et reçoit chaque soumission dès qu'elle arrive. La quatrième fait l'essai de bout en bout : pour chaque formulaire déposé, une soumission d'essai envoyée, reçue par le site sans y être gardée, relue, validée, puis supprimée.

Le formulaire de suivi des engagements attend le premier plan d'engagement : sans engagement, il n'aurait rien à proposer. La page « Liaison Kobo » signale ensuite qu'il est à déposer, et le bouton « Mettre à jour les formulaires dans Kobo » le dépose, réception en direct comprise.

Sur un site de production, ces commandes viennent après l'import des vraies coopératives : les formulaires en donnent la liste. Tant qu'aucune coopérative n'est enregistrée, la plateforme refuse de les déposer et dit quoi faire.

Chaque site a ses propres formulaires dans Kobo, même quand deux sites partagent le même compte Kobo. Sur un site de test, leur titre se termine par « (site de test) » ; sur la production, ils portent le titre simple. Un site ne touche jamais aux formulaires de l'autre. Un formulaire qui porte le titre de ce site mais n'a aucune soumission est repris. S'il contient des soumissions que ce site n'a pas déposées, la plateforme ne le remplace pas : elle le signale et ne modifie rien. Le formulaire désigné par un réglage `KOBO_ASSET_UID…` appartient au site : quand une liste change, son contenu est remplacé.

Quand une liste change (coopérative, engagement, article, marché ou message publié), la page « Liaison Kobo » le signale et l'accueil des équipes de suivi le rappelle. Le bouton « Mettre à jour les formulaires dans Kobo » redépose alors les formulaires concernés, les remet en service, puis relit dans Kobo que la nouvelle version est bien celle en service. Dans KoboCollect, les agents téléchargent ensuite la nouvelle version du formulaire. Avec Ona ou MoDa, les formulaires se remplacent encore à la main, avec les fichiers de `python manage.py export_xlsform`.

Les trois étapes sur l'ordinateur ont tourné le 20 décembre 2026 contre un vrai compte Kobo gratuit : quatre formulaires créés et déployés, puis, pour chacun, une soumission d'essai envoyée, relue, envoyée en double sans doublon, validée et supprimée (avec sa photo pour le suivi d'un engagement). Le même jour, de 15 h 37 à 15 h 43, quatre passages ont prouvé la mise à jour des formulaires sur ce vrai compte : formulaires du site de test créés sans toucher aux autres, simple lecture quand rien n'a changé, seul le formulaire dont une liste a changé remplacé puis remis en service, listes du site reprises par des formulaires réglés à la main. L'essai complet a réussi après chaque passage. Les trois commandes du site en ligne n'ont pas encore tourné sur un vrai compte.

### Les limites du compte gratuit

- **Un clic par mois, sur chaque compte** : connectez-vous à PythonAnywhere, onglet « Web », bouton « Run until 1 month from today ». Il prolonge le site d'un mois. PythonAnywhere prévient par courriel une semaine avant l'arrêt ; sans ce clic, le site est désactivé à la date affichée dans l'onglet « Web ».
- **Un compte qui reste actif** : PythonAnywhere peut effacer définitivement le contenu d'un compte resté six mois sans activité (conditions d'utilisation, article 5.16). Le clic mensuel l'évite ; gardez tout de même vos sauvegardes hors du site.
- **L'ordinateur peut rester éteint** : les sites tournent chez PythonAnywhere. L'ordinateur ne sert qu'à préparer et envoyer les mises à jour.
- **Pas de liaison avec MoDa** : un compte gratuit n'appelle que les sites d'une liste tenue par PythonAnywhere. `kf.kobotoolbox.org`, `eu.kobotoolbox.org` et `api.ona.io` y sont (liste lue le 20 décembre 2026) ; les serveurs de MoDa n'y sont pas. PythonAnywhere accepte les demandes d'ajout pour les API publiques.
- **Pas de tâche planifiée** : aucune sauvegarde automatique, pas de synchronisation de nuit, pas de courriel du lundi automatique. La réception en direct remplace la synchronisation : chaque soumission arrive au site dès qu'elle est dans Kobo. Le reste se lance à la main.
- **Sauvegarde à la main** : après chaque journée de saisie, le super administrateur ouvre son menu, « Sauvegarde », puis « Télécharger une sauvegarde ». L'archive contient la base et les fichiers envoyés, sans les sessions ouvertes. Elle se garde hors du site, en lieu sûr. La même chose depuis la console : `cd ~/convergefood && ~/.virtualenvs/convergefood/bin/python manage.py sauvegarder --dossier ~/sauvegardes`.
- **Envoi de courriels** : pas essayé sur le compte gratuit. Sans serveur d'envoi, les administrateurs donnent les codes de mot de passe de vive voix, depuis « Membres et accès ».
- **Un seul site, 512 Mo de disque, un seul processus** : prévu pour une démonstration, pas pour toutes les coopératives.
- **100 secondes de calcul par jour dans les consoles** : l'installation et les mises à jour en consomment.

Sources : [fonctions des comptes gratuits](https://help.pythonanywhere.com/pages/FreeAccountsFeatures/), [annonce des nouveaux comptes gratuits](https://blog.pythonanywhere.com/221/) et [conditions d'utilisation](https://www.pythonanywhere.com/terms/) de PythonAnywhere, lues le 20 décembre 2026.

## Quand passer au payant

Passez à un hébergement payant, ou au serveur de votre organisation, dès que l'un de ces points compte :

- plus qu'un essai pilote : toutes les coopératives, ou des données de personnes ;
- la liaison avec MoDa ;
- des sauvegardes automatiques chaque nuit ;
- beaucoup de personnes connectées en même temps.

Le parcours complet, avec PostgreSQL, les sauvegardes et la surveillance, est dans [DEPLOIEMENT_PAS_A_PAS.md](DEPLOIEMENT_PAS_A_PAS.md).
