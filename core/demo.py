"""Démonstration : comptes de test, chargement complet (`demo_setup`) et contrôles (`verifier_demo`).

Chaque module apporte ses chargeurs et ses contrôles par les points d'extension de `core/modules.py`
(`demo_reset`, `demo_load`, `demo_finish`, `demo_checks`). Les chiffres attendus sont ceux de
`demo/attendus_demo.json` (date simulée : 19 avril 2027).
"""
from __future__ import annotations

import json
import logging
import shutil
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction

from core import audit, dates
from core import permissions as perms
from core.accounts import (DEMO_AGENCY_ACCOUNTS, DEMO_AGENCY_ADMIN_ACCOUNTS, DEMO_COOP_CODES, DEMO_MEMBER_ACCOUNTS,
                           STAFF_ORGANIZATIONS, all_demo_usernames, demo_agency_admin_usernames,
                           demo_agency_usernames, demo_member_usernames, demo_usernames, role_of, scope_label)
from core.models import AccessRequest, AuditEntry, UserProfile
from core.modules import resolve, run_hooks
from core.network import hosted
from kobo.demo import load_demo_submissions
from kobo.models import KoboExchange, MockSubmission, SyncRun
from kobo.parsing import SubmissionError, decimal_text, parse_day
from kobo.registry import get_form
from kobo.simulation import create_mock_submission
from kobo.formats import validation_record
from kobo.sync import run_sync, sync_all, sync_summary
from plans.constants import APPROVED
from plans.importer import apply_plan_workbook
from plans.models import Commitment, Cooperative, FollowUp, ImportRun, Market, Partner, Plan
from plans.reference import ensure_markets, ensure_partners
from plans.services import cooperative_progress, dashboard_data, last_visits, plan_view

PLANS_FILE = "plans_engagement_demo.xlsx"
EXPECTED_FILE = "attendus_demo.json"
RECENT_DAYS = 7  # les visites de la dernière semaine restent « à valider » : la file de validation a du contenu
VALIDATOR = "suivi.maroua"
logger = logging.getLogger(__name__)
MEDIA_FOLDERS = ("preuves", "kobo-simule")

STAFF_ACCOUNTS = (
    # identifiant, nom affiché, profil, code du partenaire, nom d'utilisateur Kobo
    ("admin", "PAM, super administrateur (démo)", "admin", None, ""),
    ("suivi.maroua", "Sous-bureau de Maroua (démo)", "suivi", None, ""),
    ("lecteur", "Lecteur (démo)", "lecteur", None, ""),
    ("agent.a", "Agent du partenaire A (démo)", "agent", "A", "agent_a"),
    ("agent.b", "Agent du partenaire B (démo)", "agent", "B", "agent_b"),
)


class DemoRefused(Exception):
    """La démonstration ne peut pas être chargée (désactivée, ou fichier de démonstration illisible)."""


@dataclass(frozen=True)
class DemoAccount:
    username: str
    name: str
    role: str
    scope: str


@dataclass(frozen=True)
class Check:
    name: str
    expected: object
    obtained: object

    @property
    def ok(self) -> bool:
        return self.expected == self.obtained

    def line(self) -> str:
        if self.ok:
            return f"OK      {self.name}"
        return f"ÉCART   {self.name} : attendu {_show(self.expected)}, obtenu {_show(self.obtained)}"


def _show(value) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, default=str)
    return str(value)


# --- Comptes de test -----------------------------------------------------------------------------


def create_demo_accounts() -> list[DemoAccount]:
    """Les 21 comptes de test, recréés à l'identique, tous avec le mot de passe `DEMO_PASSWORD`."""
    users = get_user_model().objects
    hashed = make_password(settings.DEMO_PASSWORD)  # un seul calcul : les 21 comptes ont le même mot de passe
    partners = {partner.code: partner for partner in Partner.objects.all()}
    coops = {coop.code: coop for coop in Cooperative.objects.filter(code__in=DEMO_COOP_CODES)}
    specs = [(username, name, role, partners.get(code) if code else None, None, kobo)
             for username, name, role, code, kobo in STAFF_ACCOUNTS]
    specs += [(f"coop.{code.lower()}", f"Coopérative {coops[code].name} (démo)", "cooperative", None, coops[code], "")
              for code in DEMO_COOP_CODES if code in coops]
    for username, name, role, partner, coop, kobo in specs:
        user, _created = users.get_or_create(username=username)
        user.password = hashed
        user.email = f"{username}@example.org"
        user.first_name = user.last_name = ""
        user.is_active = True
        user.is_staff = user.is_superuser = role == "admin"
        user.save()
        UserProfile.objects.update_or_create(user=user, defaults={
            "role": role, "partner": partner, "cooperative": coop, "kobo_username": kobo, "display_name": name,
            "organization": STAFF_ORGANIZATIONS.get(username, ""),
        })
    order = {spec[0]: index for index, spec in enumerate(specs)}
    saved = users.filter(username__in=order).select_related("profile__partner", "profile__cooperative")
    return [
        DemoAccount(user.username, user.profile.display_name, role_of(user), scope_label(user))
        for user in sorted(saved, key=lambda user: order[user.username])
    ]


def _member_story(user, admin_esp, esp, approved: bool) -> None:
    """Journal des accès de la démonstration : la demande du membre, puis l'accès donné par l'administrateur.
    Écrit une seule fois, même si la démonstration est préparée de nouveau sans être vidée."""
    if AuditEntry.objects.filter(target=user).exists():
        return
    if approved:
        audit.record(AuditEntry.ACCESS_REQUESTED, actor=user, target=user, cooperative=esp,
                     at=dates.at_time(date_of(12), 9))
        audit.record(AuditEntry.ACCESS_GIVEN, actor=admin_esp, target=user, cooperative=esp,
                     at=dates.at_time(date_of(12), 18))
    else:
        audit.record(AuditEntry.ACCESS_REQUESTED, actor=user, target=user, cooperative=esp,
                     at=dates.at_time(date_of(18), 16, 30))


def create_demo_members() -> str:
    """Membres de la coopérative Espoir : l'un a reçu l'accès de l'administrateur, l'autre attend."""
    users = get_user_model().objects
    hashed = users.get(username="coop.esp").password  # même mot de passe de démonstration, sans nouveau hachage
    admin_esp = users.get(username="coop.esp")
    esp = Cooperative.objects.get(code="ESP")
    for username, name, code in DEMO_MEMBER_ACCOUNTS:
        user, _created = users.get_or_create(username=username)
        user.password, user.email, user.is_active = hashed, f"{username}@example.org", True
        user.is_staff = user.is_superuser = False
        user.save()
        UserProfile.objects.update_or_create(user=user, defaults={
            "role": perms.MEMBRE, "partner": None, "cooperative": esp if code else None, "display_name": name,
        })
        if code:
            AccessRequest.objects.update_or_create(user=user, defaults={
                "cooperative": esp, "status": AccessRequest.APPROVED, "created_at": dates.at_time(date_of(12), 9),
                "decided_at": dates.at_time(date_of(12), 18), "decided_by": admin_esp, "all_cooperatives": False,
            })
        else:
            AccessRequest.objects.update_or_create(user=user, defaults={
                "cooperative": esp, "status": AccessRequest.PENDING, "created_at": dates.at_time(date_of(18), 16, 30),
                "decided_at": None, "decided_by": None, "all_cooperatives": False,
            })
        _member_story(user, admin_esp, esp, approved=bool(code))
    return "Membres de la coopérative Espoir : 1 avec l'accès (lecture seule), 1 demande d'accès en attente."


def create_demo_agencies() -> str:
    """Un compte de lecture par agence du projet et un administrateur des contenus de la FAO ; le PAM, chef de file,
    a le compte « admin »."""
    users = get_user_model().objects
    hashed = users.get(username="lecteur").password  # même mot de passe de démonstration
    for username, code in DEMO_AGENCY_ACCOUNTS:
        user, _created = users.get_or_create(username=username)
        user.password, user.email, user.is_active = hashed, f"{username}@example.org", True
        user.is_staff = user.is_superuser = False
        user.save()
        UserProfile.objects.update_or_create(user=user, defaults={
            "role": perms.LECTEUR, "partner": None, "cooperative": None, "organization": code,
            "display_name": f"{code} (démo)",
        })
    for username, code in DEMO_AGENCY_ADMIN_ACCOUNTS:
        user, _created = users.get_or_create(username=username)
        user.password, user.email, user.is_active = hashed, f"{username}@example.org", True
        user.is_staff = user.is_superuser = False
        user.save()
        UserProfile.objects.update_or_create(user=user, defaults={
            "role": perms.AGENCY_ADMIN, "partner": None, "cooperative": None, "organization": code,
            "display_name": f"Administration des contenus {code} (démo)",
        })
    codes = ", ".join(code for _username, code in DEMO_AGENCY_ACCOUNTS)
    return (f"Comptes de lecture : {codes} (mêmes écrans, courriel du lundi, téléchargement des données) ; "
            "administrateur des contenus de la FAO.")


def date_of(day: int):
    """Jour d'avril 2027, le mois de la démonstration."""
    return dates.today().replace(day=day)


# --- Chargement complet ----------------------------------------------------------------------------


def clear_media_folder(name: str) -> None:
    """Vide un dossier de fichiers de la démonstration. Un fichier ouvert ailleurs (téléchargement en cours,
    sous Windows) n'arrête pas la remise à zéro : il est signalé dans le journal et reste sur le disque."""
    root = Path(settings.MEDIA_ROOT).resolve()
    folder = (root / name).resolve()
    if not (folder.is_dir() and folder.parent == root):
        return
    try:
        shutil.rmtree(folder)
    except OSError as error:
        logger.warning("Dossier de démonstration %s vidé en partie seulement : %s", folder, error)


def reset_demo_data() -> None:
    """Vide les données de démonstration : modules, plans, Kobo simulé, comptes de test, fichiers de preuve.
    Les autres comptes (créés à la main) sont gardés."""
    run_hooks("demo_reset")
    AuditEntry.objects.all().delete()
    FollowUp.objects.all().delete()
    ImportRun.objects.all().delete()
    Plan.objects.all().delete()
    get_user_model().objects.filter(username__in=all_demo_usernames()).delete()
    Cooperative.objects.all().delete()
    Market.objects.all().delete()
    Partner.objects.all().delete()
    MockSubmission.objects.all().delete()
    SyncRun.objects.all().delete()
    KoboExchange.objects.all().delete()
    for name in MEDIA_FOLDERS:
        clear_media_folder(name)


def mark_old_visits_validated(days: int = RECENT_DAYS) -> int:
    """Histoire de la démonstration : le sous-bureau a déjà validé dans Kobo les visites anciennes ;
    celles de la dernière semaine attendent. Aucun refus : les chiffres ne changent pas."""
    limit = dates.today() - timedelta(days=days)
    rows = []
    for row in MockSubmission.objects.filter(asset_uid=get_form("suivi").mock_uid):
        try:
            visit = parse_day(row.payload.get("date_visite"))
        except SubmissionError:
            continue
        if visit <= limit:
            record = validation_record(APPROVED, VALIDATOR, at=dates.at_time(visit + timedelta(days=2), 10))
            row.payload = {**row.payload, "_validation_status": record}
            rows.append(row)
    MockSubmission.objects.bulk_update(rows, ["payload"], batch_size=500)
    return len(rows)


def run_demo_setup(reset: bool = False, stdout=None) -> list[str]:
    """Charge toute la démonstration, dans l'ordre, et renvoie le résumé ligne par ligne."""
    if not settings.DEMO_MODE:
        raise DemoRefused("Démonstration désactivée (DEMO_MODE=0) : rien n'a été modifié.")
    if hosted() and settings.DEMO_PASSWORD == settings.DEFAULT_DEMO_PASSWORD:
        raise DemoRefused("Démonstration en ligne : le mot de passe publié avec le code ouvrirait les comptes à tout "
                          "le monde. Dans .env, écrivez un autre DEMO_PASSWORD : rien n'a été modifié.")
    lines: list[str] = []

    def step(line: str) -> None:
        lines.append(line)
        if stdout is not None:
            stdout.write(line)

    with transaction.atomic():
        if reset:
            reset_demo_data()
            step("Base de démonstration vidée.")
        ensure_partners()
        ensure_markets()
        with open(Path(settings.DEMO_DATA_DIR) / PLANS_FILE, "rb") as handle:
            result = apply_plan_workbook(handle, filename=PLANS_FILE)
        if not result.ok:
            raise DemoRefused("Plans de démonstration illisibles : " + " ; ".join(result.errors[:3]))
        step(f"Plans : {result.total_cooperatives} coopératives, {result.total_commitments} engagements.")
        count = load_demo_submissions()
        validated = mark_old_visits_validated()
        step(f"Kobo simulé : {count} soumissions de suivi, dont {validated} déjà validées par le sous-bureau.")
        for line in run_hooks("demo_load"):
            if line:
                step(line)
        for run in sync_all():
            step(f"Synchronisation « {get_form(run.form).title} » : {sync_summary(run)}.")
        accounts = create_demo_accounts()
        step(f"Comptes de test : {len(accounts)} (mot de passe : réglage DEMO_PASSWORD, voir docs/COMPTES_DE_TEST.md).")
        step(create_demo_members())
        step(create_demo_agencies())
        for line in run_hooks("demo_finish"):
            if line:
                step(line)
    return lines


# --- Contrôles des chiffres attendus ---------------------------------------------------------------


def load_expected() -> dict:
    return json.loads((Path(settings.DEMO_DATA_DIR) / EXPECTED_FILE).read_text(encoding="utf-8"))


def _iso(day) -> str | None:
    return day.isoformat() if day else None


def _number(value: Decimal | None):
    if value is None:
        return None
    return int(value) if value == value.to_integral_value() else float(value)


def _late_rows(data) -> list[dict]:
    return [{
        "engagement": row.commitment.code, "cooperative": row.cooperative.name, "code_cooperative": row.cooperative.code,
        "commune": row.cooperative.commune, "texte": row.commitment.text, "domaine": row.commitment.domain,
        "echeance": row.commitment.due_date.isoformat(), "jours_de_retard": row.status.days_late,
    } for row in data.late_rows]


def _espoir_rows() -> dict:
    espoir = Cooperative.objects.filter(code="ESP").first()
    if espoir is None:
        return {}
    rows = {}
    for row in sorted(plan_view(espoir).rows, key=lambda row: row.commitment.code):
        item, status = row.commitment, row.status
        rows[item.code] = {
            "texte": item.text, "categorie": status.category,
            "valeur": decimal_text(status.value) if status.value is not None else None,
            "cible": _number(item.target), "unite": item.unit or None, "echeance": item.due_date.isoformat(),
        }
    return rows


def plan_checks(expected: dict) -> list[Check]:
    """Module « Plans d'engagement » : tableau de bord, retards, visites, échéances, plan d'Espoir."""
    exp = expected["plans"]
    coops = Cooperative.objects.all()
    data = dashboard_data(coops)
    visits = last_visits(coops, dates.today())
    no_visit = [{
        "code_cooperative": row.cooperative.code, "cooperative": row.cooperative.name, "commune": row.cooperative.commune,
        "derniere_visite": _iso(row.last_visit), "jours": row.days,
    } for row in data.no_visit_rows]
    near = [{
        "engagement": row.commitment.code, "cooperative": row.cooperative.name,
        "echeance": row.commitment.due_date.isoformat(), "jours_restants": row.status.days_left,
    } for row in data.near_rows]
    by_coop = {row.cooperative.code: {"engagements": row.total, "realises": row.done, "pct": row.pct} for row in data.by_coop}
    mail_checks = resolve("digest.demo.checks")
    return [
        Check("Date simulée", exp["date_du_jour"], dates.today().isoformat()),
        Check("Coopératives", exp["cooperatives"], data.coops_total),
        Check("Plans chargés", exp["plans_charges"], data.plans_loaded),
        Check("Engagements", exp["engagements"], data.engagements),
        Check("Engagements par état", exp["par_etat"], {key: data.by_category.get(key, 0) for key in exp["par_etat"]}),
        Check("Avancement moyen (%)", exp["avancement_moyen_pct"], data.progress_pct),
        Check("Coopératives avec un retard", exp["cooperatives_avec_retard"], data.late_coops),
        Check("Avancement par coopérative", exp["avancement_par_cooperative"], by_coop),
        Check("Ordre des coopératives (avancement décroissant)", list(exp["avancement_par_cooperative"]), list(by_coop)),
        Check("Avancement par domaine", exp["avancement_par_domaine"],
              {row.domain: {"engagements": row.total, "realises": row.done, "pct": row.pct} for row in data.by_domain}),
        Check("Évolution mensuelle", exp["evolution_mensuelle"],
              {f"{point.month:%Y-%m}": {"realises": point.done, "pct": point.pct} for point in data.monthly}),
        Check("Engagements en retard (ordre et détail)", exp["engagements_en_retard"], _late_rows(data)),
        Check("Sans visite depuis plus de 30 jours", exp["sans_visite_plus_30_jours"], no_visit),
        Check("Échéances dans les 14 jours", exp["echeances_dans_14_jours"], near),
        Check("Plan de la coopérative Espoir", exp["espoir"], _espoir_rows()),
        Check("Visites reçues de Kobo", exp["soumissions_kobo"], FollowUp.objects.count()),
        Check("Dernière visite par coopérative", exp["derniere_visite"],
              {coop.code: _iso(visits.get(coop.pk)) for coop in coops.order_by("pk")}),
        *(mail_checks(expected) if mail_checks else []),
    ]


def account_checks(expected: dict) -> list[Check]:
    exp = expected["comptes_de_test"]
    users = list(get_user_model().objects.filter(username__in=demo_usernames(), is_active=True)
                 .select_related("profile__partner", "profile__cooperative"))
    hashes = {user.password for user in users}
    password_ok = bool(hashes) and all(check_password(settings.DEMO_PASSWORD, hashed) for hashed in hashes)
    expected_roles = {name: ("cooperative" if name.startswith("coop.") else name.split(".")[0]) for name in exp["identifiants"]}
    expected_roles["suivi.maroua"] = "suivi"
    agents = {user.username: perms.followed_cooperatives(user).count() for user in users if role_of(user) == "agent"}
    linked = sum(1 for user in users if role_of(user) == "cooperative" and user.profile.cooperative_id
                 and user.username == f"coop.{user.profile.cooperative.code.lower()}")
    return [
        Check("Comptes de test", exp["nombre"], len(users)),
        Check("Identifiants des comptes", sorted(exp["identifiants"]), sorted(user.username for user in users)),
        Check("Profils des comptes", expected_roles, {user.username: role_of(user) for user in users}),
        Check("Périmètre des agents (coopératives)", {"agent.a": 9, "agent.b": 7}, agents),
        Check("Comptes coopérative reliés à leur coopérative", 16, linked),
        Check("Connexion avec le mot de passe de démonstration", True, password_ok),
        Check("Agences et MINADER (comptes de lecture)", dict(DEMO_AGENCY_ACCOUNTS),
              dict(get_user_model().objects.filter(username__in=demo_agency_usernames(), profile__role=perms.LECTEUR)
                   .values_list("username", "profile__organization"))),
        Check("Agences (administrateurs des contenus)", dict(DEMO_AGENCY_ADMIN_ACCOUNTS),
              dict(get_user_model().objects.filter(username__in=demo_agency_admin_usernames(),
                                                   profile__role=perms.AGENCY_ADMIN)
                   .values_list("username", "profile__organization"))),
        Check("Membres de coopérative (accès donné, demande en attente)", {"membre.esp": "ESP", "demande.esp": None},
              {user.username: (user.profile.cooperative.code if user.profile.cooperative_id else None)
               for user in get_user_model().objects.filter(username__in=demo_member_usernames())
               .select_related("profile__cooperative")}),
    ]


def after_simulation_checks(expected: dict) -> list[Check]:
    """Le scénario du jury, joué puis annulé : ESP-04 « Réalisé » au 19 avril dans Kobo, puis synchronisation."""
    exp = expected["apres_simulation_kobo"]
    commitment = Commitment.objects.filter(code="ESP-04").first()
    if commitment is None:
        return [Check("Simulation Kobo : engagement ESP-04 présent", True, False)]
    author = get_user_model().objects.filter(username="suivi.maroua").first()
    label = "Après la simulation Kobo (essai annulé ensuite)"
    with transaction.atomic():
        create_mock_submission(author, {
            "engagement": commitment, "date_visite": dates.today(), "etat": "realise",
            "valeur_atteinte": None, "commentaire": "Compte rendu affiché au magasin.",
        })
        run_sync(form="suivi")
        data = dashboard_data(Cooperative.objects.all())
        done, _total, espoir_pct = cooperative_progress(commitment.plan.cooperative)
        checks = [
            Check(f"{label} : réalisés", exp["realises"], data.by_category.get("realise", 0)),
            Check(f"{label} : avancement moyen (%)", exp["avancement_moyen_pct"], data.progress_pct),
            Check(f"{label} : engagements en retard", exp["engagements_en_retard"], len(data.late_rows)),
            Check(f"{label} : coopératives avec un retard", exp["cooperatives_avec_retard"], data.late_coops),
            Check(f"{label} : avancement d'Espoir (%)", exp["espoir_pct"], espoir_pct),
            Check(f"{label} : engagements réalisés d'Espoir", exp["espoir_realises"], done),
        ]
        subject = resolve("digest.services.weekly_subject")
        if subject is not None:
            checks.append(Check(f"{label} : objet du courriel", exp["objet_courriel"], subject(dates.today())))
        transaction.set_rollback(True)
    return checks


def collect_demo_checks(expected: dict | None = None, simulate: bool = True) -> list[Check]:
    """Tous les contrôles : ceux de chaque module actif, les comptes, puis le scénario Kobo (annulé)."""
    expected = expected or load_expected()
    checks: list[Check] = []
    for module_checks in run_hooks("demo_checks", expected):
        checks.extend(module_checks)
    checks.extend(account_checks(expected))
    if simulate:
        checks.extend(after_simulation_checks(expected))
    return checks
