"""Démonstration du module « Nutrition et conseils » : messages SBCC et conseils par filière (référentiel),
séances dans le Kobo simulé (elles arrivent ensuite par la synchronisation, comme sur le terrain)."""
from __future__ import annotations

import csv
from datetime import datetime, timedelta
from pathlib import Path

from django.conf import settings

from django.contrib.auth import get_user_model
from django.utils import translation

from core import dates, review
from kobo.demo import demo_payload, store_submissions
from kobo.registry import get_form
from plans.models import Cooperative
from sbcc.kobo import message_codes
from sbcc.models import FACILITATORS, KINDS, CropAdvice, SbccMessage, SbccSession

MESSAGES_FILE = "sbcc_messages.csv"
SESSIONS_FILE = "sbcc_seances_demo.csv"
ADVICE_FILE = Path(__file__).resolve().parent / "data" / "conseils_filieres.csv"
with translation.override("fr"):
    KIND_CODES = {str(label): code for code, label in KINDS.items()}
    FACILITATOR_CODES = {str(label): code for code, label in FACILITATORS.items()}


def _rows(path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


def reset() -> None:
    from core.demo import clear_media_folder
    from sbcc.models import IMAGE_FOLDER

    SbccSession.objects.all().delete()
    SbccMessage.objects.all().delete()
    CropAdvice.objects.all().delete()
    clear_media_folder(IMAGE_FOLDER)


def load_messages(rows: list[dict]) -> list[SbccMessage]:
    return [SbccMessage.objects.update_or_create(code=row["code"], defaults={
        "theme": row["theme"], "title": row["titre"], "text": row["message"], "audience": row["public"],
        "status": row["statut"], "position": index})[0] for index, row in enumerate(rows)]


def load_advice(rows: list[dict] | None = None) -> list[CropAdvice]:
    """Conseils par filière (fichier `sbcc/data/conseils_filieres.csv`, mis à jour par les services techniques)."""
    rows = _rows(ADVICE_FILE) if rows is None else rows
    return [CropAdvice.objects.update_or_create(code=row["code"], defaults={
        "sector": row["filiere"], "months": row["mois"], "title": row["titre"], "text": row["conseil"],
        "stock_item": row["article_stock"], "price_product": row["produit_prix"], "status": row["statut"],
        "position": index})[0] for index, row in enumerate(rows)]


def session_payloads(rows: list[dict]) -> list[dict]:
    """Séances du fichier → soumissions Kobo de l'agent du partenaire, numérotées dans l'ordre des dates."""
    form = get_form("sbcc")
    partners = dict(Cooperative.objects.values_list("code", "partner__code"))
    ordered = sorted(enumerate(rows), key=lambda pair: (pair[1]["date"], pair[0]))
    payloads = []
    for number, (_index, row) in enumerate(ordered, start=1):
        day = datetime.strptime(row["date"], "%Y-%m-%d").date()
        fields = {
            "cooperative": row["code_cooperative"], "date_seance": row["date"], "theme": row["theme"],
            "type_seance": KIND_CODES[row["type"]], "messages": " ".join(message_codes(row["messages"])),
            "animateur": FACILITATOR_CODES[row["animateur"]], "femmes": row["participants_femmes"],
            "hommes": row["participants_hommes"], "jeunes": row["dont_jeunes_15_35"], "lieu": row["lieu"],
        }
        account = f"agent.{(partners.get(row['code_cooperative']) or 'a').lower()}"
        payloads.append(demo_payload(form, form.id_base + number, account, fields, dates.at_time(day, 16, 0)))
    return payloads


def load() -> str:
    """Sans remise à zéro, un second chargement ne change rien (mises à jour au lieu de doublons)."""
    data = Path(settings.DEMO_DATA_DIR)
    messages = load_messages(_rows(data / MESSAGES_FILE))
    advice = load_advice()
    count = store_submissions(get_form("sbcc"), session_payloads(_rows(data / SESSIONS_FILE)))
    sectors = len({item.sector for item in advice})
    return (f"Nutrition et conseils : {len(messages)} messages SBCC, {len(advice)} conseils pour {sectors} filières ; "
            f"{count} séances dans le Kobo simulé.")


# Une proposition de la FAO attend la validation de la coordination : elle montre le circuit, sans changer les chiffres attendus.
PENDING_ADVICE = {
    "sector": "riz", "months": "6,7", "title": "Semer des variétés à cycle court",
    "text": ("Quand les pluies arrivent tard, semez une variété de riz à cycle court (90 à 100 jours) : la récolte "
             "se fait avant la fin des pluies et le grain sèche mieux."),
}


def finish() -> str:
    author = get_user_model().objects.filter(username="admin.fao").first()
    if author is None:
        return ""
    CropAdvice.objects.filter(title=PENDING_ADVICE["title"]).delete()
    taken = set(CropAdvice.objects.filter(code__startswith="RIZ-").values_list("code", flat=True))
    number = next(n for n in range(1, 100) if f"RIZ-{n:02d}" not in taken)
    CropAdvice.objects.create(
        code=f"RIZ-{number:02d}", position=len(taken), **PENDING_ADVICE,
        review_status=review.PENDING, organization="FAO", proposed_by=author,
        proposed_at=dates.at_time(dates.today() - timedelta(days=1), 10, 15),
    )
    return "Contenus : 1 conseil de la FAO attend la validation de la coordination."


def checks(expected: dict) -> list:
    from core.demo import Check
    from sbcc.services import session_stats

    exp = expected["sbcc"]
    stats = session_stats(SbccSession.objects.all())
    return [
        Check("Messages SBCC", exp["messages"], review.published(SbccMessage.objects.all()).count()),
        Check("Contenus en attente de validation de la coordination", 1,
              CropAdvice.objects.filter(review_status=review.PENDING).count()
              + SbccMessage.objects.filter(review_status=review.PENDING).count()),
        Check("Séances SBCC (reçues de Kobo)", exp["seances"], stats.sessions),
        Check("Participants SBCC : femmes, hommes, dont jeunes", [exp["femmes"], exp["hommes"], exp["jeunes"]],
              [stats.women, stats.men, stats.youth]),
        Check("Séances SBCC par thème", exp["par_theme"], {row.code: row.count for row in stats.by_theme}),
    ]
