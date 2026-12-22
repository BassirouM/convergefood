"""Le programme tel que le site le présente : ses régions et ses partenaires.

Aucune agence n'est mise en avant : le gouvernement d'abord, les agences par ordre alphabétique, le bailleur à la
fin. Un partenaire s'affiche par son logo quand le fichier existe (`static/partenaires/<clé>.svg`, `.webp` ou
`.png`), sinon par son nom : la page reste complète sans les logos."""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.utils.translation import gettext, gettext_lazy, pgettext_lazy
from PIL import Image

# Régions où le programme est mis en œuvre, et le sous-bureau qui suit chacune.
PROJECT_REGIONS = {"Extrême-Nord": "Maroua", "Adamaoua": "Ngaoundéré", "Est": "Bertoua"}
# Le nom affiché de chaque région ; les données gardent le nom officiel français.
REGION_NAMES = {"Extrême-Nord": gettext_lazy("Extrême-Nord"), "Adamaoua": gettext_lazy("Adamaoua"),
                "Est": pgettext_lazy("région", "Est")}
# Départements de ces régions, écrits comme dans les textes officiels : un département tapé sans accent ni trait
# d'union (« lom et djerem ») retrouve son nom (« Lom-et-Djérem »).
DEPARTMENTS = {
    "Extrême-Nord": ("Diamaré", "Logone-et-Chari", "Mayo-Danay", "Mayo-Kani", "Mayo-Sava", "Mayo-Tsanaga"),
    "Adamaoua": ("Djérem", "Faro-et-Déo", "Mayo-Banyo", "Mbéré", "Vina"),
    "Est": ("Boumba-et-Ngoko", "Haut-Nyong", "Kadey", "Lom-et-Djérem"),
}

AGENCY_CODES = ("FAO", "ONUDI", "PAM", "UNCDF", "UNEP")
FEEDBACK_LINE = "8099"  # numéro vert du PAM : plaintes, suggestions et questions, appel gratuit
LOGO_FOLDER = "partenaires"
LOGO_FORMATS = ("svg", "webp", "png")  # du plus net et léger au plus lourd
LOGO_AREA = 4800  # surface d'affichage visée pour chaque logo, en pixels carrés
LOGO_MAX_WIDTH, LOGO_MAX_HEIGHT = 170, 56  # en pixels


@dataclass(frozen=True)
class Partner:
    key: str  # nom du fichier de son logo, sans l'extension
    short: str  # ce qui s'affiche tant que le logo manque
    name: str  # nom complet : texte de remplacement du logo, info-bulle du sigle


GOVERNMENT = (Partner("cameroun", gettext_lazy("République du Cameroun"),
                      gettext_lazy("République du Cameroun")),)
DONORS = (Partner("joint-sdg-fund", "Joint SDG Fund", "Joint SDG Fund"),)


def region_name(name: str) -> str:
    """Le nom d'une région dans la langue de la page (« Extrême-Nord », « Far North ») ; une autre garde le sien."""
    return str(REGION_NAMES.get(name, name))


def agencies() -> tuple[Partner, ...]:
    from core.accounts import ORGANIZATION_NAMES, organization_label  # import tardif : ce module se charge avant les modèles

    return tuple(Partner(code.lower(), organization_label(code), ORGANIZATION_NAMES[code]) for code in sorted(AGENCY_CODES))


@lru_cache(maxsize=None)
def logo_file(key: str) -> str:
    """Le fichier du logo dans les fichiers statiques, ou une chaîne vide s'il n'a pas été déposé."""
    for extension in LOGO_FORMATS:
        path = f"{LOGO_FOLDER}/{key}.{extension}"
        if finders.find(path):
            return path
    return ""


def display_size(width: int, height: int) -> tuple[int, int]:
    """La taille d'affichage d'un logo : la même surface pour tous, dans la limite d'une largeur et d'une hauteur.

    Un logo tout en longueur et des armoiries tout en hauteur pèsent ainsi le même poids à l'œil, sans déformation."""
    ratio = width / height
    shown_width, shown_height = math.sqrt(LOGO_AREA * ratio), math.sqrt(LOGO_AREA / ratio)
    scale = min(1.0, LOGO_MAX_WIDTH / shown_width, LOGO_MAX_HEIGHT / shown_height)
    return max(1, round(shown_width * scale)), max(1, round(shown_height * scale))


@lru_cache(maxsize=None)
def logo_size(path: str) -> tuple[int, int] | None:
    """La taille d'affichage du fichier, ou None si elle ne se lit pas (un SVG) : la feuille de style fixe alors la hauteur."""
    found = finders.find(path)
    if not found:
        return None
    try:
        with Image.open(found) as image:
            return display_size(*image.size)
    except (OSError, ValueError):
        return None


def _shown(partner: Partner) -> dict:
    path = logo_file(partner.key)
    width, height = (logo_size(path) if path else None) or (None, None)
    return {"short": partner.short, "name": partner.name, "logo": static(path) if path else "",
            "width": width, "height": height}


def groups() -> list[dict]:
    """Ce que montre le bandeau des partenaires : qui met en œuvre, puis qui finance."""
    return [
        {"title": gettext("Mise en œuvre"), "partners": [_shown(partner) for partner in GOVERNMENT + agencies()]},
        {"title": gettext("Financement"), "partners": [_shown(partner) for partner in DONORS]},
    ]
