# Maintenir l'application

Pour la personne qui s'occupe de ConvergeFood au quotidien. Les parties « Chaque mois », « Chaque semaine » et « Entre deux formations » ne demandent aucune connaissance technique.

L'utilisation de chaque page, pas à pas, est dans le [guide d'utilisation](guides/GUIDE_UTILISATION.md) ; la formation des coopératives, dans le [module de formation](guides/FORMATION_COOPERATIVES.md).

## Ce qui se fait tout seul

- **Les téléphones se mettent à jour seuls.** Dès que le réseau revient, et quand l'application revient à l'écran (au plus toutes les 30 minutes), le téléphone cherche une nouvelle version. Elle s'installe sans bandeau et sans recharger la page ouverte. Personne n'a rien à réinstaller.
- **Le travail sans réseau.** Les pages déjà ouvertes restent lisibles sans réseau. Une saisie faite sans réseau est gardée sur le téléphone, puis part seule au retour du réseau.
- **Le contrôle du code.** À chaque envoi sur GitHub, le contrôle automatique lance tous les tests sur trois versions de Python, puis répète une installation complète. Un envoi en échec apparaît en rouge sur la page du dépôt.
- **Le chiffrement.** Les deux sites sont en HTTPS : l'hébergeur fournit et renouvelle le certificat.

## Chaque mois : garder les deux sites en ligne

Cinq minutes, sur chacun des deux comptes PythonAnywhere (le site de test, puis le site de production sur `eu.pythonanywhere.com`) :

1. Connectez-vous à PythonAnywhere.
2. Ouvrez l'onglet « Web ».
3. Cliquez sur « Run until 1 month from today ».

PythonAnywhere envoie un courriel une semaine avant l'arrêt d'un site : gardez l'accès à la boîte de courriel des comptes. La date d'arrêt est écrite dans l'onglet « Web ». Ce clic évite aussi qu'un compte resté six mois sans activité soit effacé.

## Chaque semaine : sauvegarder la production

Dès que le site de production contient de vraies données :

1. Connectez-vous au site de production avec le compte du super administrateur.
2. Ouvrez le menu du compte, puis « Sauvegarde ».
3. Cliquez sur « Télécharger une sauvegarde ».
4. Rangez l'archive hors du site : clé USB, dossier partagé de l'équipe. Gardez au moins les quatre dernières.

L'archive contient la base et les fichiers envoyés (photos, documents). La restauration est décrite dans [DEPLOIEMENT.md](DEPLOIEMENT.md), section « Sauvegardes ».

## Entre deux formations : remettre le site de test à zéro

Avec un compte « Super administrateur » ou « Suivi » du site de test : menu du compte, « Réinitialiser les données », puis confirmer. Les données fictives et les comptes de test reviennent à leur état de départ. Le site de production n'a pas ce bouton.

## Donner un compte d'essai à une personne de la coordination

Sur le site de test, un compte d'essai a le profil « Suivi (sous-bureau) » : il confirme, valide et suit tout, sans gérer les comptes. Dans une console Bash du compte PythonAnywhere du site de test :

```bash
cd ~/convergefood && ~/.virtualenvs/convergefood/bin/python manage.py creer_comptes_essai coordination.essai3
```

Le mot de passe est tiré au hasard et écrit dans le fichier `comptes-essai.txt` (onglet « Files » de PythonAnywhere) ; la commande ne l'affiche pas. Envoyez-le à la personne dans un message à part, puis supprimez le fichier. Relancer la commande avec le même identifiant donne un nouveau mot de passe. Ces comptes restent quand les données d'essai sont remises à zéro. Sur le site de production, la commande ne crée rien : les comptes s'y ouvrent avec un code de premier accès.

## Une amélioration de l'application

1. La modification est faite et essayée sur l'ordinateur du projet, avec ses tests.
2. Envoyez-la sur GitHub (`git push`, ou le fichier d'envoi préparé sur l'ordinateur du projet). Le contrôle automatique de GitHub démarre seul : attendez qu'il soit vert.
3. Mettez d'abord à jour le site de test. Dans une console Bash de son compte PythonAnywhere :

   ```bash
   python3.13 ~/convergefood/deploy/pythonanywhere.py
   ```

   La commande télécharge le nouveau code, met la base à jour et recharge le site. Les données et les réglages sont gardés. Si l'amélioration apporte de nouveaux exemples, remettez ensuite le site de test à zéro (voir plus haut). Vérifiez le site.
4. Puis mettez à jour la production, avec la même commande, dans une console de son compte.
5. Les téléphones prennent la nouvelle version seuls, sans que personne ne s'en aperçoive.

Un module s'ajoute de la même façon : la méthode est dans [MODULES.md](MODULES.md).

## Corriger ou ajouter une traduction anglaise

Le français est la langue source : chaque texte s'écrit en français dans le code. Les traductions anglaises sont dans `locale/en/LC_MESSAGES/django.po`.

1. Après un changement de texte, lancez `python outils/traductions.py` : le catalogue est relu et chaque texte nouveau y apparaît avec une traduction vide (ligne `msgstr ""`).
2. Écrivez la traduction de chaque texte nouveau sur sa ligne `msgstr`, en gardant les variables telles quelles (`%(count)s`, `{name}`…).
3. Relancez `python outils/traductions.py` : le fichier compilé que lit le site est réécrit.
4. `python outils/traductions.py --verifier` doit répondre « 0 sans traduction ». Le test `core/tests/test_translation_catalog.py` fait le même contrôle avant chaque envoi.

## Surveiller

- **La page `/sante/`** de chaque site répond `"etat": "ok"` quand le site et sa base fonctionnent.
- **Une page d'erreur** : dans l'onglet « Web » de PythonAnywhere, le lien « Error log » donne la cause.
- **Le journal des accès** (menu « Comptes et accès », bouton « Journal des accès ») garde les connexions et les changements de comptes.

## Ce qui demande une décision

- **Passer au payant** : le clic mensuel disparaît, et les tâches planifiées reviennent (sauvegarde chaque nuit, courriel du lundi, synchronisation de nuit). Voir « Quand passer au payant » dans [DEPLOIEMENT_GRATUIT.md](DEPLOIEMENT_GRATUIT.md), et le coût estimatif remis à la coordination.
- **Relier la production à Kobo** : après l'import des vraies coopératives. Les commandes sont dans [DEPLOIEMENT_GRATUIT.md](DEPLOIEMENT_GRATUIT.md), section « Relier un vrai Kobo ».
- **MoDa** : la liaison demande un accès à MoDa et un hébergement qui peut l'appeler.
