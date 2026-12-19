# Mettre en ligne gratuitement

ConvergeFood peut se montrer et s'essayer sans rien payer. Ce guide donne les trois façons gratuites, de la plus simple à la plus durable, puis dit quand passer à un hébergement payant.

| Besoin | Solution gratuite | Limite |
|---|---|---|
| Essayer sur un ordinateur | `DEMARRER.bat` | visible sur cet ordinateur seulement |
| Montrer sur des téléphones, tout de suite | `METTRE_EN_LIGNE.bat` : un lien temporaire | l'ordinateur reste allumé ; l'adresse change à chaque lancement |
| Démonstration en ligne, à une adresse qui reste | PythonAnywhere, compte gratuit | voir « Les limites du compte gratuit » |

Les données de la démonstration sont fictives. Pour de vraies données de coopératives, suivez [DEPLOIEMENT_PAS_A_PAS.md](DEPLOIEMENT_PAS_A_PAS.md).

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

### Les limites du compte gratuit

- **Un clic par mois** : dans l'onglet « Web », le bouton « Run until … from today » prolonge le site. Sans ce clic, le site s'arrête au bout d'un mois.
- **Pas de liaison avec un vrai Kobo ou MoDa** : un compte gratuit n'appelle que les sites d'une liste tenue par PythonAnywhere. La démonstration utilise le Kobo simulé de l'application.
- **Pas de tâche planifiée** : la sauvegarde et le courriel du lundi se lancent à la main.
- **Un seul site, 512 Mo de disque, un seul processus** : prévu pour une démonstration, pas pour toutes les coopératives.
- **100 secondes de calcul par jour dans les consoles** : l'installation et les mises à jour en consomment.

Sources : [fonctions des comptes gratuits](https://help.pythonanywhere.com/pages/FreeAccountsFeatures/) et [annonce des nouveaux comptes gratuits](https://blog.pythonanywhere.com/221/) de PythonAnywhere.

## Quand passer au payant

Passez à un hébergement payant, ou au serveur de votre organisation, dès que l'un de ces points compte :

- de vraies données de coopératives ou de personnes ;
- la liaison avec un vrai Kobo ou MoDa ;
- des sauvegardes automatiques chaque nuit ;
- beaucoup de personnes connectées en même temps.

Le parcours complet, avec PostgreSQL, les sauvegardes et la surveillance, est dans [DEPLOIEMENT_PAS_A_PAS.md](DEPLOIEMENT_PAS_A_PAS.md).
