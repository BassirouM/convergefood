"""Import Excel des plans d'engagement (format de demo/plans_engagement_demo.xlsx).

Deux étapes : `check_plan_workbook` contrôle tout sans rien écrire ; `apply_plan_workbook` contrôle
puis écrit dans une seule transaction. Un fichier avec une erreur ne modifie rien.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import translation

from core import dates
from plans.constants import DOMAINS, REGIONS, SECTORS
from plans.models import Commitment, Cooperative, ImportRun, Market, Partner, Plan
from plans.reference import MARKETS, ensure_markets

COOP_SHEET = "Cooperatives"
COMMITMENT_SHEET = "Engagements"
COOP_COLUMNS = [
    "code_cooperative", "nom", "region", "departement", "commune", "filiere",
    "partenaire", "marche_reference", "membres", "dont_femmes", "date_validation_plan",
]
COMMITMENT_COLUMNS = [
    "code_engagement", "code_cooperative", "domaine", "engagement", "responsable", "cible", "unite", "echeance",
]
UNREADABLE = "Fichier illisible : enregistrez-le au format Excel (.xlsx)."
# La ligne d'exemple de chaque feuille du modèle. Laissée dans un fichier, elle est refusée : elle n'entre pas dans la base.
EXAMPLE_COOP = ["XYZ", "Coopérative exemple", "Extrême-Nord", "Mayo-Danay", "Yagoua", "riz", "Partenaire B", "YAG",
                40, 20, date(2027, 1, 27)]
EXAMPLE_COMMITMENT = ["XYZ-01", "XYZ", "volumes_qualite", "Livrer 5 t de riz blanc trié", "Responsable commercial",
                      5, "t", date(2027, 6, 30)]
EXAMPLE_LEFT = "c'est la ligne d'exemple du modèle. Remplacez-la ou supprimez-la."
DEFAULT_REGION = REGIONS[0]  # une région laissée vide : celle de la première version du programme
REGION_CHOICE = f"{', '.join(REGIONS[:-1])} ou {REGIONS[-1]}"
LIST_ROWS = 500  # lignes du modèle où une liste de valeurs est proposée


@dataclass
class ImportResult:
    ok: bool = False
    errors: list[str] = field(default_factory=list)
    created: dict = field(default_factory=lambda: {"cooperatives": 0, "commitments": 0})
    updated: dict = field(default_factory=lambda: {"cooperatives": 0, "commitments": 0})
    preview: list[dict] = field(default_factory=list)
    cooperatives: list[dict] = field(default_factory=list)
    commitments: list[dict] = field(default_factory=list)

    @property
    def total_cooperatives(self) -> int:
        return len(self.cooperatives)

    @property
    def total_commitments(self) -> int:
        return len(self.commitments)


# --- Lecture des valeurs ------------------------------------------------------------------------


def _plain(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", normalized).strip().lower()


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return unicodedata.normalize("NFC", str(value)).strip()  # accents saisis en deux caractères : recomposés


def parse_date(value) -> date | None:
    """Accepte une date Excel, « 31/03/2027 », « 31-03-2027 » ou « 2027-03-31 »."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = _text(value)
    for pattern in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    raise ValueError(text)


def parse_number(value) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(_text(value).replace(" ", "").replace(" ", "").replace(",", "."))
    except InvalidOperation as error:
        raise ValueError(_text(value)) from error


def parse_count(value) -> int:
    number = parse_number(value)
    if number is None:
        return 0
    if number < 0 or number != number.to_integral_value():
        raise ValueError(_text(value))
    return int(number)


def _code_from_label(value: str, mapping: dict[str, str]) -> str | None:
    """Accepte le code (« volumes_qualite ») ou le libellé (« Volumes et qualité »)."""
    plain = _plain(value)
    with translation.override("fr"):
        french = {code: _plain(str(label)) for code, label in mapping.items()}
    for code, label in mapping.items():
        if plain in (_plain(code), french[code], _plain(str(label))):
            return code
    return None


def _region(value: str) -> str | None:
    """La région telle que le programme l'écrit (« extreme nord » devient « Extrême-Nord ») ; None si elle est inconnue."""
    wanted = _plain(value).replace("-", " ")
    for name in REGIONS:
        if wanted == _plain(name).replace("-", " "):
            return name
    return None


def _is_example(code: str, label: str, example: list, label_position: int) -> bool:
    return code == example[0] and _plain(label) == _plain(example[label_position])


def _partner_code(value: str) -> str | None:
    plain = _plain(value)
    match = re.fullmatch(r"(?:partenaire )?([a-z0-9]{1,10})", plain)
    return match.group(1).upper() if match else None


# --- Lecture du classeur ---------------------------------------------------------------------------


def _find_sheet(workbook, name: str):
    for sheet in workbook.worksheets:
        if _plain(sheet.title) == _plain(name):
            return sheet
    return None


def _rows(sheet, expected: list[str], label: str, errors: list[str]):
    header = [_plain(_text(cell)) for cell in next(sheet.iter_rows(min_row=1, max_row=1, values_only=True), ())]
    positions = {}
    for name in expected:
        if name in header:
            positions[name] = header.index(name)
        else:
            errors.append(f"Feuille {label} : colonne « {name} » absente.")
    if len(positions) != len(expected):
        return []
    rows = []
    for number, values in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
        if values is None or all(value in (None, "") for value in values):
            continue
        rows.append((number, {name: values[index] if index < len(values) else None for name, index in positions.items()}))
    return rows


def _read_cooperatives(rows, errors: list[str]) -> list[dict]:
    known_markets = set(MARKETS) | set(Market.objects.values_list("code", flat=True))
    seen: dict[str, int] = {}
    result = []
    for number, row in rows:
        where = f"Coopératives, ligne {number}"
        code = _text(row["code_cooperative"]).upper()
        if not code:
            errors.append(f"{where} : code de coopérative vide")
            continue
        if code in seen:
            errors.append(f"{where} : coopérative en double « {code} » (déjà ligne {seen[code]})")
            continue
        seen[code] = number
        if _is_example(code, _text(row["nom"]), EXAMPLE_COOP, COOP_COLUMNS.index("nom")):
            errors.append(f"{where} : {EXAMPLE_LEFT}")
            continue
        typed_region = _text(row["region"])
        region = _region(typed_region) if typed_region else DEFAULT_REGION
        if region is None:
            errors.append(f"{where} : région inconnue « {typed_region} » (écrire {REGION_CHOICE})")
        item = {"line": number, "code": code, "name": _text(row["nom"]), "region": region or typed_region,
                "department": _text(row["departement"]), "commune": _text(row["commune"])}
        if not item["name"]:
            errors.append(f"{where} : nom vide")
        sector = _code_from_label(_text(row["filiere"]), SECTORS)
        if sector is None:
            errors.append(f"{where} : filière inconnue « {_text(row['filiere'])} »")
        item["sector"] = sector
        partner = _partner_code(_text(row["partenaire"]))
        if partner is None:
            errors.append(f"{where} : partenaire illisible « {_text(row['partenaire'])} »")
        item["partner"] = partner
        market = _text(row["marche_reference"]).upper()
        if market and market not in known_markets:
            errors.append(f"{where} : marché inconnu « {market} »")
        item["market"] = market or None
        try:
            item["members"] = parse_count(row["membres"])
            item["women_members"] = parse_count(row["dont_femmes"])
            if item["women_members"] > item["members"]:
                errors.append(f"{where} : plus de femmes ({item['women_members']}) que de membres ({item['members']})")
        except ValueError as error:
            errors.append(f"{where} : nombre de membres illisible « {error} »")
        try:
            item["validated_on"] = parse_date(row["date_validation_plan"])
        except ValueError as error:
            errors.append(f"{where} : date de validation illisible « {error} » (écrire 27/01/2027)")
            item["validated_on"] = None
        result.append(item)
    return result


def _read_commitments(rows, coop_codes: set[str], errors: list[str]) -> list[dict]:
    seen: dict[str, int] = {}
    result = []
    for number, row in rows:
        where = f"Ligne {number}"
        code = _text(row["code_engagement"]).upper()
        if not code:
            errors.append(f"{where} : code d'engagement vide")
            continue
        if code in seen:
            errors.append(f"{where} : code d'engagement en double « {code} » (déjà ligne {seen[code]})")
            continue
        seen[code] = number
        if _is_example(code, _text(row["engagement"]), EXAMPLE_COMMITMENT, COMMITMENT_COLUMNS.index("engagement")):
            errors.append(f"{where} : {EXAMPLE_LEFT}")
            continue
        coop = _text(row["code_cooperative"]).upper()
        if coop not in coop_codes:
            errors.append(f"{where} : coopérative inconnue « {coop} »")
        domain = _code_from_label(_text(row["domaine"]), DOMAINS)
        if domain is None:
            errors.append(f"{where} : domaine inconnu « {_text(row['domaine'])} »")
        text = _text(row["engagement"])
        if not text:
            errors.append(f"{where} : texte de l'engagement vide")
        try:
            target = parse_number(row["cible"])
        except ValueError as error:
            errors.append(f"{where} : cible illisible « {error} »")
            target = None
        try:
            due = parse_date(row["echeance"])
            if due is None:
                errors.append(f"{where} : échéance vide")
        except ValueError as error:
            errors.append(f"{where} : échéance illisible « {error} » (écrire 31/03/2027)")
            due = None
        result.append({"line": number, "code": code, "coop": coop, "domain": domain, "text": text,
                       "owner_role": _text(row["responsable"]), "target": target, "unit": _text(row["unite"]),
                       "due_date": due})
    return result


def _read(fileobj) -> ImportResult:
    import openpyxl

    result = ImportResult()
    try:
        workbook = openpyxl.load_workbook(fileobj, data_only=True, read_only=True)
    except Exception:  # openpyxl lève des erreurs variées pour un fichier qui n'est pas un classeur
        result.errors.append(UNREADABLE)
        return result
    try:
        sheets = {}
        for name in (COOP_SHEET, COMMITMENT_SHEET):
            sheets[name] = _find_sheet(workbook, name)
            if sheets[name] is None:
                result.errors.append(f"Feuille « {name} » absente du fichier.")
        if result.errors:
            return result
        coop_rows = _rows(sheets[COOP_SHEET], COOP_COLUMNS, COOP_SHEET, result.errors)
        commitment_rows = _rows(sheets[COMMITMENT_SHEET], COMMITMENT_COLUMNS, COMMITMENT_SHEET, result.errors)
        if result.errors:
            return result
        result.cooperatives = _read_cooperatives(coop_rows, result.errors)
        known = {item["code"] for item in result.cooperatives} | set(Cooperative.objects.values_list("code", flat=True))
        result.commitments = _read_commitments(commitment_rows, known, result.errors)
        if not result.commitments and not result.errors:
            result.errors.append("Feuille Engagements : aucune ligne à importer.")
    finally:
        workbook.close()
    return result


# --- Comparaison avec la base, puis écriture ----------------------------------------------------------


def _plan_year(item: dict) -> int:
    return item["validated_on"].year if item.get("validated_on") else dates.today().year


def _coop_values(item: dict) -> dict:
    return {
        "name": item["name"], "region": item["region"], "department": item["department"], "commune": item["commune"],
        "sector": item["sector"], "members": item["members"], "women_members": item["women_members"],
    }


def _commitment_values(item: dict) -> dict:
    return {"domain": item["domain"], "text": item["text"], "owner_role": item["owner_role"],
            "target": item["target"], "unit": item["unit"], "due_date": item["due_date"]}


def _differs(instance, values: dict) -> bool:
    for name, value in values.items():
        current = getattr(instance, name)
        if isinstance(current, Decimal) or isinstance(value, Decimal):
            if (current is None) != (value is None) or (current is not None and Decimal(current) != Decimal(value)):
                return True
        elif current != value:
            return True
    return False


def _compare(result: ImportResult) -> None:
    existing_coops = {coop.code: coop for coop in Cooperative.objects.select_related("partner", "reference_market")}
    existing_items = {item.code: item for item in Commitment.objects.select_related("plan__cooperative")}
    preview: dict[str, dict] = {}
    for item in result.cooperatives:
        coop = existing_coops.get(item["code"])
        if coop is None:
            status = "nouvelle"
            result.created["cooperatives"] += 1
        else:
            changed = _differs(coop, _coop_values(item)) or coop.partner.code != item["partner"] or (
                (coop.reference_market.code if coop.reference_market else None) != item["market"]
            )
            status = "modifiée" if changed else "inchangée"
            result.updated["cooperatives"] += int(changed)
        preview[item["code"]] = {"code": item["code"], "name": item["name"], "commune": item["commune"],
                                 "status": status, "new": 0, "updated": 0, "total": 0}
    for item in result.commitments:
        row = preview.setdefault(item["coop"], {"code": item["coop"], "name": item["coop"], "commune": "",
                                                "status": "inchangée", "new": 0, "updated": 0, "total": 0})
        row["total"] += 1
        current = existing_items.get(item["code"])
        if current is None:
            row["new"] += 1
            result.created["commitments"] += 1
        elif current.plan.cooperative.code != item["coop"] or _differs(current, _commitment_values(item)):
            row["updated"] += 1
            result.updated["commitments"] += 1
    result.preview = sorted(preview.values(), key=lambda row: row["name"])


def check_plan_workbook(fileobj) -> ImportResult:
    """Contrôle complet et aperçu, sans rien écrire."""
    result = _read(fileobj)
    if not result.errors:
        _compare(result)
    result.ok = not result.errors
    return result


def apply_plan_workbook(fileobj, user=None, filename: str = "") -> ImportResult:
    """Contrôle puis écrit tout, dans une transaction ; rien n'est écrit s'il y a une erreur."""
    result = check_plan_workbook(fileobj)
    if result.ok:
        with transaction.atomic():
            _write(result)
    ImportRun.objects.create(
        user=user if getattr(user, "is_authenticated", False) else None,
        filename=filename[:255],
        ok=result.ok,
        cooperatives_created=result.created["cooperatives"],
        cooperatives_updated=result.updated["cooperatives"],
        commitments_created=result.created["commitments"],
        commitments_updated=result.updated["commitments"],
        errors=result.errors[:200],
    )
    return result


def _write(result: ImportResult) -> None:
    ensure_markets()
    markets = {market.code: market for market in Market.objects.all()}
    plans: dict[str, Plan] = {}
    for item in result.cooperatives:
        partner, _ = Partner.objects.get_or_create(code=item["partner"], defaults={"name": f"Partenaire {item['partner']}"})
        values = _coop_values(item) | {"partner": partner, "reference_market": markets.get(item["market"])}
        coop, _ = Cooperative.objects.update_or_create(code=item["code"], defaults=values)
        year = _plan_year(item)
        plan, _ = Plan.objects.update_or_create(
            cooperative=coop, year=year,
            defaults={"title": f"Plan d'engagement {year}", "validated_on": item["validated_on"]},
        )
        plans[coop.code] = plan
    for item in result.commitments:
        plan = plans.get(item["coop"])
        if plan is None:
            coop = Cooperative.objects.get(code=item["coop"])
            plan = coop.plans.order_by("-year").first() or Plan.objects.create(
                cooperative=coop, year=dates.today().year, title=f"Plan d'engagement {dates.today().year}"
            )
            plans[item["coop"]] = plan
        current = Commitment.objects.filter(code=item["code"]).first()
        values = _commitment_values(item)
        if current is None:
            Commitment.objects.create(code=item["code"], plan=plan, **values)
        elif current.plan_id != plan.pk or _differs(current, values):
            for name, value in values.items():
                setattr(current, name, value)
            current.plan = plan
            current.save()


def template_workbook():
    """Modèle vide : mêmes feuilles et colonnes que le fichier de démonstration, une ligne d'exemple."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    markets = MARKETS | {code: name for code, name in Market.objects.values_list("code", "name") if code not in MARKETS}

    workbook = openpyxl.Workbook()
    readme = workbook.active
    readme.title = "Lisez-moi"
    for line in (
        "Plans d'engagement des coopératives : modèle d'import.",
        "",
        "Feuille Cooperatives : une ligne par coopérative.",
        "Feuille Engagements : une ligne par engagement du plan. Leur nombre est libre : il peut changer d'une "
        "coopérative à l'autre.",
        "La ligne 2 de chaque feuille est un exemple : remplacez-la par vos données, ou supprimez-la.",
        f"Régions : {REGION_CHOICE}.",
        f"Domaines : {', '.join(DOMAINS)}.",
        f"Filières : {', '.join(SECTORS)}.",
        "Partenaire : un code court, 10 lettres ou chiffres au plus, sans espace (par exemple A, affiché "
        "« Partenaire A »).",
        f"Marché de référence : {', '.join(f'{code} ({name})' for code, name in markets.items())}. "
        "Laissez la case vide si le marché n'est pas dans cette liste.",
        "Dates : 31/03/2027. Cible et unité : facultatives (par exemple 10 et t).",
        "Un fichier qui contient une erreur ne modifie rien : corrigez la ligne indiquée et recommencez.",
    ):
        readme.append([line])
    readme.column_dimensions["A"].width = 100
    bold = Font(bold=True)
    fill = PatternFill("solid", fgColor="E2F2FB")
    examples = {
        COOP_SHEET: (COOP_COLUMNS, EXAMPLE_COOP),
        COMMITMENT_SHEET: (COMMITMENT_COLUMNS, EXAMPLE_COMMITMENT),
    }
    choices = {COOP_SHEET: {"region": REGIONS, "filiere": list(SECTORS)}, COMMITMENT_SHEET: {"domaine": list(DOMAINS)}}
    for title, (columns, example) in examples.items():
        sheet = workbook.create_sheet(title)
        sheet.append(columns)
        sheet.append(example)
        for cell in sheet[1]:
            cell.font = bold
            cell.fill = fill
        for index, name in enumerate(columns, start=1):
            sheet.column_dimensions[get_column_letter(index)].width = max(14, len(name) + 4)
        for cell in sheet[2]:
            if isinstance(cell.value, date):
                cell.number_format = "DD/MM/YYYY"
        for name, values in choices[title].items():
            letter = get_column_letter(columns.index(name) + 1)
            rule = DataValidation(type="list", formula1=f'"{",".join(values)}"', allow_blank=True)
            rule.errorTitle, rule.error = "Valeur hors de la liste", "Choisissez une valeur dans la liste proposée."
            sheet.add_data_validation(rule)
            rule.add(f"{letter}2:{letter}{LIST_ROWS + 1}")
    return workbook
