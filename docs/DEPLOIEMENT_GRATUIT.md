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

- le premier reste en démonstration : il sert aux essais et aux formations, avec ses données fictives. Il porte la mention « Site de test » en tête de chaque page, au début du titre de l'onglet et dans le nom de l'application installée ;
- le second ne reçoit que les vraies données : ni donnée fictive, ni texte d'exemple, ni mention de test.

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

Puis sur le site en ligne, dans la console, trois commandes :

```bash
cd ~/convergefood && ~/.virtualenvs/convergefood/bin/python manage.py enregistrer_cle_kobo --fichier .env
```

```bash
cd ~/convergefood && ~/.virtualenvs/convergefood/bin/python outils/essayer_kobo_reel.py --fichier .env
```

```bash
python3.13 ~/convergefood/deploy/pythonanywhere.py
```

La première range la clé dans les réglages du site, sans l'afficher. La deuxième crée ou retrouve les formulaires, fait l'essai et range leurs identifiants. La troisième recharge le site, qui parle alors au vrai Kobo.

Sur un site de production, ces commandes viennent après l'import des vraies coopératives : les formulaires en donnent la liste. Un formulaire déjà présent dans le compte Kobo sous le même titre n'est pas recréé : pour la production, prenez un autre compte Kobo que celui de l'essai, ou retirez-en d'abord les formulaires d'essai, qui listent les coopératives fictives. Quand une coopérative s'ajoute, le formulaire se remplace aujourd'hui à la main dans Kobo, avec le fichier écrit par `python manage.py export_xlsform`.

Les trois étapes sur l'ordinateur ont tourné le 20 décembre 2026 contre un vrai compte Kobo gratuit : quatre formulaires créés et déployés, puis, pour chacun, une soumission d'essai envoyée, relue, envoyée en double sans doublon, validée et supprimée (avec sa photo pour le suivi d'un engagement). Les trois commandes du site en ligne n'ont pas encore tourné sur un vrai compte.

### Les limites du compte gratuit

- **Un clic par mois** : dans l'onglet « Web », le bouton « Run until … from today » prolonge le site. Sans ce clic, le site s'arrête au bout d'un mois.
- **Pas de liaison avec MoDa** : un compte gratuit n'appelle que les sites d'une liste tenue par PythonAnywhere. `kf.kobotoolbox.org`, `eu.kobotoolbox.org` et `api.ona.io` y sont (liste lue le 20 décembre 2026) ; les serveurs de MoDa n'y sont pas. PythonAnywhere accepte les demandes d'ajout pour les API publiques.
- **Pas de tâche planifiée** : aucune sauvegarde automatique, pas de synchronisation de nuit, pas de courriel du lundi automatique. Tout se lance à la main.
- **Sauvegarde à la main** : après chaque journée de saisie, le super administrateur ouvre son menu, « Sauvegarde », puis « Télécharger une sauvegarde ». L'archive contient la base et les fichiers envoyés, sans les sessions ouvertes. Elle se garde hors du site, en lieu sûr. La même chose depuis la console : `cd ~/convergefood && ~/.virtualenvs/convergefood/bin/python manage.py sauvegarder --dossier ~/sauvegardes`.
- **Envoi de courriels** : pas essayé sur le compte gratuit. Sans serveur d'envoi, les administrateurs donnent les codes de mot de passe de vive voix, depuis « Membres et accès ».
- **Un seul site, 512 Mo de disque, un seul processus** : prévu pour une démonstration, pas pour toutes les coopératives.
- **100 secondes de calcul par jour dans les consoles** : l'installation et les mises à jour en consomment.

Sources : [fonctions des comptes gratuits](https://help.pythonanywhere.com/pages/FreeAccountsFeatures/) et [annonce des nouveaux comptes gratuits](https://blog.pythonanywhere.com/221/) de PythonAnywhere.

## Quand passer au payant

Passez à un hébergement payant, ou au serveur de votre organisation, dès que l'un de ces points compte :

- plus qu'un essai pilote : toutes les coopératives, ou des données de personnes ;
- la liaison avec MoDa ;
- des sauvegardes automatiques chaque nuit ;
- beaucoup de personnes connectées en même temps.

Le parcours complet, avec PostgreSQL, les sauvegardes et la surveillance, est dans [DEPLOIEMENT_PAS_A_PAS.md](DEPLOIEMENT_PAS_A_PAS.md).
