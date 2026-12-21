r"""Schéma d'architecture et dossier Word pour la direction.

Écrit docs/architecture.html (le schéma), docs/architecture.png (le même en image, par le navigateur de
Playwright) et docs/ARCHITECTURE.docx (le dossier : schéma, pile technique, modules, Kobo, droits, 3G, sécurité).
    .venv\Scripts\python.exe outils\documenter_architecture.py
Aucune requête Internet : la police et les icônes sont celles de l'application.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "convergefood.settings")
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "0")  # navigateur rangé dans .venv, rien ailleurs sur l'ordinateur

import django  # noqa: E402

django.setup()

from docx.shared import Cm, Pt  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

from core import brand  # noqa: E402
from core.word import MUTED, bullets, heading, new_document, para, table  # noqa: E402

DOCS = BASE_DIR / "docs"
HTML_FILE = DOCS / "architecture.html"
PNG_FILE = DOCS / "architecture.png"
DOCX_FILE = DOCS / "ARCHITECTURE.docx"
ICONS = BASE_DIR / "static" / "icons"
EDITION = "décembre 2026"
TESTS = "1\u00a0105"  # tests de la suite, écrits à la française
WIDTH = 1600
SCALE = 1.5  # image de 2 400 points de large : nette une fois imprimée

USERS = (
    ("cooperative", "Coopératives",
     "L'administrateur désigné est le seul à mettre à jour la fiche et le plan d'engagement. Il tient le stock. "
     "Les membres consultent."),
    ("visites", "Agents de terrain",
     "Consultent les plans, les stocks et les conseils. Les visites se saisissent dans KoboCollect."),
    ("tableau-de-bord", "Agences",
     "FAO, ONUDI, PAM, UNCDF, UNEP\u00a0: tableaux de bord, alertes et exports. Elles proposent photos, sons et vidéos. Le MINADER consulte."),
    ("verifie", "Coordination du programme",
     "Super administrateur et sous-bureaux\u00a0: valident les fiches, les déclarations, les visites et les contenus."),
)
PHONE_FEATURES = ("Pages gardées hors ligne", "Saisies gardées sans réseau", "Mise à jour sans rien demander",
                  "Bouton « Écouter »", "Pages compressées\u00a0: 3 à 8 Ko")
CORE = ("Comptes, profils et droits", "Accueil « À faire » et menus", "Validations de la coordination",
        "Alertes et courriel du lundi", "Exports Excel, notes Word", "Journal des accès")
MODULES = ("Plans d'engagement", "Registre et profil des coopératives", "Stocks des magasins", "Prix des marchés",
           "Nutrition et SBCC", "Contenus\u00a0: photo, son, vidéo", "Alertes", "Convergence des agences",
           "Ressources du projet")
PLANNED = "Prévus\u00a0: ventes groupées, intrants et équipements, formations, finances de la coopérative, récoltes"
KOBO = (
    ("Lecture", "la plateforme lit les soumissions et ne garde que les champs utiles."),
    ("Réception en direct", "Kobo prévient la plateforme à chaque soumission."),
    ("Validation", "la décision de la coordination est d'abord écrite dans Kobo, qui en garde la trace."),
    ("Saisies", "ce qui est saisi dans la plateforme part dans Kobo comme une soumission."),
)
FORMS = ("Suivi des engagements", "Mouvements de stock", "Relevés de prix", "Séances de nutrition")
DATA = (
    ("Base de données", "PostgreSQL en production, SQLite en démonstration."),
    ("Fichiers protégés", "Photos, sons, vidéos et documents, servis après contrôle des droits."),
    ("Sauvegarde", "Chaque nuit, relue avant d'être gardée\u00a0; 14 archives."),
)
STACK = ("Python", "Django 6", "PostgreSQL", "waitress", "Caddy (HTTPS)", "WhiteNoise", "HTML et CSS, un petit script",
         "Service worker et IndexedDB", "Graphiques SVG", "openpyxl et python-docx", "Pillow et qrcode",
         "Docker ou systemd", f"{TESTS} tests automatiques")

CSS = """
@font-face { font-family: "Atkinson Hyperlegible"; font-weight: 400;
  src: url("../static/fonts/atkinson-hyperlegible-latin-400-normal.woff2") format("woff2"); }
@font-face { font-family: "Atkinson Hyperlegible"; font-weight: 700;
  src: url("../static/fonts/atkinson-hyperlegible-latin-700-normal.woff2") format("woff2"); }
* { box-sizing: border-box; margin: 0; padding: 0; }
body { width: 1600px; padding: 44px 48px 44px; background: #fff; color: #1E2A24;
  font-family: "Atkinson Hyperlegible", Arial, sans-serif; font-size: 16px; line-height: 1.4; }
svg.i { width: 22px; height: 22px; flex: none; }
.head { display: flex; align-items: center; gap: 18px; padding-bottom: 26px; margin-bottom: 26px;
  border-bottom: 1px solid #DCE3DD; }
.head .mark { width: 64px; height: 64px; flex: none; }
.head h1 { font-size: 34px; line-height: 1.15; color: #0B4A6E; letter-spacing: -.01em; }
.head p { font-size: 19px; color: #5F6B66; margin-top: 4px; }
.head .when { margin-left: auto; text-align: right; font-size: 15px; color: #5F6B66; }
.grid { display: grid; grid-template-columns: 1fr 132px 372px; }
.label { font-size: 17px; font-weight: 700; color: #0B4A6E; margin-bottom: 10px; }
.box { border: 1px solid #DCE3DD; border-radius: 10px; background: #fff; }
.users { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; }
.user { padding: 16px 18px; }
.user h3, .side h3, .data h3 { display: flex; align-items: center; gap: 9px; font-size: 18px; margin-bottom: 6px; }
.user h3 svg, .side h3 svg { color: #006BA6; }
.user p, .side p, .data p { font-size: 15px; color: #45524C; }
.down { display: flex; align-items: center; justify-content: center; gap: 10px; height: 58px; color: #006BA6;
  font-size: 14.5px; }
.down span { color: #45524C; }
.phone { background: #E2F2FB; border-color: #B9DDF1; padding: 18px 22px; display: flex; align-items: center; gap: 22px; }
.phone h3 { display: flex; align-items: center; gap: 10px; font-size: 19px; color: #0B4A6E; flex: none; width: 300px; }
.phone h3 svg { width: 26px; height: 26px; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chip { background: #fff; border: 1px solid #B9DDF1; border-radius: 999px; padding: 5px 13px; font-size: 14.5px;
  color: #0B4A6E; white-space: nowrap; }
.server { border: 2px solid #006BA6; padding: 20px 22px 18px; }
.server > h3 { font-size: 20px; color: #0B4A6E; }
.server > p { font-size: 15.5px; color: #45524C; margin: 2px 0 16px; }
.inside { display: grid; grid-template-columns: 270px 1fr; gap: 22px; }
.core { background: #F2F4F0; border-radius: 8px; padding: 14px 16px; }
.core h4, .mods h4 { font-size: 16px; color: #0B4A6E; margin-bottom: 8px; }
.core li { list-style: none; font-size: 15px; padding: 5px 0; border-top: 1px solid #DCE3DD; }
.core li:first-of-type { border-top: 0; }
.tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; }
.tile { background: #E2F2FB; border: 1px solid #B9DDF1; border-radius: 8px; padding: 10px 12px; font-size: 15px;
  font-weight: 700; color: #0B4A6E; min-height: 62px; display: flex; align-items: center; }
.planned { grid-column: 1 / -1; background: #fff; border: 1.5px dashed #8E9A93; color: #5F6B66; font-weight: 400;
  min-height: 0; }
.note { font-size: 14px; color: #5F6B66; margin-top: 10px; }
.side { padding: 16px 18px; }
.kobo { border: 2px solid #3D5A73; background: #F3F6F9; display: flex; flex-direction: column; }
.kobo h3 svg { color: #3D5A73; }
.kobo ul { list-style: none; margin-top: 12px; display: grid; gap: 10px; }
.kobo li { font-size: 15px; color: #33413A; padding-left: 12px; border-left: 3px solid #3D5A73; }
.kobo li b { color: #1E2A24; }
.kobo h4 { font-size: 16px; color: #3D5A73; margin: 22px 0 8px; }
.kobo .chip { background: #fff; border-color: #C9D3DC; color: #33413A; }
.kobo .foot { margin-top: auto; padding-top: 14px; font-size: 14px; color: #5F6B66; }
.link { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px;
  color: #006BA6; font-size: 14px; text-align: center; padding: 0 8px; }
.link span { color: #45524C; }
.datas { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }
.data { background: #F2F4F0; border: 1px solid #DCE3DD; border-radius: 10px; padding: 14px 18px; }
.data h3 { font-size: 17px; }
.stack { margin-top: 30px; padding-top: 22px; border-top: 1px solid #DCE3DD; display: flex; align-items: center;
  gap: 18px; }
.stack .label { margin: 0; flex: none; }
.stack .chip { background: #F2F4F0; border-color: #DCE3DD; color: #1E2A24; }
"""


def icon(name: str) -> str:
    markup = (ICONS / f"{name}.svg").read_text(encoding="utf-8")
    return markup.replace("<svg ", '<svg class="i" aria-hidden="true" ', 1)


def arrow_down(label: str) -> str:
    return (f'<div class="down"><svg width="18" height="40" viewBox="0 0 18 40" aria-hidden="true">'
            f'<path d="M9 2v34M3 29l6 8 6-8" fill="none" stroke="currentColor" stroke-width="2.2" '
            f'stroke-linecap="round" stroke-linejoin="round"/></svg><span>{label}</span></div>')


def arrow_across(label: str, both: bool) -> str:
    start = '<path d="M10 6l-8 6 8 6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" ' \
            'stroke-linejoin="round"/>' if both else ""
    return (f'<div class="link"><span>{label}</span><svg width="112" height="24" viewBox="0 0 112 24" aria-hidden="true">'
            f'<path d="M3 12h106" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>{start}'
            f'<path d="M102 6l8 6-8 6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" '
            f'stroke-linejoin="round"/></svg></div>')


def mark() -> str:
    return str(brand.svg("mark", "grand")).replace(' width="64" height="64"', "", 1)


def html() -> str:
    users = "".join(f'<div class="box user"><h3>{icon(name)}{title}</h3><p>{text}</p></div>'
                    for name, title, text in USERS)
    chips = "".join(f'<span class="chip">{text}</span>' for text in PHONE_FEATURES)
    core = "".join(f"<li>{text}</li>" for text in CORE)
    tiles = "".join(f'<div class="tile">{text}</div>' for text in MODULES)
    kobo = "".join(f"<li><b>{title}</b>\u00a0: {text}</li>" for title, text in KOBO)
    forms = "".join(f'<span class="chip">{text}</span>' for text in FORMS)
    datas = "".join(f'<div class="data"><h3>{title}</h3><p>{text}</p></div>' for title, text in DATA)
    stack = "".join(f'<span class="chip">{text}</span>' for text in STACK)
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>Architecture de ConvergeFood</title><style>{CSS}</style></head>
<body>
<header class="head">{mark()}<div><h1>Architecture de ConvergeFood</h1><p>{brand.SLOGAN}</p></div>
  <div class="when">Version 1<br>{EDITION}</div></header>
<div class="grid">
  <div class="label" style="grid-area: 1 / 1">Qui l'utilise</div>
  <div class="label" style="grid-area: 1 / 3">Les systèmes du programme</div>
  <div class="users" style="grid-area: 2 / 1">{users}</div>
  <div class="box side" style="grid-area: 2 / 3"><h3>{icon("telephone")}KoboCollect</h3>
    <p>Les agents de terrain remplissent les formulaires du programme, même sans réseau.</p></div>
  <div style="grid-area: 3 / 1">{arrow_down("Navigateur ou application installée sur le téléphone")}</div>
  <div style="grid-area: 3 / 3">{arrow_down("Soumissions")}</div>
  <div class="box phone" style="grid-area: 4 / 1"><h3>{icon("telephone")}Application installable (PWA)</h3>
    <div class="chips">{chips}</div></div>
  <div style="grid-area: 5 / 1">{arrow_down("HTTPS, pages compressées")}</div>
  <div class="box server" style="grid-area: 6 / 1">
    <h3>Le serveur</h3>
    <p>Relais HTTPS Caddy, puis Django 6 sur Python, servi par waitress. Courriels par le serveur d'envoi de l'organisation qui héberge.</p>
    <div class="inside">
      <div class="core"><h4>Le socle commun</h4><ul>{core}</ul></div>
      <div class="mods"><h4>Les modules enfichables</h4><div class="tiles">{tiles}
        <div class="tile planned">{PLANNED}</div></div>
        <p class="note">Un module tient dans un dossier avec son fichier module.py\u00a0: le socle le découvre seul.
        Le réglage MODULES l'active ou le coupe, sans toucher au reste.</p></div>
    </div>
  </div>
  <div style="grid-area: 6 / 2; align-self: center">{arrow_across("API, dans les deux sens", True)}</div>
  <div class="box side kobo" style="grid-area: 4 / 3 / 7 / 4"><h3>{icon("synchroniser")}Kobo ou MoDa du PAM</h3>
    <p>La base de référence des données de terrain.</p><ul>{kobo}</ul>
    <h4>Quatre formulaires</h4><div class="chips">{forms}</div>
    <p class="foot">Deux dialectes\u00a0: KoboToolbox et Ona, sur lequel MoDa est construit. Si la base de la
    plateforme est perdue, elle se reconstruit à partir de Kobo.</p></div>
  <div style="grid-area: 7 / 1">{arrow_down("Données et fichiers")}</div>
  <div class="datas" style="grid-area: 8 / 1">{datas}</div>
  <div style="grid-area: 8 / 2; align-self: center">{arrow_across("Chaque nuit", False)}</div>
  <div class="box side" style="grid-area: 8 / 3"><h3>{icon("telecharger")}Copie hors du serveur</h3>
    <p>Les sauvegardes sont copiées ailleurs par l'équipe informatique.</p></div>
</div>
<div class="stack"><div class="label">La pile technique</div><div class="chips">{stack}</div></div>
</body></html>
"""


def write_png() -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": WIDTH, "height": 900}, device_scale_factor=SCALE)
        page.goto(HTML_FILE.resolve().as_uri())
        page.evaluate("document.fonts.ready")
        PNG_FILE.write_bytes(page.screenshot(full_page=True))
        browser.close()


STACK_ROWS = (
    ("Application", "Python et Django 6 (essayé avec Python 3.14 et Django 6.1)",
     "Cadre très répandu, sûr par défaut, avec une administration intégrée. Un seul code à maintenir."),
    ("Pages", "HTML produit par le serveur, une feuille de style, un petit script sans bibliothèque",
     "Pages de quelques kilo-octets, lisibles sur un téléphone d'entrée de gamme. Tout marche même si le script "
     "ne charge pas."),
    ("Téléphone", "Application web installable (PWA) : service worker et IndexedDB",
     "Pas de magasin d'applications. Pages gardées hors ligne, saisies gardées sans réseau puis envoyées, "
     "mises à jour sans rien demander."),
    ("Base de données", "PostgreSQL en production, SQLite en démonstration",
     "PostgreSQL tient la charge et se sauvegarde bien ; SQLite permet un essai en un double-clic."),
    ("Serveur", "waitress derrière Caddy",
     "Caddy obtient et renouvelle seul le certificat HTTPS. waitress marche sous Linux et sous Windows, "
     "sans compilation."),
    ("Fichiers statiques", "WhiteNoise",
     "Fichiers compressés et gardés un an par le téléphone : un seul téléchargement par version."),
    ("Données de terrain", "KoboToolbox ou MoDa (Ona), par leur API",
     "La base de référence reste le serveur Kobo du programme. Les deux dialectes sont pris en charge."),
    ("Graphiques", "SVG produits par Python",
     "Aucune bibliothèque à télécharger ; les graphiques s'impriment et restent lisibles hors ligne."),
    ("Documents", "openpyxl (Excel), python-docx (Word), Pillow (images), qrcode",
     "Exports Excel, notes de situation Word, photos allégées, QR code du lien à partager."),
    ("Son et vidéo", "Lecteurs du navigateur, voix de synthèse du téléphone",
     "Sons et vidéos servis par morceaux ; le bouton « Écouter » lit le texte à voix haute."),
    ("Hébergement", "Docker Compose ou service systemd, sur un petit serveur Linux",
     "Au choix de l'équipe informatique ; tout est décrit dans le guide de déploiement."),
    ("Qualité", f"{TESTS} tests automatiques, contrôle des chiffres de la démonstration, Playwright",
     "Chaque changement est vérifié avant d'être enregistré ; les écrans sont contrôlés de 320 à 1 440 points "
     "de large."),
)
MODULE_ROWS = (
    ("Plans d'engagement", "Engagements de chaque coopérative, avancement, visites et preuves",
     "La coopérative déclare, la coordination vérifie"),
    ("Registre des coopératives", "Fiche, membres et documents ; profil de maturité et diagnostic",
     "L'administrateur désigné ; la coordination confirme et tient le profil"),
    ("Stocks des magasins", "Entrées, sorties, soldes, fiche de stock imprimable", "L'administrateur désigné, ou la coordination"),
    ("Prix des marchés", "Relevés de la semaine, variations, courbes", "La coordination et le formulaire Kobo des relevés"),
    ("Nutrition et SBCC", "Séances et messages clés illustrés", "La coordination et le formulaire Kobo des séances"),
    ("Contenus", "Photos, sons et vidéos des messages et des conseils agricoles",
     "Proposés par les agences, publiés après validation de la coordination"),
    ("Alertes", "Retards, échéances proches, stocks bas, prix en forte hausse", "Calculées par la plateforme"),
    ("Convergence", "Ce que chaque coopérative reçoit, module par module ; note de situation Word",
     "Calculée par la plateforme"),
    ("Ressources du projet", "Document de projet, évaluations, fiches d'information, rapports, articles",
     "Proposées par les agences, publiées par la coordination"),
)
ROLE_ROWS = (
    ("Super administrateur (coordination du programme)", "Tout",
     "Crée les comptes, nomme l'administrateur de chaque coopérative, valide fiches, déclarations, visites et contenus"),
    ("Sous-bureau", "Tout", "Synchronise Kobo, valide les visites, confirme fiches et déclarations, valide les "
     "contenus, saisit prix et séances"),
    ("Administrateur d'agence (FAO, MINADER, ONUDI, PAM, UNCDF, UNEP)", "Tableaux de bord, plans, alertes",
     "Propose photos, sons, vidéos, messages et conseils"),
    ("Agence ou institution (agences des Nations unies, MINADER)", "Tableaux de bord, plans, alertes, stocks, prix",
     "Consulte et télécharge ; reçoit le courriel du lundi ; ne modifie rien"),
    ("Agent de terrain", "Tout, en lecture", "Consulte ; saisit les visites dans KoboCollect"),
    ("Administrateur désigné de la coopérative", "Sa coopérative",
     "Seul à mettre à jour la fiche et le plan d'engagement ; tient le stock ; donne l'accès aux membres"),
    ("Membre de la coopérative", "Sa coopérative", "Consulte"),
)


def write_docx() -> None:
    document = new_document("Architecture de ConvergeFood",
                            f"{brand.SLOGAN} Dossier pour la direction et l'équipe informatique, version 1, {EDITION}.",
                            f"ConvergeFood. Architecture de l'application, version 1, {EDITION}.")
    heading(document, "En bref")
    bullets(document, [
        "Une seule application web, en français, pour la coordination du programme, les agences, les agents de terrain et les "
        "coopératives. Chacun voit seulement ce qui le concerne.",
        "Kobo ou MoDa du PAM reste la base de référence des données de terrain : la plateforme lit les formulaires et "
        "y renvoie les validations et les saisies.",
        "Pensée pour la 3G : pages produites par le serveur et compressées (3 à 8 Ko), installable sur le téléphone, "
        "utilisable sans réseau.",
        "Modulaire : les plans d'engagement sont un module parmi huit. Un nouveau module s'ajoute sans toucher aux autres.",
        "La coordination du programme valide tout : fiches des coopératives, déclarations d'avancement, visites et contenus des agences.",
        "Code ouvert sous licence MIT, sans abonnement ni licence à payer.",
    ])
    document.add_picture(str(PNG_FILE), width=Cm(17))
    caption = para(document, "Qui utilise l'application, ce qui tourne sur le téléphone et sur le serveur, et la "
                             "liaison avec Kobo ou MoDa.")
    caption.runs[0].font.size, caption.runs[0].font.color.rgb = Pt(9.5), MUTED
    heading(document, "La pile technique")
    table(document, ("Couche", "Technologie", "Pourquoi"), STACK_ROWS, (3.1, 5.4, 8.5))
    heading(document, "Les modules")
    table(document, ("Module", "Ce qu'il apporte", "Qui le met à jour"), MODULE_ROWS, (3.6, 7.4, 6.0))
    para(document, "ventes groupées et contrats d'achat, intrants et équipements, formations, finances de la "
                   "coopérative, récoltes et pertes après récolte. La commande « python manage.py nouveau_module » crée "
                   "un module prêt à brancher ; le réglage MODULES active ou coupe chaque module.",
         bold_start="Prévus : ")
    heading(document, "Kobo ou MoDa au centre")
    bullets(document, [(f"{title} : ", text) for title, text in KOBO])
    para(document, "suivi des engagements, mouvements de stock, relevés de prix et séances de nutrition. Si la base "
                   "de la plateforme est perdue, elle se reconstruit à partir de Kobo. Deux dialectes sont pris en "
                   "charge : KoboToolbox et Ona, sur lequel MoDa est construit.", bold_start="Quatre formulaires : ")
    heading(document, "Qui fait quoi")
    table(document, ("Profil", "Voit", "Fait"), ROLE_ROWS, (4.6, 3.8, 8.6))
    para(document, "Toutes les règles sont écrites à un seul endroit (core/permissions.py) et vérifiées par une "
                   "matrice de tests, page par page et profil par profil.")
    heading(document, "Pensée pour la 3G et les coupures")
    bullets(document, [
        "Pages produites par le serveur et compressées : 3 à 8 Ko par page.",
        "Styles, script, police et icônes gardés un an sur le téléphone : un seul téléchargement par version.",
        "Photos allégées au format WebP, en deux tailles ; sons et vidéos chargés seulement quand on appuie sur lecture.",
        "Pages déjà ouvertes consultables sans réseau. Une saisie faite sans réseau est gardée, puis envoyée une seule "
        "fois au retour du réseau.",
        "La nouvelle version s'installe d'elle-même quand le téléphone retrouve Internet, sans rien demander.",
    ])
    heading(document, "Sécurité et confidentialité")
    bullets(document, [
        "HTTPS obligatoire, cookies protégés, règle de sécurité du navigateur : aucun script extérieur.",
        "Mots de passe chiffrés ; après 5 essais ratés, 15 minutes d'attente.",
        "Chaque fichier (photo de preuve, document, son, vidéo) est servi après contrôle des droits du lecteur.",
        "Journal des accès : chaque accès donné, retiré ou validé y est inscrit et n'est jamais modifié.",
        "Secrets hors du code, dans le fichier de réglages du serveur.",
        "Aucune requête vers Internet en dehors de Kobo et du serveur de courriel.",
    ])
    heading(document, "Ajouter un module")
    bullets(document, [
        "« python manage.py nouveau_module formations » crée le dossier, la page, l'entrée de menu et les tests.",
        "Le module déclare dans son fichier module.py ses pages, ses menus, ses formulaires Kobo, ses alertes et sa "
        "colonne dans la vue Convergence.",
        "Le réglage MODULES l'active ; le reste de l'application ne change pas.",
    ])
    heading(document, "Écarté, et pourquoi")
    bullets(document, [
        "Une application JavaScript (React, Next.js) avec une API : plusieurs centaines de kilo-octets avant le premier "
        "écran, et deux codes à maintenir.",
        "Une application Android native : un second produit à publier, et rien pour les iPhone ni les ordinateurs des "
        "agences.",
        "Kobo seul avec un outil de tableaux de bord : pas d'espace pour les coopératives, pas de circuit « la "
        "coopérative déclare, la coordination vérifie ».",
    ])
    para(document, "Le détail technique est dans docs/ARCHITECTURE.md ; l'installation pas à pas, dans "
                   "docs/DEPLOIEMENT.md.")
    document.save(str(DOCX_FILE))


def main() -> int:
    HTML_FILE.write_text(html(), encoding="utf-8")
    write_png()
    write_docx()
    for path in (HTML_FILE, PNG_FILE, DOCX_FILE):
        print(f"{path.relative_to(BASE_DIR)} : {path.stat().st_size // 1024} Ko")
    return 0


if __name__ == "__main__":
    sys.exit(main())
