# Guide d'utilisation ConvergeFood

Agir ensemble, nourrir durablement. Pas à pas, pour chaque profil, sur ordinateur et sur téléphone.

Sommaire : 1. Avant de commencer ; 2. Se connecter ; 3. Installer l'application sur le téléphone ; 4. La coordination (super administrateur et sous-bureau) ; 5. Les agences et le MINADER ; 6. Les agents de terrain ; 7. Les coopératives (sur le téléphone) ; 8. En cas de problème.

## 1. Avant de commencer

ConvergeFood suit les plans d'engagement des coopératives et des petites entreprises agricoles de l'Extrême-Nord, de l'Adamaoua et de l'Est : leurs engagements, leurs stocks, les prix des marchés, la nutrition, les conseils agricoles et leur profil. Les images viennent du site de test, celui des formations : les coopératives, les comptes et les chiffres y sont inventés. Le site de production a les mêmes écrans, avec les vraies données.

### Ce qu'il faut

- Un téléphone Android ou un iPhone, ou un ordinateur, avec Chrome, Safari, Edge ou Firefox.
- L'adresse du site, donnée par la coordination.
- Un identifiant : un numéro de téléphone pour une coopérative, une adresse de courriel pour une agence ou une institution.
- Une connexion, même lente : le site est pensé pour la 3G. Les pages déjà ouvertes restent lisibles sans réseau.

### Qui fait quoi

Chaque compte a un profil. Le profil décide de ce que la personne voit et de ce qu'elle peut changer. La coopérative met à jour ses informations ; la coordination confirme, valide et corrige une erreur ; les agences et le MINADER consultent ; les agents de terrain consultent.

| Profil | Ce qu'il fait |
| --- | --- |
| Super administrateur | Tout, dont la création, la désactivation et la réactivation des comptes, l'accès à toutes les coopératives, la nomination de l'administrateur de chaque coopérative, un code à usage unique pour tout compte, le journal des accès et l'administration Django. |
| Suivi (sous-bureau) | Tout voir ; importer les plans et les fiches du diagnostic ; synchroniser Kobo ; confirmer les mises à jour et les déclarations des coopératives ; tenir le profil de maturité et corriger une erreur dans une fiche ou un diagnostic ; valider les contenus et les ressources proposés par les agences ; formulaire Kobo ; stocks, prix et séances ; partager ; réinitialiser les données. |
| Agence ou institution (lecture) | Agences des Nations unies (UNEP, ONUDI, UNCDF, FAO), MINADER et autres institutions, bailleurs : les mêmes écrans, en lecture (tableau de bord et filtres, convergence, coopératives et plans, profil et diagnostic des coopératives, alertes, stocks, prix, nutrition et conseils, ressources du projet), courriel du lundi, téléchargement des données (Excel). Aucune modification. |
| Administrateur d'agence (contenus validés par la coordination) | Proposer, au nom de son agence, des messages de sensibilisation, des conseils agricoles (texte, photo, audio, vidéo) et des ressources du projet, publiés après validation de la coordination ; tableaux de bord, courriel du lundi, téléchargement des données. |
| Agent de terrain du partenaire (consultation) | Consulter les coopératives de son partenaire (plans, fiches, profil et diagnostic, documents, alertes) et le tableau de bord. Aucune saisie : la coopérative met à jour, la coordination confirme. |
| Administrateur de la coopérative | Le point focal de la coopérative, un seul par coopérative : voir le tableau de bord, son plan, ses visites, ses alertes, les prix et les conseils ; seul à mettre à jour les informations de la coopérative (fiche, confirmée par la coordination ; stocks, documents) ; lit son profil de maturité et son diagnostic ; à ajouter des membres, à leur donner l'accès et à leur donner un code (premier accès, mot de passe oublié) ; lit le journal des accès de sa coopérative. |
| Membre de la coopérative (lecture seule) | Voir sa coopérative en lecture seule (plan, visites, stocks, prix, conseils, documents, profil et diagnostic), une fois l'accès donné, ou le compte ajouté, par l'administrateur de la coopérative ou le super administrateur. |

## 2. Se connecter

La même page sert sur ordinateur et sur téléphone.

### Le premier accès, avec un code

Un nouveau compte n'a pas encore de mot de passe. La personne reçoit un code de premier accès, de la coordination ou de l'administrateur de sa coopérative.

1. Ouvrez l'adresse du site.
2. Touchez « Entrer un code ».
3. Tapez votre identifiant, puis le code reçu.
4. Choisissez votre mot de passe et tapez-le deux fois. Vous êtes connecté.

![La page de connexion sur un téléphone.](images/connexion-telephone.png)

*La page de connexion sur un téléphone.*

![Le premier accès avec un code.](images/code-telephone.png)

*Le premier accès avec un code.*

### Les fois suivantes

1. Tapez votre identifiant et votre mot de passe.
2. Touchez « Se connecter ».

> Après cinq essais ratés, l'identifiant attend un quart d'heure avant un nouvel essai.

### Mot de passe oublié

1. Demandez un nouveau code à l'administrateur de votre coopérative ou à la coordination.
2. Si votre compte a une adresse de courriel, vous pouvez aussi recevoir le code par courriel, depuis la page « Entrer un code ».
3. Entrez le code, puis choisissez un nouveau mot de passe.

### Demander un accès (membre d'une coopérative)

1. Sur la page de connexion, touchez « Demander un accès ».
2. Remplissez le formulaire : votre coopérative, votre numéro de téléphone.
3. L'administrateur de votre coopérative reçoit la demande et vous donne l'accès.

![La demande d'accès d'un membre.](images/demander-un-acces-telephone.png)

*La demande d'accès d'un membre.*

### Le numéro vert

Une plainte, une suggestion, une question : appelez le numéro vert du PAM, le 8099. L'appel est gratuit. Le numéro est sur la page de connexion et, pour les coopératives, dans « Plus ».

## 3. Installer l'application sur le téléphone

L'application s'installe depuis le site, sans magasin d'applications. Elle prend très peu de place et se met à jour toute seule.

### Sur Android (Chrome)

1. Ouvrez le site dans Chrome et connectez-vous.
2. Une barre propose « Installer l'application sur ce téléphone » : touchez « Installer ». Si la barre n'apparaît pas, ouvrez le menu ⋮ en haut à droite et touchez « Installer l'application » ou « Ajouter à l'écran d'accueil ».
3. Confirmez. L'icône ConvergeFood apparaît sur l'écran d'accueil du téléphone.
4. Ouvrez désormais ConvergeFood depuis cette icône, comme une autre application.

### Sur iPhone (Safari)

1. Ouvrez le site dans Safari et connectez-vous. La barre « Installer l'application sur ce téléphone » rappelle le geste.
2. Touchez le bouton Partager (le carré avec une flèche vers le haut).
3. Touchez « Sur l'écran d'accueil », puis « Ajouter ».

### Sans réseau

Les pages déjà ouvertes avec du réseau restent lisibles sans réseau. Une saisie faite sans réseau (une déclaration, une entrée de stock…) est gardée sur le téléphone, puis envoyée toute seule dès que le réseau revient.

![Sans réseau : la page qui s'affiche quand une page n'a jamais été ouverte.](images/hors-ligne-telephone.png)

*Sans réseau : la page qui s'affiche quand une page n'a jamais été ouverte.*

![Une saisie gardée sur le téléphone, envoyée au retour du réseau.](images/envoi-garde-telephone.png)

*Une saisie gardée sur le téléphone, envoyée au retour du réseau.*

### Les mises à jour

Il n'y a rien à faire : quand le site change, le téléphone prend la nouvelle version tout seul, dès qu'il retrouve le réseau. Pas besoin de réinstaller l'application.

## 4. La coordination (super administrateur et sous-bureau)

La coordination suit toutes les coopératives. Elle confirme ce que les coopératives envoient, valide ce que les agences proposent et corrige une erreur. Ces pages s'utilisent surtout sur ordinateur.

### L'accueil et « À traiter »

1. Connectez-vous : l'accueil s'ouvre.
2. En tête, « À traiter » liste ce qui attend une décision : visites reçues de Kobo, déclarations d'avancement, mises à jour de fiches, contenus et ressources proposés par les agences.
3. Touchez une ligne pour ouvrir la page où décider.

![L'accueil de la coordination.](images/accueil-ordinateur.png)

*L'accueil de la coordination.*

### Le tableau de bord

1. Dans le menu, ouvrez « Tableau de bord ».
2. Choisissez les filtres : région, partenaire, filière, coopérative, domaine, mois.
3. Lisez la part des engagements réalisés, ce qui est à surveiller, puis la ligne de chaque coopérative : une case par engagement.
4. Touchez « Télécharger (Excel) » pour emporter les chiffres.

![Le tableau de bord.](images/tableau-de-bord-ordinateur.png)

*Le tableau de bord.*

### Le plan d'une coopérative

1. Ouvrez « Plans d'engagement », puis une coopérative.
2. Chaque case est un engagement : réalisé, en cours, en retard ou pas commencé.
3. Ouvrez un engagement pour voir ses visites, ses photos et ses déclarations.
4. Les onglets en haut mènent aux visites, au stock, à la nutrition, à la fiche et au profil de la coopérative.

![Le plan d'une coopérative.](images/plan-espoir-ordinateur.png)

*Le plan d'une coopérative.*

![Un engagement, avec sa déclaration à vérifier.](images/engagement-esp-07-ordinateur.png)

*Un engagement, avec sa déclaration à vérifier.*

### Valider les visites reçues de Kobo

1. Ouvrez « Visites à valider ».
2. Lisez chaque visite et ses photos.
3. Touchez « Valider », « Mettre en attente » ou « Refuser ». Le statut repart dans Kobo ; une visite refusée ne compte plus dans les chiffres.

![Les visites reçues de Kobo.](images/validation-kobo-ordinateur.png)

*Les visites reçues de Kobo.*

### Vérifier une déclaration d'avancement

1. Ouvrez « Déclarations ».
2. Lisez ce que la coopérative déclare et regardez la preuve jointe.
3. Touchez « Confirmer », ou « Renvoyer » avec une remarque qui dit quoi corriger.

![Les déclarations à vérifier.](images/declarations-pam-ordinateur.png)

*Les déclarations à vérifier.*

### Confirmer la mise à jour d'une fiche

1. Ouvrez « Mises à jour ».
2. Chaque ligne montre l'ancienne valeur et la nouvelle.
3. Touchez « Confirmer et envoyer dans Kobo » : la fiche change. Ou « Renvoyer », avec une remarque.

![Les mises à jour envoyées par les coopératives.](images/mises-a-jour-ordinateur.png)

*Les mises à jour envoyées par les coopératives.*

### Corriger une erreur dans une fiche

1. Ouvrez la coopérative, onglet « Fiche et documents ».
2. Touchez « Corriger la fiche ».
3. Corrigez la valeur fausse, écrivez en une ligne ce qui est corrigé, puis touchez « Enregistrer la correction ».

> Le changement compte tout de suite et reste dans l'historique des mises à jour. Si la coopérative a envoyé une mise à jour, confirmez-la ou renvoyez-la d'abord.

![La correction d'une fiche par la coordination.](images/fiche-corriger-ordinateur.png)

*La correction d'une fiche par la coordination.*

### Le profil et le diagnostic d'une coopérative

Le profil vient des fiches du diagnostic des coopératives : dix domaines notés sur 100, la situation de référence, puis chaque évaluation de suivi, à côté, avec l'écart.

1. Ouvrez la coopérative, onglet « Profil et diagnostic ».
2. Lisez l'indice global, la note de chaque domaine, les atouts et les points à renforcer.
3. Plus bas : les contraintes, les éléments complémentaires, les besoins et la programmation proposée.

![Le profil de maturité, la référence et le suivi.](images/profil-cooperative-ordinateur.png)

*Le profil de maturité, la référence et le suivi.*

### Ajouter une évaluation de suivi

1. Sur le profil, touchez « Ajouter une évaluation ».
2. Indiquez la date, la source, et notez les dix domaines de 0 à 100. L'indice global est facultatif.
3. Touchez « Enregistrer l'évaluation ». La situation de référence reste ; l'évaluation s'affiche à côté.

> Une erreur de saisie se corrige avec « Corriger », à côté de l'évaluation. La situation de référence reste la référence.

![L'ajout d'une évaluation de suivi.](images/maturite-ajouter-ordinateur.png)

*L'ajout d'une évaluation de suivi.*

### Corriger le diagnostic

1. Sur le profil, touchez « Corriger le diagnostic ».
2. Une contrainte ou un élément par ligne ; pour chaque priorité, le domaine, la thématique, la modalité et l'indicateur de suivi.
3. Touchez « Enregistrer la correction ».

![La correction du diagnostic.](images/diagnostic-corriger-ordinateur.png)

*La correction du diagnostic.*

### Importer les plans et les fiches du diagnostic

1. Ouvrez « Import ».
2. Pour les plans : téléchargez le modèle Excel, remplissez-le, puis importez-le.
3. Pour les fiches du diagnostic : touchez « Importer les fiches du diagnostic » et choisissez le document Word des fiches.
4. Lisez l'aperçu : chaque fiche, la coopérative qu'elle met à jour ou crée. Puis confirmez.

> Rien n'est enregistré avant la confirmation. Une coopérative déjà présente est reconnue par son nom, avec ou sans accents ; la fiche qu'elle a déjà fait confirmer n'est pas écrasée.

![L'import des plans d'engagement.](images/import-ordinateur.png)

*L'import des plans d'engagement.*

![L'import des fiches du diagnostic.](images/import-fiches-ordinateur.png)

*L'import des fiches du diagnostic.*

### Les alertes

Retards, échéances proches, coopératives sans visite, stocks bas, fortes variations de prix. Les agences les reçoivent aussi dans le courriel du lundi.

![Les alertes.](images/alertes-ordinateur.png)

*Les alertes.*

### Les stocks

1. Ouvrez « Stocks » : chaque magasin, ses articles et leur solde.
2. Ouvrez un article pour sa fiche de stock : entrées, sorties, solde, à imprimer ou à télécharger.

![Les stocks des magasins.](images/stocks-ordinateur.png)

*Les stocks des magasins.*

![La fiche de stock d'un article.](images/fiche-de-stock-ordinateur.png)

*La fiche de stock d'un article.*

### Les prix des marchés

1. Ouvrez « Prix » : le relevé de la semaine, marché par marché, avec les variations.
2. Touchez « Saisir un relevé » pour le relevé de la semaine, ou importez un fichier.

![Les prix des marchés.](images/prix-ordinateur.png)

*Les prix des marchés.*

### Nutrition : séances, messages et conseils

1. Ouvrez « Nutrition » : les séances de sensibilisation tenues avec chaque coopérative.
2. « Messages SBCC » : les messages clés, avec leur photo et leur audio, à montrer pendant une causerie.
3. « Conseils » : les conseils agricoles du mois, par filière, avec photo, audio ou vidéo.
4. « Contenus » : les messages et conseils proposés par les agences ; publiez-les ou renvoyez-les.

![Les messages de sensibilisation.](images/messages-sbcc-ordinateur.png)

*Les messages de sensibilisation.*

![Les contenus proposés par les agences, à valider.](images/contenus-ordinateur.png)

*Les contenus proposés par les agences, à valider.*

### Les ressources du projet

1. Ouvrez « Ressources du projet » : document de projet, évaluations, fiches d'information, rapports, articles.
2. Touchez « Ajouter une ressource » : un fichier ou un lien, un titre, un type, une date. Elle est publiée tout de suite.
3. Une ressource proposée par une agence attend dans « À valider » : publiez-la ou renvoyez-la.

![Les ressources du projet, côté coordination.](images/ressources-coordination-ordinateur.png)

*Les ressources du projet, côté coordination.*

### Comptes et accès

1. Ouvrez « Comptes et accès » (super administrateur).
2. Touchez « Créer un compte » : le profil, l'identifiant (numéro de téléphone ou adresse de courriel).
3. La page suivante montre un code de premier accès : donnez-le à la personne.
4. Un compte se désactive et se réactive ; rien n'est effacé.

![Les comptes et leurs accès.](images/acces-ordinateur.png)

*Les comptes et leurs accès.*

![La création d'un compte.](images/compte-ajouter-admin-ordinateur.png)

*La création d'un compte.*

### La liaison avec Kobo

Dans le menu, « Liaison Kobo » montre les formulaires Kobo, les soumissions lues et le journal des échanges. Touchez « Synchroniser maintenant » pour lire les dernières soumissions. Sur le site de test, « Formulaire Kobo » remplace le téléphone de l'agent, pour s'exercer ; il n'existe pas sur le site de production.

![La liaison avec Kobo.](images/synchronisation-ordinateur.png)

*La liaison avec Kobo.*

### La sauvegarde

Le super administrateur ouvre « Sauvegarde » et touche « Télécharger une sauvegarde ». Faites-le chaque semaine et gardez le fichier en lieu sûr.

![La sauvegarde.](images/sauvegarde-admin-ordinateur.png)

*La sauvegarde.*

## 5. Les agences et le MINADER

Les agences des Nations unies, le MINADER et les autres institutions voient les mêmes écrans que la coordination, en lecture. Un administrateur d'agence propose aussi des contenus et des ressources, publiés après validation de la coordination.

### L'accueil et le tableau de bord

1. Connectez-vous avec votre adresse de courriel.
2. L'accueil résume chaque module ; le tableau de bord a les mêmes filtres que pour la coordination.
3. Touchez « Télécharger (Excel) » pour emporter les chiffres.

![L'accueil d'une agence.](images/agence-accueil-ordinateur.png)

*L'accueil d'une agence.*

![Le tableau de bord, en lecture.](images/agence-tableau-de-bord-ordinateur.png)

*Le tableau de bord, en lecture.*

### Le profil d'une coopérative

1. Ouvrez une coopérative, onglet « Profil et diagnostic ».
2. Lisez la situation de référence, le suivi et les besoins de la coopérative.

![Le profil d'une coopérative, en lecture.](images/agence-profil-ordinateur.png)

*Le profil d'une coopérative, en lecture.*

### Les ressources du projet

1. Ouvrez « Ressources du projet ».
2. Cherchez par type ou par mot, avec ou sans accents.
3. Ouvrez un document ou un lien.

![Les ressources du projet.](images/ressources-ordinateur.png)

*Les ressources du projet.*

### Proposer une ressource, un message ou un conseil (administrateur d'agence)

1. Ouvrez « Ressources du projet », puis « Proposer une ressource » ; ou « Messages SBCC » et « Conseils » pour un contenu.
2. Remplissez le formulaire et joignez le fichier, la photo, l'audio ou la vidéo.
3. Envoyez : la proposition attend la validation de la coordination, puis elle est publiée au nom de votre agence.

![La proposition d'une ressource.](images/ressource-ajouter-ordinateur.png)

*La proposition d'une ressource.*

![La proposition d'un message de sensibilisation.](images/agence-message-ajouter-ordinateur.png)

*La proposition d'un message de sensibilisation.*

### Le courriel du lundi

Chaque lundi matin, un résumé part aux équipes et aux agences : avancement, alertes, ce qui a changé dans la semaine.

## 6. Les agents de terrain

L'agent de terrain du partenaire consulte les coopératives qu'il suit. Il ne saisit rien dans l'application : la coopérative met à jour, la coordination confirme.

### Consulter ses coopératives

1. Connectez-vous : l'accueil montre les coopératives de votre partenaire.
2. Ouvrez une coopérative : plan, visites, stock, fiche, profil et diagnostic.
3. « Déclarations » montre ce que les coopératives ont déclaré et ce qui attend la coordination.

![L'accueil d'un agent de terrain.](images/agent-accueil-ordinateur.png)

*L'accueil d'un agent de terrain.*

![Les déclarations des coopératives suivies.](images/declarations-ordinateur.png)

*Les déclarations des coopératives suivies.*

## 7. Les coopératives (sur le téléphone)

L'administrateur de la coopérative (une personne désignée) met à jour les informations de sa coopérative. Les membres lisent. Les onglets du bas : Coopérative, Mon plan, Stock, Prix, Plus.

### L'accueil de la coopérative

1. En tête, « À faire » : ce qui attend la coopérative.
2. « Saisir » : déclarer l'avancement, une entrée ou une sortie de stock, un document.
3. Plus bas : la fiche de la coopérative, son suivi, ses documents, ses membres.

![L'accueil d'une coopérative.](images/coop-accueil-telephone.png)

*L'accueil d'une coopérative.*

### Mon plan

1. Touchez « Mon plan ».
2. Chaque engagement s'affiche avec son état : réalisé, en cours, en retard, pas commencé.
3. Plus bas, « Pistes du diagnostic » rappelle les besoins relevés par le diagnostic.

> Les pistes du diagnostic aident à élaborer le plan d'engagement. C'est la coopérative qui choisit ses engagements.

![Le plan de la coopérative.](images/coop-mon-plan-telephone.png)

*Le plan de la coopérative.*

### Déclarer l'avancement d'un engagement

1. Dans « Mon plan », touchez l'engagement.
2. Touchez « Déclarer l'avancement ».
3. Indiquez où en est l'engagement et ajoutez une photo comme preuve.
4. Envoyez : la déclaration attend la vérification de la coordination.

![La déclaration de l'avancement.](images/declarer-telephone.png)

*La déclaration de l'avancement.*

![Une déclaration qui attend la coordination.](images/declaration-en-attente-coop-telephone.png)

*Une déclaration qui attend la coordination.*

### Le stock du magasin

1. Touchez « Stock » : le solde de chaque article.
2. Touchez « Entrée de stock » ou « Sortie de stock ».
3. Choisissez l'article, la quantité, la date, puis enregistrez.

> Une sortie plus grande que le solde est refusée, avec le solde du jour.

![Le stock du magasin.](images/coop-stock-telephone.png)

*Le stock du magasin.*

![Une entrée de stock.](images/coop-entree-telephone.png)

*Une entrée de stock.*

### Les prix, les conseils et les alertes

1. « Prix » : les prix de la semaine sur les marchés proches.
2. Dans « Plus », « Conseils » : les conseils agricoles du mois pour votre filière, à lire ou à écouter.
3. Dans « Plus », « Alertes » : ce qui demande votre attention.

![Les prix des marchés.](images/coop-prix-telephone.png)

*Les prix des marchés.*

![Les conseils du mois.](images/coop-conseils-telephone.png)

*Les conseils du mois.*

### Mettre à jour la fiche de la coopérative

1. À l'accueil, dans « Fiche de la coopérative », touchez « Mettre à jour la fiche ».
2. Corrigez ce qui a changé : identification, membres, compte bancaire, plan de production…
3. Écrivez un mot pour la coordination, puis envoyez.
4. La mise à jour compte dès que la coordination la confirme.

![La mise à jour de la fiche.](images/coop-fiche-telephone.png)

*La mise à jour de la fiche.*

### Le profil et le diagnostic

1. À l'accueil, touchez « Profil de maturité et diagnostic ».
2. Lisez la note de chaque domaine, la situation de référence et le suivi, les atouts et les points à renforcer.
3. Plus bas : les besoins et la programmation proposée par le diagnostic.

![Le profil de la coopérative.](images/coop-profil-telephone.png)

*Le profil de la coopérative.*

### Les documents

1. À l'accueil, touchez « Ajouter un document ».
2. Choisissez le type (statuts, procès-verbal, rapport…), la date, puis le fichier ou une photo.
3. Tous les membres le voient dans « Documents de la coopérative ».

![L'ajout d'un document.](images/document-ajouter-coop-telephone.png)

*L'ajout d'un document.*

### Les membres et leurs accès

1. À l'accueil, touchez « Membres et accès ».
2. Acceptez une demande d'accès, ou touchez « Ajouter un membre » avec son numéro de téléphone.
3. Donnez au membre son code de premier accès.

![Les membres et leurs accès.](images/membres-coop-telephone.png)

*Les membres et leurs accès.*

### Plus

L'onglet « Plus » regroupe les conseils, les alertes, les documents, le mot de passe et le numéro vert du PAM, le 8099.

![L'onglet « Plus ».](images/coop-plus-telephone.png)

*L'onglet « Plus ».*

### Ce que voit un membre

Un membre lit sa coopérative : plan, visites, stocks, prix, conseils, documents, profil. Il ne change rien.

![L'accueil d'un membre.](images/membre-accueil-telephone.png)

*L'accueil d'un membre.*

## 8. En cas de problème

Les situations les plus courantes.

### Questions fréquentes

- Je ne peux plus me connecter : demandez un nouveau code à l'administrateur de votre coopérative ou à la coordination.
- Le téléphone n'a pas de réseau : continuez ; ce que vous saisissez part au retour du réseau.
- Un chiffre de ma fiche est faux : mettez la fiche à jour ; la coordination confirme. Si c'est urgent, appelez la coordination.
- Une page affiche « Accès refusé » : votre profil ne donne pas cette page. Demandez à la coordination.
- Pour une plainte ou une suggestion : le numéro vert du PAM, le 8099, gratuit.
