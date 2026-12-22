r"""Guides d'utilisation : le guide pas à pas de chaque fonction (ordinateur et téléphone, installation comprise) et
le module de formation des coopératives. Les images viennent du site de test (outils/captures.py), jamais du site
de production : les coopératives et les chiffres y sont inventés.

    .venv\Scripts\python.exe outils\captures.py
    .venv\Scripts\python.exe outils\generer_guides.py

Écrit docs/guides/ : GUIDE_UTILISATION.md et .docx, FORMATION_COOPERATIVES.md et .docx, et images/ (les captures
utilisées, réduites pour le dépôt public). Aucun mot de passe ni aucune adresse de site dans ces documents :
le formateur les donne à part.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from outils.generer_documents import (  # noqa: E402  (prépare Django)
    CAPTURES, DOCS, MUTED, bullets, fr, heading, new_document, para, table)
from docx.shared import Cm, Pt  # noqa: E402
from PIL import Image  # noqa: E402

from core.brand import SLOGAN  # noqa: E402
from core.programme import FEEDBACK_LINE  # noqa: E402

GUIDES = DOCS / "guides"
IMAGES = GUIDES / "images"
PHONE_SUFFIX, COMPUTER_SUFFIX = "-telephone", "-ordinateur"
PHONE_WIDTH_CM, COMPUTER_WIDTH_CM = 6.2, 16.0
COMPUTER_IMAGE_WIDTH, COMPUTER_IMAGE_HEIGHT = 1100, 1250  # une capture d'ordinateur réduite, coupée sous le haut
FOOTER = "ConvergeFood. Images du site de test (orange) : coopératives et chiffres inventés."
TEST_SITE_NOTE = ("Les images viennent du site de test, celui des formations, reconnaissable à sa couleur orange : les "
                  "coopératives, les comptes et les chiffres y sont inventés. Le site de production a les mêmes "
                  "écrans, en bleu, avec les vraies données.")


@dataclass(frozen=True)
class Figure:
    name: str  # nom de la capture, sans « .png » : « coop-accueil-telephone »
    caption: str

    @property
    def phone(self) -> bool:
        return self.name.endswith(PHONE_SUFFIX)


@dataclass(frozen=True)
class Task:
    title: str
    intro: str = ""
    steps: tuple[str, ...] = ()
    figures: tuple[Figure, ...] = ()
    notes: tuple[str, ...] = ()
    numbered: bool = True  # des étapes à suivre dans l'ordre ; sinon, une simple liste


@dataclass(frozen=True)
class Chapter:
    title: str
    intro: str
    tasks: tuple[Task, ...]


@dataclass(frozen=True)
class Guide:
    filename: str  # sans extension
    title: str
    subtitle: str
    chapters: tuple[Chapter, ...]


# --- Guide d'utilisation --------------------------------------------------------------------------------------------

START = Chapter("1. Avant de commencer", "ConvergeFood suit les plans d'engagement des coopératives et des petites "
                "entreprises agricoles de l'Extrême-Nord, de l'Adamaoua et de l'Est : leurs engagements, leurs stocks, "
                "les prix des marchés, la nutrition, les conseils agricoles et leur profil. " + TEST_SITE_NOTE, (
    Task("Ce qu'il faut", numbered=False, steps=(
        "Un téléphone Android ou un iPhone, ou un ordinateur, avec Chrome, Safari, Edge ou Firefox.",
        "L'adresse du site, donnée par la coordination.",
        "Un identifiant : un numéro de téléphone pour une coopérative, une adresse de courriel pour une agence ou "
        "une institution.",
        "Une connexion, même lente : le site est pensé pour la 3G. Les pages déjà ouvertes restent lisibles sans "
        "réseau.",
    )),
    Task("Qui fait quoi", intro="Chaque compte a un profil. Le profil décide de ce que la personne voit et de ce "
         "qu'elle peut changer. La coopérative met à jour ses informations ; la coordination confirme, valide et "
         "corrige une erreur ; les agences et le MINADER consultent ; les agents de terrain consultent."),
    Task("Votre parcours, selon votre profil", numbered=False, intro="Le chemin de la première semaine. Les "
         "chiffres entre parenthèses renvoient aux chapitres de ce guide.", steps=(
        "Coordination : premier accès avec le code (2) ; importer les plans et les fiches du diagnostic (4) ; créer "
        "les comptes et l'administrateur de chaque coopérative (4) ; chaque jour, « À traiter » (4) ; chaque "
        "semaine, une sauvegarde (4).",
        "Agence, MINADER ou autre institution : se connecter avec son adresse de courriel (2) ; le tableau de bord et "
        "ses filtres (5) ; le profil des coopératives (5) ; les ressources du projet (5) ; le courriel du lundi (5).",
        "Administrateur d'agence : en plus, proposer des messages, des conseils et des ressources, publiés après "
        "validation de la coordination (5).",
        "Agent de terrain : se connecter (2) ; installer l'application (3) ; consulter ses coopératives (6).",
        "Administrateur de la coopérative : premier accès avec le code (2) ; installer l'application (3) ; vérifier "
        "la fiche et lire le profil (7) ; déclarer l'avancement avec une photo (7) ; tenir le stock (7) ; donner "
        "l'accès aux membres (7).",
        "Membre de la coopérative : demander l'accès (2) ; installer l'application (3) ; lire sa coopérative (7).",
    )),
))

SIGN_IN = Chapter("2. Se connecter", "La même page sert sur ordinateur et sur téléphone.", (
    Task("Le premier accès, avec un code", intro="Un nouveau compte n'a pas encore de mot de passe. La personne "
         "reçoit un code de premier accès, de la coordination ou de l'administrateur de sa coopérative.", steps=(
        "Ouvrez l'adresse du site.",
        "Touchez « Entrer un code ».",
        "Tapez votre identifiant, puis le code reçu.",
        "Choisissez votre mot de passe et tapez-le deux fois. Vous êtes connecté.",
    ), figures=(Figure("connexion-telephone", "La page de connexion sur un téléphone."),
                Figure("code-telephone", "Le premier accès avec un code."))),
    Task("Les fois suivantes", steps=(
        "Tapez votre identifiant et votre mot de passe.",
        "Touchez « Se connecter ».",
    ), notes=("Après cinq essais ratés, l'identifiant attend un quart d'heure avant un nouvel essai.",)),
    Task("Mot de passe oublié", steps=(
        "Demandez un nouveau code à l'administrateur de votre coopérative ou à la coordination.",
        "Si votre compte a une adresse de courriel, vous pouvez aussi recevoir le code par courriel, depuis la page "
        "« Entrer un code ».",
        "Entrez le code, puis choisissez un nouveau mot de passe.",
    )),
    Task("Demander un accès (membre d'une coopérative)", steps=(
        "Sur la page de connexion, touchez « Demander un accès ».",
        "Remplissez le formulaire : votre coopérative, votre numéro de téléphone.",
        "L'administrateur de votre coopérative reçoit la demande et vous donne l'accès.",
    ), figures=(Figure("demander-un-acces-telephone", "La demande d'accès d'un membre."),)),
    Task("Choisir la langue : français ou anglais", intro="Le site s'affiche en français ou en anglais. Le "
         "français est la langue de départ.", steps=(
        "Sur la page de connexion, touchez « English » : la page passe en anglais.",
        "Une fois connecté, le même choix se trouve dans le menu du compte.",
        "Touchez « Français » pour revenir au français.",
    ), figures=(Figure("connexion-anglais-telephone", "La page de connexion en anglais."),),
         notes=("Le choix suit le compte sur tous ses appareils. Les courriels (code de premier accès, résumé du "
                "lundi) arrivent dans la langue choisie.",
                "Les données saisies (noms, commentaires, messages des agences) et les formulaires Kobo restent en "
                "français.")),
    Task("Le numéro vert", intro=f"Une plainte, une suggestion, une question : appelez le numéro vert du PAM, le "
         f"{FEEDBACK_LINE}. L'appel est gratuit. Le numéro est sur la page de connexion et, pour les coopératives, "
         "dans « Plus »."),
))

INSTALL = Chapter("3. Installer l'application sur le téléphone", "L'application s'installe depuis le site, sans "
                  "magasin d'applications. Elle prend très peu de place et se met à jour toute seule.", (
    Task("Sur Android (Chrome)", steps=(
        "Ouvrez le site dans Chrome et connectez-vous.",
        "Une barre propose « Installer l'application sur ce téléphone » : touchez « Installer ». Si la barre "
        "n'apparaît pas, ouvrez le menu ⋮ en haut à droite et touchez « Installer l'application » ou « Ajouter à "
        "l'écran d'accueil ».",
        "Confirmez. L'icône ConvergeFood apparaît sur l'écran d'accueil du téléphone : bleue pour le site de "
        "production, orange et nommée « Test ConvergeFood » pour le site de test.",
        "Ouvrez désormais ConvergeFood depuis cette icône, comme une autre application.",
    )),
    Task("Sur iPhone (Safari)", steps=(
        "Ouvrez le site dans Safari et connectez-vous. La barre « Installer l'application sur ce téléphone » "
        "rappelle le geste.",
        "Touchez le bouton Partager (le carré avec une flèche vers le haut).",
        "Touchez « Sur l'écran d'accueil », puis « Ajouter ».",
    )),
    Task("Sans réseau", intro="Les pages déjà ouvertes avec du réseau restent lisibles sans réseau. Une saisie faite "
         "sans réseau (une déclaration, une entrée de stock…) est gardée sur le téléphone, puis envoyée toute seule "
         "dès que le réseau revient.", figures=(
        Figure("hors-ligne-telephone", "Sans réseau : la page qui s'affiche quand une page n'a jamais été ouverte."),
        Figure("envoi-garde-telephone", "Une saisie gardée sur le téléphone, envoyée au retour du réseau."))),
    Task("Les mises à jour", intro="Il n'y a rien à faire : quand le site change, le téléphone prend la nouvelle "
         "version tout seul, dès qu'il retrouve le réseau. Pas besoin de réinstaller l'application."),
    Task("Bien travailler en 3G", numbered=False, steps=(
        "Ouvrez les pages dont vous aurez besoin quand le réseau est bon : elles restent lisibles ensuite, sans "
        "réseau.",
        "Une saisie faite sans réseau part toute seule au retour du réseau : ne la refaites pas, elle arriverait "
        "deux fois.",
        "Ouvrez l'application depuis son icône plutôt que depuis le navigateur : elle s'ouvre plus vite.",
        "Gardez le téléphone à jour et assez de place libre pour les photos des preuves.",
    )),
))

COORDINATION = Chapter("4. La coordination (super administrateur et sous-bureau)", "La coordination suit toutes "
                       "les coopératives. Elle confirme ce que les coopératives envoient, valide ce que les agences "
                       "proposent et corrige une erreur. Ces pages s'utilisent surtout sur ordinateur.", (
    Task("L'accueil et « À traiter »", steps=(
        "Connectez-vous : l'accueil s'ouvre.",
        "En tête, « À traiter » liste ce qui attend une décision : visites reçues de Kobo, déclarations "
        "d'avancement, mises à jour de fiches, contenus et ressources proposés par les agences.",
        "Touchez une ligne pour ouvrir la page où décider.",
    ), figures=(Figure("accueil-ordinateur", "L'accueil de la coordination."),)),
    Task("Le tableau de bord", steps=(
        "Dans le menu, ouvrez « Tableau de bord ».",
        "Choisissez les filtres : région, partenaire, filière, coopérative, domaine, mois.",
        "Lisez la part des engagements réalisés, ce qui est à surveiller, puis la ligne de chaque coopérative : une "
        "case par engagement.",
        "Touchez « Télécharger les données (Excel) » pour emporter les chiffres.",
    ), figures=(Figure("tableau-de-bord-ordinateur", "Le tableau de bord."),)),
    Task("Le plan d'une coopérative", steps=(
        "Dans le menu, ouvrez « Coopératives », puis une coopérative.",
        "Chaque case est un engagement : réalisé, en cours, en retard ou pas commencé.",
        "Ouvrez un engagement pour voir ses visites, ses photos et ses déclarations.",
        "Les onglets en haut mènent aux visites, au stock, à la nutrition, à la fiche et au profil de la "
        "coopérative.",
    ), figures=(Figure("plan-espoir-ordinateur", "Le plan d'une coopérative."),
                Figure("engagement-esp-07-ordinateur", "Un engagement, avec sa déclaration à vérifier."))),
    Task("Valider les visites reçues de Kobo", steps=(
        "Ouvrez « Visites à valider ».",
        "Lisez chaque visite et ses photos.",
        "Touchez « Valider », « Mettre en attente » ou « Refuser ». Le statut repart dans Kobo ; une visite refusée "
        "ne compte plus dans les chiffres.",
        "Une déclaration de coopérative que la coordination a confirmée n'y figure pas : sa confirmation vaut "
        "validation, et le statut est déjà écrit dans Kobo.",
    ), figures=(Figure("validation-kobo-ordinateur", "Les visites reçues de Kobo."),)),
    Task("Vérifier une déclaration d'avancement", steps=(
        "Ouvrez « Déclarations ».",
        "Lisez ce que la coopérative déclare et regardez la preuve jointe.",
        "Touchez « Confirmer », ou « Renvoyer » avec une remarque qui dit quoi corriger.",
    ), figures=(Figure("declarations-pam-ordinateur", "Les déclarations à vérifier."),)),
    Task("Confirmer la mise à jour d'une fiche", steps=(
        "Ouvrez « Mises à jour ».",
        "Chaque ligne montre l'ancienne valeur et la nouvelle.",
        "Touchez « Confirmer et envoyer dans Kobo » : la fiche change. Ou « Renvoyer », avec une remarque.",
    ), figures=(Figure("mises-a-jour-ordinateur", "Les mises à jour envoyées par les coopératives."),)),
    Task("Corriger une erreur dans une fiche", steps=(
        "Ouvrez la coopérative, onglet « Fiche et documents ».",
        "Touchez « Corriger la fiche ».",
        "Corrigez la valeur fausse, écrivez en une ligne ce qui est corrigé, puis touchez « Enregistrer la "
        "correction ».",
    ), figures=(Figure("fiche-corriger-ordinateur", "La correction d'une fiche par la coordination."),),
         notes=("Le changement compte tout de suite et reste dans l'historique des mises à jour. Si la coopérative "
                "a envoyé une mise à jour, confirmez-la ou renvoyez-la d'abord.",)),
    Task("Le profil et le diagnostic d'une coopérative", intro="Le profil vient des fiches du diagnostic des "
         "coopératives : dix domaines notés sur 100, la situation de référence, puis chaque évaluation de suivi, "
         "à côté, avec l'écart.", steps=(
        "Ouvrez la coopérative, onglet « Profil et diagnostic ».",
        "Lisez l'indice global, la note de chaque domaine, les atouts et les points à renforcer.",
        "Plus bas : les contraintes, les éléments complémentaires, les besoins et la programmation proposée.",
    ), figures=(Figure("profil-cooperative-ordinateur", "Le profil de maturité, la référence et le suivi."),)),
    Task("Ajouter une évaluation de suivi", steps=(
        "Sur le profil, touchez « Ajouter une évaluation ».",
        "Indiquez la date, la source, et notez les dix domaines de 0 à 100. L'indice global est facultatif.",
        "Touchez « Enregistrer l'évaluation ». La situation de référence reste ; l'évaluation s'affiche à côté.",
    ), figures=(Figure("maturite-ajouter-ordinateur", "L'ajout d'une évaluation de suivi."),),
         notes=("Une erreur de saisie se corrige avec « Corriger », à côté de l'évaluation. La situation de "
                "référence reste la référence.",)),
    Task("Corriger le diagnostic", steps=(
        "Sur le profil, touchez « Corriger le diagnostic ».",
        "Une contrainte ou un élément par ligne ; pour chaque priorité, le domaine, la thématique, la modalité et "
        "l'indicateur de suivi.",
        "Touchez « Enregistrer la correction ».",
    ), figures=(Figure("diagnostic-corriger-ordinateur", "La correction du diagnostic."),)),
    Task("Importer les plans et les fiches du diagnostic", steps=(
        "Dans le menu, ouvrez « Coopératives », puis touchez « Importer des plans ».",
        "Pour les plans : téléchargez le modèle Excel, remplissez-le, puis importez-le.",
        "Pour les fiches du diagnostic : touchez « Importer les fiches du diagnostic » et choisissez le document "
        "Word des fiches.",
        "Lisez l'aperçu : chaque fiche, la coopérative qu'elle met à jour ou crée. Puis confirmez.",
    ), figures=(Figure("import-ordinateur", "L'import des plans d'engagement."),
                Figure("import-fiches-ordinateur", "L'import des fiches du diagnostic.")),
         notes=("Rien n'est enregistré avant la confirmation. Une coopérative déjà présente est reconnue par son nom, "
                "avec ou sans accents ; la fiche qu'elle a déjà fait confirmer n'est pas écrasée.",)),
    Task("Les alertes", intro="Retards, échéances proches, coopératives sans visite, stocks bas, fortes variations "
         "de prix. Les agences les reçoivent aussi dans le courriel du lundi.",
         figures=(Figure("alertes-ordinateur", "Les alertes."),)),
    Task("Les stocks", steps=(
        "Ouvrez « Stocks » : chaque magasin, ses articles et leur solde.",
        "Ouvrez un article pour sa fiche de stock : entrées, sorties, solde, à imprimer ou à télécharger.",
    ), figures=(Figure("stocks-ordinateur", "Les stocks des magasins."),
                Figure("fiche-de-stock-ordinateur", "La fiche de stock d'un article."))),
    Task("Les prix des marchés", steps=(
        "Ouvrez « Prix » : le relevé de la semaine, marché par marché, avec les variations.",
        "Touchez « Saisir un relevé » pour le relevé de la semaine, ou importez un fichier.",
    ), figures=(Figure("prix-ordinateur", "Les prix des marchés."),)),
    Task("Nutrition : séances, messages et conseils", steps=(
        "Ouvrez « Nutrition » : les séances de sensibilisation tenues avec chaque coopérative.",
        "« Messages SBCC » : les messages clés, avec leur photo et leur audio, à montrer pendant une causerie.",
        "« Conseils » : les conseils agricoles du mois, par filière, avec photo, audio ou vidéo.",
        "« Contenus » : les messages et conseils proposés par les agences ; publiez-les ou renvoyez-les.",
    ), figures=(Figure("messages-sbcc-ordinateur", "Les messages de sensibilisation."),
                Figure("contenus-ordinateur", "Les contenus proposés par les agences, à valider."))),
    Task("Les ressources du projet", steps=(
        "Ouvrez « Ressources du projet » : document de projet, évaluations, fiches d'information, rapports, "
        "articles.",
        "Touchez « Ajouter une ressource » : un fichier ou un lien, un titre, un type, une date. Elle est publiée "
        "tout de suite.",
        "Une ressource proposée par une agence attend dans « À valider » : publiez-la ou renvoyez-la.",
    ), figures=(Figure("ressources-coordination-ordinateur", "Les ressources du projet, côté coordination."),)),
    Task("Comptes et accès", steps=(
        "Ouvrez « Comptes et accès » (super administrateur).",
        "Touchez « Créer un compte » : choisissez le profil, puis l'identifiant : le numéro de téléphone pour une "
        "coopérative, l'adresse de courriel pour une agence ou une institution.",
        "Pour une coopérative, choisissez le profil « Administrateur de la coopérative » et la coopérative : une "
        "seule personne par coopérative met à jour ses informations.",
        "La page suivante montre un code de premier accès : donnez-le à la personne, de vive voix ou par SMS. Il ne "
        "sert qu'une fois.",
        "Mot de passe oublié : sur la ligne du compte, touchez « Donner un code ».",
        "Une personne quitte le projet : touchez « Désactiver ». Rien n'est effacé ; « Réactiver » lui rend l'accès.",
        "« Journal des accès » dit qui a créé, désactivé ou réactivé un compte, donné ou retiré un accès, donné un "
        "code, et quand.",
    ), figures=(Figure("acces-ordinateur", "Les comptes et leurs accès."),
                Figure("compte-ajouter-admin-ordinateur", "La création d'un compte."))),
    Task("La liaison avec Kobo", intro="Kobo garde chaque saisie du terrain. Chacun saisit dans ConvergeFood avec "
         "son identifiant et selon ses droits : la plateforme transmet à Kobo, et Kobo renvoie aussitôt chaque "
         "nouvelle soumission au site (réception en direct). Personne n'a besoin d'un compte Kobo.", steps=(
        "Ouvrez « Liaison Kobo » dans le menu : chaque formulaire, ses soumissions et le journal des échanges.",
        "Touchez « Tester la connexion » : chaque formulaire doit être trouvé, avec ses questions.",
        "Un formulaire qui n'a encore rien à proposer attend : le suivi des engagements attend le premier plan "
        "d'engagement.",
        "Après un changement de liste (une coopérative, un engagement, un article, un marché, un message publié), "
        "touchez « Mettre à jour les formulaires dans Kobo » : les téléphones reçoivent les nouvelles listes.",
        "« Synchroniser maintenant » relit tout Kobo : utile seulement pour rattraper une soumission qui ne serait "
        "pas arrivée.",
    ), notes=("Sur le site de test, Kobo est simulé : le « Formulaire Kobo simulé » pose les mêmes questions que le "
              "vrai formulaire, pour s'exercer. Il n'existe pas sur le site de production.",),
         figures=(Figure("synchronisation-ordinateur", "La liaison avec Kobo."),)),
    Task("La sauvegarde", intro="Le super administrateur ouvre « Sauvegarde » et touche « Télécharger une "
         "sauvegarde ». Faites-le chaque semaine et gardez le fichier en lieu sûr.",
         figures=(Figure("sauvegarde-admin-ordinateur", "La sauvegarde."),)),
))

AGENCIES = Chapter("5. Les agences et le MINADER", "Les agences des Nations unies, le MINADER et les autres "
                   "institutions voient les mêmes écrans que la coordination, en lecture. Un administrateur d'agence "
                   "propose aussi des contenus et des ressources, publiés après validation de la coordination.", (
    Task("L'accueil et le tableau de bord", steps=(
        "Connectez-vous avec votre adresse de courriel.",
        "L'accueil résume chaque module ; le tableau de bord a les mêmes filtres que pour la coordination.",
        "Touchez « Télécharger les données (Excel) » pour emporter les chiffres.",
    ), figures=(Figure("agence-accueil-ordinateur", "L'accueil d'une agence."),
                Figure("agence-tableau-de-bord-ordinateur", "Le tableau de bord, en lecture."))),
    Task("Lire le site en anglais", steps=(
        "Sur la page de connexion, ou dans le menu du compte, touchez « English ».",
        "Menus, tableaux, graphiques, exports Excel et courriels passent en anglais.",
        "Le choix suit votre compte sur tous vos appareils ; « Français » revient au français.",
    ), figures=(Figure("agence-tableau-de-bord-anglais-ordinateur", "Le tableau de bord en anglais."),),
         notes=("Les données saisies (noms, commentaires, messages) et les formulaires Kobo restent en français.",)),
    Task("Le profil d'une coopérative", steps=(
        "Ouvrez une coopérative, onglet « Profil et diagnostic ».",
        "Lisez la situation de référence, le suivi et les besoins de la coopérative.",
    ), figures=(Figure("agence-profil-ordinateur", "Le profil d'une coopérative, en lecture."),)),
    Task("Les ressources du projet", steps=(
        "Ouvrez « Ressources du projet ».",
        "Cherchez par type ou par mot, avec ou sans accents.",
        "Ouvrez un document ou un lien.",
    ), figures=(Figure("ressources-ordinateur", "Les ressources du projet."),)),
    Task("Proposer une ressource, un message ou un conseil (administrateur d'agence)", steps=(
        "Ouvrez « Ressources du projet », puis « Proposer une ressource » ; ou « Messages SBCC » et « Conseils » "
        "pour un contenu.",
        "Remplissez le formulaire et joignez le fichier, la photo, l'audio ou la vidéo.",
        "Envoyez : la proposition attend la validation de la coordination, puis elle est publiée au nom de votre "
        "agence.",
    ), figures=(Figure("ressource-ajouter-ordinateur", "La proposition d'une ressource."),
                Figure("agence-message-ajouter-ordinateur", "La proposition d'un message de sensibilisation."))),
    Task("Le courriel du lundi", intro="Chaque lundi matin, un résumé part aux équipes et aux agences : avancement, "
         "alertes, ce qui a changé dans la semaine."),
))

AGENTS = Chapter("6. Les agents de terrain", "L'agent de terrain du partenaire consulte les coopératives qu'il suit. "
                 "Il ne saisit rien dans l'application : la coopérative met à jour, la coordination confirme.", (
    Task("Consulter ses coopératives", steps=(
        "Connectez-vous : l'accueil montre les coopératives de votre partenaire.",
        "Ouvrez une coopérative : plan, visites, stock, fiche, profil et diagnostic.",
        "« Déclarations » montre ce que les coopératives ont déclaré et ce qui attend la coordination.",
    ), figures=(Figure("agent-accueil-ordinateur", "L'accueil d'un agent de terrain."),
                Figure("declarations-ordinateur", "Les déclarations des coopératives suivies."))),
))

COOPERATIVES = Chapter("7. Les coopératives (sur le téléphone)", "L'administrateur de la coopérative (une personne "
                       "désignée) met à jour les informations de sa coopérative. Les membres lisent. Les onglets du "
                       "bas : Coopérative, Mon plan, Stock, Prix, Plus.", (
    Task("L'accueil de la coopérative", steps=(
        "En tête, « À faire » : ce qui attend la coopérative.",
        "« Saisir » : déclarer l'avancement, une entrée ou une sortie de stock, un document.",
        "Plus bas : la fiche de la coopérative, son suivi, ses documents, ses membres.",
    ), figures=(Figure("coop-accueil-telephone", "L'accueil d'une coopérative."),)),
    Task("Votre coopérative, et elle seule", intro="Le compte d'une coopérative, administrateur ou membre, ne montre "
         "que cette coopérative : accueil, plan, stocks, prix, alertes, documents et tableau de bord. Les autres "
         "coopératives n'y apparaissent jamais.", figures=(
        Figure("coop-tableau-de-bord-telephone", "Le tableau de bord du compte d'une coopérative : sa coopérative "
               "seulement."),)),
    Task("Mon plan", steps=(
        "Touchez « Mon plan ».",
        "Chaque engagement s'affiche avec son état : réalisé, en cours, en retard, pas commencé.",
        "Plus bas, « Pistes du diagnostic » rappelle les besoins relevés par le diagnostic.",
    ), figures=(Figure("coop-mon-plan-telephone", "Le plan de la coopérative."),),
         notes=("Les pistes du diagnostic aident à élaborer le plan d'engagement. C'est la coopérative qui choisit "
                "ses engagements.",)),
    Task("Déclarer l'avancement d'un engagement", steps=(
        "Dans « Mon plan », touchez l'engagement.",
        "Touchez « Déclarer l'avancement ».",
        "Indiquez où en est l'engagement et ajoutez une photo comme preuve.",
        "Envoyez : la déclaration attend la vérification de la coordination.",
    ), figures=(Figure("declarer-telephone", "La déclaration de l'avancement."),
                Figure("declaration-en-attente-coop-telephone", "Une déclaration qui attend la coordination."))),
    Task("Le stock du magasin", steps=(
        "Touchez « Stock » : le solde de chaque article.",
        "Touchez « Entrée de stock » ou « Sortie de stock ».",
        "Choisissez l'article, la quantité, la date, puis enregistrez.",
    ), figures=(Figure("coop-stock-telephone", "Le stock du magasin."),
                Figure("coop-entree-telephone", "Une entrée de stock.")),
         notes=("Une sortie plus grande que le solde est refusée, avec le solde du jour.",)),
    Task("Les prix, les conseils et les alertes", steps=(
        "« Prix » : les prix de la semaine sur les marchés proches.",
        "Dans « Plus », « Conseils » : les conseils agricoles du mois pour votre filière, à lire ou à écouter.",
        "Dans « Plus », « Alertes » : ce qui demande votre attention.",
    ), figures=(Figure("coop-prix-telephone", "Les prix des marchés."),
                Figure("coop-conseils-telephone", "Les conseils du mois."))),
    Task("Mettre à jour la fiche de la coopérative", steps=(
        "À l'accueil, dans « Fiche de la coopérative », touchez « Mettre à jour la fiche ».",
        "Corrigez ce qui a changé : identification, membres, compte bancaire, plan de production…",
        "Écrivez un mot pour la coordination, puis envoyez.",
        "La mise à jour compte dès que la coordination la confirme.",
    ), figures=(Figure("coop-fiche-telephone", "La mise à jour de la fiche."),)),
    Task("Le profil et le diagnostic", steps=(
        "À l'accueil, touchez « Profil de maturité et diagnostic ».",
        "Lisez la note de chaque domaine, la situation de référence et le suivi, les atouts et les points à "
        "renforcer.",
        "Plus bas : les besoins et la programmation proposée par le diagnostic.",
    ), figures=(Figure("coop-profil-telephone", "Le profil de la coopérative."),)),
    Task("Les documents", steps=(
        "À l'accueil, touchez « Ajouter un document ».",
        "Choisissez le type (statuts, procès-verbal, rapport…), la date, puis le fichier ou une photo.",
        "Tous les membres le voient dans « Documents de la coopérative ».",
    ), figures=(Figure("document-ajouter-coop-telephone", "L'ajout d'un document."),)),
    Task("Les membres et leurs accès", steps=(
        "À l'accueil, touchez « Membres et accès ».",
        "Acceptez une demande d'accès, ou touchez « Ajouter un membre » avec son numéro de téléphone.",
        "Donnez au membre son code de premier accès.",
    ), figures=(Figure("membres-coop-telephone", "Les membres et leurs accès."),)),
    Task("Plus", intro=f"L'onglet « Plus » regroupe les conseils, les alertes, les documents, le mot de passe et le "
         f"numéro vert du PAM, le {FEEDBACK_LINE}.", figures=(Figure("coop-plus-telephone", "L'onglet « Plus »."),)),
    Task("Ce que voit un membre", intro="Un membre lit sa coopérative : plan, visites, stocks, prix, conseils, "
         "documents, profil. Il ne change rien.", figures=(Figure("membre-accueil-telephone", "L'accueil d'un membre."),)),
))

HELP = Chapter("8. En cas de problème", "Les situations les plus courantes.", (
    Task("Questions fréquentes", numbered=False, steps=(
        "Je ne peux plus me connecter : demandez un nouveau code à l'administrateur de votre coopérative ou à la "
        "coordination.",
        "Le téléphone n'a pas de réseau : continuez ; ce que vous saisissez part au retour du réseau.",
        "Un chiffre de ma fiche est faux : mettez la fiche à jour ; la coordination confirme. Si c'est urgent, "
        "appelez la coordination.",
        "Une page affiche « Accès refusé » : votre profil ne donne pas cette page. Demandez à la coordination.",
        f"Pour une plainte ou une suggestion : le numéro vert du PAM, le {FEEDBACK_LINE}, gratuit.",
        "Une visite saisie dans Kobo n'apparaît pas : la coordination touche « Synchroniser maintenant » dans "
        "« Liaison Kobo ».",
        "Sur quel site suis-je ? Orange : le site de test, pour les formations. Bleu : le site de production, pour "
        "le vrai suivi.",
        "Le site de test et le site de production ne montrent pas les mêmes écrans : comparez leur version (chapitre "
        "9) et prévenez la coordination.",
    )),
))

TWO_SITES = Chapter("9. Le site de test et le site de production", "Deux sites, le même code : ce qu'on apprend sur "
                    "le site de test se fait de la même façon sur le site de production.", (
    Task("Les reconnaître d'un coup d'œil", numbered=False, steps=(
        "Le site de test est orange : le bandeau « Site de test » en haut de chaque page, le logo, les boutons, "
        "les liens et les graphiques.",
        "Le site de production est bleu, sans bandeau.",
        "Sur le téléphone, l'application du site de test s'appelle « Test ConvergeFood », avec une icône orange ; "
        "celle du site de production s'appelle « ConvergeFood », avec une icône bleue.",
        "Avant de saisir, regardez la couleur : sur un écran orange, rien de vrai ne se saisit.",
    ), notes=("Une application du site de test installée avant le passage à l'orange peut garder son icône bleue : "
              "supprimez-la du téléphone, puis installez-la de nouveau depuis le site de test.",)),
    Task("Le site de test", numbered=False, steps=(
        "Pour les formations et les essais.",
        "Des données de simulation : les coopératives, les comptes et les chiffres sont inventés.",
        "La couleur orange et un bandeau « Site de test » en haut de chaque page.",
        "Kobo est simulé : le « Formulaire Kobo simulé » pose les mêmes questions que le vrai formulaire.",
        "La date est fixée au lundi 19 avril 2027, pour que les exemples gardent leur sens.",
        "La coordination peut remettre les données à zéro avant une formation : « Réinitialiser les données ».",
    )),
    Task("Le site de production", numbered=False, steps=(
        "Pour le vrai suivi : les vraies coopératives, leurs plans et leurs chiffres.",
        "La couleur bleue, sans bandeau.",
        "Des comptes personnels, ouverts avec un code de premier accès.",
        "Le vrai Kobo, avec la réception en direct.",
        "La date du jour.",
    )),
    Task("Ce qui est identique", intro="Les pages, les menus, les boutons, les droits de chaque profil et les règles "
         "de calcul ; seule la couleur change. Les deux sites tournent avec le même code et sont mis à jour "
         "ensemble, le même jour."),
    Task("Vérifier que les deux sites ont la même version", steps=(
        "Sur chaque site, ouvrez « À propos et code source » : depuis le menu du compte, ou en bas de la page de "
        "connexion.",
        "Lisez la ligne « Version… code du… », avec le jour et le début de l'identifiant du code.",
        "Les deux sites doivent montrer le même code. Sinon, prévenez la coordination : la mise à jour d'un des deux "
        "sites n'est pas faite.",
    )),
    Task("Passer du site de test au site de production", numbered=False, steps=(
        "Les gestes sont les mêmes ; seules les données changent.",
        "Sur le site de production, l'identifiant d'une coopérative est le numéro de téléphone de son administrateur.",
        "Le premier accès se fait avec un code donné par la coordination ou par l'administrateur de la coopérative.",
        "Ne saisissez jamais de vraies informations sur le site de test : il est remis à zéro.",
    )),
))

GLOSSARY = Chapter("10. Lexique", "Les mots du programme, tels que le site les emploie.", (
    Task("Les mots", numbered=False, steps=(
        "Plan d'engagement : les engagements qu'une coopérative choisit de tenir, avec leurs échéances.",
        "Engagement : une action du plan. Son état : réalisé, en cours, en retard ou pas commencé.",
        "Déclaration d'avancement : la coopérative dit où en est un engagement, avec une photo comme preuve.",
        "Visite : le passage d'un agent sur le terrain, saisi dans Kobo, puis validé par la coordination.",
        "Fiche de la coopérative : son identification, ses membres et ses capacités ; la coopérative la met à jour, "
        "la coordination confirme.",
        "Profil de maturité : dix domaines notés sur 100, avec un indice global.",
        "Situation de référence : le profil relevé par le diagnostic ; chaque évaluation de suivi s'affiche à côté.",
        "Pistes du diagnostic : les besoins et la programmation proposée, pour aider la coopérative à élaborer son "
        "plan.",
        "Fiche de stock : les entrées, les sorties et le solde d'un article du magasin.",
        "Relevé de prix : les prix de la semaine sur un marché.",
        "SBCC : la communication pour le changement de comportement, en nutrition : séances, messages clés.",
        "Code de premier accès : un code à usage unique pour choisir son mot de passe.",
        "Réception en direct : Kobo envoie chaque nouvelle soumission au site dès qu'elle arrive.",
        "Site de test : le site orange des formations et des essais, avec des données inventées.",
        "Site de production : le site bleu du vrai suivi, avec les vraies données.",
    )),
))

USER_GUIDE = Guide("GUIDE_UTILISATION", "Guide d'utilisation ConvergeFood",
                   f"{SLOGAN} Pas à pas, pour chaque profil, sur ordinateur et sur téléphone.",
                   (START, SIGN_IN, INSTALL, COORDINATION, AGENCIES, AGENTS, COOPERATIVES, HELP, TWO_SITES, GLOSSARY))

# --- Module de formation des coopératives ----------------------------------------------------------------------------

TRAINER = Chapter("Pour le formateur", "Ce module forme l'administrateur de chaque coopérative et ses membres. Il se "
                  "donne sur le site de test, jamais sur le site de production : chaque participant peut s'y tromper "
                  "sans conséquence.", (
    Task("Objectifs", numbered=False, intro="À la fin, chaque administrateur sait :", steps=(
        "se connecter et installer l'application sur son téléphone ;",
        "lire son plan d'engagement et déclarer l'avancement d'un engagement ;",
        "tenir le stock du magasin ;",
        "lire les prix, les conseils et les alertes ;",
        "mettre à jour la fiche de la coopérative et lire son profil ;",
        "ajouter un document et donner l'accès à un membre ;",
        "travailler sans réseau.",
    )),
    Task("Préparer la séance", steps=(
        "La veille, remettez le site de test à zéro : menu du compte, « Réinitialiser les données » (compte de la "
        "coordination).",
        "Vérifiez que le site de test et le site de production ont la même version : « À propos et code source », "
        "sur chacun. Les écrans et les gestes de la formation sont alors ceux du site de production.",
        "Préparez un compte de test par coopérative ou par binôme, avec le mot de passe du site de test. Écrivez-les "
        "sur une fiche ; ils ne sont pas dans ce document.",
        "Vérifiez la connexion de la salle et ayez un téléphone de démonstration chargé.",
        "Comptez trois heures, pause et évaluation comprises, pour 10 à 20 participants.",
    )),
    Task("Déroulé", intro="Huit séances courtes. Chacune : montrer, faire faire, retenir."),
    Task("Rappeler la différence avec la production", numbered=False, steps=(
        "Le site de test est orange et garde des données de simulation ; le site de production est bleu et a les "
        "vraies données.",
        "Sur le site de production, l'identifiant de la coopérative est le numéro de téléphone de son "
        "administrateur, et le premier accès se fait avec un code.",
        "Rien de vrai ne se saisit sur le site de test.",
    )),
))

SESSIONS = Chapter("Les séances", "Chaque séance part d'un écran du téléphone. Le formateur montre, puis chaque "
                   "participant refait les étapes sur son téléphone.", (
    Task("Séance 1 : se connecter et installer l'application (20 minutes)", steps=(
        "Ouvrir l'adresse du site de test, entrer l'identifiant et le mot de passe donnés par le formateur.",
        "Installer l'application : sur Android, « Installer » dans la barre, ou le menu ⋮ puis « Installer "
        "l'application » ; sur iPhone, Partager puis « Sur l'écran d'accueil ».",
        "Fermer le navigateur, rouvrir l'application depuis l'icône orange « Test ConvergeFood ».",
    ), figures=(Figure("connexion-telephone", "La page de connexion."),),
         notes=("Exercice : chaque participant installe l'application et l'ouvre depuis l'icône.",
                "À retenir : pour un nouveau compte, « Entrer un code » ; le mot de passe est personnel.")),
    Task("Séance 2 : lire son plan d'engagement (20 minutes)", steps=(
        "Toucher « Mon plan ».",
        "Repérer les engagements réalisés, en cours, en retard et pas commencés.",
        "Ouvrir un engagement : son échéance, ses visites, ses photos.",
    ), figures=(Figure("coop-mon-plan-telephone", "Le plan de la coopérative."),),
         notes=("Exercice : combien d'engagements sont en retard ? Lequel arrive à échéance en premier ?",
                "À retenir : c'est la coopérative qui choisit ses engagements ; les pistes du diagnostic l'aident.",
                "À retenir : le compte de la coopérative ne montre que votre coopérative ; les autres coopératives "
                "n'y apparaissent pas.")),
    Task("Séance 3 : déclarer l'avancement (20 minutes)", steps=(
        "Ouvrir un engagement en cours, toucher « Déclarer l'avancement ».",
        "Indiquer l'avancement, ajouter une photo comme preuve, envoyer.",
        "Voir la déclaration « en attente » : la coordination la vérifie.",
    ), figures=(Figure("declarer-telephone", "La déclaration de l'avancement."),),
         notes=("Exercice : déclarer l'avancement d'un engagement avec une photo prise dans la salle.",
                "À retenir : une déclaration renvoyée arrive avec une remarque qui dit quoi corriger.")),
    Task("Séance 4 : tenir le stock du magasin (20 minutes)", steps=(
        "Toucher « Stock », lire le solde de chaque article.",
        "Enregistrer une entrée de stock, puis une sortie.",
        "Essayer une sortie plus grande que le solde : elle est refusée.",
    ), figures=(Figure("coop-stock-telephone", "Le stock du magasin."),
                Figure("coop-sortie-telephone", "Une sortie de stock.")),
         notes=("Exercice : enregistrer l'entrée de 100 kg, puis la sortie de 40 kg ; vérifier le solde.",
                "À retenir : chaque mouvement de stock est enregistré le jour même.")),
    Task("Séance 5 : prix, conseils et alertes (15 minutes)", steps=(
        "Toucher « Prix » : comparer le prix de la semaine sur deux marchés.",
        "Dans « Plus », ouvrir « Conseils » : lire ou écouter le conseil du mois.",
        "Dans « Plus », ouvrir « Alertes » : ce qui demande votre attention.",
    ), figures=(Figure("coop-prix-telephone", "Les prix des marchés."),
                Figure("coop-alertes-telephone", "Les alertes de la coopérative.")),
         notes=("Exercice : sur quel marché vendre cette semaine ? Pourquoi ?",)),
    Task("Séance 6 : la fiche, le profil et le diagnostic (20 minutes)", steps=(
        "À l'accueil, lire la fiche : identification, puis profil institutionnel, membres et capacités de base.",
        "Toucher « Mettre à jour la fiche », changer le nombre de membres, envoyer.",
        "Ouvrir « Profil de maturité et diagnostic » : la note de chaque domaine, la référence, les besoins.",
    ), figures=(Figure("coop-fiche-telephone", "La mise à jour de la fiche."),
                Figure("coop-profil-telephone", "Le profil de la coopérative.")),
         notes=("Exercice : citer les trois atouts et les trois points à renforcer de la coopérative.",
                "À retenir : la fiche change quand la coordination confirme ; le profil de maturité est tenu par "
                "la coordination.")),
    Task("Séance 7 : documents, membres et accès (15 minutes)", steps=(
        "Toucher « Ajouter un document », joindre la photo d'un procès-verbal.",
        "Ouvrir « Membres et accès », ajouter un membre avec son numéro de téléphone.",
        "Donner au membre son code de premier accès.",
    ), figures=(Figure("membres-coop-telephone", "Les membres et leurs accès."),),
         notes=("À retenir : un seul administrateur par coopérative ; les membres lisent, sans rien changer.",)),
    Task("Séance 8 : sans réseau, et le numéro vert (10 minutes)", steps=(
        "Couper les données mobiles, ouvrir une page déjà vue : elle reste lisible.",
        "Enregistrer une entrée de stock sans réseau : elle est gardée sur le téléphone.",
        "Rallumer les données : l'envoi part tout seul.",
    ), figures=(Figure("envoi-garde-telephone", "Une saisie gardée sans réseau."),),
         notes=(f"À retenir : pour une plainte ou une suggestion, le numéro vert du PAM, le {FEEDBACK_LINE}, "
                "gratuit.",)),
))

QUIZ = Chapter("Évaluation de fin de formation", "Dix questions, à l'oral ou sur papier. Les réponses attendues sont "
               "pour le formateur.", (
    Task("Questions et réponses attendues", steps=(
        "Que faire la première fois, sans mot de passe ? Toucher « Entrer un code » et taper le code reçu.",
        "Comment installer l'application ? Android : menu ⋮, « Installer l'application » ; iPhone : Partager, « Sur "
        "l'écran d'accueil ».",
        "Que veut dire une case en retard sur le plan ? L'échéance est passée et l'engagement n'est pas réalisé.",
        "Qui vérifie une déclaration d'avancement ? La coordination.",
        "Que se passe-t-il si une sortie de stock dépasse le solde ? Elle est refusée, avec le solde du jour.",
        "Où lire les conseils du mois ? Dans « Plus », « Conseils ».",
        "Quand une mise à jour de la fiche compte-t-elle ? Quand la coordination la confirme.",
        "Qui choisit les engagements du plan ? La coopérative.",
        "Que faire sans réseau ? Continuer : la saisie part au retour du réseau.",
        f"Quel numéro appeler pour une plainte ? Le numéro vert du PAM, le {FEEDBACK_LINE}.",
    )),
    Task("Je sais faire", numbered=False, intro="À cocher par chaque participant à la fin de la séance :", steps=(
        "Je me connecte et j'ouvre l'application depuis son icône.",
        "Je lis mon plan et je déclare l'avancement d'un engagement.",
        "J'enregistre une entrée et une sortie de stock.",
        "Je mets à jour la fiche de ma coopérative.",
        "Je lis le profil et les besoins de ma coopérative.",
        "J'ajoute un document et je donne l'accès à un membre.",
    )),
))

TRAINING = Guide("FORMATION_COOPERATIVES", "Module de formation des coopératives",
                 f"{SLOGAN} Pour l'administrateur de la coopérative et ses membres, sur le site de test.",
                 (TRAINER, SESSIONS, QUIZ))

GUIDE_LIST = (USER_GUIDE, TRAINING)

# --- Rendu --------------------------------------------------------------------------------------------------------


def figures_of(guide: Guide) -> list[Figure]:
    return [figure for chapter in guide.chapters for task in chapter.tasks for figure in task.figures]


def texts_of(guide: Guide) -> list[str]:
    """Tous les textes d'un guide, pour les contrôles (mot de passe, adresse, typographie)."""
    found = [guide.title, guide.subtitle]
    for chapter in guide.chapters:
        found += [chapter.title, chapter.intro]
        for task in chapter.tasks:
            found += [task.title, task.intro, *task.steps, *task.notes, *(figure.caption for figure in task.figures)]
    return [text for text in found if text]


def _profiles_rows() -> list[tuple[str, str]]:
    from core.accounts import ROLE_LABELS, ROLE_ORDER, ROLE_RIGHTS

    return [(ROLE_LABELS[role], ROLE_RIGHTS[role]) for role in ROLE_ORDER]


def markdown(guide: Guide) -> str:
    lines = [f"# {guide.title}", "", guide.subtitle, ""]
    if guide is USER_GUIDE:
        lines += ["Sommaire : " + " ; ".join(chapter.title for chapter in guide.chapters) + ".", ""]
    for chapter in guide.chapters:
        lines += [f"## {chapter.title}", "", chapter.intro, ""]
        for task in chapter.tasks:
            lines += [f"### {task.title}", ""]
            if task.intro:
                lines += [task.intro, ""]
            if task.steps:
                lines += [f"{index}. {step}" if task.numbered else f"- {step}" for index, step in enumerate(task.steps, 1)]
                lines.append("")
            if task is START.tasks[1]:
                lines += ["| Profil | Ce qu'il fait |", "| --- | --- |"]
                lines += [f"| {label} | {rights} |" for label, rights in _profiles_rows()]
                lines.append("")
            for note in task.notes:
                lines += [f"> {note}", ""]
            for figure in task.figures:
                lines += [f"![{figure.caption}](images/{figure.name}.png)", "", f"*{figure.caption}*", ""]
    return fr("\n".join(lines).rstrip() + "\n")


def guide_image(figure: Figure, source_dir: Path = CAPTURES) -> Image.Image | None:
    """La capture prête pour le guide : un téléphone tel quel ; un ordinateur réduit et coupé sous le haut de page."""
    source = source_dir / f"{figure.name}.png"
    if not source.is_file():
        return None
    image = Image.open(source).convert("RGB")
    if not figure.phone:
        ratio = COMPUTER_IMAGE_WIDTH / image.width
        image = image.resize((COMPUTER_IMAGE_WIDTH, round(image.height * ratio)), Image.Resampling.LANCZOS)
        image = image.crop((0, 0, image.width, min(image.height, COMPUTER_IMAGE_HEIGHT)))
    return image


def write_images(guides, source_dir: Path = CAPTURES, target_dir: Path = IMAGES) -> tuple[int, list[str]]:
    """Écrit les images des guides (palette de 256 couleurs : légères pour le dépôt public) ; renvoie le nombre
    d'images écrites et les captures manquantes."""
    target_dir.mkdir(parents=True, exist_ok=True)
    written, missing = 0, []
    names = sorted({figure.name for guide in guides for figure in figures_of(guide)})
    by_name = {figure.name: figure for guide in guides for figure in figures_of(guide)}
    for name in names:
        image = guide_image(by_name[name], source_dir)
        if image is None:
            missing.append(name)
            continue
        image.quantize(colors=256, method=Image.Quantize.MEDIANCUT).save(target_dir / f"{name}.png", optimize=True)
        written += 1
    for stale in target_dir.glob("*.png"):
        if stale.stem not in by_name:
            stale.unlink()
    return written, missing


def numbered_steps(document, steps) -> None:
    """Étapes numérotées qui repartent de 1 à chaque liste (le style « List Number » de Word, lui, continue la
    numérotation d'une liste à l'autre)."""
    for index, step in enumerate(steps, 1):
        paragraph = document.add_paragraph()
        paragraph.paragraph_format.left_indent = Cm(0.7)
        paragraph.paragraph_format.first_line_indent = Cm(-0.7)
        paragraph.paragraph_format.space_after = Pt(3)
        paragraph.add_run(f"{index}.\t").bold = True
        paragraph.add_run(fr(step))
        paragraph.paragraph_format.tab_stops.add_tab_stop(Cm(0.7))


def docx(guide: Guide, images_dir: Path = IMAGES):
    document = new_document(guide.title, guide.subtitle, FOOTER)
    for chapter in guide.chapters:
        heading(document, chapter.title, 1)
        para(document, chapter.intro)
        for task in chapter.tasks:
            heading(document, task.title, 2)
            if task.intro:
                para(document, task.intro)
            if task.numbered:
                numbered_steps(document, task.steps)
            else:
                bullets(document, task.steps)
            if task is START.tasks[1]:
                table(document, ("Profil", "Ce qu'il fait"), _profiles_rows(), (4.6, 12.4))
            for note in task.notes:
                paragraph = para(document, note)
                paragraph.paragraph_format.left_indent = Cm(0.6)
                for run in paragraph.runs:
                    run.italic = True
            for figure in task.figures:
                source = images_dir / f"{figure.name}.png"
                if not source.is_file():
                    continue
                document.add_picture(str(source), width=Cm(PHONE_WIDTH_CM if figure.phone else COMPUTER_WIDTH_CM))
                legend = document.add_paragraph()
                run = legend.add_run(fr(figure.caption))
                run.italic, run.font.size, run.font.color.rgb = True, Pt(9), MUTED
    return document


def main() -> int:
    GUIDES.mkdir(parents=True, exist_ok=True)
    written, missing = write_images(GUIDE_LIST)
    if missing:
        print("Captures manquantes (lancez d'abord outils\\captures.py) : " + ", ".join(missing))
        return 1
    for guide in GUIDE_LIST:
        (GUIDES / f"{guide.filename}.md").write_text(markdown(guide), encoding="utf-8")
        docx(guide).save(GUIDES / f"{guide.filename}.docx")
    print(f"docs/guides : {len(GUIDE_LIST)} guides (Markdown et Word), {written} images.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
