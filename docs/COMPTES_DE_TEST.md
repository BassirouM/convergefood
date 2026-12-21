# Comptes de test ConvergeFood

> Comptes et données fictifs, pour la démonstration uniquement.

Mot de passe de tous les comptes : `Demo-2027` (réglage `DEMO_PASSWORD` du fichier `.env`).
Adresse sur l'ordinateur de démonstration : http://127.0.0.1:8000/ ; depuis un téléphone : le lien public affiché par `METTRE_EN_LIGNE.bat` (page « Partager l'application »).

Sur la page de connexion, les boutons de connexion rapide ouvrent chaque profil sans taper le mot de passe (démonstration seulement). Après 5 essais ratés, un identifiant attend 15 minutes. Par le lien public, le compte `admin` ne s'ouvre pas : il se connecte sur l'ordinateur de démonstration.

Mot de passe oublié ou premier accès : « Entrer un code », sur la page de connexion. L'administrateur de la coopérative donne un code à ses membres, et le super administrateur à tout compte, depuis « Membres et accès ». Un compte qui a une adresse électronique peut aussi le recevoir par courriel ; en démonstration, ce courriel est écrit dans instance/courriels/.

Nouveaux comptes : l'administrateur d'une coopérative choisit « Ajouter un membre » dans « Membres et accès » ; le super administrateur choisit « Créer un compte » dans « Comptes et accès », pour tout profil sauf super administrateur. Le compte naît sans mot de passe : la page suivante montre un code de premier accès, à donner à la personne. Le super administrateur peut aussi désactiver un compte, puis le réactiver ; rien n'est effacé.

Identifiant d'un nouveau compte : un numéro de téléphone pour une coopérative, une adresse de courriel pour une agence ou une institution, l'un ou l'autre pour un agent de terrain. Les comptes de démonstration gardent leur nom.

29 comptes, générés depuis la base par `outils/generer_documents.py`.

## Super administrateur

Ce que ces comptes peuvent faire : Tout, dont la création, la désactivation et la réactivation des comptes, l'accès à toutes les coopératives, la nomination de l'administrateur de chaque coopérative, un code à usage unique pour tout compte, le journal des accès et l'administration Django.

| Identifiant | Mot de passe | Nom affiché | Périmètre |
| --- | --- | --- | --- |
| `admin` | `Demo-2027` | Super administrateur | Toutes les coopératives |

## Suivi (sous-bureau)

Ce que ces comptes peuvent faire : Tout voir ; importer les plans et les fiches du diagnostic ; synchroniser Kobo ; confirmer les mises à jour et les déclarations des coopératives ; tenir le profil de maturité et corriger une erreur dans une fiche ou un diagnostic ; valider les contenus et les ressources proposés par les agences ; formulaire Kobo ; stocks, prix et séances ; partager ; réinitialiser les données.

| Identifiant | Mot de passe | Nom affiché | Périmètre |
| --- | --- | --- | --- |
| `suivi.maroua` | `Demo-2027` | Sous-bureau de Maroua | Toutes les coopératives |

## Agence ou institution (lecture)

Ce que ces comptes peuvent faire : Agences des Nations unies (UNEP, ONUDI, UNCDF, FAO), MINADER et autres institutions, bailleurs : les mêmes écrans, en lecture (tableau de bord et filtres, convergence, coopératives et plans, profil et diagnostic des coopératives, alertes, stocks, prix, nutrition et conseils, ressources du projet), courriel du lundi, téléchargement des données (Excel). Aucune modification.

| Identifiant | Mot de passe | Nom affiché | Périmètre |
| --- | --- | --- | --- |
| `agence.fao` | `Demo-2027` | FAO | FAO : toutes les coopératives, lecture seule |
| `agence.onudi` | `Demo-2027` | ONUDI | ONUDI : toutes les coopératives, lecture seule |
| `agence.uncdf` | `Demo-2027` | UNCDF | UNCDF : toutes les coopératives, lecture seule |
| `agence.unep` | `Demo-2027` | UNEP | UNEP : toutes les coopératives, lecture seule |
| `lecteur` | `Demo-2027` | Lecteur | Toutes les coopératives, lecture seule |
| `minader` | `Demo-2027` | MINADER | MINADER : toutes les coopératives, lecture seule |

## Administrateur d'agence (contenus validés par la coordination)

Ce que ces comptes peuvent faire : Proposer, au nom de son agence, des messages de sensibilisation, des conseils agricoles (texte, photo, audio, vidéo) et des ressources du projet, publiés après validation de la coordination ; tableaux de bord, courriel du lundi, téléchargement des données.

| Identifiant | Mot de passe | Nom affiché | Périmètre |
| --- | --- | --- | --- |
| `admin.fao` | `Demo-2027` | Administration des contenus FAO | FAO : contenus de conseil et de sensibilisation, publiés après validation de la coordination |

## Agent de terrain du partenaire (consultation)

Ce que ces comptes peuvent faire : Consulter les coopératives de son partenaire (plans, fiches, profil et diagnostic, documents, alertes) et le tableau de bord. Aucune saisie : la coopérative met à jour, la coordination confirme.

| Identifiant | Mot de passe | Nom affiché | Périmètre |
| --- | --- | --- | --- |
| `agent.a` | `Demo-2027` | Agent du partenaire A | 9 coopératives du partenaire A (CON, COU, EFF, ENT, LUM, PAI, SOL, UNI, VIC) |
| `agent.b` | `Demo-2027` | Agent du partenaire B | 7 coopératives du partenaire B (AVE, ESP, HAR, PRG, REN, REU, UNT) |

## Administrateur de la coopérative

Ce que ces comptes peuvent faire : Le point focal de la coopérative, un seul par coopérative : voir le tableau de bord, son plan, ses visites, ses alertes, les prix et les conseils ; seul à mettre à jour les informations de la coopérative (fiche, confirmée par la coordination ; stocks, documents) ; lit son profil de maturité et son diagnostic ; à ajouter des membres, à leur donner l'accès et à leur donner un code (premier accès, mot de passe oublié) ; lit le journal des accès de sa coopérative.

| Identifiant | Mot de passe | Nom affiché | Périmètre |
| --- | --- | --- | --- |
| `coop.ave` | `Demo-2027` | Coopérative Avenir | Coopérative Avenir (Kousseri) |
| `coop.con` | `Demo-2027` | Coopérative Confiance | Coopérative Confiance (Mora) |
| `coop.cou` | `Demo-2027` | Coopérative Courage | Coopérative Courage (Mokolo) |
| `coop.eff` | `Demo-2027` | Coopérative Effort | Coopérative Effort (Kaélé) |
| `coop.ent` | `Demo-2027` | Coopérative Entente | Coopérative Entente (Mokolo) |
| `coop.esp` | `Demo-2027` | Coopérative Espoir | Coopérative Espoir (Yagoua) |
| `coop.har` | `Demo-2027` | Coopérative Harmonie | Coopérative Harmonie (Yagoua) |
| `coop.lum` | `Demo-2027` | Coopérative Lumière | Coopérative Lumière (Mora) |
| `coop.pai` | `Demo-2027` | Coopérative Paix | Coopérative Paix (Kaélé) |
| `coop.prg` | `Demo-2027` | Coopérative Progrès | Coopérative Progrès (Goulfey) |
| `coop.ren` | `Demo-2027` | Coopérative Renouveau | Coopérative Renouveau (Maga) |
| `coop.reu` | `Demo-2027` | Coopérative Réussite | Coopérative Réussite (Kousseri) |
| `coop.sol` | `Demo-2027` | Coopérative Solidarité | Coopérative Solidarité (Maroua 1er) |
| `coop.uni` | `Demo-2027` | Coopérative Union | Coopérative Union (Maroua 1er) |
| `coop.unt` | `Demo-2027` | Coopérative Unité | Coopérative Unité (Maga) |
| `coop.vic` | `Demo-2027` | Coopérative Victoire | Coopérative Victoire (Meri) |

## Membre de la coopérative (lecture seule)

Ce que ces comptes peuvent faire : Voir sa coopérative en lecture seule (plan, visites, stocks, prix, conseils, documents, profil et diagnostic), une fois l'accès donné, ou le compte ajouté, par l'administrateur de la coopérative ou le super administrateur.

| Identifiant | Mot de passe | Nom affiché | Périmètre |
| --- | --- | --- | --- |
| `demande.esp` | `Demo-2027` | Secrétariat de la coopérative Espoir | Aucune coopérative tant que l'accès n'est pas donné |
| `membre.esp` | `Demo-2027` | Membre de la coopérative Espoir | Coopérative Espoir (Yagoua) |
