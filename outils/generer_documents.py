r"""Documents de la démonstration : comptes de test (Markdown et Word), guide de démonstration (Word),
crédits des photos (Markdown).

Les comptes sont lus dans la base, tels qu'ils existent : lancer après DEMARRER.bat (la démonstration est chargée).
    .venv\Scripts\python.exe outils\generer_documents.py
Les captures de docs/captures (outils/captures.py) illustrent le guide quand elles existent.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "convergefood.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from docx import Document  # noqa: E402
from docx.enum.table import WD_TABLE_ALIGNMENT  # noqa: E402
from docx.oxml import OxmlElement  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Cm, Pt, RGBColor  # noqa: E402
from PIL import Image  # noqa: E402

from core.brand import SLOGAN  # noqa: E402
from core.accounts import ROLE_LABELS, ROLE_ORDER, ROLE_RIGHTS, account_rows, all_demo_usernames  # noqa: E402

DOCS = BASE_DIR / "docs"
CAPTURES = DOCS / "captures"
WARNING = "Comptes et données fictifs, pour la démonstration uniquement."
LOCAL_URL = "http://127.0.0.1:8000/"
DEEP = RGBColor(0x0B, 0x4A, 0x6E)
MUTED = RGBColor(0x5E, 0x6E, 0x66)
HEADER_FILL = "E2F2FB"
PAGE_WIDTH_CM = 17.0
TYPO = ((" :", " :"), (" ;", " ;"), (" ?", " ?"), (" !", " !"), (" %", " %"),
        ("« ", "« "), (" »", " »"))


def fr(text: str) -> str:
    """Typographie française : espace insécable avant « : ; ? ! % » et dans les guillemets."""
    for plain, nbsp in TYPO:
        text = text.replace(plain, nbsp)
    return text


# --- Comptes ------------------------------------------------------------------------------------


def demo_accounts():
    """Les comptes de démonstration présents en base, groupés par profil, dans l'ordre des profils."""
    known = set(all_demo_usernames())
    rows = [row for row in account_rows() if row.username in known]
    return [(role, [row for row in rows if row.role == role]) for role in ROLE_ORDER if any(row.role == role for row in rows)]


CODES_TEXT = ("Mot de passe oublié ou premier accès : « Entrer un code », sur la page de connexion. L'administrateur "
              "de la coopérative donne un code à ses membres, et le super administrateur à tout compte, depuis « Membres et "
              "accès ». Un compte qui a une adresse électronique peut aussi le recevoir par courriel ; en démonstration, ce "
              "courriel est écrit dans instance/courriels/.")
IDENTIFIERS_TEXT = ("Identifiant d'un nouveau compte : un numéro de téléphone pour une coopérative, une adresse de courriel "
                    "pour une agence ou une institution, l'un ou l'autre pour un agent de terrain. Les comptes de "
                    "démonstration gardent leur nom.")
NEW_ACCOUNTS_TEXT = ("Nouveaux comptes : l'administrateur d'une coopérative choisit « Ajouter un membre » dans « Membres et "
                     "accès » ; le super administrateur choisit « Créer un compte » dans « Comptes et accès », pour tout "
                     "profil sauf super administrateur. Le compte naît sans mot de passe : la page suivante montre un code "
                     "de premier accès, à donner à la personne. Le super administrateur peut aussi désactiver un compte, "
                     "puis le réactiver ; rien n'est effacé.")


def accounts_markdown(groups) -> str:
    total = sum(len(rows) for _role, rows in groups)
    lines = [
        "# Comptes de test ConvergeFood", "",
        f"> {WARNING}", "",
        f"Mot de passe de tous les comptes : `{settings.DEMO_PASSWORD}` (réglage `DEMO_PASSWORD` du fichier `.env`).",
        f"Adresse sur l'ordinateur de démonstration : {LOCAL_URL} ; depuis un téléphone : le lien public affiché par "
        "`METTRE_EN_LIGNE.bat` (page « Partager l'application »).", "",
        "Sur la page de connexion, les boutons de connexion rapide ouvrent chaque profil sans taper le mot de passe "
        "(démonstration seulement). Après 5 essais ratés, un identifiant attend 15 minutes. Par le lien public, le compte "
        "`admin` ne s'ouvre pas : il se connecte sur l'ordinateur de démonstration.", "",
        CODES_TEXT, "",
        NEW_ACCOUNTS_TEXT, "",
        IDENTIFIERS_TEXT, "",
        f"{total} comptes, générés depuis la base par `outils/generer_documents.py`.", "",
    ]
    for role, rows in groups:
        lines += [f"## {ROLE_LABELS[role]}", "", f"Ce que ces comptes peuvent faire : {ROLE_RIGHTS[role]}", "",
                  "| Identifiant | Mot de passe | Nom affiché | Périmètre |", "| --- | --- | --- | --- |"]
        lines += [f"| `{row.username}` | `{settings.DEMO_PASSWORD}` | {row.name} | {row.scope} |" for row in rows]
        lines.append("")
    return fr("\n".join(lines))


# --- Word : mise en page commune ----------------------------------------------------------------
LOGO = DOCS / "logo" / "convergefood-logo.png"  # fichiers du logo : outils/exporter_logo.py
LOGO_WIDTH_CM = 6


def new_document(title: str, subtitle: str, footer_text: str = "") -> Document:
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(2)
    section.top_margin = section.bottom_margin = Cm(2)
    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = "Arial", Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    for name, size in (("Title", 24), ("Heading 1", 16), ("Heading 2", 13)):
        style = document.styles[name]
        style.font.name, style.font.size, style.font.bold = "Arial", Pt(size), True
        style.font.color.rgb = DEEP
        style.paragraph_format.space_before = Pt(14 if name != "Title" else 0)
        style.paragraph_format.space_after = Pt(6)
        style.paragraph_format.keep_with_next = True
    for name in ("List Bullet", "List Number"):
        document.styles[name].font.name = "Arial"
    footer = section.footer.paragraphs[0]
    footer.text = fr(footer_text or f"ConvergeFood, version 1 de démonstration. {WARNING}")
    footer.runs[0].font.size, footer.runs[0].font.color.rgb = Pt(8.5), MUTED
    if LOGO.exists():
        document.add_picture(str(LOGO), width=Cm(LOGO_WIDTH_CM))
    document.add_paragraph(fr(title), style="Title")
    note = document.add_paragraph()
    run = note.add_run(fr(subtitle))
    run.font.color.rgb, run.font.size = MUTED, Pt(11)
    return document


def heading(document, text: str, level: int = 1):
    document.add_heading(fr(text), level=level)


def para(document, text: str, bold_start: str = ""):
    paragraph = document.add_paragraph()
    if bold_start:
        paragraph.add_run(fr(bold_start)).bold = True
    paragraph.add_run(fr(text))
    return paragraph


def bullets(document, items, style="List Bullet"):
    for item in items:
        if isinstance(item, tuple):
            paragraph = document.add_paragraph(style=style)
            paragraph.add_run(fr(item[0])).bold = True
            paragraph.add_run(fr(item[1]))
        else:
            document.add_paragraph(fr(item), style=style)


def shade(cell, fill: str):
    properties = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), fill)
    properties.append(shading)


def table(document, header, rows, widths_cm):
    """Tableau aux largeurs fixées (colonnes et cellules), en-tête bleu clair répété sur chaque page."""
    grid = document.add_table(rows=1, cols=len(header))
    grid.style = "Table Grid"
    grid.alignment = WD_TABLE_ALIGNMENT.CENTER
    grid.autofit = False
    for index, text in enumerate(header):
        cell = grid.rows[0].cells[index]
        cell.text = ""
        cell.paragraphs[0].add_run(fr(text)).bold = True
        shade(cell, HEADER_FILL)
    header_properties = grid.rows[0]._tr.get_or_add_trPr()
    repeat = OxmlElement("w:tblHeader")
    repeat.set(qn("w:val"), "true")
    header_properties.append(repeat)
    for values in rows:
        cells = grid.add_row().cells
        for index, value in enumerate(values):
            cells[index].text = fr(str(value))
    for row in grid.rows:
        for index, width in enumerate(widths_cm):
            row.cells[index].width = Cm(width)
            for paragraph in row.cells[index].paragraphs:
                paragraph.paragraph_format.space_after = Pt(2)
                for run in paragraph.runs:
                    run.font.size = Pt(9.5)
    return grid


def picture(document, name: str, caption: str, width_cm: float = PAGE_WIDTH_CM, max_height_px: int = 1100):
    """Insère une capture (recadrée en haut si elle est très longue) ; rien si la capture manque."""
    source = CAPTURES / f"{name}.png"
    if not source.is_file():
        return
    image = Image.open(source)
    if image.height > max_height_px:
        image = image.crop((0, 0, image.width, max_height_px))
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / f"{name}.png"
        image.save(target)
        document.add_picture(str(target), width=Cm(width_cm))
    legend = document.add_paragraph()
    run = legend.add_run(fr(caption))
    run.italic, run.font.size, run.font.color.rgb = True, Pt(9), MUTED


# --- Comptes de test (Word) ---------------------------------------------------------------------


def accounts_docx(groups) -> Document:
    document = new_document("Comptes de test ConvergeFood", WARNING)
    para(document, f"{settings.DEMO_PASSWORD} (le même pour tous les comptes).", bold_start="Mot de passe : ")
    para(document, f"{LOCAL_URL} sur l'ordinateur de démonstration ; depuis un téléphone, le lien public affiché "
                   "par METTRE_EN_LIGNE.bat.", bold_start="Adresse : ")
    para(document, "Les boutons de connexion rapide de la page de connexion ouvrent chaque profil sans mot de passe "
                   "(démonstration seulement). Après 5 essais ratés, un identifiant attend 15 minutes. Par le lien public, "
                   "le compte admin ne s'ouvre pas : il se connecte sur l'ordinateur de démonstration.")
    para(document, CODES_TEXT)
    para(document, NEW_ACCOUNTS_TEXT)
    para(document, IDENTIFIERS_TEXT)
    for role, rows in groups:
        heading(document, ROLE_LABELS[role], 2)
        para(document, ROLE_RIGHTS[role], bold_start="Ce que ces comptes peuvent faire : ")
        table(document, ("Identifiant", "Mot de passe", "Nom affiché", "Périmètre"),
              [(row.username, settings.DEMO_PASSWORD, row.name, row.scope) for row in rows], (3.6, 2.6, 4.6, 6.2))
    return document


# --- Guide de démonstration (Word) --------------------------------------------------------------

PAGES = (
    ("accueil-ordinateur", "Accueil", "en tête, « À traiter » : ce qui attend une décision (visites reçues de Kobo à "
     "valider, déclarations et fiches à vérifier) ; puis les trois régions du projet et leur sous-bureau, les chiffres "
     "de chaque module, les modules prévus."),
    ("tableau-de-bord-ordinateur", "Tableau de bord", "la part des engagements réalisés, ce qui est à surveiller "
     "(retards, coopératives sans visite, échéances proches) et, pour chaque coopérative, une case par engagement ; "
     "filtres par région, partenaire, filière, coopérative, domaine et mois ; téléchargement Excel."),
    ("plan-espoir-ordinateur", "Plan d'une coopérative", "une case par engagement, comme des parcelles : réalisé, en cours, "
     "en retard, pas commencé ; chaque engagement mène à ses visites et à leurs photos."),
    ("simulation-kobo-ordinateur", "Formulaire Kobo", "le formulaire de visite, comme dans KoboCollect ; la soumission "
     "part dans Kobo, puis la synchronisation met à jour la plateforme."),
    ("validation-kobo-ordinateur", "Visites à valider", "les visites reçues de Kobo, à valider ou à mettre en attente ; "
     "le statut repart dans Kobo."),
    ("synchronisation-ordinateur", "Liaison Kobo", "les formulaires Kobo, les soumissions lues, la synchronisation et le "
     "journal des échanges."),
    ("alertes-ordinateur", "Alertes", "retards, échéances proches, coopératives sans visite, stocks bas, fortes variations "
     "de prix ; les agences les reçoivent aussi dans le courriel du lundi."),
    ("fiche-de-stock-ordinateur", "Fiche de stock", "entrées, sorties et solde d'un article d'un magasin, à imprimer ou à "
     "télécharger en Excel."),
    ("prix-ordinateur", "Prix des marchés", "le relevé de la semaine sur six marchés pour huit produits, avec les variations."),
    ("messages-sbcc-ordinateur", "Messages de sensibilisation", "une photo par message, à montrer pendant la causerie "
     "(licence libre, auteur crédité sous la photo) ; l'équipe nutrition peut la remplacer par son image validée ; "
     "fiches imprimables."),
    ("courriels-ordinateur", "Courriel du lundi", "le résumé envoyé chaque lundi aux équipes et aux agences ; en "
     "démonstration, il est écrit dans un fichier au lieu d'être envoyé."),
)


def guide_docx(groups) -> Document:
    document = new_document("Guide de démonstration ConvergeFood",
                            f"{SLOGAN} Version 1 de la plateforme commune des partenaires du programme. " + WARNING)
    heading(document, "1. Démarrer l'application")
    bullets(document, [
        "Double-cliquez sur DEMARRER.bat, dans le dossier de l'application.",
        "La première fois, la fenêtre prépare tout : environnement Python, bibliothèques (il faut Internet), base de "
        "données et démonstration. Comptez quelques minutes.",
        f"Le navigateur s'ouvre ensuite sur {LOCAL_URL}. Gardez la fenêtre noire ouverte pendant la démonstration ; "
        "pour arrêter, fermez-la.",
    ], "List Number")
    para(document, "Python 3.11 ou plus récent doit être installé (python.org, case « Add python.exe to PATH » cochée).")

    heading(document, "2. Se connecter")
    para(document, f"Tous les comptes de test utilisent le mot de passe {settings.DEMO_PASSWORD}. La liste complète est "
                   "dans COMPTES_DE_TEST.docx. En démonstration, la page de connexion propose aussi des boutons de "
                   "connexion rapide.")
    table(document, ("Profil", "Exemple de compte", "Ce qu'il fait"), [
        (ROLE_LABELS[role], rows[0].username, ROLE_RIGHTS[role]) for role, rows in groups
    ], (4.6, 3.0, 9.4))

    heading(document, "3. Mettre en ligne pour les téléphones")
    bullets(document, [
        "Double-cliquez sur METTRE_EN_LIGNE.bat. La fenêtre affiche un lien en https://…trycloudflare.com, et la page "
        "« Partager l'application » (menu du compte) montre ce lien et son QR code.",
        "Sur le téléphone, scannez le QR code ou ouvrez le lien, puis connectez-vous (par exemple coop.esp, "
        "administrateur de la coopérative Espoir).",
        "Pour installer l'application, choisissez « Installer l'application » ou « Ajouter à l'écran d'accueil » "
        "dans le menu du navigateur.",
        "Le lien marche tant que la fenêtre METTRE EN LIGNE reste ouverte. Il ne sert qu'aux données fictives. "
        "Le compte admin ne s'ouvre pas par ce lien.",
    ], "List Number")

    heading(document, "4. Ce que fait chaque page")
    for name, title, text in PAGES:
        heading(document, title, 2)
        para(document, text[0].upper() + text[1:])
        picture(document, name, f"{title} (capture de la démonstration).")
    heading(document, "Sur le téléphone : l'espace de la coopérative", 2)
    para(document, "L'accueil de la coopérative commence par « À faire » (ce qu'on attend d'elle), puis « Saisir » : "
                   "de gros boutons vers ses formulaires (déclarer l'avancement, entrée et sortie de stock, document). "
                   "Cinq onglets en bas de l'écran : Coopérative, Mon plan, Stock, Prix et Plus (conseils, alertes). "
                   "Seul l'administrateur de la coopérative modifie ; les membres consultent. Les pages déjà ouvertes "
                   "restent lisibles sans réseau, et une saisie faite sans réseau part seule au retour du réseau.")
    picture(document, "coop-accueil-telephone", "Accueil de la coopérative sur un téléphone (compte coop.esp).",
            width_cm=6.5)
    picture(document, "coop-mon-plan-telephone", "« Mon plan » sur un téléphone (compte coop.esp).", width_cm=6.5)

    heading(document, "5. Le scénario du jury en 5 minutes")
    bullets(document, [
        ("Connexion : ", "« Sous-bureau de Maroua »."),
        ("Tableau de bord : ", "16 plans, 42 % d'avancement, 6 engagements en retard dans 5 coopératives, 2 coopératives "
         "sans visite depuis plus de 30 jours ; filtre Partenaire B, puis filière riz."),
        ("Plan d'Espoir : ", "puis l'engagement « Livrer 10 t de riz blanc trié aux normes », ses visites et ses photos."),
        ("Formulaire Kobo : ", "compte « Agent du partenaire B », Espoir, « Tenir l'assemblée générale et afficher le "
         "compte rendu », état Réalisé, Enregistrer ; puis « Passer au sous-bureau pour synchroniser » et « Synchroniser maintenant » : "
         "43 %, 5 retards dans 4 coopératives, Espoir à 50 %."),
        ("Modules : ", "alertes, fiche de stock du riz blanc d'Espoir (imprimer, Excel), prix (oignon +18 % en une semaine à Maroua), "
         "« Nutrition » : séances SBCC et messages illustrés."),
        ("Téléphone : ", "lien public et QR code, compte coop.esp, « À faire » et « Saisir », « Mon plan », mode hors "
         "ligne."),
        ("Courriel du lundi : ", "« Courriels de démonstration » dans le menu du compte, puis « Envoyer maintenant » : "
         "« Engagements en retard : 5 dans 4 coopératives »."),
        ("Après la présentation : ", "« Réinitialiser la démonstration »."),
    ], "List Number")
    para(document, "Le déroulé minute par minute est dans docs/SCENARIO_JURY.md.")

    heading(document, "6. Réinitialiser la démonstration")
    para(document, "Menu du compte (Sous-bureau ou super administrateur), « Réinitialiser la démonstration », puis "
                   "confirmer : les données fictives et les comptes de test reviennent à leur état de départ. On peut aussi "
                   "fermer l'application et double-cliquer sur REINITIALISER_DEMO.bat.")

    heading(document, "7. Si quelque chose ne marche pas")
    table(document, ("Ce que vous voyez", "Que faire"), [
        ("« Python est introuvable »", "Installer Python 3.11 ou plus récent (python.org), case « Add python.exe to PATH » "
         "cochée, puis relancer DEMARRER.bat."),
        ("La page ne s'ouvre pas", f"Vérifier que la fenêtre DEMARRER est ouverte, puis ouvrir {LOCAL_URL} à la main."),
        ("« Le port 8000 est déjà utilisé »", "Une autre fenêtre DEMARRER ou METTRE EN LIGNE tourne déjà : la fermer, "
         "puis relancer."),
        ("« Identifiant ou mot de passe incorrect »", f"Vérifier le compte dans COMPTES_DE_TEST ; le mot de passe est "
         f"{settings.DEMO_PASSWORD}. Après 5 essais, attendre 15 minutes."),
        ("Le compte admin est refusé sur le téléphone", "C'est voulu : par le lien public, il ne s'ouvre pas. Utiliser "
         "suivi.maroua, ou se connecter sur l'ordinateur."),
        ("Le lien public n'apparaît pas", "Vérifier la connexion Internet ; au premier lancement, METTRE_EN_LIGNE.bat "
         "télécharge l'outil cloudflared."),
        ("Les chiffres ne sont plus ceux du scénario", "Réinitialiser la démonstration."),
    ], (6.0, 11.0))
    return document


# --- Crédits des photos ------------------------------------------------------------------------


def photo_credits_markdown() -> str:
    from sbcc.models import PHOTOS, SbccMessage

    titles = dict(SbccMessage.objects.values_list("code", "title"))
    lines = [
        "# Crédits des photos", "",
        "Les photos des messages de sensibilisation (`static/sbcc/photos/`) illustrent la démonstration. Elles viennent "
        "de Wikimedia Commons et gardent leur propre licence, différente de la licence MIT du code.", "",
        "Modifications : chaque photo est recadrée au format 16/10 et réduite à 800 × 500 pixels, avec une version de "
        "480 × 300 pixels pour les téléphones ; les photos prises en "
        "hauteur sont posées entières sur un fond flouté tiré de la même photo. Les photos adaptées d'une licence CC BY-SA "
        "restent sous la même licence.", "",
        "Avant un usage réel, l'équipe nutrition du programme remplace ces photos par des images validées (bouton « Changer "
        "l'image » de la page « Messages SBCC »), en particulier pour le consentement des personnes photographiées.", "",
        "| Message | Photo | Auteur | Licence |", "| --- | --- | --- | --- |",
    ]
    for code, photo in PHOTOS.items():
        name = unquote(photo.source_url.rsplit("File:", 1)[1]).replace("_", " ")
        lines.append(f"| {code} {titles.get(code, '')} | [{name}]({photo.source_url}) | {photo.author} | "
                     f"[{photo.license}]({photo.license_url}) |")
    return fr(chr(10).join(lines)) + chr(10)


def main() -> int:
    DOCS.mkdir(exist_ok=True)
    groups = demo_accounts()
    if not groups:
        print("Aucun compte de démonstration en base : lancez d'abord DEMARRER.bat.")
        return 1
    (DOCS / "COMPTES_DE_TEST.md").write_text(accounts_markdown(groups), encoding="utf-8")
    accounts_docx(groups).save(DOCS / "COMPTES_DE_TEST.docx")
    guide_docx(groups).save(DOCS / "GUIDE_DEMO.docx")
    (DOCS / "CREDITS_PHOTOS.md").write_text(photo_credits_markdown(), encoding="utf-8")
    total = sum(len(rows) for _role, rows in groups)
    print(f"docs/COMPTES_DE_TEST.md, docs/COMPTES_DE_TEST.docx ({total} comptes), docs/GUIDE_DEMO.docx "
          "et docs/CREDITS_PHOTOS.md écrits.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
