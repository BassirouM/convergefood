# Contribuer à ConvergeFood

Merci de votre intérêt. Ce guide dit comment proposer une correction ou un nouveau module.

## Avant de commencer

- Pour un défaut ou une idée, ouvrez d'abord une « issue » : décrivez ce que vous avez fait, ce que vous attendiez et ce que vous avez vu.
- Pour un problème de sécurité, n'ouvrez pas d'issue publique : suivez [SECURITY.md](SECURITY.md).
- Les données restent fictives. Aucun nom de personne, aucune donnée réelle d'une coopérative dans le code, les tests ou les captures d'écran.

## Installer et lancer les tests

Il faut Python 3.12 ou plus récent.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python manage.py test
.venv/bin/python manage.py migrate
.venv/bin/python manage.py demo_setup --si-vide
.venv/bin/python manage.py verifier_demo
```

Sous Windows, l'interpréteur est `.venv\Scripts\python.exe`.

`manage.py test` ne demande aucun réseau. `verifier_demo` compare chaque chiffre de la démonstration à `demo/attendus_demo.json` : ces chiffres ne doivent pas bouger sans raison.

## Les règles de la maison

- **Un test d'abord.** Écrivez le test, regardez-le échouer, puis écrivez le code. Une correction de défaut commence par le test qui le montre.
- **Les droits à un seul endroit.** Toute règle d'accès se décide dans `core/permissions.py`, et la matrice de `core/tests/test_permissions.py` liste chaque page pour chaque profil.
- **Léger en 3G.** Pas de bibliothèque JavaScript, pas de CDN, pas de service extérieur. Un test contrôle le poids des pages.
- **L'interface en français, le code en anglais.** Phrases courtes, vocabulaire du terrain. Typographie française : espace insécable avant « : ; ? ! % », « 1 500 », « 6,5 t ».
- **Un module ne touche pas au socle.** Il déclare ses pages, ses droits, ses formulaires Kobo et ses alertes dans son fichier `module.py`. Le guide est dans [docs/MODULES.md](docs/MODULES.md).
- **Petites fonctions, petits fichiers.** Moins de 50 lignes par fonction, moins de 800 lignes par fichier.

## Proposer une modification

1. Créez une branche à partir de `main`.
2. Faites une modification à la fois, avec ses tests.
3. Vérifiez que `python manage.py test` et `python manage.py verifier_demo` passent.
4. Ouvrez une « pull request » qui dit ce qui change et comment vous l'avez essayé. Pour une page, joignez une capture d'écran à 390 px de large.

Le contrôle automatique du dépôt relance les tests et installe l'application avec Docker à chaque proposition.

## Licence

En contribuant, vous acceptez que votre contribution soit publiée sous la licence MIT du projet (fichier [LICENSE](LICENSE)).
