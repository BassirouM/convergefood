"""Données de démonstration du registre : une fiche par coopérative et une mise à jour dans chaque état."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile

from core import dates
from core.templatetags.fr import date_fr
from registry import documents
from registry.models import CooperativeDocument, CooperativeSheet, SheetUpdate
from registry.pdf import one_page

FOOTER = "Document fictif créé pour la démonstration ConvergeFood. Il n'a aucune valeur juridique."

# Surface moyenne cultivée par membre (ha), selon la filière ; lait et œufs : pâturages et poulaillers.
AREA_PER_MEMBER = {"riz": Decimal("0.6"), "mais": Decimal("1.2"), "sorgho": Decimal("1.4"), "niebe": Decimal("1.0"),
                   "oignon": Decimal("0.4"), "lait": Decimal("0.8"), "oeufs": Decimal("0.1")}
DEPARTMENT_CODES = {"Mayo-Danay": "MD", "Logone-et-Chari": "LC", "Diamaré": "DI", "Mayo-Sava": "MS",
                    "Mayo-Tsanaga": "MT", "Mayo-Kani": "MK"}


def _at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=dates.DOUALA)


def reset() -> None:
    from core.demo import clear_media_folder

    CooperativeDocument.objects.all().delete()
    clear_media_folder(documents.FOLDER)
    SheetUpdate.objects.all().delete()
    CooperativeSheet.objects.all().delete()


def _sheets(users: dict) -> None:
    from plans.models import Cooperative

    for index, coop in enumerate(Cooperative.objects.select_related("partner").order_by("code")):
        seed = sum(ord(letter) for letter in coop.code)
        CooperativeSheet.objects.update_or_create(cooperative=coop, defaults={
            "young_members": round(coop.members * (18 + seed % 9) / 100),
            "area_ha": (AREA_PER_MEMBER.get(coop.sector, Decimal(1)) * coop.members).quantize(Decimal("1")),
            "storage_t": Decimal(40 + (seed % 7) * 20),
            "registration": f"EN/{DEPARTMENT_CODES.get(coop.department, 'EN')}/COOP/{2018 + seed % 5}/{index + 11:03d}",
            "last_assembly": date(2027, 1 + seed % 3, 4 + seed % 20),
            "confirmed_at": _at(date(2027, 2, 1 + seed % 25), 10),
            "confirmed_by": users.get("agent.a" if coop.partner.code == "A" else "agent.b"),
        })


def finish() -> str:
    """Après la création des comptes : fiches des 16 coopératives et trois mises à jour (en attente,
    confirmée, renvoyée). La mise à jour en attente n'est pas appliquée : les chiffres attendus ne bougent pas."""
    from plans.models import Cooperative

    users = {user.username: user for user in get_user_model().objects.filter(
        username__in=["coop.esp", "coop.lum", "coop.reu", "agent.a", "agent.b"])}
    _sheets(users)
    SheetUpdate.objects.all().delete()
    lum = Cooperative.objects.get(code="LUM")
    lum_sheet = lum.sheet
    SheetUpdate.objects.create(
        cooperative=lum, status=SheetUpdate.CONFIRMED, proposed_by=users.get("coop.lum"),
        proposed_at=_at(date(2027, 4, 13), 9, 30), decided_by=users.get("agent.a"),
        decided_at=_at(date(2027, 4, 15), 11),
        changes={"storage_t": [str(lum_sheet.storage_t.quantize(Decimal("0.1"))), "100.0"],
                 "last_assembly": [lum_sheet.last_assembly.isoformat(), "2027-03-28"]},
        note="Nouveau magasin de 100 t reçu ; assemblée générale tenue le 28 mars.",
    )
    lum_sheet.storage_t, lum_sheet.last_assembly = Decimal("100"), date(2027, 3, 28)
    lum_sheet.confirmed_at, lum_sheet.confirmed_by = _at(date(2027, 4, 15), 11), users.get("agent.a")
    lum_sheet.save()
    reu = Cooperative.objects.get(code="REU")
    SheetUpdate.objects.create(
        cooperative=reu, status=SheetUpdate.RETURNED, proposed_by=users.get("coop.reu"),
        proposed_at=_at(date(2027, 4, 14), 15), decided_by=users.get("agent.b"),
        decided_at=_at(date(2027, 4, 16), 8, 45),
        changes={"last_assembly": [reu.sheet.last_assembly.isoformat(), "2027-03-30"]},
        remark="La date de l'assemblée générale ne correspond pas au procès-verbal déposé : corrigez-la.",
    )
    esp = Cooperative.objects.get(code="ESP")
    SheetUpdate.objects.create(
        cooperative=esp, status=SheetUpdate.PENDING, proposed_by=users.get("coop.esp"),
        proposed_at=_at(dates.today().replace(day=18), 10, 15),
        changes={"members": [esp.members, esp.members + 3], "women_members": [esp.women_members, esp.women_members + 2],
                 "young_members": [esp.sheet.young_members, 13],
                 "last_assembly": [esp.sheet.last_assembly.isoformat(), "2027-04-12"]},
        note="Trois adhésions votées à l'assemblée du 12 avril, dont deux femmes.",
    )
    count = _documents()
    return (f"Registre : 16 fiches, {count} documents ; mises à jour : 1 à confirmer (Espoir), 1 confirmée (Lumière), "
            "1 renvoyée (Réussite).")


def _statutes(coop, day: date) -> list[str]:
    return [
        f"Société coopérative simplifiée des producteurs de la filière {coop.get_sector_display()} de {coop.commune} "
        f"({coop.department}), région de l'{coop.region}.",
        f"Numéro d'enregistrement : {coop.sheet.registration}. Siège : {coop.commune}.",
        "Article 1. La coopérative regroupe des producteurs de la commune qui adhèrent librement à ses statuts.",
        "Article 2. Elle a pour objet de produire, stocker et vendre ensemble les récoltes de ses membres, et de "
        "leur faciliter l'accès aux intrants et aux formations.",
        "Article 3. L'assemblée générale réunit tous les membres au moins une fois par an. Chaque membre dispose "
        "d'une voix.",
        "Article 4. Le conseil d'administration élit le bureau : la Présidence, le Secrétariat et la Trésorerie.",
        "Article 5. Les comptes, les procès-verbaux et la fiche de stock sont tenus à la disposition des membres.",
        f"Statuts adoptés en assemblée générale constitutive le {date_fr(day)}.",
    ]


def _assembly(coop, day: date, present: int, second_resolution: str) -> list[str]:
    return [
        f"Coopérative {coop.name}, {coop.commune}. Assemblée générale ordinaire du {date_fr(day)}.",
        f"Membres présents ou représentés : {present} sur {coop.members}. Le quorum est atteint.",
        "Ordre du jour : rapport d'activités, situation du magasin et des stocks, avancement du plan "
        "d'engagement, questions diverses.",
        "Résolution 1. Le rapport d'activités et les comptes de l'exercice sont adoptés.",
        second_resolution,
        "Résolution 3. La coopérative poursuit les engagements de son plan avec l'appui de son partenaire.",
        "Procès-verbal signé par la Présidence et le Secrétariat.",
    ]


def _espoir_extras(coop, statutes_day: date) -> list[tuple]:
    partner = f"partenaire {coop.partner.code}"
    grown = _assembly(coop, date(2027, 4, 12), round(coop.members * 0.8),
                      f"Résolution 2. Trois nouvelles adhésions sont acceptées, dont deux femmes. La coopérative compte "
                      f"désormais {coop.members + 3} membres, dont {coop.women_members + 2} femmes.")
    return [
        (CooperativeDocument.RULES, "Règlement intérieur", statutes_day, _at(date(2027, 2, 3), 9), [
            "Adhésion : toute demande est examinée par le conseil d'administration, puis votée en assemblée générale.",
            "Cotisation : son montant est fixé chaque année par l'assemblée générale.",
            "Magasin : chaque livraison est pesée et inscrite sur la fiche de stock en présence du membre.",
            "Documents : les statuts, les procès-verbaux et les rapports sont consultables par tous les membres, "
            "y compris dans l'application de la coopérative.",
            "Discipline : tout manquement est examiné par le conseil d'administration, qui entend le membre concerné.",
        ]),
        (CooperativeDocument.ASSEMBLY, "Procès-verbal de l'assemblée générale du 12 avril 2027", date(2027, 4, 12),
         _at(date(2027, 4, 18), 10, 10), grown),
        (CooperativeDocument.REPORT, "Rapport d'activités 2026", date(2027, 1, 30), _at(date(2027, 2, 3), 9, 5), [
            f"Coopérative {coop.name}, {coop.commune} : rapport présenté à l'assemblée générale.",
            f"Membres au 31 décembre 2026 : {coop.members}, dont {coop.women_members} femmes.",
            f"Activités : préparation des parcelles, campagne de {coop.get_sector_display()}, stockage au magasin de "
            "la coopérative, ventes groupées.",
            f"Accompagnement : plan d'engagement signé avec le {partner}, visites de suivi de son agent, séances de "
            "sensibilisation.",
            "Difficultés : accès aux semences améliorées et coût du transport vers les marchés.",
            "Priorités pour 2027 : tenir la fiche de stock à jour, augmenter les ventes groupées, former les membres "
            "aux bonnes pratiques de stockage.",
        ]),
        (CooperativeDocument.CONTRACT, f"Convention d'accompagnement avec le {partner}", date(2026, 10, 1),
         _at(date(2027, 2, 3), 9, 10), [
            f"Convention d'accompagnement entre la coopérative {coop.name} et le {partner}, dans le cadre du "
            "programme ConvergeFood.",
            "Le partenaire accompagne la coopérative dans la mise en œuvre de son plan d'engagement : visites de "
            "suivi, appui à la tenue des documents et à la vente groupée.",
            "L'agent du partenaire consulte le plan et la fiche de la coopérative ; la coordination du programme confirme les mises à jour.",
            "Durée : du 1er octobre 2026 au 30 septembre 2027, renouvelable.",
            "Signée par la Présidence de la coopérative et la direction du partenaire.",
        ]),
    ]


def _documents() -> int:
    """Statuts et procès-verbal de la dernière assemblée pour chaque coopérative ; quatre de plus pour Espoir."""
    from plans.models import Cooperative

    admins = {user.username: user for user in get_user_model().objects.filter(username__startswith="coop.")}
    last_day = dates.today() - timedelta(days=1)
    count = 0
    for coop in Cooperative.objects.select_related("partner", "sheet").order_by("code"):
        seed = sum(ord(letter) for letter in coop.code)
        sheet = coop.sheet
        statutes_day = date(int(sheet.registration.split("/")[3]), 2 + seed % 9, 5 + seed % 20)
        joined = _at(date(2027, 2, 1 + seed % 25), 9)
        present = round(coop.members * (62 + seed % 20) / 100)
        entries = [
            (CooperativeDocument.STATUTES, f"Statuts de la coopérative {coop.name}", statutes_day, joined,
             _statutes(coop, statutes_day)),
            (CooperativeDocument.ASSEMBLY, f"Procès-verbal de l'assemblée générale du {date_fr(sheet.last_assembly)}",
             sheet.last_assembly, _at(min(sheet.last_assembly + timedelta(days=3), last_day), 11),
             _assembly(coop, sheet.last_assembly, present,
                       "Résolution 2. Les entrées et sorties du magasin sont inscrites sur la fiche de stock et "
                       "contrôlées chaque mois par la Trésorerie.")),
        ]
        if coop.code == "ESP":
            entries += _espoir_extras(coop, statutes_day)
        for category, title, day, uploaded_at, paragraphs in entries:
            content = one_page(title, paragraphs, FOOTER)
            document = CooperativeDocument(cooperative=coop, title=title, category=category, document_date=day,
                                           size=len(content), uploaded_by=admins.get(f"coop.{coop.code.lower()}"),
                                           uploaded_at=uploaded_at)
            document.file.save("document.pdf", ContentFile(content), save=False)
            document.save()
            count += 1
    return count


def checks(expected: dict) -> list:
    from core.demo import Check

    states = dict(SheetUpdate.objects.values_list("cooperative__code", "status"))
    return [
        Check("Fiches des coopératives (registre)", 16, CooperativeSheet.objects.count()),
        Check("Documents des coopératives (fichiers présents)", 36,
              sum(1 for document in CooperativeDocument.objects.all() if document.file.storage.exists(document.file.name))),
        Check("Mises à jour de fiche (à confirmer, confirmée, renvoyée)",
              {"ESP": SheetUpdate.PENDING, "LUM": SheetUpdate.CONFIRMED, "REU": SheetUpdate.RETURNED}, states),
    ]
