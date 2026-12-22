"""Import des fiches du diagnostic (« Fiches individuelles des OP/PME », document Word).

Chaque fiche a six parties : 1. identification et positionnement ; 2. profil institutionnel, membres et capacités
de base ; 3. profil de maturité et de potentiel ; 4. atouts, fragilités et contraintes ; 5. éléments diagnostiques
complémentaires ; 6. besoins spécifiques et programmation proposée.

Les parties 1 et 2 remplissent la fiche de la coopérative (elle la tient ensuite à jour) ; la partie 3 devient la
situation de référence de son profil de maturité ; les parties 4 à 6 s'affichent telles quelles. Un nouvel import ne
touche ni aux évaluations de suivi, ni à une fiche que la coopérative a déjà fait confirmer.
"""
from __future__ import annotations

import logging
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.db import transaction
from django.utils import translation

from core import permissions as perms
from core.programme import DEPARTMENTS, PROJECT_REGIONS
from core.text import fold
from plans.constants import SECTORS
from registry import maturity

logger = logging.getLogger(__name__)

PARTNER_TO_COME = ("APRECISER", "Partenaire à préciser")  # la coordination le précise ensuite (import des plans)
CODE_PREFIX = "OP"  # OP01, OP02… : le numéro de la fiche du diagnostic
MONTHS = ("janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre",
          "decembre")
MONTH_NAMES = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
               "novembre", "décembre")
HEADER = re.compile(r"^FICHE\s+(\d+)\s*[—–-]\s*(.+)$", re.IGNORECASE)
INDEX = re.compile(r"IMPC\s*([\d.,]+)\s*/\s*100", re.IGNORECASE)
SECTION = re.compile(r"^([1-6])\.\s")
SCORE = re.compile(r"^(.*?)\s*(\d+(?:[.,]\d+)?)\s*%$")
PERCENT = re.compile(r"(\d+(?:[.,]\d+)?)\s*%?")
RANK = re.compile(r"Rang parmi les (\d+)[^:]*:\s*(\d+)", re.IGNORECASE)
REGIONAL_RANK = re.compile(r"Rang r[ée]gional\s*:\s*(\d+)", re.IGNORECASE)
CLUSTER = re.compile(r"CAH\s*:\s*(?:Profil\s+)?(.+)$", re.IGNORECASE)
PRIORITY = re.compile(r"^(P\d)\s*[—–-]\s*(.+)$")
TRAINING = "besoins de formation declares"


class FicheError(ValueError):
    """Fichier illisible ou import refusé ; le message dit quoi faire."""


@dataclass
class Sheet:
    number: int
    name: str
    index: Decimal | None = None
    region: str = ""
    department: str = ""
    commune: str = ""
    locality: str = ""
    sector: str = ""
    organization_type: str = ""
    members: int = 0
    women_pct: int = 0
    youth_pct: int = 0
    bank_account: bool | None = None
    production_plan: str = ""
    basic_processing: bool | None = None
    scores: dict = field(default_factory=dict)
    rank: int | None = None
    ranked_among: int | None = None
    regional_rank: int | None = None
    cluster: str = ""
    constraints: list = field(default_factory=list)
    findings: list = field(default_factory=list)
    priorities: list = field(default_factory=list)
    training_needs: str = ""

    @property
    def label(self) -> str:
        return f"Fiche {self.number:02d}"

    @property
    def sector_label(self) -> str:
        label = SECTORS.get(self.sector, self.sector)
        return label[:1].upper() + label[1:]


@dataclass
class Reading:
    assessed_on: date | None
    source: str
    sheets: list[Sheet]  # les fiches lues sans problème
    problems: list[str]
    found: int = 0  # toutes les fiches du document

    @property
    def ok(self) -> bool:
        return bool(self.sheets) and not self.problems


# --- Petits outils de lecture ---------------------------------------------------------------------


def _clean(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text or "").split())


def _capital(text: str) -> str:
    text = _clean(text)
    return text[:1].upper() + text[1:]


def _key(text: str) -> str:
    return " ".join(fold(text).replace("-", " ").replace("/", " ").split())


def _region(value: str) -> str | None:
    wanted = _key(value)
    return next((name for name in PROJECT_REGIONS if _key(name) == wanted), None)


def _department(value: str, region: str | None) -> str:
    wanted = _key(value)
    names = DEPARTMENTS.get(region, ()) if region else ()
    for name in (*names, *(name for group in DEPARTMENTS.values() for name in group)):
        if _key(name) == wanted:
            return name
    return _capital(value)


def _sector(value: str) -> str | None:
    wanted = _key(value)
    with translation.override("fr"):  # le document des fiches est en français
        return next((key for key, label in SECTORS.items() if wanted in (_key(key), _key(str(label)))), None)


def _organization_type(value: str) -> str:
    wanted = re.sub(r"[\d\s]+$", "", _key(value))
    if wanted.startswith("coop"):
        return "cooperative"
    if wanted in ("gic", "pme", "association"):
        return wanted
    return "autre"


def _yes_no(value: str) -> bool | None:
    wanted = _key(value)
    if wanted.startswith("oui"):
        return True
    if wanted.startswith("non"):
        return False
    return None


def _production_plan(value: str) -> str:
    wanted = _key(value)
    if wanted.startswith("oui"):
        return "document" if "document" in wanted and "sans" not in wanted else "oui"
    return "non" if wanted.startswith("non") else ""


def _number(text: str) -> Decimal:
    return Decimal(text.replace(",", "."))


def _percent(value: str) -> int | None:
    match = PERCENT.search(value or "")
    if not match:
        return None
    return int(_number(match.group(1)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _diagnostic_date(lines: list[str]) -> tuple[date | None, str]:
    month_line = next((line for line in lines if re.fullmatch(r"[a-z]+ \d{4}", _key(line))
                       and _key(line).split()[0] in MONTHS), "")
    if not month_line:
        return None, ""
    month_name, year = _key(month_line).split()
    month = MONTHS.index(month_name) + 1
    title = "Analyse diagnostique ConvergeFood" if any(_key(line) == "analyse diagnostique convergefood"
                                                       for line in lines) else "Diagnostic des coopératives"
    return date(int(year), month, 1), f"{title}, {MONTH_NAMES[month - 1]} {year}"


# --- Lecture du document -----------------------------------------------------------------------------


def _rows(table) -> list[list[str]]:
    return [[_clean(cell.text) for cell in row.cells] for row in table.rows]


def _pairs(rows) -> dict[str, str]:
    found = {}
    for row in rows:
        for position in range(0, len(row) - 1, 2):
            found[_key(row[position])] = row[position + 1]
    return found


def _identification(sheet: Sheet, rows, problems: list[str]) -> None:
    values = _pairs(rows)
    typed_region = values.get("region", "")
    region = _region(typed_region)
    if region is None:
        problems.append(f"{sheet.label} : région inconnue « {typed_region} » (Extrême-Nord, Adamaoua ou Est).")
    sheet.region = region or ""
    sheet.department = _department(values.get("departement", ""), region)
    sheet.commune = _capital(values.get("arrondissement", ""))
    sheet.locality = _capital(values.get("localite village", ""))
    typed_sector = values.get("filiere cible", "")
    sector = _sector(typed_sector)
    if sector is None:
        problems.append(f"{sheet.label} : filière inconnue « {typed_sector} ».")
    sheet.sector = sector or ""
    sheet.organization_type = _organization_type(values.get("type d’organisation", values.get("type d'organisation", "")))


def _institution(sheet: Sheet, rows, problems: list[str]) -> None:
    values = _pairs(rows)
    try:
        sheet.members = int(_number(values.get("membres", "")))
    except InvalidOperation:
        problems.append(f"{sheet.label} : nombre de membres illisible « {values.get('membres', '')} ».")
    for key, attribute in (("% femmes", "women_pct"), ("% jeunes", "youth_pct")):
        value = _percent(values.get(key, ""))
        if value is None or not 0 <= value <= 100:
            problems.append(f"{sheet.label} : pourcentage illisible « {values.get(key, '')} » ({key}).")
        else:
            setattr(sheet, attribute, value)
    sheet.bank_account = _yes_no(values.get("compte bancaire", ""))
    sheet.production_plan = _production_plan(values.get("plan de production", ""))
    sheet.basic_processing = _yes_no(values.get("transformation de base", ""))


def _maturity(sheet: Sheet, rows, problems: list[str]) -> None:
    for row in rows:
        for cell in row:
            match = SCORE.match(cell)
            key = maturity.domain_key(match.group(1)) if match else ""
            if key:
                sheet.scores[key] = int(_number(match.group(2)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            elif RANK.search(cell):
                rank, regional, cluster = RANK.search(cell), REGIONAL_RANK.search(cell), CLUSTER.search(cell)
                sheet.ranked_among, sheet.rank = int(rank.group(1)), int(rank.group(2))
                sheet.regional_rank = int(regional.group(1)) if regional else None
                sheet.cluster = cluster.group(1).strip() if cluster else ""
    if len(sheet.scores) < len(maturity.DOMAINS):
        problems.append(f"{sheet.label} : profil de maturité incomplet ({len(sheet.scores)} domaines sur "
                        f"{len(maturity.DOMAINS)}).")


def _strengths(sheet: Sheet, rows) -> None:
    for row in rows:
        if len(row) >= 2 and _key(row[0]) == "contraintes declarees":
            sheet.constraints = [item.strip() for item in row[1].split(";") if item.strip()]


def _priorities(sheet: Sheet, rows) -> None:
    for row in rows[1:]:
        match = PRIORITY.match(row[0]) if row else None
        if not match or len(row) < 4:
            continue
        domain = maturity.domain_key(match.group(2)) or match.group(2).strip()
        sheet.priorities.append({"rank": match.group(1), "domain": domain, "support": row[1], "modality": row[2],
                                 "indicator": row[3]})


def _paragraph(sheet: Sheet, section: int, text: str) -> None:
    plain = fold(text)
    if TRAINING in plain:
        sheet.training_needs = _clean(text.split(":", 1)[1]) if ":" in text else ""
    elif section == 5:
        sheet.findings += [_clean(part) for part in text.split("•") if _clean(part)]


def read(handle) -> Reading:
    """Lit le document Word des fiches. Lève FicheError si ce n'est pas un document Word ou s'il n'a aucune fiche."""
    from docx import Document
    from docx.opc.exceptions import PackageNotFoundError
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        document = Document(handle)
    except (PackageNotFoundError, zipfile.BadZipFile, KeyError, ValueError) as error:
        raise FicheError("Ce fichier n'est pas un document Word (.docx) : enregistrez les fiches au format Word, "
                         "puis téléversez-les de nouveau.") from error
    sheets: list[Sheet] = []
    problems: list[str] = []
    before: list[str] = []
    current, section = None, 0
    readers = {1: _identification, 2: _institution, 3: _maturity}
    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            text = _clean(Paragraph(child, document).text)
            if not text:
                continue
            match = SECTION.match(text)
            if current is None:
                before.append(text)
            elif match:
                section = int(match.group(1))
            else:
                _paragraph(current, section, text)
            continue
        if tag != "tbl":
            continue
        rows = _rows(Table(child, document))
        header = HEADER.match(rows[0][0]) if rows and rows[0] else None
        if header:
            index = INDEX.search(rows[0][-1])
            current = Sheet(number=int(header.group(1)), name=_clean(header.group(2)),
                            index=_number(index.group(1)) if index else None)
            sheets.append(current)
            section = 0
        elif current is not None and section in readers:
            readers[section](current, rows, problems)
        elif current is not None and section == 4:
            _strengths(current, rows)
        elif current is not None and section == 6:
            _priorities(current, rows)
    if not sheets:
        raise FicheError("Aucune fiche trouvée : le document doit contenir les fiches du diagnostic "
                         "(un tableau « FICHE 01 — nom de l'organisation » en tête de chacune).")
    assessed_on, source = _diagnostic_date(before)
    if assessed_on is None:
        problems.insert(0, "Date du diagnostic introuvable : écrivez le mois et l'année (« Septembre 2026 ») en tête "
                           "du document.")
    wrong = {problem.split(" : ", 1)[0] for problem in problems}
    return Reading(assessed_on, source, [sheet for sheet in sheets if sheet.label not in wrong], problems, len(sheets))


# --- Import --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Match:
    sheet: Sheet
    cooperative: object  # Cooperative existante, ou None
    code: str

    @property
    def label(self) -> str:
        if self.cooperative is None:
            return f"nouvelle coopérative, code {self.code}"
        return f"coopérative existante, code {self.code}"


@dataclass(frozen=True)
class Summary:
    created: int
    updated: int


def _new_code(number: int, taken: set[str]) -> str:
    code = f"{CODE_PREFIX}{number:02d}"
    suffix = 2
    while code in taken:
        code = f"{CODE_PREFIX}{number:02d}-{suffix}"
        suffix += 1
    taken.add(code)
    return code


def matches(reading: Reading) -> list[Match]:
    """Pour chaque fiche, la coopérative qu'elle met à jour (même nom, sans tenir compte des accents ni des
    majuscules), ou le code de la coopérative qu'elle crée."""
    from plans.models import Cooperative

    existing = {_key(coop.name): coop for coop in Cooperative.objects.all()}
    taken = set(Cooperative.objects.values_list("code", flat=True))
    found = []
    for sheet in reading.sheets:
        coop = existing.get(_key(sheet.name))
        found.append(Match(sheet, coop, coop.code if coop else _new_code(sheet.number, taken)))
    return found


def _share(members: int, percent: int) -> int:
    return int((Decimal(members) * percent / 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _write_sheet(coop, sheet: Sheet) -> None:
    from registry.services import sheet_of

    record = sheet_of(coop)
    if record.confirmed_at is not None:  # la coopérative a déjà fait confirmer sa fiche : on n'y touche plus
        return
    coop.region, coop.department, coop.commune, coop.sector = sheet.region, sheet.department, sheet.commune, sheet.sector
    coop.members, coop.women_members = sheet.members, _share(sheet.members, sheet.women_pct)
    coop.save()
    record.young_members = _share(sheet.members, sheet.youth_pct)
    record.locality, record.organization_type = sheet.locality, sheet.organization_type
    record.bank_account, record.production_plan = sheet.bank_account, sheet.production_plan
    record.basic_processing = sheet.basic_processing
    record.save()


def apply(reading: Reading, by) -> Summary:
    from plans.models import Cooperative, Partner
    from registry.models import Diagnostic, MaturityAssessment

    if not perms.can_import(by):
        raise FicheError("Seule la coordination importe les fiches du diagnostic.")
    if not reading.ok:
        raise FicheError("Corrigez d'abord le document : " + " ".join(reading.problems[:3]))
    created = updated = 0
    with transaction.atomic():
        partner = None
        for match in matches(reading):
            sheet, coop = match.sheet, match.cooperative
            if coop is None:
                if partner is None:
                    partner, _ = Partner.objects.get_or_create(code=PARTNER_TO_COME[0],
                                                               defaults={"name": PARTNER_TO_COME[1]})
                coop = Cooperative.objects.create(code=match.code, name=sheet.name, region=sheet.region,
                                                  sector=sheet.sector, partner=partner)
                created += 1
            else:
                updated += 1
            _write_sheet(coop, sheet)
            source = f"{reading.source}, fiche {sheet.number:02d}"
            MaturityAssessment.objects.update_or_create(cooperative=coop, is_reference=True, defaults={
                "assessed_on": reading.assessed_on, "source": source, "index": sheet.index, "scores": sheet.scores,
                "rank": sheet.rank, "ranked_among": sheet.ranked_among, "regional_rank": sheet.regional_rank,
                "cluster": sheet.cluster, "recorded_by": by})
            Diagnostic.objects.update_or_create(cooperative=coop, defaults={
                "source": source, "constraints": sheet.constraints, "findings": sheet.findings,
                "priorities": sheet.priorities, "training_needs": sheet.training_needs, "updated_by": by})
    logger.info("Fiches du diagnostic importées par %s : %d créées, %d mises à jour.", by.get_username(), created, updated)
    return Summary(created, updated)
