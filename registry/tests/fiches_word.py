"""Un fichier Word de fiches de diagnostic, construit pour les tests, de la même forme que celui du programme
(« Fiches individuelles des OP/PME ») : six parties par fiche, avec ses tableaux. Les coopératives et toutes les
valeurs sont inventées : aucune ne vient du vrai document."""
from __future__ import annotations

import io

from docx import Document

DOMAINS = ("Gouvernance", "Gestion", "Production", "Commercialisation", "Transformation", "Post-récolte/qualité",
           "Inclusion", "Climat/environnement", "Nutrition", "Digitalisation")

FIRST = {
    "number": 1, "name": "KOULA SOLEIL", "impc": "61.4", "region": "Adamaoua", "department": "vina",
    "commune": "ngaoundere 3e", "locality": "KOULA-CENTRE (quartier des Puits)", "sector": "Lait", "type": "cooperative",
    "members": "12", "women": "25%", "youth": "50%", "bank": "Oui", "plan": "Oui, document disponible",
    "processing": "Oui", "scores": (88, 74, 44, 52, 31, 92, 63, 79, 57, 97),
    "ranks": "Rang parmi les 150 enquêtées : 7 | Rang régional : 2 | CAH : Profil Climat/environnement & Gestion",
    "constraints": "Pistes coupées en saison des pluies ; Manque de semences certifiées ; Coût du transport vers le marché",
    "findings": "• Registre des ventes : tenu à la main. • Fiche de suivi de la traite : Non; "
                "caisse commune : Oui. • Magasin réfrigéré : Non; téléphone de la coopérative : Oui.",
    "priorities": (("P1 — Transformation", "Hygiène de la traite et lait caillé.", "Atelier pratique puis visite d'échange",
                    "Score Transformation mesuré de nouveau dans un an."),
                   ("P2 — Production", "Alimentation du bétail en saison sèche.", "Conseiller sur place",
                    "Score Production mesuré de nouveau dans un an."),
                   ("P3 — Commercialisation", "Vente groupée aux laiteries.", "Session collective puis suivi",
                    "Score Commercialisation mesuré de nouveau dans un an.")),
    "training": "Besoins de formation déclarés : fabrication du fromage",
}
SECOND = FIRST | {
    "number": 2, "name": "GIC LES ÉLEVEURS DE TCHÉRÉ", "impc": "54.3", "region": "Extrême-Nord",
    "department": "mayo danay", "commune": "kar hay", "locality": "Hamaré-Plaine", "sector": "Œufs", "type": "gic 1",
    "members": "8", "women": "25%", "youth": "0%", "bank": "Non", "plan": "Non", "processing": "Non",
    "scores": (55, 83, 28, 71, 64, 98, 96, 58, 22, 94),
    "ranks": "Rang parmi les 150 enquêtées : 46 | Rang régional : 14 | CAH : Profil Inclusion & Transformation",
    "constraints": "Maladies des volailles ; Vol d’œufs sur la route du marché",
    "training": "éBesoins de formation déclarés : hygiène des œufs",
}


def _pairs(document, rows):
    table = document.add_table(rows=len(rows), cols=4)
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            table.cell(r, c).text = text


def add_fiche(document, fiche: dict) -> None:
    header = document.add_table(rows=1, cols=2)
    header.cell(0, 0).text = f"FICHE {fiche['number']:02d} — {fiche['name']}"
    header.cell(0, 1).text = f"IMPC {fiche['impc']}/100"
    document.add_paragraph("1. Identification et positionnement")
    _pairs(document, [("Région", fiche["region"], "Département", fiche["department"]),
                      ("Arrondissement", fiche["commune"], "Localité / village", fiche["locality"]),
                      ("Filière cible", fiche["sector"], "Type d’organisation", fiche["type"])])
    document.add_paragraph("2. Profil institutionnel, membres et capacités de base")
    _pairs(document, [("Membres", fiche["members"], "% femmes", fiche["women"]),
                      ("% jeunes", fiche["youth"], "Compte bancaire", fiche["bank"]),
                      ("Plan de production", fiche["plan"], "Transformation de base", fiche["processing"])])
    document.add_paragraph("3. Profil de maturité et de potentiel")
    maturity = document.add_table(rows=3, cols=5)
    for index, (label, score) in enumerate(zip(DOMAINS, fiche["scores"])):
        maturity.cell(index // 5, index % 5).text = f"{label} {score}%"
    merged = maturity.cell(2, 0).merge(maturity.cell(2, 4))
    merged.text = fiche["ranks"]
    document.add_paragraph("4. Atouts, fragilités et contraintes observées")
    strengths = document.add_table(rows=3, cols=2)
    for r, (label, text) in enumerate((("Atouts relatifs", "Digitalisation (97%)"),
                                       ("Domaines les plus faibles", "Transformation (31%)"),
                                       ("Contraintes déclarées", fiche["constraints"]))):
        strengths.cell(r, 0).text, strengths.cell(r, 1).text = label, text
    document.add_paragraph("5. Éléments diagnostiques complémentaires")
    document.add_paragraph(fiche["findings"])
    document.add_paragraph("6. Besoins spécifiques et programmation proposée")
    plan = document.add_table(rows=4, cols=4)
    for c, text in enumerate(("Priorité", "Thématique d’appui", "Modalité recommandée", "Indicateur MEAL proposé")):
        plan.cell(0, c).text = text
    for r, row in enumerate(fiche["priorities"], start=1):
        for c, text in enumerate(row):
            plan.cell(r, c).text = text
    document.add_paragraph(fiche["training"])


def fiches_docx(*fiches: dict, month: str = "Septembre 2026") -> bytes:
    document = Document()
    for line in ("ANALYSE DIAGNOSTIQUE CONVERGEFOOD", f"FICHES INDIVIDUELLES DES {len(fiches)} OP/PME", month):
        document.add_paragraph(line)
    for fiche in fiches:
        add_fiche(document, fiche)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
